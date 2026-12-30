from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi import Response as EmptyResponse
from fastapi.responses import ORJSONResponse as Response

from app.core import config
from app.core.config import Env
from app.dependencies.security import get_request_user
from app.dtos.users import UserInfoResponse, UserUpdateRequest, UserUpdateResponse, UserWithdrawRequest
from app.models.users import User
from app.services.user_withdrawal import UserWithdrawalService
from app.services.users import UserManageService

user_router = APIRouter(prefix="/users", tags=["users"])


@user_router.get("/me", response_model=UserInfoResponse, status_code=status.HTTP_200_OK)
async def user_me_info(
    user: Annotated[User, Depends(get_request_user)],
) -> Response:
    return Response(UserInfoResponse.model_validate(user).model_dump(), status_code=status.HTTP_200_OK)


@user_router.patch("/me", response_model=UserUpdateResponse, status_code=status.HTTP_200_OK)
async def update_user_me_info(
    update_data: UserUpdateRequest,
    user: Annotated[User, Depends(get_request_user)],
    user_manage_service: Annotated[UserManageService, Depends(UserManageService)],
) -> Response:
    updated_user = await user_manage_service.update_user(user=user, data=update_data)
    body = UserUpdateResponse.model_validate(updated_user)
    body.restriction_notice = user_manage_service.restriction_notice(updated_user)
    return Response(body.model_dump(), status_code=status.HTTP_200_OK)


@user_router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_user_me(
    data: UserWithdrawRequest,
    user: Annotated[User, Depends(get_request_user)],
    service: Annotated[UserWithdrawalService, Depends(UserWithdrawalService)],
) -> EmptyResponse:
    """회원 탈퇴 (API 7, REQ-AUTH-005). RESTRICTED 계정도 호출 가능. 성공 시 204 + refresh 쿠키 삭제."""
    await service.withdraw(user, data)
    resp = EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=True if config.ENV == Env.PROD else False,
        domain=config.COOKIE_DOMAIN or None,
    )
    return resp
