"""챌린지 규칙 계산 (순수 함수). DB 접근 없이 테스트할 수 있게 분리한다.

프로토타입 `frontend/src/logic/challenges.ts`(recommend · weeklyProgress · marbleCounts · glassDailyCap ·
smokingStreak)와 챌린지 설계서 v0.3 4·6·7장을 옮겼다. AI 예측값·SHAP·LDL 수치는 쓰지 않는다(REQ-CHAL-001).
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from app.models.assessments import ExerciseRestriction
from app.models.challenges import GoalType, WeeklyResult

# ── 챌린지 코드·항목 ──────────────────────────────────────────────
DIT_10 = "DIT-10"
ACT_11 = "ACT-11"
ACT_12 = "ACT-12"
ACT_13 = "ACT-13"
SMK_10 = "SMK-10"
ACT_CODES = (ACT_11, ACT_12, ACT_13)

# 집 운동 종목 id (마이그레이션 2_20261209200000_core_mvp 초기 데이터, 설계서 5.2.1)
HOME_EXERCISE_TYPE_BY_CODE = {ACT_11: 11, ACT_12: 12, ACT_13: 13}
HOME_CODE_BY_EXERCISE_TYPE = {v: k for k, v in HOME_EXERCISE_TYPE_BY_CODE.items()}

# DIT-10 확인 항목 (설계서 5.1). DIT-05 등푸른 생선은 주간 횟수만, 하루 달성률 제외 (TBD-036)
DIET_ITEM_CODES = ("DIT-01", "DIT-02", "DIT-03", "DIT-04", "DIT-05", "DIT-06")
DIET_DAILY_ITEM_CODES = ("DIT-01", "DIT-02", "DIT-03", "DIT-04", "DIT-06")
DIET_FISH_CODE = "DIT-05"

MANUAL_MIN_MINUTES = 10  # 직접 입력은 10분 이상만 챌린지 실적 (설계서 5.2)
HOME_DAILY_NOTICE_MINUTES = 60  # 그날 집 운동 60분 초과 시 쉬어 가기 안내 1회 (설계서 5.2)
STREAK_MIN_RECORDED_DAYS = 3  # STREAK 최소 관측 기준 (TBD-013 제안)
CONTINUOUS_WEEK_THRESHOLD = 60  # 연속 주 기준 (REQ-GAME-001)

# ── 운동 허용 범위 (IN-048, 설계서 4.2·4.3, SR-020) ─────────────────
ALLOWED_ACT_BY_RESTRICTION: dict[ExerciseRestriction, tuple[str, ...]] = {
    ExerciseRestriction.NONE: (ACT_11, ACT_12, ACT_13),
    ExerciseRestriction.LIGHT_WALK_OK: (ACT_11, ACT_13),
    ExerciseRestriction.SEATED_ONLY: (ACT_13,),
    ExerciseRestriction.PROHIBITED: (),
    ExerciseRestriction.UNKNOWN: (),
}
# 허용 범위 안에서 먼저 권하는 집 운동 (설계서 4.2 R-ACT 표). 나머지 허용 운동은 직접 선택만
SUGGESTED_ACT_BY_RESTRICTION: dict[ExerciseRestriction, tuple[str, ...]] = {
    ExerciseRestriction.NONE: (ACT_11, ACT_12),
    ExerciseRestriction.LIGHT_WALK_OK: (ACT_11, ACT_13),
    ExerciseRestriction.SEATED_ONLY: (ACT_13,),
}
RESTRICTION_LABEL = {
    ExerciseRestriction.LIGHT_WALK_OK: "가벼운 걷기 가능",
    ExerciseRestriction.SEATED_ONLY: "앉아서만 가능",
}

# 추천 이유 — 사용자가 입력한 사실로만 쓴다 (설계서 4.1 ④, REQ-CHAL-010, SR-012)
REASON_BY_CODE = {
    DIT_10: "식습관이 LDL 관리의 기본이라 먼저 권해요",
    SMK_10: "흡연 중이라 금연을 함께 권해요",
    # 제자리 걷기만 유산소라 주 150분에 들어간다. 의자·팔 들기는 근력 운동이라 일수로 센다 (설계서 v0.3 5.2, 12.7)
    ACT_11: "권장 운동량(주 150분)을 조금씩 채워요",
    ACT_12: "근력 운동은 차차 주 2일 이상으로 늘려요",
    ACT_13: "앉아서 할 수 있는 가벼운 운동이에요",
}
DIET_RESTRICTION_NOTICE = "의료진 안내를 먼저 따르세요"

LOCK_MSG_NO_EXERCISE = "운동 범위를 의료진과 상의해 보세요"
LOCK_MSG_OUT_OF_RANGE = "의료진과 상의 후 이용할 수 있어요"
LOCK_MSG_BP = "혈압이 안정될 때까지 몸을 움직이는 챌린지는 쉬어요"
LOCK_MSG_EMERGENCY = "응급 의심 증상을 알려 주셔서 몸을 움직이는 챌린지는 쉬어요"
PAUSED_NOTICE = "건강 정보가 바뀌어 이 챌린지는 잠시 멈췄어요. 미달성으로 치지 않아요."

LOCK_KIND_RESTRICTION = "RESTRICTION"
LOCK_KIND_BP = "BP"


@dataclass(frozen=True)
class Lock:
    kind: str  # RESTRICTION | BP
    reason_code: str  # Exercise_restriction 값 또는 BP_SAFETY_HOLD / EMERGENCY_SAFETY_HOLD
    message: str


def physical_lock(
    code: str,
    is_physical: bool,
    restriction: ExerciseRestriction | None,
    bp_hold: dict | None,
) -> Lock | None:
    """신체활동 챌린지 잠금 판정 (설계서 4.3, SR-020, SR-035). 문진이 없거나 미응답이면 UNKNOWN과 같이 잠근다."""
    if not is_physical:
        return None
    r = restriction or ExerciseRestriction.UNKNOWN
    allowed = ALLOWED_ACT_BY_RESTRICTION.get(r, ())
    if not allowed:
        return Lock(LOCK_KIND_RESTRICTION, r.value, LOCK_MSG_NO_EXERCISE)
    if code not in allowed:
        label = RESTRICTION_LABEL.get(r)
        msg = (
            f"의료진이 허용한 활동 범위({label})에 맞춰 이 운동은 잠겨 있어요. {LOCK_MSG_OUT_OF_RANGE}"
            if label
            else LOCK_MSG_OUT_OF_RANGE
        )
        return Lock(LOCK_KIND_RESTRICTION, r.value, msg)
    if bp_hold and bp_hold.get("held"):
        if bp_hold.get("reason") == "EMERGENCY":
            return Lock(LOCK_KIND_BP, "EMERGENCY_SAFETY_HOLD", LOCK_MSG_EMERGENCY)
        return Lock(LOCK_KIND_BP, "BP_SAFETY_HOLD", LOCK_MSG_BP)
    return None


def max_level_for(is_physical: bool, restriction: ExerciseRestriction | None) -> int:
    """운동 제한이 있으면 집 운동은 2단계까지 (설계서 4.3, 7장)."""
    if is_physical and (restriction or ExerciseRestriction.UNKNOWN) != ExerciseRestriction.NONE:
        return 2
    return 3


# ── 날짜 (한국 시간, 월요일 시작, TBD-013) ─────────────────────────
def week_start_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def is_editable_date(target: date, today: date) -> bool:
    """기록은 당일·전날까지만 입력·수정 (설계서 6.1, TBD-013 제안)."""
    return target in (today, today - timedelta(days=1))


def daterange(start: date, end: date) -> Iterable[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ── 목표·달성률 (설계서 6.2) ─────────────────────────────────────
def level_target(level_targets: dict | None, level: int) -> float | None:
    if not level_targets:
        return None
    value = level_targets.get(f"level_{level}")
    return float(value) if isinstance(value, int | float) else None


def adjusted_target(
    base_target: float | None,
    goal_type: GoalType,
    week_start: date,
    active_from: date,
    active_to: date,
) -> float | None:
    """주 중간 시작·종료·안전 제한은 남은 날 비율로 목표를 줄인다(올림).

    - WEEKLY_TOTAL은 10분 단위 올림, 토·일에 시작한 주는 적응 주로 미집계(None) (TBD-013 제안).
    - STREAK은 조정하지 않는다(목표 없음).
    """
    if base_target is None or goal_type == GoalType.STREAK:
        return None
    week_end = week_start + timedelta(days=6)
    start = max(active_from, week_start)
    end = min(active_to, week_end)
    if start > end:
        return None
    if active_from > week_start and active_from.weekday() >= 5:
        return None  # 토·일 시작 적응 주
    days = (end - start).days + 1
    if days >= 7:
        return base_target
    raw = base_target * days / 7
    if goal_type == GoalType.WEEKLY_TOTAL:
        return float(math.ceil(raw / 10) * 10)
    return float(math.ceil(raw))


def achievement_rate(actual: float | None, target: float | None) -> int | None:
    """min(실적 ÷ 목표, 1) × 100, 내림 정수. 목표·실적이 없으면 미집계(None)."""
    if actual is None or not target:
        return None
    return int(min(actual / target, 1.0) * 100)


def weekly_result_of(rate: int | None) -> WeeklyResult:
    """주간 판정 4단계 + 기록 없음 (설계서 6.3, REQ-GAME-002, REQ-DASH-005)."""
    if rate is None:
        return WeeklyResult.NO_RECORD
    if rate >= 100:
        return WeeklyResult.ACHIEVED
    if rate >= 60:
        return WeeklyResult.ALMOST
    if rate >= 1:
        return WeeklyResult.STARTED
    return WeeklyResult.RESTED


STAMP_LABEL = {
    WeeklyResult.ACHIEVED: "참 잘했어요",
    WeeklyResult.ALMOST: "잘했어요",
    WeeklyResult.STARTED: "시작했어요",
    WeeklyResult.RESTED: "다음 주에 또 만나요",
    WeeklyResult.NO_RECORD: None,
}
RESULT_MESSAGE = {
    WeeklyResult.ACHIEVED: "이번 주 목표를 채웠어요.",
    WeeklyResult.ALMOST: "조금만 더 하면 닿았어요.",
    WeeklyResult.STARTED: "시작한 것만으로도 충분히 의미 있어요.",
    WeeklyResult.RESTED: "이번 주는 쉬어 갔어요. 다음 주는 가볍게 다시 시작해요.",
    WeeklyResult.NO_RECORD: "이번 주 기록이 없어요.",
}


def diet_day_rate(kept_codes: Iterable[str]) -> float:
    """하루 달성률 = 지켰어요 ÷ 5개 항목 (DIT-05 제외, 설계서 6.2)."""
    kept = set(kept_codes)
    return sum(1 for c in DIET_DAILY_ITEM_CODES if c in kept) / len(DIET_DAILY_ITEM_CODES)


def streak_rate(done_by_date: dict[date, bool]) -> int | None:
    """STREAK 주간 달성률 = 지킨 날 ÷ 기록한 날. 기록 3일 미만이면 미집계 (TBD-013 제안)."""
    recorded = len(done_by_date)
    if recorded < STREAK_MIN_RECORDED_DAYS:
        return None
    kept = sum(1 for v in done_by_date.values() if v)
    return int(min(kept / recorded, 1.0) * 100)


# ── 금연 개근·정근 (REQ-CHAL-006, 설계서 5.3) ──────────────────────
def smoking_streak(done_by_date: dict[date, bool], today: date) -> tuple[int, int]:
    """(개근 연속 일수, 정근 누적 일수).

    수정 허용 기간(오늘·어제)의 빈칸은 아직 남길 수 있으므로 건너뛰고 연속을 유지한다.
    그 전날까지 비어 있거나 피운 날이면 연속이 멈춘다("다시 시작해요"). 누적은 그대로 남는다.
    """
    k = today
    for _ in range(2):
        if k in done_by_date:
            break
        k -= timedelta(days=1)
    streak = 0
    while done_by_date.get(k) is True:
        streak += 1
        k -= timedelta(days=1)
    total = sum(1 for v in done_by_date.values() if v)
    return streak, total


def best_smoking_streak(done_by_date: dict[date, bool]) -> int:
    best = run = 0
    prev: date | None = None
    for d in sorted(done_by_date):
        if prev is not None and d - prev != timedelta(days=1):
            run = 0
        run = run + 1 if done_by_date[d] else 0
        best = max(best, run)
        prev = d
    return best


def show_quit_support(done_by_date: dict[date, bool], today: date) -> bool:
    """최근 3일 연속 "피웠어요" 기록이면 금연 도움말 버튼 노출 (설계서 5.3, API 34)."""
    recent = [d for d in done_by_date if d <= today]
    if not recent:
        return False
    last = max(recent)
    if last < today - timedelta(days=1):
        return False
    return all(done_by_date.get(last - timedelta(days=i)) is False for i in range(3))


# ── 구슬 (설계서 6.6, REQ-GAME-005) ────────────────────────────────
ACT_11_LEVEL_TARGETS = {1: 60, 2: 100, 3: 150}


def glass_daily_cap(act11_level: int | None, act11_level_targets: dict | None = None) -> int:
    """유리구슬 하루 상한 = 현재 ACT-11 단계 주간 목표 ÷ 5일 (1단계 12 · 2단계 20 · 3단계 30, 미진행 12)."""
    level = act11_level or 1
    target = level_target(act11_level_targets, level) if act11_level_targets else None
    if target is None:
        target = ACT_11_LEVEL_TARGETS.get(level, 60)
    return int(target // 5)


def amber_by_date(done_by_date: dict[date, bool]) -> dict[date, int]:
    """호박색 구슬: 개근 5·10·15…일째마다 1개 + 정근 100·200…일째마다 1개 (같은 날 둘 다면 2개).

    기록 없는 날로 끊기면 개근은 0부터 다시 센다. 다시 피워도 받은 구슬은 그대로다.
    """
    result: dict[date, int] = {}
    run = total = 0
    prev: date | None = None
    for d in sorted(done_by_date):
        if prev is not None and d - prev != timedelta(days=1):
            run = 0
        if done_by_date[d]:
            run += 1
            total += 1
            earned = (1 if run % 5 == 0 else 0) + (1 if total % 100 == 0 else 0)
            if earned:
                result[d] = earned
        else:
            run = 0
        prev = d
    return result


def moderate_plus_minutes(is_aerobic: bool, intensity: str, minutes: int) -> int:
    """중강도 이상 유산소 운동 시간 (고강도 2배 환산, 근력 제외 — 설계서 5.2.1, API 36)."""
    if not is_aerobic:
        return 0
    if intensity == "VIGOROUS":
        return minutes * 2
    if intensity == "MODERATE":
        return minutes
    return 0
