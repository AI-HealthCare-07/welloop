from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.core.validators import is_minor
from app.dtos.users import UserUpdateRequest
from app.models.users import User, UserStatus
from app.repositories.user_repository import UserRepository
from app.services.auth import AuthService

# 미성년 정정 시 탈퇴 안내 (API 6 restriction_notice, REQ-AUTH-004). 문구 표준표 확정 전 초안
RESTRICTION_NOTICE = (
    "웰루프는 만 19세 이상만 이용할 수 있어요. 건강 기능 이용을 멈췄어요. "
    "내 기록 보기·고치기·지우기, 동의 철회와 회원 탈퇴는 계속 할 수 있어요."
)


class UserManageService:
    def __init__(self):
        self.repo = UserRepository()
        self.auth_service = AuthService()

    async def update_user(self, user: User, data: UserUpdateRequest) -> User:
        """회원정보 수정 (API 6). 생년월일을 고치면 성인 여부를 다시 확인한다 (REQ-AUTH-004).

        만 19세 미만 → RESTRICTED (건강 기능 403 USER_RESTRICTED, 정보주체 권리 기능은 허용).
        RESTRICTED 계정이 생년월일을 성인으로 다시 정정하면 ACTIVE 로 되돌린다(오입력 정정, 확인 절차는 TBD-027).
        """
        values = data.model_dump(exclude_none=True)
        if not values:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "VALIDATION_ERROR", "message": "수정할 값을 보내 주세요."},
            )
        if data.birth_date is not None:
            if is_minor(data.birth_date):
                values["status"] = UserStatus.RESTRICTED
            elif user.status == UserStatus.RESTRICTED:
                values["status"] = UserStatus.ACTIVE
        async with in_transaction():
            await self.repo.update_instance(user=user, data=values)
            await user.refresh_from_db()
        return user

    @staticmethod
    def restriction_notice(user: User) -> str | None:
        return RESTRICTION_NOTICE if user.status == UserStatus.RESTRICTED else None
