"""챌린지 도메인 공통 — 건강정보 동의 확인과 오류 응답 (REQ-AUTH-003, SR-037).

다른 도메인과 공유할 동의 헬퍼가 생기면 그쪽으로 옮긴다.
"""

from datetime import date, datetime

from fastapi import HTTPException, status

from app.core import config
from app.models.consents import Consent, ConsentType
from app.models.users import User, UserStatus


def api_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def not_found(message: str = "기록을 찾을 수 없어요.") -> HTTPException:
    """남의 기록도 같은 404로 숨긴다 (SR-003)."""
    return api_error(status.HTTP_404_NOT_FOUND, "NOT_FOUND", message)


def validation_error(message: str) -> HTTPException:
    return api_error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", message)


async def has_active_consent(user_id: int, consent_type: ConsentType) -> bool:
    """동의는 이력으로 쌓이므로 종류별 최신 행이 현재 상태다 (ERD consents)."""
    latest = await Consent.filter(user_id=user_id, consent_type=consent_type).order_by("-agreed_at", "-id").first()
    return bool(latest and latest.agreed)


async def require_health_consent(user: User, allow_restricted: bool = False) -> None:
    """건강정보 입력·추천 기능은 건강정보 처리 동의가 있어야 쓸 수 있다 (REQ-AUTH-003).

    allow_restricted=True: 본인 기록 정정(PATCH)은 정보주체 권리라 미성년 제한 계정도 허용 (REQ-AUTH-004, SR-037).
    """
    if user.status == UserStatus.RESTRICTED and not allow_restricted:
        raise api_error(status.HTTP_403_FORBIDDEN, "USER_RESTRICTED", "현재 계정은 이 기능을 이용할 수 없어요.")
    if not await has_active_consent(user.id, ConsentType.HEALTH_DATA):
        raise api_error(
            status.HTTP_403_FORBIDDEN,
            "CONSENT_REQUIRED",
            "건강정보 처리에 동의해야 이용할 수 있어요. 설정에서 동의 상태를 확인해 주세요.",
        )


def now_kst() -> datetime:
    return datetime.now(config.TIMEZONE)


def today_kst() -> date:
    return now_kst().date()
