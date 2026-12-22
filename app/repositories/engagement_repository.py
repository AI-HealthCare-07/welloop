"""engagement 도메인 저장소 — 알림·리포트는 읽기/쓰기, 다른 도메인 기록은 읽기 전용."""

from datetime import date, datetime
from typing import Any

from tortoise.exceptions import IntegrityError

from app.models.assessments import CheckupRecord, Questionnaire
from app.models.challenges import (
    ChallengeLog,
    ExerciseLog,
    UserChallenge,
    UserChallengeStatus,
    WeeklyChallengeResult,
    WeeklySummary,
)
from app.models.health_logs import AlertType, BloodPressureLog, HealthLog, SafetyAlert
from app.models.notifications import Notification, NotificationSetting, NotificationType
from app.models.predictions import DeterminationReason, ModelDetermination, RiskPrediction
from app.models.reports import HealthReport

ONGOING_CHALLENGE_STATUSES = (UserChallengeStatus.ACTIVE, UserChallengeStatus.MAINTENANCE)


class NotificationRepository:
    async def get_settings(self, user_id: int) -> list[NotificationSetting]:
        return await NotificationSetting.filter(user_id=user_id).all()

    async def create_setting(self, user_id: int, ntf_type: NotificationType, **values: Any) -> NotificationSetting:
        try:
            return await NotificationSetting.create(user_id=user_id, ntf_type=ntf_type, **values)
        except IntegrityError:
            return await NotificationSetting.get(user_id=user_id, ntf_type=ntf_type)

    async def ensure_settings(
        self, user_id: int, defaults: dict[NotificationType, dict[str, Any]]
    ) -> dict[NotificationType, NotificationSetting]:
        rows = {s.ntf_type: s for s in await self.get_settings(user_id)}
        missing = [
            NotificationSetting(user_id=user_id, ntf_type=ntf_type, **values)
            for ntf_type, values in defaults.items()
            if ntf_type not in rows
        ]
        if missing:
            await NotificationSetting.bulk_create(missing, ignore_conflicts=True)
            rows = {s.ntf_type: s for s in await self.get_settings(user_id)}
        return rows

    async def upsert_setting(self, user_id: int, ntf_type: NotificationType, values: dict[str, Any]) -> None:
        setting = await NotificationSetting.get_or_none(user_id=user_id, ntf_type=ntf_type)
        if setting is None:
            try:
                await NotificationSetting.create(user_id=user_id, ntf_type=ntf_type, **values)
                return
            except IntegrityError:
                setting = await NotificationSetting.get(user_id=user_id, ntf_type=ntf_type)
        for key, value in values.items():
            setattr(setting, key, value)
        await setting.save()

    async def create(
        self,
        user_id: int,
        ntf_type: NotificationType,
        template_code: str,
        link_target: str | None,
        expires_at: datetime,
    ) -> Notification:
        return await Notification.create(
            user_id=user_id,
            ntf_type=ntf_type,
            template_code=template_code,
            link_target=link_target,
            expires_at=expires_at,
        )

    async def latest_of(
        self, user_id: int, ntf_type: NotificationType, template_code: str | None = None
    ) -> Notification | None:
        qs = Notification.filter(user_id=user_id, ntf_type=ntf_type)
        if template_code is not None:
            qs = qs.filter(template_code=template_code)
        return await qs.order_by("-created_at", "-id").first()

    async def count_since(self, user_id: int, ntf_type: NotificationType, since: datetime) -> int:
        return await Notification.filter(user_id=user_id, ntf_type=ntf_type, created_at__gte=since).count()

    async def list_visible(
        self,
        user_id: int,
        now: datetime,
        types: list[NotificationType] | None,
        unread_only: bool,
    ) -> list[Notification]:
        qs = Notification.filter(user_id=user_id, expires_at__gt=now)
        if types is not None:
            qs = qs.filter(ntf_type__in=types)
        if unread_only:
            qs = qs.filter(is_read=False)
        return await qs.order_by("-created_at", "-id").all()

    async def get_own(self, user_id: int, notification_id: int) -> Notification | None:
        return await Notification.get_or_none(id=notification_id, user_id=user_id)

    async def resolve_open(self, user_id: int, ntf_type: NotificationType, since: datetime, now: datetime) -> None:
        await Notification.filter(user_id=user_id, ntf_type=ntf_type, created_at__gte=since, resolved_at=None).update(
            resolved_at=now
        )


class EngagementReadRepository:
    """다른 도메인 모델 읽기 전용 조회 모음 (대시보드·리포트·알림 생성 판단)."""

    # ── 검사·문진 ──
    async def ldl_checkups(
        self, user_id: int, start: date | None = None, end: date | None = None
    ) -> list[CheckupRecord]:
        qs = CheckupRecord.filter(user_id=user_id, ldl_cholesterol__isnull=False)
        if start is not None:
            qs = qs.filter(checkup_date__gte=start)
        if end is not None:
            qs = qs.filter(checkup_date__lte=end)
        return await qs.order_by("checkup_date", "id").all()

    async def latest_ldl_checkup(self, user_id: int) -> CheckupRecord | None:
        return (
            await CheckupRecord.filter(user_id=user_id, ldl_cholesterol__isnull=False)
            .order_by("-checkup_date", "-id")
            .first()
        )

    async def latest_completed_questionnaire(self, user_id: int) -> Questionnaire | None:
        return await Questionnaire.filter(user_id=user_id, is_completed=True).order_by("-completed_at", "-id").first()

    # ── 건강 기록 ──
    async def bp_logs(self, user_id: int, start: datetime, end: datetime) -> list[BloodPressureLog]:
        return (
            await BloodPressureLog.filter(user_id=user_id, measured_at__gte=start, measured_at__lt=end)
            .order_by("measured_at", "id")
            .all()
        )

    async def health_logs(self, user_id: int, start: date, end: date) -> list[HealthLog]:
        return (
            await HealthLog.filter(user_id=user_id, log_date__gte=start, log_date__lte=end)
            .order_by("log_date", "id")
            .all()
        )

    async def high_bp_alert_count(self, user_id: int, start: datetime, end: datetime) -> int:
        return await SafetyAlert.filter(
            user_id=user_id, reason_code__startswith="BP_HIGH", created_at__gte=start, created_at__lt=end
        ).count()

    async def has_open_emergency(self, user_id: int) -> bool:
        return await SafetyAlert.filter(
            user_id=user_id, alert_type=AlertType.EMERGENCY_119, cleared_at__isnull=True
        ).exists()

    async def hold_alerts_cleared_between(self, user_id: int, start: datetime, end: datetime) -> list[SafetyAlert]:
        """기간 안에 해제된 챌린지 제한 경보 (해제 당일 독려 재개 보류용, REQ-NOTI-002)."""
        return await SafetyAlert.filter(
            user_id=user_id, restricts_challenge=True, cleared_at__gte=start, cleared_at__lt=end
        ).all()

    # ── 챌린지·운동 ──
    async def ongoing_challenges(self, user_id: int) -> list[UserChallenge]:
        return (
            await UserChallenge.filter(user_id=user_id, status__in=ONGOING_CHALLENGE_STATUSES)
            .prefetch_related("challenge")
            .all()
        )

    async def any_challenge_started_before(self, user_id: int, day: date) -> bool:
        return await UserChallenge.filter(user_id=user_id, started_on__lt=day).exists()

    async def exercise_logs(self, user_id: int, start: date, end: date) -> list[ExerciseLog]:
        return (
            await ExerciseLog.filter(user_id=user_id, log_date__gte=start, log_date__lte=end)
            .prefetch_related("exercise_type")
            .order_by("log_date", "id")
            .all()
        )

    async def challenge_log_dates(self, user_id: int, start: date, end: date) -> set[date]:
        rows = await ChallengeLog.filter(user_challenge__user_id=user_id, log_date__gte=start, log_date__lte=end)
        return {r.log_date for r in rows}

    async def exercise_log_dates(self, user_id: int, start: date, end: date) -> set[date]:
        rows = await ExerciseLog.filter(user_id=user_id, log_date__gte=start, log_date__lte=end)
        return {r.log_date for r in rows}

    async def last_practice_date(self, user_id: int) -> date | None:
        """챌린지 기록·운동 기록 중 가장 최근 날짜 (미기록 감쇠 판단용, REQ-NOTI-006)."""
        last_ch = await ChallengeLog.filter(user_challenge__user_id=user_id).order_by("-log_date").first()
        last_ex = await ExerciseLog.filter(user_id=user_id).order_by("-log_date").first()
        dates = [x.log_date for x in (last_ch, last_ex) if x is not None]
        return max(dates) if dates else None

    async def weekly_summaries(self, user_id: int, start: date, end: date) -> list[WeeklySummary]:
        return (
            await WeeklySummary.filter(user_id=user_id, week_start__gte=start, week_start__lte=end)
            .order_by("week_start")
            .all()
        )

    async def weekly_summary(self, user_id: int, week_start: date) -> WeeklySummary | None:
        return await WeeklySummary.get_or_none(user_id=user_id, week_start=week_start)

    async def weekly_challenge_results(self, user_id: int, week_start: date) -> list[WeeklyChallengeResult]:
        return (
            await WeeklyChallengeResult.filter(user_challenge__user_id=user_id, week_start=week_start)
            .prefetch_related("user_challenge__challenge")
            .order_by("id")
            .all()
        )

    # ── 판정·예측 (대시보드만, REQ-DASH-003) ──
    async def latest_determination(self, user_id: int) -> ModelDetermination | None:
        return (
            await ModelDetermination.filter(user_id=user_id)
            .order_by("-determined_at", "-id")
            .prefetch_related("checkup_record")
            .first()
        )

    async def determination_reason_codes(self, determination_id: int) -> list[str]:
        rows = await DeterminationReason.filter(determination_id=determination_id).order_by("id")
        return [r.reason_code for r in rows]

    async def prediction_of(self, determination_id: int) -> RiskPrediction | None:
        return await RiskPrediction.get_or_none(determination_id=determination_id)


class ReportRepository:
    async def create(
        self, user_id: int, period_start: date, period_end: date, include_sections: list[str]
    ) -> HealthReport:
        return await HealthReport.create(
            user_id=user_id, period_start=period_start, period_end=period_end, include_sections=include_sections
        )

    async def list_own(self, user_id: int, offset: int, limit: int) -> tuple[int, list[HealthReport]]:
        qs = HealthReport.filter(user_id=user_id)
        total = await qs.count()
        rows = await qs.order_by("-created_at", "-id").offset(offset).limit(limit).all()
        return total, rows

    async def get_own(self, user_id: int, report_id: int) -> HealthReport | None:
        return await HealthReport.get_or_none(id=report_id, user_id=user_id)

    async def delete(self, report: HealthReport) -> None:
        await report.delete()
