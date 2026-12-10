"""챌린지 규칙 순수 함수 (설계서 v0.3 4.3·6.2·6.3·6.6, 프로토타입 challenges.ts와 같은 결과인지)."""

from datetime import date, timedelta

from app.models.assessments import ExerciseRestriction
from app.models.challenges import GoalType, WeeklyResult
from app.services import challenge_rules as rules

MON = date(2026, 12, 7)


def test_physical_lock_by_restriction() -> None:
    assert rules.physical_lock("ACT-12", True, ExerciseRestriction.NONE, None) is None
    lock = rules.physical_lock("ACT-12", True, ExerciseRestriction.LIGHT_WALK_OK, None)
    assert lock and lock.reason_code == "LIGHT_WALK_OK" and lock.kind == "RESTRICTION"
    assert rules.physical_lock("ACT-11", True, ExerciseRestriction.LIGHT_WALK_OK, None) is None
    assert rules.physical_lock("ACT-11", True, ExerciseRestriction.SEATED_ONLY, None) is not None
    assert rules.physical_lock("ACT-13", True, ExerciseRestriction.SEATED_ONLY, None) is None
    for r in (ExerciseRestriction.PROHIBITED, ExerciseRestriction.UNKNOWN, None):
        lock = rules.physical_lock("ACT-13", True, r, None)
        assert lock and lock.message == rules.LOCK_MSG_NO_EXERCISE
    # 식단·금연은 몸을 쓰지 않아 잠그지 않는다
    assert rules.physical_lock("DIT-10", False, ExerciseRestriction.PROHIBITED, {"held": True}) is None


def test_physical_lock_bp_hold() -> None:
    lock = rules.physical_lock("ACT-11", True, ExerciseRestriction.NONE, {"held": True, "reason": "HIGH"})
    assert lock and lock.kind == "BP" and lock.reason_code == "BP_SAFETY_HOLD"
    lock = rules.physical_lock("ACT-11", True, ExerciseRestriction.NONE, {"held": True, "reason": "EMERGENCY"})
    assert lock and lock.reason_code == "EMERGENCY_SAFETY_HOLD"


def test_adjusted_target_mid_week() -> None:
    thu = MON + timedelta(days=3)
    sun = MON + timedelta(days=6)
    # 목요일 시작 주 5일 → 4/7 × 5 = 2.86 → 3일 (설계서 6.2 예시)
    assert rules.adjusted_target(5, GoalType.WEEKLY_DAYS, MON, thu, sun) == 3
    # WEEKLY_TOTAL은 10분 단위 올림: 60 × 4/7 = 34.3 → 40
    assert rules.adjusted_target(60, GoalType.WEEKLY_TOTAL, MON, thu, sun) == 40
    # 토·일 시작은 적응 주 미집계
    assert rules.adjusted_target(60, GoalType.WEEKLY_TOTAL, MON, MON + timedelta(days=5), sun) is None
    # 온전한 주는 그대로, STREAK은 목표 없음
    assert rules.adjusted_target(3, GoalType.DAILY_CHECKLIST, MON, MON, sun) == 3
    assert rules.adjusted_target(3, GoalType.STREAK, MON, MON, sun) is None
    # 수요일에 그만두면 그만둔 날까지 3/7
    assert (
        rules.adjusted_target(60, GoalType.WEEKLY_TOTAL, MON, MON - timedelta(days=30), MON + timedelta(days=2)) == 30
    )


def test_weekly_result_levels() -> None:
    assert rules.weekly_result_of(100) == WeeklyResult.ACHIEVED
    assert rules.weekly_result_of(60) == WeeklyResult.ALMOST
    assert rules.weekly_result_of(59) == WeeklyResult.STARTED
    assert rules.weekly_result_of(0) == WeeklyResult.RESTED
    assert rules.weekly_result_of(None) == WeeklyResult.NO_RECORD
    assert rules.achievement_rate(45, 60) == 75
    assert rules.achievement_rate(90, 60) == 100
    assert rules.achievement_rate(None, 60) is None


def test_smoking_streak_keeps_editable_gap() -> None:
    today = date(2026, 12, 9)
    done = {today - timedelta(days=i): True for i in range(1, 5)}  # 오늘 빈칸, 어제부터 4일
    assert rules.smoking_streak(done, today) == (4, 4)
    done[today - timedelta(days=2)] = False  # 그저께 피움 → 연속은 어제 1일
    assert rules.smoking_streak(done, today) == (1, 3)
    # 오늘·어제 모두 비고 그저께부터 기록이 있으면 그저께부터 센다
    gap = {today - timedelta(days=2): True, today - timedelta(days=3): True}
    assert rules.smoking_streak(gap, today) == (2, 2)
    # 사흘 전 이전 기록만 있으면 연속은 멈춤
    old = {today - timedelta(days=3): True}
    assert rules.smoking_streak(old, today) == (0, 1)


def test_amber_marbles() -> None:
    start = date(2026, 1, 1)
    done = {start + timedelta(days=i): True for i in range(10)}
    amber = rules.amber_by_date(done)
    assert amber == {start + timedelta(days=4): 1, start + timedelta(days=9): 1}
    # 6일째 피움 → 개근 다시 0부터, 받은 구슬은 그대로
    done[start + timedelta(days=5)] = False
    amber = rules.amber_by_date(done)
    assert sum(amber.values()) == 1


def test_glass_cap_and_diet_rate() -> None:
    assert rules.glass_daily_cap(None) == 12
    assert rules.glass_daily_cap(2) == 20
    assert rules.glass_daily_cap(3) == 30
    assert rules.diet_day_rate(["DIT-01", "DIT-05"]) == 0.2  # DIT-05는 하루 달성률 제외
    assert rules.streak_rate({MON: True, MON + timedelta(days=1): False}) is None  # 3일 미만 미집계
    assert rules.moderate_plus_minutes(True, "VIGOROUS", 20) == 40
    assert rules.moderate_plus_minutes(False, "VIGOROUS", 20) == 0
