from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.models.users import User, UserStatus
from app.repositories.user_repository import UserRepository
from app.services.jwt import JwtService
from app.services.user_withdrawal import account_not_found

security = HTTPBearer()


async def get_request_user(credential: Annotated[HTTPAuthorizationCredentials, Depends(security)]) -> User:
    token = credential.credentials
    verified = JwtService().verify_jwt(token=token, token_type="access")
    user_id = verified.payload["user_id"]
    user = await UserRepository().get_user(user_id)
    # 없는 계정·탈퇴 계정은 남은 토큰으로 호출해도 401 ACCOUNT_NOT_FOUND (API 5·7, REQ-AUTH-005)
    if not user or user.status == UserStatus.WITHDRAWN:
        raise account_not_found()
    return user
