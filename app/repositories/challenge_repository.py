"""챌린지·실천 기록 저장소 (ERD v3.0 challenges · user_challenges · challenge_logs · exercise_logs 등)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.models.assessments import CheckupRecord, Questionnaire, RecordChangeLog, RecordChangeType
from app.models.challenges import (
    Challenge,
    ChallengeLog,
    ChallengeLogItem,
    ChecklistResult,
    ExerciseLog,
    ExerciseType,
    UserChallenge,
    UserChallengeStatus,
    UserStreak,
    WeeklyChallengeResult,
    WeeklyResult,
    WeeklySummary,
)
from app.models.health_logs import HealthLog

RECORD_CHANGE_KEEP_DAYS = 30  # REQ-LOG-005, TBD-018

OPEN_STATUSES = (
    UserChallengeStatus.ACTIVE,
    UserChallengeStatus.MAINTENANCE,
    UserChallengeStatus.PAUSED,
    UserChallengeStatus.SAFETY_HOLD,
)


class ChallengeRepository:
    # ── 챌린지 마스터 ──
    async def list_active_challenges(self) -> list[Challenge]:
        return await Challenge.filter(is_active=True).order_by("id")

    async def get_challenge(self, challenge_id: int) -> Challenge | None:
        return await Challenge.get_or_none(id=challenge_id)

    async def get_challenge_by_code(self, code: str) -> Challenge | None:
        return await Challenge.get_or_none(code=code)

    # ── 문진·신체 계측 (추천 정렬·안전 규칙 입력) ──
    async def latest_questionnaire(self, user_id: int) -> Questionnaire | None:
        return await Questionnaire.filter(user_id=user_id, is_completed=True).order_by("-completed_at", "-id").first()

    async def latest_waist(self, user_id: int) -> Decimal | None:
        """실측 허리둘레만 (DR-023). 건강 기록과 검진 중 최근 값."""
        hl = await HealthLog.filter(user_id=user_id, waist_size__isnull=False).order_by("-log_date", "-id").first()
        cr = (
            await CheckupRecord.filter(user_id=user_id, waist_size__isnull=False)
            .order_by("-checkup_date", "-id")
            .first()
        )
        if hl and cr:
            return hl.waist_size if hl.log_date >= cr.checkup_date else cr.waist_size
        if hl:
            return hl.waist_size
        return cr.waist_size if cr else None

    # ── 사용자 챌린지 ──
    async def list_user_challenges(self, user_id: int, open_only: bool = False) -> list[UserChallenge]:
        qs = UserChallenge.filter(user_id=user_id)
        if open_only:
            qs = qs.filter(status__in=OPEN_STATUSES)
        return await qs.prefetch_related("challenge").order_by("id")

    async def get_user_challenge(self, user_id: int, user_challenge_id: int) -> UserChallenge | None:
        uc = await UserChallenge.get_or_none(id=user_challenge_id, user_id=user_id)
        if uc:
            await uc.fetch_related("challenge")
        return uc

    async def has_open_challenge(self, user_id: int, challenge_id: int) -> bool:
        return await UserChallenge.filter(user_id=user_id, challenge_id=challenge_id, status__in=OPEN_STATUSES).exists()

    async def create_user_challenge(self, **kwargs) -> UserChallenge:
        uc = await UserChallenge.create(**kwargs)
        await uc.fetch_related("challenge")
        return uc

    # ── 챌린지 일별 기록 ──
    async def get_log(self, user_challenge_id: int, log_date: date) -> ChallengeLog | None:
        return await ChallengeLog.get_or_none(user_challenge_id=user_challenge_id, log_date=log_date)

    async def get_log_by_id_for_user(self, user_id: int, log_id: int) -> ChallengeLog | None:
        log = await ChallengeLog.get_or_none(id=log_id, user_challenge__user_id=user_id)
        if log:
            await log.fetch_related("user_challenge", "user_challenge__challenge")
        return log

    async def logs_between(self, user_challenge_ids: list[int], start: date, end: date) -> list[ChallengeLog]:
        if not user_challenge_ids:
            return []
        return (
            await ChallengeLog.filter(user_challenge_id__in=user_challenge_ids, log_date__gte=start, log_date__lte=end)
            .prefetch_related("items")
            .order_by("log_date")
        )

    async def logs_for_codes(self, user_id: int, codes: tuple[str, ...]) -> list[ChallengeLog]:
        return (
            await ChallengeLog.filter(user_challenge__user_id=user_id, user_challenge__challenge__code__in=codes)
            .prefetch_related("items")
            .order_by("log_date", "id")
        )

    async def get_or_create_log(self, user_challenge_id: int, log_date: date) -> ChallengeLog:
        log, _ = await ChallengeLog.get_or_create(user_challenge_id=user_challenge_id, log_date=log_date)
        return log

    async def replace_items(self, log: ChallengeLog, results: dict[str, ChecklistResult], suggested: set[str]) -> None:
        await ChallengeLogItem.filter(challenge_log_id=log.id).delete()
        for code, result in results.items():
            await ChallengeLogItem.create(
                challenge_log_id=log.id, item_code=code, result=result, was_suggested=code in suggested
            )

    async def items_of(self, log: ChallengeLog) -> list[ChallengeLogItem]:
        return await ChallengeLogItem.filter(challenge_log_id=log.id).order_by("item_code")

    # ── 주간 결과·요약·연속 주 ──
    async def weekly_results_for(self, user_challenge_ids: list[int]) -> list[WeeklyChallengeResult]:
        if not user_challenge_ids:
            return []
        return await WeeklyChallengeResult.filter(user_challenge_id__in=user_challenge_ids)

    async def upsert_weekly_result(
        self,
        user_challenge_id: int,
        week_start: date,
        level: int,
        target: float | None,
        actual: float | None,
        rate: int | None,
        result: WeeklyResult,
        computed_at: datetime,
        keep_level: bool = True,
    ) -> WeeklyChallengeResult:
        row = await WeeklyChallengeResult.get_or_none(user_challenge_id=user_challenge_id, week_start=week_start)
        values: dict[str, Any] = {
            "target_value": Decimal(str(target or 0)),
            "actual_value": Decimal(str(actual)) if actual is not None else None,
            "achievement_rate": rate,
            "result": result,
            "computed_at": computed_at,
        }
        if row is None:
            return await WeeklyChallengeResult.create(
                user_challenge_id=user_challenge_id, week_start=week_start, level=level, **values
            )
        if not keep_level:
            row.level = level
        for k, v in values.items():
            setattr(row, k, v)
        await row.save()
        return row

    async def upsert_weekly_summary(
        self,
        user_id: int,
        week_start: date,
        rate: int | None,
        result: WeeklyResult,
        streak_weeks: int,
        recorded_days: int,
        now: datetime,
    ) -> None:
        await WeeklySummary.update_or_create(
            defaults={
                "overall_rate": rate,
                "result": result,
                "streak_weeks": streak_weeks,
                "recorded_days": recorded_days,
                "computed_at": now,
            },
            user_id=user_id,
            week_start=week_start,
        )

    async def get_or_create_streak(self, user_id: int) -> UserStreak:
        row, _ = await UserStreak.get_or_create(user_id=user_id)
        return row

    # ── 운동 기록 ──
    async def list_exercise_types(self) -> list[ExerciseType]:
        return await ExerciseType.filter(is_active=True).order_by("sort_order", "id")

    async def get_exercise_type(self, exercise_type_id: int) -> ExerciseType | None:
        return await ExerciseType.get_or_none(id=exercise_type_id, is_active=True)

    async def exercise_logs_between(self, user_id: int, start: date, end: date) -> list[ExerciseLog]:
        return (
            await ExerciseLog.filter(user_id=user_id, log_date__gte=start, log_date__lte=end)
            .prefetch_related("exercise_type")
            .order_by("log_date", "id")
        )

    async def timer_logs(self, user_id: int) -> list[ExerciseLog]:
        return await ExerciseLog.filter(user_id=user_id, source="TIMER").order_by("log_date")

    async def get_exercise_log(self, user_id: int, log_id: int) -> ExerciseLog | None:
        log = await ExerciseLog.get_or_none(id=log_id, user_id=user_id)
        if log:
            await log.fetch_related("exercise_type")
        return log

    # ── 수정·삭제 메타데이터 (값 미보존, 30일 보관) ──
    async def add_change_log(
        self,
        user_id: int,
        record_table: str,
        record_id: int,
        change_type: RecordChangeType,
        changed_fields: list[str] | None,
        now: datetime,
    ) -> None:
        await RecordChangeLog.create(
            user_id=user_id,
            record_table=record_table,
            record_id=record_id,
            change_type=change_type,
            changed_fields=",".join(changed_fields)[:255] if changed_fields else None,
            changed_at=now,
            expires_at=now + timedelta(days=RECORD_CHANGE_KEEP_DAYS),
        )
