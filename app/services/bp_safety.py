"""가정혈압 안전 프로토콜과 안전 제한(SAFETY_HOLD) 계산 (SR-035, REQ-CHAL-002, TBD-015).

다른 도메인(챌린지)이 import 하는 공개 함수:

    async def get_bp_hold(user_id: int) -> dict
        반환: {"held": bool, "reason": "HIGH" | "LOW" | "EMERGENCY" | None, "since": datetime | None}

    held=True 이면 is_physical 챌린지(ACT-*)를 SAFETY_HOLD로 막는다.
    reason == "EMERGENCY" 이면 모든 챌린지 실천 독려를 멈춘다.

제한 상태의 원천은 safety_alerts 의 미해제(cleared_at IS NULL)·restricts_challenge 행이다.
- BP_LOG 출처 이상 혈압(BP_HIGH_180_120 / BP_LOW_90_60) → HIGH / LOW 제한.
  다음 날이 되어도 저절로 풀리지 않는다. 나중에 '방금' 잰 값이 기준 안이고 증상이 없을 때
  (REMEASURE_NORMAL) 또는 사용자가 의료진 재개 확인을 표시했을 때(CLINICIAN_CONFIRMED) 해제.
- EMERGENCY_119(출처 무관) → EMERGENCY 제한. 의료진 재개 확인으로만 해제.
재측정을 하지 않거나 거절해도 해제하지 않는다. 확인 버튼은 의학적 판정·면책 근거가 아니다.
LLM에 판단을 위임하지 않는다 (SR-035).
"""

from dataclasses import dataclass
from typing import Any, Literal

from app.models.health_logs import AlertSource, AlertType, BpMeasureTiming, SafetyAlert, SafetyClearReason
from app.repositories.health_log_repository import SafetyAlertRepository
from app.services.bp_safety_guides import get_guide
from app.services.health_log_validation import to_kst

BpLevel = Literal["HIGH", "LOW", "OK"]
HoldReason = Literal["HIGH", "LOW", "EMERGENCY"]

REASON_HIGH = "BP_HIGH_180_120"
REASON_LOW = "BP_LOW_90_60"
REASON_EMERGENCY = "EMERGENCY_SYMPTOM"

CURRENT_TIMINGS = (BpMeasureTiming.JUST_NOW, BpMeasureTiming.TODAY, BpMeasureTiming.ONE_TWO_DAYS_AGO)


def bp_level(sbp: int, dbp: int) -> BpLevel:
    """SR-035 기준. 고혈압 SBP>180 또는 DBP>120 (엄격 초과), 저혈압 SBP<90 또는 DBP<60."""
    if sbp > 180 or dbp > 120:
        return "HIGH"
    if sbp < 90 or dbp < 60:
        return "LOW"
    return "OK"


@dataclass(frozen=True)
class BpSymptoms:
    """증상 답 — 저장하지 않고 판정에만 쓴다 (safety_alerts 에도 증상 내용 미저장).

    has_emergency_symptom: API 명세 28-1 단일 플래그(true면 무조건 119).
    high_bp_*: 고혈압 관련 증상(가슴 통증·숨참·등 통증·저림·힘 빠짐·시야 변화·말 어눌함) 있음 / 새로 생기거나 갑자기 심해짐.
    low_bp_*: 저혈압 관련 증상(혼란·어지러움·메스꺼움·기절·피로·목/허리 통증·두통·흐린 시야·두근거림) 있음 /
              기절·의식 흐려짐·점점 심해짐.
    """

    has_emergency_symptom: bool = False
    high_bp_symptom: bool | None = None
    high_bp_symptom_acute: bool | None = None
    low_bp_symptom: bool | None = None
    low_bp_symptom_acute: bool | None = None

    @property
    def any_symptom(self) -> bool:
        return bool(self.has_emergency_symptom or self.high_bp_symptom or self.low_bp_symptom)


def relevant_symptoms(sbp: int | None, dbp: int | None, s: BpSymptoms) -> BpSymptoms:
    """혈압 구간에 맞는 증상 답만 남긴다 (12/10 증상 확인 구조 변경).

    - SBP>180 또는 DBP>120 → 고혈압 관련 증상만
    - SBP<90 또는 DBP<60 → 저혈압 관련 증상만
    - 그 외 → 구간별 문진 생략 (has_emergency_symptom 공통 응급 플래그는 항상 유지)
    """
    high = (sbp is not None and sbp > 180) or (dbp is not None and dbp > 120)
    low = not high and ((sbp is not None and sbp < 90) or (dbp is not None and dbp < 60))
    return BpSymptoms(
        has_emergency_symptom=s.has_emergency_symptom,
        high_bp_symptom=s.high_bp_symptom if high else None,
        high_bp_symptom_acute=s.high_bp_symptom_acute if high else None,
        low_bp_symptom=s.low_bp_symptom if low else None,
        low_bp_symptom_acute=s.low_bp_symptom_acute if low else None,
    )


def is_emergency(sbp: int | None, dbp: int | None, timing: BpMeasureTiming | None, s: BpSymptoms) -> bool:
    """응급 의심 판정. 입력 범위 밖 수치도 쓴다 — 검증 통과가 응급 안내의 선행 조건이 아니다 (§3.5, NFR-103).

    구간에 맞지 않는 증상 답은 무시한다 (relevant_symptoms).
    - 고혈압 관련 증상 + (방금 잰 값이거나 증상이 새로 생김/갑자기 심해짐) → 119
    - 저혈압 관련 증상 + 기절·의식 흐려짐·악화 → 119
    """
    s = relevant_symptoms(sbp, dbp, s)
    if s.has_emergency_symptom:
        return True
    current_high = timing == BpMeasureTiming.JUST_NOW and (
        (sbp is not None and sbp > 180) or (dbp is not None and dbp > 120)
    )
    if s.high_bp_symptom and (current_high or s.high_bp_symptom_acute):
        return True
    return bool(s.low_bp_symptom and s.low_bp_symptom_acute)


@dataclass
class BpSafetyDecision:
    alert_type: AlertType | None = None
    reason_code: str | None = None
    restricts_challenge: bool = False
    template_code: str | None = None
    title: str | None = None
    message: str | None = None
    notice: str | None = None  # 경보가 아닌 안내 (3일 이상 전 기록, 재측정 요청 등)
    release_hold: bool = False  # '방금' 정상 + 증상 없음 → HIGH/LOW 제한 해제 대상
    hold_all_challenges: bool = False


def _alert(
    d: BpSafetyDecision, alert_type: AlertType, reason: str, title: str, message: str, template: str | None = None
) -> BpSafetyDecision:
    guide = get_guide(alert_type, reason)
    d.alert_type = alert_type
    d.reason_code = reason
    d.restricts_challenge = True
    d.template_code = template or guide["template_code"]
    d.title = title
    d.message = message
    return d


def evaluate_bp_safety(
    sbp: int, dbp: int, timing: BpMeasureTiming, is_remeasure: bool, symptoms: BpSymptoms
) -> BpSafetyDecision:
    """혈압 1건에 대한 안전 안내 결정 (순수 함수, 저장 여부와 무관)."""
    d = BpSafetyDecision()
    level = bp_level(sbp, dbp)
    symptoms = relevant_symptoms(sbp, dbp, symptoms)  # 구간 밖 증상 답은 판정·해제에 쓰지 않는다

    # 1) 현재 응급 의심 증상은 측정 시점·수치와 무관하게 최우선 (SR-035)
    if is_emergency(sbp, dbp, timing, symptoms):
        reason = REASON_EMERGENCY
        template = "MSG-021"
        if symptoms.high_bp_symptom and timing == BpMeasureTiming.JUST_NOW and level == "HIGH":
            template = "MSG-022"
        elif symptoms.low_bp_symptom and symptoms.low_bp_symptom_acute:
            template = "MSG-082"
        _alert(
            d,
            AlertType.EMERGENCY_119,
            reason,
            "응급상황이 의심돼요. 즉시 119에 연락하세요",
            "다시 재거나 기다리지 않아도 돼요. 혈압 기록은 저장했고, 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요.",
            template,
        )
        d.hold_all_challenges = True
        return d

    # 2) 3일 이상 전 값은 기록만 — 현재 급성 판정에 쓰지 않는다
    if timing == BpMeasureTiming.THREE_PLUS_DAYS_AGO:
        d.template_code = "MSG-084" if level != "OK" else None
        d.notice = "예전에 잰 값으로 기록했어요. 지금 상태를 알려면 다시 재 보시고, 걱정되면 의료진과 상담해 보세요."
        return d

    # 3) 오늘·1~2일 전 이상 혈압 → 최초 확인 시점부터 제한 + 지금 다시 재기 권고
    if timing != BpMeasureTiming.JUST_NOW:
        if level == "OK":
            d.notice = "기록했어요. 지금 상태는 다시 재서 '방금'으로 넣어 주세요."
            return d
        return _alert(
            d,
            AlertType.REMEASURE,
            REASON_HIGH if level == "HIGH" else REASON_LOW,
            "지금 혈압을 한 번 더 재 주세요",
            "기준 밖 수치라 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요. 새로 잰 값을 '방금'으로 기록해 주세요.",
            "MSG-083",
        )

    # 4) 방금 잰 값
    return _evaluate_just_now(d, level, is_remeasure, symptoms)


def _evaluate_just_now(
    d: BpSafetyDecision, level: BpLevel, is_remeasure: bool, symptoms: BpSymptoms
) -> BpSafetyDecision:
    """'방금' 잰 값 경로 — 고혈압 재측정·의료진 연락, 저혈압 재측정·진료, 정상이면 제한 해제 후보."""
    if level == "HIGH":
        if is_remeasure:
            return _alert(
                d,
                AlertType.CONTACT_CLINICIAN,
                REASON_HIGH,
                "가능한 한 빨리 의료진에게 연락해 주세요",
                "다시 잰 값도 수축기 180 mmHg 초과 또는 이완기 120 mmHg 초과예요. 그 사이 가슴 통증, 숨참, "
                "갑자기 힘이 빠짐, 말이 어눌해짐 같은 증상이 생기면 바로 119에 연락하세요.",
            )
        return _alert(
            d,
            AlertType.REMEASURE,
            REASON_HIGH,
            "1~2분간 안정을 취한 뒤 혈압을 다시 측정해 주세요",
            "수축기 혈압 180 mmHg 초과 또는 이완기 혈압 120 mmHg 초과가 확인되었습니다. 응급 증상이 있다면 즉시 "
            "119에 연락하시고, 증상이 없다면 1~2분 안정 후 재측정해 주세요. 혈압이 안정될 때까지 몸을 움직이는 "
            "챌린지는 쉬어요.",
        )
    if level == "LOW":
        if is_remeasure and symptoms.low_bp_symptom:
            return _alert(
                d,
                AlertType.CLINIC_VISIT,
                REASON_LOW,
                "낮은 혈압과 증상이 계속되면 진료를 받아 보세요",
                "기절·심한 의식 변화·증상 악화가 있으면 바로 119에 연락하거나 응급실로 가세요.",
            )
        return _alert(
            d,
            AlertType.REMEASURE,
            REASON_LOW,
            "1~2분 뒤 다시 재 주세요",
            "수축기 90 mmHg 미만 또는 이완기 60 mmHg 미만이에요. 어지러움이나 메스꺼움 같은 증상이 있는지 함께 "
            "살펴봐 주세요. 혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요.",
        )

    # 방금 잰 값이 기준 안
    if symptoms.any_symptom:
        d.notice = "혈압을 기록했어요. 증상이 이어지면 쉬고 가능한 한 빨리 의료진과 상담해 보세요."
    else:
        d.release_hold = True
        d.notice = "혈압을 기록했어요."
        if is_remeasure:
            d.template_code = "MSG-025"
            d.notice = "두 값 모두 기록했어요. 높게 나온 적이 있으니 의료진과 상담해 보세요."
    return d


async def apply_bp_safety(
    user_id: int, decision: BpSafetyDecision, *, is_latest_record: bool
) -> tuple[SafetyAlert | None, bool]:
    """결정을 safety_alerts 에 반영. (생성된 경보, 제한 해제 여부) 반환.

    해제는 사용자의 가장 최근 혈압 기록일 때만 — 옛 기록을 고쳐서 나중 경보를 풀지 않는다.
    """
    repo = SafetyAlertRepository()
    created: SafetyAlert | None = None
    if decision.alert_type is not None and decision.reason_code is not None:
        created = await repo.create(
            user_id=user_id,
            alert_type=decision.alert_type,
            reason_code=decision.reason_code,
            source=AlertSource.BP_LOG,
            restricts_challenge=decision.restricts_challenge,
        )
    released = False
    if decision.release_hold and is_latest_record:
        active = await repo.active_restricting(user_id)
        targets = [a.id for a in active if _is_bp_level_alert(a)]
        await repo.clear(targets, SafetyClearReason.REMEASURE_NORMAL)
        released = bool(targets)
    return created, released


def _is_bp_level_alert(a: SafetyAlert) -> bool:
    return (
        a.source == AlertSource.BP_LOG
        and a.alert_type != AlertType.EMERGENCY_119
        and a.reason_code in (REASON_HIGH, REASON_LOW)
    )


def _counts_for_hold(a: SafetyAlert) -> bool:
    return a.alert_type == AlertType.EMERGENCY_119 or _is_bp_level_alert(a)


def compute_hold(alerts: list[SafetyAlert]) -> dict[str, Any]:
    """미해제 restricts_challenge 경보 목록 → 제한 상태 (순수 함수)."""
    relevant = [a for a in alerts if _counts_for_hold(a)]
    if not relevant:
        return {"held": False, "reason": None, "since": None}
    emergencies = [a for a in relevant if a.alert_type == AlertType.EMERGENCY_119]
    if emergencies:
        since = min(to_kst(a.created_at) for a in emergencies)
        return {"held": True, "reason": "EMERGENCY", "since": since}
    latest = max(relevant, key=lambda a: (to_kst(a.created_at), a.id))
    reason: HoldReason = "HIGH" if latest.reason_code == REASON_HIGH else "LOW"
    since = min(to_kst(a.created_at) for a in relevant)
    return {"held": True, "reason": reason, "since": since}


async def get_bp_hold(user_id: int) -> dict[str, Any]:
    """현재 혈압 안전 제한 상태 — 챌린지 도메인이 import 해서 쓴다 (REQ-CHAL-002, SR-035).

    반환: {"held": bool, "reason": "HIGH" | "LOW" | "EMERGENCY" | None, "since": datetime(KST aware) | None}
    """
    alerts = await SafetyAlertRepository().active_restricting(user_id)
    return compute_hold(alerts)


async def confirm_resume_with_clinician(user_id: int) -> dict[str, Any]:
    """'의료진에게 재개 확인했어요' — HIGH/LOW/EMERGENCY 제한을 모두 해제 (CLINICIAN_CONFIRMED).

    사용자 확인 표시일 뿐 의학적 판정이나 면책 근거가 아니다 (SR-035).
    """
    repo = SafetyAlertRepository()
    active = await repo.active_restricting(user_id)
    targets = [a.id for a in active if _counts_for_hold(a)]
    await repo.clear(targets, SafetyClearReason.CLINICIAN_CONFIRMED)
    return {"cleared_count": len(targets), **(await get_bp_hold(user_id))}


async def record_emergency_from_rejected_input(user_id: int) -> SafetyAlert:
    """입력 거부·오타 확인으로 저장하지 못해도 응급 안내·제한은 남긴다 (NFR-103)."""
    return await SafetyAlertRepository().create(
        user_id=user_id,
        alert_type=AlertType.EMERGENCY_119,
        reason_code=REASON_EMERGENCY,
        source=AlertSource.BP_LOG,
        restricts_challenge=True,
    )


__all__ = [
    "BpSafetyDecision",
    "BpSymptoms",
    "apply_bp_safety",
    "bp_level",
    "compute_hold",
    "confirm_resume_with_clinician",
    "evaluate_bp_safety",
    "get_bp_hold",
    "is_emergency",
    "relevant_symptoms",
    "record_emergency_from_rejected_input",
]
