"""engagement 도메인(알림·대시보드·리포트) 공통 — 오류 형식·건강정보 동의·이용 제한 확인.

다른 도메인과 공유할 헬퍼가 생기면 그쪽으로 옮긴다 (REQ-AUTH-003·004, SR-037).
"""

from datetime import date, datetime, timedelta

from fastapi import status
from fastapi.responses import ORJSONResponse

from app.core import config
from app.models.consents import Consent, ConsentType
from app.models.users import User, UserStatus


class EngagementError(Exception):
    """공통 에러 응답 형식 {"detail", "code"} 로 바꿔 내려줄 도메인 예외 (API 명세서 공통 규칙)."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail

    def to_response(self) -> ORJSONResponse:
        return ORJSONResponse({"detail": self.detail, "code": self.code}, status_code=self.status_code)


def validation_error(detail: str) -> EngagementError:
    return EngagementError(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", detail)


def not_found(detail: str = "요청한 항목을 찾을 수 없어요.") -> EngagementError:
    # 타인 소유 리소스도 존재 여부를 숨기려고 404 (SR-003)
    return EngagementError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", detail)


async def has_health_consent(user_id: int) -> bool:
    """HEALTH_DATA 동의의 현재 상태 = 가장 최근 행의 agreed (consents는 이력으로 쌓음, SR-036)."""
    latest = (
        await Consent.filter(user_id=user_id, consent_type=ConsentType.HEALTH_DATA)
        .order_by("-agreed_at", "-id")
        .first()
    )
    return bool(latest and latest.agreed)


def ensure_not_restricted(user: User) -> None:
    """미성년 확인 계정은 건강 기능 중지 (REQ-AUTH-004)."""
    if user.status == UserStatus.RESTRICTED:
        raise EngagementError(
            status.HTTP_403_FORBIDDEN, "USER_RESTRICTED", "이용이 제한된 계정이라 이 기능을 쓸 수 없어요."
        )


async def ensure_health_access(user: User, allow_restricted: bool = False) -> None:
    """건강정보 기반 기능 진입 조건: 제한 계정 아님 + 건강정보 동의 (REQ-AUTH-003·004).

    allow_restricted=True: 이미 만든 본인 리포트 열람(GET)은 정보주체 권리라 제한 계정도 허용 (SR-037).
    """
    if not allow_restricted:
        ensure_not_restricted(user)
    if not await has_health_consent(user.id):
        raise EngagementError(
            status.HTTP_403_FORBIDDEN,
            "CONSENT_REQUIRED",
            "건강정보 수집·이용에 동의해야 이 기능을 쓸 수 있어요. 동의 설정에서 바꿀 수 있어요.",
        )


# ── 날짜 도우미 (기준 시간대 KST) ──


def now_kst() -> datetime:
    return datetime.now(config.TIMEZONE)


def today_kst() -> date:
    return now_kst().date()


def to_kst(value: datetime) -> datetime:
    """DB에서 읽은 일시를 KST aware 로 맞춘다 (naive면 KST로 간주)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=config.TIMEZONE)
    return value.astimezone(config.TIMEZONE)


def week_start_of(day: date) -> date:
    """그 날이 속한 주의 월요일 (주는 월~일, KST)."""
    return day - timedelta(days=day.weekday())
