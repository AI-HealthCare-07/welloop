"""건강정보(HEALTH_DATA) 동의 확인 (REQ-AUTH-003·004).

consents는 이력으로 쌓이므로 HEALTH_DATA 최신 행의 agreed 값이 현재 상태다.
다른 도메인과 공용 헬퍼가 생기면 그쪽으로 옮긴다.
"""

from fastapi import HTTPException, status

from app.models.consents import Consent, ConsentType
from app.models.users import User, UserStatus


async def has_health_data_consent(user_id: int) -> bool:
    latest = (
        await Consent.filter(user_id=user_id, consent_type=ConsentType.HEALTH_DATA)
        .order_by("-agreed_at", "-id")
        .first()
    )
    return bool(latest and latest.agreed)


async def ensure_health_data_consent(user: User, allow_restricted: bool = False) -> None:
    """미성년 제한 계정은 USER_RESTRICTED, 건강정보 동의가 없으면 CONSENT_REQUIRED (403).

    allow_restricted=True: 본인 기록 정정(PATCH)은 정보주체 권리라 제한 계정도 허용 (REQ-AUTH-004, SR-037).
    """
    if user.status == UserStatus.RESTRICTED and not allow_restricted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USER_RESTRICTED", "message": "이용이 제한된 계정이라 건강 기록을 저장할 수 없어요."},
        )
    if not await has_health_data_consent(user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CONSENT_REQUIRED",
                "message": "건강정보 수집·이용에 동의해야 건강 기록을 저장할 수 있어요.",
            },
        )
