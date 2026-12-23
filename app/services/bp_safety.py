"""가정혈압 안전 프로토콜과 안전 제한(SAFETY_HOLD) 계산 (SR-035, REQ-CHAL-002, TBD-015).

다른 도메인(챌린지)이 import 하는 공개 함수:

    async def get_bp_hold(user_id: int) -> dict
        반환: {"held": bool, "reason": "HIGH" | "LOW" | "EMERGENCY" | None, "since": datetime | None}

    held=True 이면 is_physical 챌린지(ACT-*)를 SAFETY_HOLD로 막는다.
    reason == "EMERGENCY" 이면 모든 챌린지 실천 독려를 멈춘다.

제한 상태의 원천은 safety_alerts 의 미해제(cleared_at IS NULL)·restricts_challenge 행이다.
판정 규칙은 SR-035 세부 혈압 구간 7개 + 고·저혈압 동시 충족 예외이고, 프론트(logic/challenges.ts bpBand,
screens/Records.tsx nextHold)와 같다 (2026-12-22 정합, #275 후속).
- '방금' 잰 매우 높은 혈압·저혈압(BP_HIGH_180_120 / BP_LOW_90_60) → HIGH / LOW 제한. 오늘·1~2일 전 값은 제한하지 않는다.
  다음 날이 되어도 저절로 풀리지 않는다. 다시 잰 값(is_remeasure)이 제한 대상이 아닐 때(REMEASURE_NORMAL)
  또는 사용자가 의료진 재개 확인을 표시했을 때(CLINICIAN_CONFIRMED) 해제. 처음 잰 값은 정상이어도 풀지 않는다.
- EMERGENCY_119(출처 무관, '방금' 잰 극심한 고·저혈압 포함) → EMERGENCY 제한. 의료진 재개 확인으로만 해제.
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
BpBand = Literal[
    "EXTREME_HIGH", "MIXED_EXTREME_HIGH", "VERY_HIGH", "HIGH", "ELEVATED", "MIXED", "NORMAL", "LOW", "EXTREME_LOW"
]

REASON_HIGH = "BP_HIGH_180_120"
REASON_LOW = "BP_LOW_90_60"
REASON_EXTREME_HIGH = "BP_EXTREME_HIGH_220"
REASON_EXTREME_LOW = "BP_EXTREME_LOW_80"
REASON_EMERGENCY = "EMERGENCY_SYMPTOM"

CURRENT_TIMINGS = (BpMeasureTiming.JUST_NOW, BpMeasureTiming.TODAY, BpMeasureTiming.ONE_TWO_DAYS_AGO)

# 구간 경계 (mmHg). 프론트 logic/challenges.ts BP_BOUNDS 와 같은 값이다. 바꾸면 두 곳을 같이 고친다.
SBP_EXTREME_LOW, SBP_LOW, SBP_ELEVATED, SBP_HIGH, SBP_VERY_HIGH, SBP_EXTREME_HIGH = 80, 90, 135, 160, 180, 220
DBP_LOW, DBP_ELEVATED, DBP_HIGH, DBP_VERY_HIGH = 60, 85, 100, 120

HIGH_SIDE_BANDS = ("EXTREME_HIGH", "MIXED_EXTREME_HIGH", "VERY_HIGH")
LOW_SIDE_BANDS = ("EXTREME_LOW", "LOW")
EXTREME_BANDS = ("EXTREME_HIGH", "EXTREME_LOW")


def bp_mixed(sbp: int | None, dbp: int | None) -> bool:
    """고·저혈압 동시 충족 (수축기 ≥135 및 이완기 <60, 또는 수축기 <90 및 이완기 ≥85). 수축기 > 이완기일 때만 본다."""
    if sbp is None or dbp is None or sbp <= dbp:
        return False
    return (sbp >= SBP_ELEVATED and dbp < DBP_LOW) or (sbp < SBP_LOW and dbp >= DBP_ELEVATED)


def bp_band(sbp: int | None, dbp: int | None) -> BpBand | None:
    """SR-035 세부 혈압 구간 7개 + 고·저혈압 동시 충족 (프론트 logic/challenges.ts bpBand 와 같은 규칙).

    극심한 구간을 먼저 보고, 나머지는 챌린지를 제한하는 구간(매우 높음·저혈압)부터 본다.
    - EXTREME_HIGH 수축기 ≥220 · EXTREME_LOW 수축기 <80: 지금 잰 값이면 바로 119, 응급 제한
    - MIXED_EXTREME_HIGH 수축기 ≥220 및 이완기 <60: 일시 제한 + 고혈압 증상 먼저 확인 (동시 충족 예외)
    - VERY_HIGH 수축기 >180 또는 이완기 >120 · LOW 수축기 <90 또는 이완기 <60: 처음 잰 값부터 일시 제한
      (매우 높은 혈압이 섞인 동시 충족, 예: 190/55 는 VERY_HIGH)
    - MIXED 그 밖의 동시 충족(예: 150/55): 입력값 확인·다시 재기, 새로 제한하지도 걸린 제한을 풀지도 않는다
    - HIGH 수축기 ≥160 또는 이완기 ≥100 · ELEVATED 수축기 ≥135 또는 이완기 ≥85: 안내만, 제한 없음
    - NORMAL 수축기 90~134 및 이완기 60~84
    수축기 ≤ 이완기(칸 바뀜)는 입력 오류라 판정하지 않는다(None, §3.5).
    """
    if sbp is None and dbp is None:
        return None
    if sbp is not None and dbp is not None and sbp <= dbp:
        return None
    low_dbp = dbp is not None and dbp < DBP_LOW
    if sbp is not None and sbp >= SBP_EXTREME_HIGH:
        return "MIXED_EXTREME_HIGH" if low_dbp else "EXTREME_HIGH"
    if sbp is not None and sbp < SBP_EXTREME_LOW:
        return "EXTREME_LOW"
    if (sbp is not None and sbp > SBP_VERY_HIGH) or (dbp is not None and dbp > DBP_VERY_HIGH):
        return "VERY_HIGH"
    if bp_mixed(sbp, dbp):
        return "MIXED"
    if (sbp is not None and sbp < SBP_LOW) or low_dbp:
        return "LOW"
    if (sbp is not None and sbp >= SBP_HIGH) or (dbp is not None and dbp >= DBP_HIGH):
        return "HIGH"
    if (sbp is not None and sbp >= SBP_ELEVATED) or (dbp is not None and dbp >= DBP_ELEVATED):
        return "ELEVATED"
    return "NORMAL"


def bp_level(sbp: int, dbp: int) -> BpLevel:
    """챌린지를 제한하는 쪽 (SR-035). 극심한·매우 높은 혈압(동시 충족 예외 포함)은 HIGH, 저혈압·극심한 저혈압은 LOW.

    일반 동시 충족(예: 150/55)·높은 혈압·일반 고혈압·일반 범위·칸 바뀜은 OK (제한 대상 아님).
    """
    band = bp_band(sbp, dbp)
    if band in HIGH_SIDE_BANDS:
        return "HIGH"
    if band in LOW_SIDE_BANDS:
        return "LOW"
    return "OK"


@dataclass(frozen=True)
class BpSymptoms:
    """증상 답 — 저장하지 않고 판정에만 쓴다 (safety_alerts 에도 증상 내용 미저장).

    has_emergency_symptom: API 명세 28-1 단일 플래그(true면 무조건 119).
    high_bp_symptom: 고혈압 관련 증상(가슴 통증·숨참·등 통증·저림·힘 빠짐·시야 변화·말 어눌함). 하나라도 있으면 True.
    low_bp_symptom: 저혈압 관련 증상(혼란·어지러움·메스꺼움·기절·목/허리 통증·두통·흐린 시야·두근거림). 하나라도 있으면 True.
    None 은 답하지 않음 — "없음"으로 보지 않는다 (SR-035 미응답).
    *_acute: SR-035 개정으로 추가 문진은 없앴다. 지난 기록 정정처럼 '방금' 값이 아닌 때 "지금 새로 생김·갑자기 심해짐"을
             알리는 용도로만 남겨 둔다(API 호환).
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

    - 높은 쪽 제한 구간(극심한·매우 높은 혈압, 수축기 ≥220 동시 충족) → 고혈압 관련 증상만
    - 낮은 쪽 제한 구간(저혈압·극심한 저혈압) → 저혈압 관련 증상만
    - 그 외 → 구간별 문진 생략 (has_emergency_symptom 공통 응급 플래그는 항상 유지)
    """
    band = bp_band(sbp, dbp)
    high = band in HIGH_SIDE_BANDS
    low = band in LOW_SIDE_BANDS
    return BpSymptoms(
        has_emergency_symptom=s.has_emergency_symptom,
        high_bp_symptom=s.high_bp_symptom if high else None,
        high_bp_symptom_acute=s.high_bp_symptom_acute if high else None,
        low_bp_symptom=s.low_bp_symptom if low else None,
        low_bp_symptom_acute=s.low_bp_symptom_acute if low else None,
    )


def is_emergency(sbp: int | None, dbp: int | None, timing: BpMeasureTiming | None, s: BpSymptoms) -> bool:
    """응급 의심 판정. 입력 범위 밖 수치도 쓴다 — 검증 통과가 응급 안내의 선행 조건이 아니다 (§3.5, NFR-103).

    timing 이 None 이면(지난 기록 정정) 지금 측정으로 보지 않는다. 구간에 맞지 않는 증상 답은 무시한다.
    - 공통 응급 플래그 → 119
    - '방금' 잰 극심한 고·저혈압(수축기 ≥220, <80, 동시 충족 예외 제외) → 증상과 관계없이 119
    - '방금' 잰 높은 쪽 제한 구간 + 고혈압 관련 증상 하나라도 → 119
    - '방금' 잰 낮은 쪽 제한 구간 + 저혈압 관련 증상 하나라도 → 119 (SR-035: 하나라도 해당 시 119, 추가 문진 없음)
    - '방금'이 아니면 관련 증상이 지금 새로 생김·갑자기 심해짐(*_acute)일 때만 119
    """
    s = relevant_symptoms(sbp, dbp, s)
    if s.has_emergency_symptom:
        return True
    now = timing == BpMeasureTiming.JUST_NOW
    band = bp_band(sbp, dbp)
    if now and band in EXTREME_BANDS:
        return True
    if s.high_bp_symptom and (now or s.high_bp_symptom_acute):
        return True
    return bool(s.low_bp_symptom and (now or s.low_bp_symptom_acute))


@dataclass
class BpSafetyDecision:
    alert_type: AlertType | None = None
    reason_code: str | None = None
    restricts_challenge: bool = False
    template_code: str | None = None
    title: str | None = None
    message: str | None = None
    notice: str | None = None  # 경보가 아닌 안내 (지난 기록, 제한 없는 구간 등)
    release_hold: bool = False  # 다시 잰 값이 제한 대상이 아님 → HIGH/LOW 제한 해제 대상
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


EMERGENCY_TITLE = "응급상황이 의심돼요. 즉시 119에 연락하세요"
REST = "몸을 움직이는 챌린지는 쉬어요."
REST_STILL = "몸을 움직이는 챌린지는 계속 쉬어요."
CALL_IF_SYMPTOM = "위 증상이 지금 있거나 생기면 바로 119에 연락하세요."


def evaluate_bp_safety(
    sbp: int, dbp: int, timing: BpMeasureTiming, is_remeasure: bool, symptoms: BpSymptoms
) -> BpSafetyDecision:
    """혈압 1건에 대한 안전 안내 결정 (순수 함수, 저장 여부와 무관). SR-035 세부 구간표·동시 충족 예외를 따른다.

    프론트 Records.tsx nextHold·BpResult 와 같은 규칙이다. 바꾸면 두 곳을 같이 고친다.
    - 응급 의심(is_emergency)은 측정 시점과 관계없이 최우선 → 119 + 응급 제한
    - 제한은 '방금' 잰 값으로만 정한다. 오늘·1~2일 전·3일 이상 전 값은 기록만 하고 지금 다시 재도록 안내한다
      (SR-035 "오늘 또는 1~2일 전 측정은 현재 재측정 후 위 경로 적용", 챌린지 설계서 4.3·8장 12/10)
    - 비응급 제한은 다시 잰 값(is_remeasure)이 제한 대상이 아닐 때만 푼다. 처음 잰 값은 정상이어도 풀지 않는다
      (SR-035 비응급 제한 해제). 높은 혈압·일반 고혈압으로 바뀐 경우도 푼다. 일반 동시 충족은 풀지도 걸지도 않는다.
    """
    d = BpSafetyDecision()
    band = bp_band(sbp, dbp)
    symptoms = relevant_symptoms(sbp, dbp, symptoms)  # 구간 밖 증상 답은 판정·해제에 쓰지 않는다

    # 1) 응급 의심 (공통 응급 증상·'방금' 극심한 수치·구간 증상) — 측정 시점·저장과 무관하게 최우선 (SR-035)
    if is_emergency(sbp, dbp, timing, symptoms):
        template = "MSG-021"
        reason = REASON_EMERGENCY
        message = (
            "다시 재거나 기다리지 않아도 돼요. 혈압 기록은 저장했고, 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요."
        )
        if not symptoms.any_symptom and band in EXTREME_BANDS:
            reason = REASON_EXTREME_HIGH if band == "EXTREME_HIGH" else REASON_EXTREME_LOW
            template = "MSG-022" if band == "EXTREME_HIGH" else "MSG-082"
            message = (
                (
                    "수축기 혈압이 220 mmHg 이상이에요. "
                    if band == "EXTREME_HIGH"
                    else "수축기 혈압이 80 mmHg 미만이에요. "
                )
                + "다시 재 볼 수도 있지만 신고를 미루지 마세요. "
                + "혈압 기록은 저장했고, 몸을 움직이는 챌린지와 실천 독려는 잠시 멈춰요."
            )
        elif symptoms.high_bp_symptom and timing == BpMeasureTiming.JUST_NOW:
            template = "MSG-022"
        elif symptoms.low_bp_symptom:
            template = "MSG-082"
        _alert(d, AlertType.EMERGENCY_119, reason, EMERGENCY_TITLE, message, template)
        d.hold_all_challenges = True
        return d

    out_of_range = band not in (None, "NORMAL")

    # 2) 3일 이상 전 값은 기록만 — 현재 급성 판정에 쓰지 않는다. 기준 밖일 때만 지금 다시 재기·상담 안내
    if timing == BpMeasureTiming.THREE_PLUS_DAYS_AGO:
        d.template_code = "MSG-084" if out_of_range else None
        d.notice = (
            "예전에 잰 값으로 기록했어요. 지금 상태를 알려면 다시 재 보시고, 걱정되면 의료진과 상담해 보세요."
            if out_of_range
            else "기록했어요."
        )
        return d

    # 3) 오늘·1~2일 전 값도 기록만 — 제한하지 않는다. 기준 밖이면 지금 다시 재서 '방금'으로 넣도록 안내하고, 정상이면 기록만 알린다
    if timing != BpMeasureTiming.JUST_NOW:
        if out_of_range:
            d.template_code = "MSG-083"
            d.notice = (
                "기록했어요. 기준 밖 수치예요. 지금 다시 재서 '지금 쟀어요'로 넣어 주시면 그 값으로 안내해 드릴게요."
            )
        else:
            d.notice = "기록했어요."
        return d

    # 4) 방금 잰 값
    return _evaluate_just_now(d, band, is_remeasure, symptoms)


def _evaluate_just_now(
    d: BpSafetyDecision, band: BpBand | None, is_remeasure: bool, symptoms: BpSymptoms
) -> BpSafetyDecision:
    """'방금' 잰 값 경로 (SR-035 세부 구간표 · 동시 충족 예외). 응급 의심은 앞에서 이미 걸렀다."""
    if band == "MIXED_EXTREME_HIGH":
        return _mixed_extreme_high(d, is_remeasure, symptoms)
    if band in ("VERY_HIGH", "LOW"):
        return _restricting(d, band == "VERY_HIGH", is_remeasure, symptoms)
    return _not_restricting(d, band, is_remeasure)


def _mixed_extreme_high(d: BpSafetyDecision, is_remeasure: bool, symptoms: BpSymptoms) -> BpSafetyDecision:
    # 동시 충족에 극심한 고혈압 포함: 일시 제한 + 증상 먼저 확인. 증상이 없으면 다시 재기, 다시 재도 같으면 긴급 평가
    no_answer = symptoms.high_bp_symptom is None
    if no_answer:
        return _alert(
            d,
            AlertType.CONTACT_CLINICIAN,
            REASON_HIGH,
            "증상이 없다고 보지 않아요. 되도록 빨리 의료진 평가를 받아 보세요",
            ("다시 재도 " if is_remeasure else "")
            + "수축기 혈압이 220 mmHg 이상이에요. 증상에 답하지 않으셔서 증상이 없다고 보지 않아요. "
            + f"{CALL_IF_SYMPTOM} 되도록 빨리 의료진 평가를 받아 보세요. {REST_STILL}",
        )
    if is_remeasure:
        return _alert(
            d,
            AlertType.CONTACT_CLINICIAN,
            REASON_HIGH,
            "오늘 바로 의료진 평가를 받아 보세요",
            f"다시 재도 수축기 혈압이 220 mmHg 이상이에요. 오늘 바로 의료진 평가를 받아 보세요. {CALL_IF_SYMPTOM} {REST_STILL}",
        )
    return _alert(
        d,
        AlertType.REMEASURE,
        REASON_HIGH,
        "숫자를 확인하고 1~2분 뒤 다시 재 주세요",
        f"수축기 혈압이 220 mmHg 이상이에요. 1~2분 쉬고 다시 재 보세요. {CALL_IF_SYMPTOM} 다시 잴 때까지 {REST}",
    )


def _restricting(d: BpSafetyDecision, high: bool, is_remeasure: bool, symptoms: BpSymptoms) -> BpSafetyDecision:
    """매우 높은 혈압·저혈압: 처음 잰 값부터 일시 제한, 다시 재도 같으면 증상 답에 따라 안내 (SR-035)."""
    reason = REASON_HIGH if high else REASON_LOW
    what = "매우 높아요" if high else "낮아요"
    if is_remeasure:
        answered = (symptoms.high_bp_symptom if high else symptoms.low_bp_symptom) is not None
        if answered:  # 증상 "없음" (있음은 앞에서 119)
            body = f"다시 재도 혈압이 {what}. 오늘 의료진 상담이나 진료를 받아 보세요. {REST_STILL}"
        else:  # 미응답은 음성으로 보지 않는다 (SR-035)
            body = (
                f"다시 재도 혈압이 {what}. 증상이 하나라도 있으면 바로 119에 연락하세요. "
                f"없으면 오늘 의료진 상담이나 진료를 받아 보세요. {REST_STILL}"
            )
        return _alert(
            d,
            AlertType.CONTACT_CLINICIAN if high else AlertType.CLINIC_VISIT,
            reason,
            "오늘 의료진 상담이나 진료를 받아 보세요",
            body,
        )
    return _alert(
        d,
        AlertType.REMEASURE,
        reason,
        "1~2분간 안정을 취한 뒤 혈압을 다시 측정해 주세요",
        (
            "수축기 혈압 180 mmHg 초과 또는 이완기 혈압 120 mmHg 초과가 확인되었습니다. "
            if high
            else "수축기 90 mmHg 미만 또는 이완기 60 mmHg 미만이에요. "
        )
        + "응급 의심 증상이 있다면 즉시 119에 연락하시고, 증상이 없다면 1~2분 안정 후 재측정해 주세요. "
        + f"다시 잴 때까지 {REST}",
    )


def _not_restricting(d: BpSafetyDecision, band: BpBand | None, is_remeasure: bool) -> BpSafetyDecision:
    """제한하지 않는 구간: 일반 동시 충족·높은 혈압·일반 고혈압·일반 범위."""
    if band == "MIXED":
        # 일반 동시 충족: 새로 제한하지도, 걸린 제한을 풀지도 않는다 (SR-035 동시 충족 예외)
        d.notice = (
            "다시 재도 수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려요. 의료진 상담이나 진료를 받아 보세요."
            if is_remeasure
            else "수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려요. 숫자를 잘못 넣지 않았는지 확인하고, "
            "1~2분 쉬고 다시 재 보세요."
        )
        return d

    # 제한 없는 구간 (높은 혈압·일반 고혈압·일반 범위). 다시 잰 값이면 비응급 제한을 푼다.
    d.release_hold = is_remeasure
    if band == "HIGH":
        d.notice = (
            "다시 잰 혈압이 높아요. 가까운 시일 안에 진료를 받아 보시고, 무리한 활동은 피하세요."
            if is_remeasure
            else "혈압이 높게 나왔어요. 1~2분 쉬고 다시 재 보세요. 다시 재도 높으면 가까운 시일 안에 진료를 받아 "
            "보시고, 무리한 활동은 피하세요."
        )
    elif band == "ELEVATED":
        d.notice = (
            "다시 잰 혈압이 조금 높아요. 무리한 활동은 피하세요."
            if is_remeasure
            else "혈압이 조금 높게 나왔어요. 1~2분 쉬고 다시 재 보세요. 다시 재도 같으면 무리한 활동은 피하세요."
        )
    else:
        d.notice = "혈압을 기록했어요."
        if is_remeasure:
            d.template_code = "MSG-025"
            d.notice = "두 값 모두 기록했어요. 높거나 낮게 나온 적이 있으면 의료진과 상담해 보세요."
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


async def record_emergency_symptom(user_id: int, source: AlertSource) -> dict[str, Any]:
    """기록을 저장하지 않아도 사용자가 고른 응급 의심 증상으로 응급 제한을 남긴다 (SR-035, 설계서 v0.3 4.3).

    이미 응급 제한 중이면 새로 쌓지 않는다. 증상 내용은 저장하지 않는다.
    """
    hold = await get_bp_hold(user_id)
    if hold["reason"] == "EMERGENCY":
        return hold
    await SafetyAlertRepository().create(
        user_id=user_id,
        alert_type=AlertType.EMERGENCY_119,
        reason_code=REASON_EMERGENCY,
        source=source,
        restricts_challenge=True,
    )
    return await get_bp_hold(user_id)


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
    "BpBand",
    "BpSafetyDecision",
    "BpSymptoms",
    "apply_bp_safety",
    "bp_band",
    "bp_level",
    "bp_mixed",
    "compute_hold",
    "confirm_resume_with_clinician",
    "evaluate_bp_safety",
    "get_bp_hold",
    "is_emergency",
    "relevant_symptoms",
    "record_emergency_from_rejected_input",
    "record_emergency_symptom",
]
