"""회원 탈퇴 및 건강정보 처리 (API 7 DELETE /api/v1/users/me, REQ-AUTH-005, SR-037, TBD-030).

- 이메일 가입 계정은 비밀번호 확인 필수(누락 400 VALIDATION_ERROR, 불일치 401 UNAUTHORIZED).
- 건강정보·개인별 파생정보는 동의 철회 파기와 같은 저장소(HealthDataPurgeRepository)로 즉시 지운다.
  탈퇴는 계정까지 정리하므로 동의 이력·알림 설정도 함께 지운다("판정·동의 이력 포함 지체 없이 파기").
- users 행은 status=WITHDRAWN·withdrawn_at 으로 남기고(행 삭제 시점은 TBD-030), 이메일은 익명 값으로 바꿔
  개인정보를 지우고 같은 이메일로 다시 가입할 수 있게 한다. 비밀번호 해시도 무작위 값으로 바꾼다.
- 남은 access·refresh 토큰은 get_request_user·토큰 재발급에서 401 ACCOUNT_NOT_FOUND 로 막는다.
  Redis 블랙리스트는 아직 없어 요청의 refresh_token 은 받기만 하고, 응답에서 refresh 쿠키를 지운다.
"""

import secrets
from datetime import datetime

from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.core import config
from app.core.utils.security import hash_password, verify_password
from app.dtos.users import UserWithdrawRequest
from app.models.consents import Consent
from app.models.notifications import NotificationSetting
from app.models.users import User, UserStatus
from app.repositories.assessment_repository import HealthDataPurgeRepository
from app.services.community import purge_user_community

WITHDRAWN_EMAIL_DOMAIN = "withdrawn.invalid"


def account_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "ACCOUNT_NOT_FOUND", "message": "탈퇴했거나 찾을 수 없는 계정이에요."},
    )


def anonymized_email(user_id: int) -> str:
    return f"deleted-{user_id}@{WITHDRAWN_EMAIL_DOMAIN}"


class UserWithdrawalService:
    def __init__(self) -> None:
        self.purge_repo = HealthDataPurgeRepository()

    async def withdraw(self, user: User, data: UserWithdrawRequest) -> None:
        if user.status == UserStatus.WITHDRAWN:
            raise account_not_found()
        from app.services.social_auth import social_provider_of  # 순환 import 피하기

        # 소셜 계정은 비밀번호가 없어 로그인 상태(access 토큰)로 본인 확인 (REQ-AUTH-007)
        if not social_provider_of(user.email):
            if not data.password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "VALIDATION_ERROR", "message": "탈퇴하려면 비밀번호를 입력해 주세요."},
                )
            if not verify_password(data.password, user.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"code": "UNAUTHORIZED", "message": "비밀번호가 올바르지 않아요."},
                )
        now = datetime.now(config.TIMEZONE)
        async with in_transaction():
            await self.purge_repo.purge(user.id)  # 건강정보·판정·챌린지·기록·알림·리포트·변경 이력
            await NotificationSetting.filter(user_id=user.id).delete()
            await Consent.filter(user_id=user.id).delete()
            await purge_user_community(user.id)  # 글·댓글·공감·신고·차단 (REQ-COMM-005)
            user.status = UserStatus.WITHDRAWN
            user.withdrawn_at = now
            user.email = anonymized_email(user.id)
            user.hashed_password = hash_password(secrets.token_urlsafe(32))
            user.failed_login_count = 0
            user.locked_until = None
            user.nickname = None  # type: ignore[assignment]
            await user.save(
                update_fields=[
                    "status",
                    "withdrawn_at",
                    "email",
                    "hashed_password",
                    "failed_login_count",
                    "locked_until",
                    "nickname",
                    "updated_at",
                ]
            )
