"""동의 이력 저장·조회와 건강정보 동의 확인 (API 8·9번, REQ-AUTH-003·005, SR-036·037).

`require_health_access`는 건강정보 기반 기능의 공통 관문이다. 다른 영역에서도 그대로 가져다 쓸 수 있다.
"""

from datetime import datetime

from fastapi import status
from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.assessment import ConsentCreateRequest, ConsentItemResponse, ConsentListResponse
from app.models.consents import Consent, ConsentType
from app.models.users import User, UserStatus
from app.repositories.assessment_repository import ConsentRepository, HealthDataPurgeRepository
from app.services.assessment_errors import AssessmentApiError, consent_required, user_restricted, validation_error


async def has_health_consent(user_id: int) -> bool:
    latest = await ConsentRepository().latest_of(user_id, ConsentType.HEALTH_DATA)
    return latest is not None and latest.agreed


async def require_health_access(user: User) -> None:
    """건강정보 수집·이용 기능 진입 조건: 미성년 제한 계정 아님 + 건강정보 별도 동의 (REQ-AUTH-003·004)."""
    if user.status == UserStatus.RESTRICTED:
        raise user_restricted()
    if not await has_health_consent(user.id):
        raise consent_required()


def _to_item(row: Consent) -> ConsentItemResponse:
    return ConsentItemResponse(
        id=row.id,
        consent_type=row.consent_type,
        document_version=row.document_version,
        agreed=row.agreed,
        agreed_at=row.agreed_at,
    )


class ConsentService:
    def __init__(self) -> None:
        self.repo = ConsentRepository()
        self.purge_repo = HealthDataPurgeRepository()

    async def list_latest(self, user: User) -> ConsentListResponse:
        latest = await self.repo.latest_by_type(user.id)
        ordered = [latest[t] for t in ConsentType if t in latest]
        return ConsentListResponse(items=[_to_item(r) for r in ordered])

    def _validate(self, user: User, data: ConsentCreateRequest) -> None:
        if not data.consents:
            raise validation_error("저장할 동의 항목이 없어요.")
        types = [c.consent_type for c in data.consents]
        if len(types) != len(set(types)):
            raise validation_error("같은 동의 종류를 한 번에 두 번 보낼 수 없어요.")
        for item in data.consents:
            if item.consent_type == ConsentType.PRIVACY_GENERAL and not item.agreed:
                raise validation_error("필수 개인정보 동의는 회원 탈퇴로만 철회할 수 있어요.")
            if item.agreed and user.status == UserStatus.RESTRICTED:
                raise user_restricted()
        if user.status == UserStatus.WITHDRAWN:
            raise AssessmentApiError(status.HTTP_401_UNAUTHORIZED, "ACCOUNT_NOT_FOUND", "탈퇴 처리된 계정이에요.")

    async def create(self, user: User, data: ConsentCreateRequest) -> ConsentListResponse:
        """동의·철회를 새 이력 행으로 추가 (덮어쓰지 않음, SR-036).

        HEALTH_DATA 철회 시 건강정보와 개인별 파생정보(판정·예측·챌린지·기록·알림·리포트·변경 이력)를
        즉시 파기하고 계정은 유지한다 (REQ-AUTH-005). 재동의 시 새로 입력한다.
        """
        self._validate(user, data)
        now = datetime.now(config.TIMEZONE)
        rows: list[Consent] = []
        async with in_transaction():
            for item in data.consents:
                rows.append(await self.repo.create(user.id, item.consent_type, item.document_version, item.agreed, now))
                if item.consent_type == ConsentType.HEALTH_DATA and not item.agreed:
                    await self.purge_repo.purge(user.id)
        return ConsentListResponse(items=[_to_item(r) for r in rows])
