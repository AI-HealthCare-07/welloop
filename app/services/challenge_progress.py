"""챌린지 주간 진행·달성률·구슬 계산 (설계서 v0.3 6.1~6.6, REQ-CHAL-004·006, REQ-GAME-001·002·005).

실적은 사용자가 기록·확인한 실천(challenge_logs, exercise_logs)에서만 계산한다. 건강지표·증상·사진 인식 결과는
넣지 않는다(REQ-CHAL-004, REQ-GAME-004). 기록이 없으면 0%가 아니라 미집계(None)다(REQ-DASH-005).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from app.core import config
from app.models.challenges import (
    ChallengeLog,
    ChecklistResult,
    ExerciseClass,
    ExerciseLog,
    ExerciseLogSource,
    GoalType,
    UserChallenge,
    UserChallengeStatus,
    WeeklyChallengeResult,
    WeeklyResult,
)
from app.repositories.challenge_repository import ChallengeRepository
from app.services import challenge_rules as rules

FAR_FUTURE = date(9999, 12, 31)


@dataclass
class Progress:
    level: int
    target: float | None
    actual: float | None
    rate: int | None
    result: WeeklyResult
    extra: dict[str, Any] = field(default_factory=dict)


def _kst_date(dt: datetime | None) -> date | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.date()
    return dt.astimezone(config.TIMEZONE).date()


def type_id(log: ExerciseLog) -> int:
    return int(log.exercise_type_id)  # type: ignore[attr-defined]


def counts_for_act11(log: ExerciseLog) -> bool:
    """ACT-11 실적: ACT-11 게임 판 시간 + 직접 입력 유산소 10분 이상 (강도 무관 1배, 설계서 6.2)."""
    if log.source == ExerciseLogSource.TIMER:
        return type_id(log) == rules.HOME_EXERCISE_TYPE_BY_CODE[rules.ACT_11]
    return log.exercise_type.exercise_class == ExerciseClass.AEROBIC and log.minutes >= rules.MANUAL_MIN_MINUTES


def counts_for_days(code: str, log: ExerciseLog) -> bool:
    """ACT-12·13 실천일: 해당 게임 1판 이상, 또는 직접 입력 근력(ACT-12)·앉아서 하는 운동(ACT-13) 10분 이상."""
    if log.source == ExerciseLogSource.TIMER:
        return type_id(log) == rules.HOME_EXERCISE_TYPE_BY_CODE[code] and (log.rounds or 0) >= 1
    if log.minutes < rules.MANUAL_MIN_MINUTES:
        return False
    et = log.exercise_type
    if code == rules.ACT_13:
        return bool(et.is_seated)
    return et.exercise_class == ExerciseClass.STRENGTH and not et.is_seated


class UserChallengeContext:
    """한 사용자의 챌린지·기록을 한 번에 읽어 계산한다."""

    def __init__(self, user_id: int, today: date):
        self.user_id = user_id
        self.today = today
        self.repo = ChallengeRepository()
        self.ucs: list[UserChallenge] = []
        self.logs: dict[int, dict[date, ChallengeLog]] = {}
        self.exercise_logs: list[ExerciseLog] = []
        self.weekly_rows: dict[tuple[int, date], WeeklyChallengeResult] = {}

    async def load(self) -> "UserChallengeContext":
        self.ucs = await self.repo.list_user_challenges(self.user_id)
        ids = [uc.id for uc in self.ucs]
        earliest = min((uc.started_on for uc in self.ucs), default=self.today)
        self.logs = defaultdict(dict)
        for log in await self.repo.logs_between(ids, date(2000, 1, 1), FAR_FUTURE):
            self.logs[log.user_challenge_id][log.log_date] = log  # type: ignore[attr-defined]
        # 첫 주 월요일부터 읽는다 (주간 요약의 기록한 날에 시작일 전 같은 주 운동 기록도 들어가게)
        start = min(rules.week_start_of(earliest), self.today - timedelta(days=14))
        self.exercise_logs = await self.repo.exercise_logs_between(self.user_id, start, FAR_FUTURE)
        self.weekly_rows = {
            (r.user_challenge_id, r.week_start): r  # type: ignore[attr-defined]
            for r in await self.repo.weekly_results_for(ids)
        }
        return self

    # ── 기간 ──
    def span_end(self, uc: UserChallenge) -> date:
        """챌린지가 진행된 마지막 날 (종료일, 멈춘 날까지). 진행 중이면 먼 미래."""
        if uc.status == UserChallengeStatus.ENDED and uc.ended_on:
            return uc.ended_on
        if uc.status in (UserChallengeStatus.PAUSED, UserChallengeStatus.SAFETY_HOLD):
            # 멈춘 날까지의 비율로 목표를 줄인다(6.2). 상태 이력 테이블이 없어 마지막 상태 변경일로 근사한다.
            return _kst_date(uc.updated_at) or self.today
        return FAR_FUTURE

    def level_for_week(self, uc: UserChallenge, week_start: date) -> int:
        """단계 변경은 다음 주 월요일부터 적용 — 주간 결과 행에 남긴 단계가 있으면 그 주는 그 단계로 계산한다."""
        row = self.weekly_rows.get((uc.id, week_start))
        return row.level if row else uc.current_level

    # ── 주간 진행 ──
    def progress(self, uc: UserChallenge, week_start: date, reference: date | None = None) -> Progress:
        ref = reference or self.today
        challenge = uc.challenge
        week_end = week_start + timedelta(days=6)
        level = self.level_for_week(uc, week_start)
        span_end = self.span_end(uc)
        start = max(uc.started_on, week_start)
        end = min(span_end, week_end, ref)
        base = rules.level_target(challenge.level_targets, level)
        target = rules.adjusted_target(base, challenge.goal_type, week_start, uc.started_on, min(span_end, week_end))
        extra: dict[str, Any] = {}
        actual: float | None = None
        rate: int | None = None
        code = challenge.code

        if challenge.goal_type == GoalType.DAILY_CHECKLIST:
            closed = [
                log for d, log in self.logs.get(uc.id, {}).items() if start <= d <= end and log.checklist_closed_at
            ]
            day_rates = [rules.diet_day_rate(self._kept_codes(log)) for log in closed]
            extra["weekly_recorded_days"] = len(closed)
            extra["weekly_elapsed_days"] = max((end - start).days + 1, 0)
            # 생선은 하루 달성률에 안 들어가는 주간 횟수라, 「오늘 확인 마치기」 전이라도 먹었다고 누른 날을 센다
            extra["weekly_fish_count"] = sum(
                1
                for d, log in self.logs.get(uc.id, {}).items()
                if start <= d <= end and rules.DIET_FISH_CODE in self._kept_codes(log)
            )
            today_log = self.logs.get(uc.id, {}).get(ref)
            extra["is_today_closed"] = bool(today_log and today_log.checklist_closed_at)
            if day_rates:
                actual = round(sum(day_rates), 1)
                rate = rules.achievement_rate(actual, target)
        elif challenge.goal_type == GoalType.WEEKLY_TOTAL:
            logs = [e for e in self.exercise_logs if start <= e.log_date <= end and counts_for_act11(e)]
            minutes = sum(e.minutes for e in logs)
            extra["weekly_rounds"] = sum(e.rounds or 0 for e in logs if e.source == ExerciseLogSource.TIMER)
            if minutes:
                actual = float(minutes)
                rate = rules.achievement_rate(actual, target)
        elif challenge.goal_type == GoalType.WEEKLY_DAYS:
            days = {e.log_date for e in self.exercise_logs if start <= e.log_date <= end and counts_for_days(code, e)}
            home_type = rules.HOME_EXERCISE_TYPE_BY_CODE.get(code)
            extra["weekly_rounds"] = sum(
                int(e.rounds or 0)
                for e in self.exercise_logs
                if start <= e.log_date <= end and e.source == ExerciseLogSource.TIMER and type_id(e) == home_type
            )
            if days:
                actual = float(len(days))
                rate = rules.achievement_rate(actual, target)
        elif challenge.goal_type == GoalType.STREAK:
            week_done = {
                d: bool(log.is_done)
                for d, log in self.logs.get(uc.id, {}).items()
                if start <= d <= end and log.is_done is not None
            }
            rate = rules.streak_rate(week_done)
            target = None
        if target is None and challenge.goal_type != GoalType.STREAK:
            rate = None  # 적응 주 등 미집계
        return Progress(level, target, actual, rate, rules.weekly_result_of(rate), extra)

    @staticmethod
    def _kept_codes(log: ChallengeLog) -> set[str]:
        return {i.item_code for i in log.items if i.result == ChecklistResult.KEPT}  # type: ignore[attr-defined]

    def overlaps(self, uc: UserChallenge, week_start: date) -> bool:
        week_end = week_start + timedelta(days=6)
        return uc.started_on <= week_end and self.span_end(uc) >= week_start

    def overall(self, week_start: date, reference: date | None = None) -> tuple[int | None, WeeklyResult]:
        """전체 주간 달성률 = 집계된 챌린지 달성률 평균. 미집계는 평균에서 뺀다 (6.2)."""
        rates = []
        for uc in self.ucs:
            if not self.overlaps(uc, week_start):
                continue
            p = self.progress(uc, week_start, reference)
            if p.rate is not None:
                rates.append(p.rate)
        if not rates:
            return None, WeeklyResult.NO_RECORD
        rate = int(sum(rates) / len(rates))
        return rate, rules.weekly_result_of(rate)

    # ── 금연 ──
    def smoking_map(self, uc: UserChallenge | None = None) -> dict[date, bool]:
        """금연 기록 (출석부를 다시 시작해 행이 여러 개여도 날짜 기준으로 합친다)."""
        result: dict[date, bool] = {}
        targets = [uc] if uc else [u for u in self.ucs if u.challenge.code == rules.SMK_10]
        for u in sorted(targets, key=lambda x: x.id):
            for d, log in self.logs.get(u.id, {}).items():
                if log.is_done is not None:
                    result[d] = bool(log.is_done)
        return result

    # ── 구슬 (6.6) ──
    def act11_level_on(self, d: date) -> int:
        for uc in self.ucs:
            if uc.challenge.code != rules.ACT_11:
                continue
            if uc.started_on <= d and (uc.status != UserChallengeStatus.ENDED or (uc.ended_on and d <= uc.ended_on)):
                return self.level_for_week(uc, rules.week_start_of(d))
        return 1

    def glass_cap_on(self, d: date) -> int:
        return rules.glass_daily_cap(self.act11_level_on(d))

    def marbles_by_date(self) -> dict[date, dict[str, int]]:
        """날짜별 유리·사이다·호박색 구슬. 누적 획득 구슬은 이 합계라 기록을 지우지 않는 한 줄지 않는다."""
        by_date: dict[date, dict[str, int]] = defaultdict(lambda: {"glass": 0, "cider_green": 0, "amber": 0})
        rounds: dict[date, int] = defaultdict(int)
        for e in self.exercise_logs:
            if e.source == ExerciseLogSource.TIMER:
                rounds[e.log_date] += e.rounds or 0
        for d, n in rounds.items():
            earned = min(n, self.glass_cap_on(d))
            if earned:
                by_date[d]["glass"] = earned
        cider_days = {
            d
            for uc in self.ucs
            if uc.challenge.code == rules.DIT_10
            for d, log in self.logs.get(uc.id, {}).items()
            if log.checklist_closed_at
        }
        for d in cider_days:
            by_date[d]["cider_green"] = 1
        for d, n in rules.amber_by_date(self.smoking_map()).items():
            by_date[d]["amber"] = n
        return by_date

    def today_rounds(self, d: date) -> int:
        return sum(e.rounds or 0 for e in self.exercise_logs if e.source == ExerciseLogSource.TIMER and e.log_date == d)

    # ── 주간 결과 남기기 ──
    async def snapshot_weeks(self, uc: UserChallenge, through_week: date, now: datetime) -> None:
        """단계를 바꾸기 전에 시작 주부터 through_week까지 주간 결과 행을 남겨, 지난 주·이번 주 목표와 유리구슬 상한이
        새 단계로 바뀌지 않게 한다 (6.2 "수락한 주는 기존 목표", 6.6 누적 구슬 비감소)."""
        ws = rules.week_start_of(uc.started_on)
        while ws <= through_week:
            p = self.progress(uc, ws)
            row = await self.repo.upsert_weekly_result(
                uc.id, ws, p.level, p.target, p.actual, p.rate, p.result, now, keep_level=True
            )
            self.weekly_rows[(uc.id, ws)] = row
            ws += timedelta(days=7)
