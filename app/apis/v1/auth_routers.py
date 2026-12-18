from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse as Response

from app.core import config
from app.core.config import Env
from app.dtos.auth import (
    LoginRequest,
    LoginResponse,
    OAuthLoginRequest,
    OAuthPendingResponse,
    OAuthStartResponse,
    SignUpRequest,
    TokenRefreshResponse,
)
from app.models.users import User, UserStatus
from app.repositories.user_repository import UserRepository
from app.services.auth import AuthService
from app.services.jwt import JwtService
from app.services.social_auth import SIGNUP_TTL_SECONDS, SocialAuthService, error, get_provider, start
from app.services.user_withdrawal import account_not_found

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(
    request: SignUpRequest,
    auth_service: Annotated[AuthService, Depends(AuthService)],
) -> Response:
    await auth_service.signup(request)
    return Response(content={"detail": "회원가입이 성공적으로 완료되었습니다."}, status_code=status.HTTP_201_CREATED)


@auth_router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(
    request: LoginRequest,
    auth_service: Annotated[AuthService, Depends(AuthService)],
) -> Response:
    user = await auth_service.authenticate(request)
    return await _login_response(auth_service, user)


async def _login_response(auth_service: AuthService, user: User) -> Response:
    """JWT 발급 + refresh 쿠키 (2번 로그인과 소셜 로그인이 같이 쓴다)."""
    tokens = await auth_service.login(user)
    resp = Response(
        content=LoginResponse(access_token=str(tokens["access_token"])).model_dump(), status_code=status.HTTP_200_OK
    )
    resp.set_cookie(
        key="refresh_token",
        value=str(tokens["refresh_token"]),
        httponly=True,
        secure=True if config.ENV == Env.PROD else False,
        domain=config.COOKIE_DOMAIN or None,
        # 쿠키 수명은 refresh 토큰 수명(초)으로 둔다 (expires에 epoch를 넘기면 "지금부터 N초"로 해석됨)
        max_age=config.REFRESH_TOKEN_EXPIRE_MINUTES * 60,
    )
    return resp


@auth_router.get("/token/refresh", response_model=TokenRefreshResponse, status_code=status.HTTP_200_OK)
async def token_refresh(
    jwt_service: Annotated[JwtService, Depends(JwtService)],
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> Response:
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is missing.")
    verified = jwt_service.verify_jwt(token=refresh_token, token_type="refresh")
    # 탈퇴 계정의 남은 refresh 토큰으로는 재발급하지 않는다 (API 7, REQ-AUTH-005)
    user = await UserRepository().get_user(verified.payload["user_id"])
    if user is None or user.status == UserStatus.WITHDRAWN:
        raise account_not_found()
    access_token = verified.access_token
    return Response(
        content=TokenRefreshResponse(access_token=str(access_token)).model_dump(), status_code=status.HTTP_200_OK
    )


@auth_router.post("/logout", status_code=status.HTTP_200_OK)
async def logout() -> Response:
    """로그아웃 (REQ-AUTH-002): httpOnly refresh 쿠키를 지운다. access 토큰은 클라이언트가 버린다."""
    resp = Response(content={"detail": "로그아웃되었어요."}, status_code=status.HTTP_200_OK)
    resp.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=True if config.ENV == Env.PROD else False,
        domain=config.COOKIE_DOMAIN or None,
    )
    return resp


@auth_router.get("/oauth/{provider}/start", response_model=OAuthStartResponse)
async def oauth_start(provider: str, redirect_uri: Annotated[str, Query(max_length=300)]) -> OAuthStartResponse:
    """API 4-4 (REQ-AUTH-007): 카카오·네이버 로그인 주소와 서버가 서명한 state(10분)를 준다. 키가 없으면 501."""
    return OAuthStartResponse(**start(get_provider(provider), redirect_uri))


@auth_router.post(
    "/oauth/{provider}",
    response_model=LoginResponse,
    responses={202: {"model": OAuthPendingResponse}},
)
async def oauth_login(
    provider: str,
    request: OAuthLoginRequest,
    auth_service: Annotated[AuthService, Depends(AuthService)],
) -> Response:
    """API 4-3 (REQ-AUTH-007): 가입한 계정이면 2번 로그인과 같은 JWT, 처음이면 202와 가입 토큰.
    가입 토큰과 성별·생년월일(만 19세 이상)을 보내면 계정을 만들고 로그인한다. 동의는 이메일 가입처럼 다음 화면에서 받는다."""
    p = get_provider(provider)
    social = SocialAuthService()
    if request.oauth_signup_token:
        if request.sex is None or request.birth_date is None:
            raise error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "성별과 생년월일을 넣어 주세요.")
        user = await social.signup(p, request.oauth_signup_token, request.sex, request.birth_date)
        return await _login_response(auth_service, user)
    if not (request.authorization_code and request.state and request.redirect_uri):
        raise error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "로그인 정보가 빠졌어요. 처음부터 다시 해 주세요.")
    result = await social.login_or_pending(p, request.authorization_code, request.state, request.redirect_uri)
    if isinstance(result, str):
        body = OAuthPendingResponse(oauth_signup_token=result, expires_in=SIGNUP_TTL_SECONDS)
        return Response(content=body.model_dump(), status_code=status.HTTP_202_ACCEPTED)
    return await _login_response(auth_service, result)
