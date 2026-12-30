"""소셜 로그인 (REQ-AUTH-007, API 4-3·4-4): 카카오·네이버 인가 코드로 가입·로그인한다.

흐름
1. 화면이 GET /auth/oauth/{provider}/start 로 로그인 주소와 state를 받아 카카오·네이버로 보낸다.
2. 돌아온 인가 코드를 POST /auth/oauth/{provider} 로 보내면, 서버가 코드를 토큰으로 바꾸고 회원번호만 받는다.
3. 이미 가입한 계정이면 로그인(JWT). 처음이면 202와 짧은 가입 토큰을 주고, 화면이 성별·생년월일을 받아
   같은 주소로 다시 보내면 계정을 만든다(성인 확인은 이메일 가입과 같은 검사, REQ-AUTH-001).

정하지 않은 것을 줄이려고 DB를 바꾸지 않는다.
- 소셜 계정은 users.email에 예약 도메인(.invalid, RFC 2606)의 가짜 주소를 넣어 찾는다. 회원번호를 해시해서
  넣으므로 실제 이메일·이름·전화번호는 받지도 저장하지도 않는다(최소 수집).
- .invalid 주소는 이메일 가입·로그인 검사(EmailStr)를 통과하지 못해 비밀번호 로그인과 섞이지 않는다.
- 비밀번호 칸에는 아무도 모르는 임의 값의 해시를 넣는다. 탈퇴는 비밀번호 대신 로그인 상태로 확인한다.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError

from app.core import config
from app.core.utils.security import hash_password
from app.models.users import Sex, User, UserStatus
from app.repositories.user_repository import UserRepository
from app.services.user_withdrawal import account_not_found

SOCIAL_EMAIL_DOMAIN = "social.invalid"
STATE_TTL_SECONDS = 10 * 60
SIGNUP_TTL_SECONDS = 10 * 60
HTTP_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class Provider:
    key: str
    prefix: str  # 가짜 이메일 앞글자 (users.email 40자 안에 들어가게 짧게)
    authorize_url: str
    token_url: str
    profile_url: str

    @property
    def client_id(self) -> str:
        return str(getattr(config, f"{self.key.upper()}_CLIENT_ID"))

    @property
    def client_secret(self) -> str:
        return str(getattr(config, f"{self.key.upper()}_CLIENT_SECRET"))

    def ready(self) -> bool:
        # 카카오는 Client Secret을 끌 수 있어 ID만 있어도 된다. 네이버는 둘 다 있어야 한다
        return bool(self.client_id) and (self.key == "kakao" or bool(self.client_secret))


PROVIDERS = {
    "kakao": Provider(
        "kakao",
        "k",
        "https://kauth.kakao.com/oauth/authorize",
        "https://kauth.kakao.com/oauth/token",
        "https://kapi.kakao.com/v2/user/me",
    ),
    "naver": Provider(
        "naver",
        "n",
        "https://nid.naver.com/oauth2.0/authorize",
        "https://nid.naver.com/oauth2.0/token",
        "https://openapi.naver.com/v1/nid/me",
    ),
}


def error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def social_email(provider: Provider, provider_user_id: str) -> str:
    digest = hashlib.sha256(f"{provider.key}:{provider_user_id}".encode()).hexdigest()[:22]
    return f"{provider.prefix}_{digest}@{SOCIAL_EMAIL_DOMAIN}"  # 2+1+22+15 = 40자 이하


def social_provider_of(email: str) -> str | None:
    """users.email이 소셜 가짜 주소면 "KAKAO"·"NAVER", 아니면 None (화면 표시·탈퇴 확인 방식에 쓴다)."""
    if not email.endswith("@" + SOCIAL_EMAIL_DOMAIN):
        return None
    prefix = email.split("_", 1)[0]
    return next((p.key.upper() for p in PROVIDERS.values() if p.prefix == prefix), None)


def get_provider(key: str) -> Provider:
    provider = PROVIDERS.get(key)
    if provider is None:
        raise error(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "지원하지 않는 로그인 방식이에요.")
    if not provider.ready():
        raise error(status.HTTP_501_NOT_IMPLEMENTED, "NOT_CONFIGURED", "이 로그인 방식은 아직 준비 중이에요.")
    return provider


def check_redirect_uri(redirect_uri: str) -> None:
    allowed = {u.strip() for u in config.OAUTH_REDIRECT_URIS.split(",") if u.strip()}
    if redirect_uri not in allowed:
        raise error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "허용되지 않은 돌아올 주소예요.")


# ── 서버가 서명한 짧은 토큰 (state·가입 토큰). 비밀키는 JWT와 같은 SECRET_KEY ──
def _b64(data: bytes) -> str:
    return urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict[str, Any]) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    mac = hmac.new(config.SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64(mac)}"


def unsign(token: str, purpose: str, provider: Provider) -> dict[str, Any]:
    invalid = error(
        status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "로그인 정보가 만료됐어요. 처음부터 다시 해 주세요."
    )
    try:
        body, mac = token.split(".", 1)
        expected = hmac.new(config.SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(mac)):
            raise invalid
        payload: dict[str, Any] = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        raise invalid from None
    if payload.get("purpose") != purpose or payload.get("provider") != provider.key:
        raise invalid
    if int(payload.get("exp", 0)) < time.time():
        raise invalid
    return payload


def start(provider: Provider, redirect_uri: str) -> dict[str, str]:
    check_redirect_uri(redirect_uri)
    state = sign(
        {
            "purpose": "oauth_state",
            "provider": provider.key,
            "nonce": secrets.token_urlsafe(12),
            "exp": int(time.time()) + STATE_TTL_SECONDS,
        }
    )
    query = {"response_type": "code", "client_id": provider.client_id, "redirect_uri": redirect_uri, "state": state}
    return {"authorize_url": f"{provider.authorize_url}?{urlencode(query)}", "state": state}


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)


async def fetch_provider_user_id(provider: Provider, code: str, state: str, redirect_uri: str) -> str:
    """인가 코드 → 액세스 토큰 → 회원번호. 회원번호 말고는 아무것도 꺼내지 않는다."""
    form = {
        "grant_type": "authorization_code",
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri,
        "code": code,
    }
    if provider.client_secret:
        form["client_secret"] = provider.client_secret
    if provider.key == "naver":
        form["state"] = state
    failed = error(
        status.HTTP_502_BAD_GATEWAY, "OAUTH_FAILED", "로그인 서비스에서 확인하지 못했어요. 다시 시도해 주세요."
    )
    try:
        async with _http_client() as client:
            token_res = await client.post(provider.token_url, data=form)
            access_token = token_res.json().get("access_token") if token_res.status_code == 200 else None
            if not access_token:
                raise failed
            me = await client.get(provider.profile_url, headers={"Authorization": f"Bearer {access_token}"})
            if me.status_code != 200:
                raise failed
            data = me.json()
    except (httpx.HTTPError, ValueError):
        raise failed from None
    raw_id = data.get("id") if provider.key == "kakao" else (data.get("response") or {}).get("id")
    if raw_id in (None, ""):
        raise failed
    return str(raw_id)


class SocialAuthService:
    def __init__(self) -> None:
        self.user_repo = UserRepository()

    async def login_or_pending(self, provider: Provider, code: str, state: str, redirect_uri: str) -> User | str:
        """가입한 계정이면 User, 처음이면 가입 토큰(str)을 돌려준다."""
        check_redirect_uri(redirect_uri)
        unsign(state, "oauth_state", provider)
        email = social_email(provider, await fetch_provider_user_id(provider, code, state, redirect_uri))
        user = await self.user_repo.get_user_by_email(email)
        if user is not None:
            if user.status == UserStatus.WITHDRAWN:  # 탈퇴하면 이메일이 바뀌므로 보통 여기 오지 않는다
                raise account_not_found()
            return user
        return sign(
            {
                "purpose": "oauth_signup",
                "provider": provider.key,
                "email": email,
                "exp": int(time.time()) + SIGNUP_TTL_SECONDS,
            }
        )

    async def signup(self, provider: Provider, signup_token: str, sex: Sex, birth_date: Any) -> User:
        email = str(unsign(signup_token, "oauth_signup", provider)["email"])
        if await self.user_repo.exists_by_email(email):  # 가입 토큰은 한 번만 (API 4-3 비고): 다시 로그인하게 한다
            raise error(
                status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "이미 가입한 계정이에요. 다시 로그인해 주세요."
            )
        try:
            return await self.user_repo.create_user(
                email=email,
                hashed_password=hash_password(secrets.token_urlsafe(32)),  # 아무도 모르는 값: 비밀번호 로그인 불가
                sex=sex,
                birth_date=birth_date,
            )
        except IntegrityError:  # 같은 토큰으로 동시에 두 번 눌렀을 때 (users.email unique)
            raise error(
                status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "이미 가입한 계정이에요. 다시 로그인해 주세요."
            ) from None
