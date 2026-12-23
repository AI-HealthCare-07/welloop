from datetime import date, datetime, timedelta
from typing import Any

from app.core import config
from app.models.assessments import Questionnaire, RecordChangeLog, RecordChangeType
from app.models.health_logs import (
    AlertSource,
    AlertType,
    BloodPressureLog,
    HealthLog,
    SafetyAlert,
    SafetyClearReason,
    SleepLog,
)

CHANGE_LOG_RETENTION_DAYS = 30  # record_change_logs 30일 보관 후 파기 (REQ-LOG-005)


class HealthLogRepository:
    """health_logs (체중·실측 허리둘레)."""

    async def create(self, user_id: int, data: dict[str, Any]) -> HealthLog:
        return await HealthLog.create(user_id=user_id, **data)

    async def get_own(self, user_id: int, health_log_id: int) -> HealthLog | None:
        return await HealthLog.get_or_none(id=health_log_id, user_id=user_id)

    async def list_own(
        self, user_id: int, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> tuple[list[HealthLog], int]:
        qs = HealthLog.filter(user_id=user_id)
        if from_date:
            qs = qs.filter(log_date__gte=from_date)
        if to_date:
            qs = qs.filter(log_date__lte=to_date)
        total = await qs.count()
        items = await qs.order_by("-log_date", "-id").offset((page - 1) * size).limit(size)
        return list(items), total

    async def save(self, log: HealthLog, fields: list[str]) -> None:
        await log.save(update_fields=[*fields, "updated_at"])

    async def delete(self, log: HealthLog) -> None:
        await log.delete()


class BloodPressureLogRepository:
    """blood_pressure_logs (가정혈압)."""

    async def create(self, user_id: int, data: dict[str, Any]) -> BloodPressureLog:
        return await BloodPressureLog.create(user_id=user_id, **data)

    async def get_own(self, user_id: int, bp_log_id: int) -> BloodPressureLog | None:
        return await BloodPressureLog.get_or_none(id=bp_log_id, user_id=user_id)

    async def latest_id(self, user_id: int) -> int | None:
        latest = await BloodPressureLog.filter(user_id=user_id).order_by("-id").first()
        return latest.id if latest else None

    async def list_own(
        self, user_id: int, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> tuple[list[BloodPressureLog], int]:
        qs = BloodPressureLog.filter(user_id=user_id)
        if from_date:
            qs = qs.filter(measured_at__gte=datetime.combine(from_date, datetime.min.time()))
        if to_date:
            qs = qs.filter(measured_at__lt=datetime.combine(to_date + timedelta(days=1), datetime.min.time()))
        total = await qs.count()
        items = await qs.order_by("-measured_at", "-id").offset((page - 1) * size).limit(size)
        return list(items), total

    async def save(self, log: BloodPressureLog, fields: list[str]) -> None:
        await log.save(update_fields=fields)

    async def delete(self, log: BloodPressureLog) -> None:
        await log.delete()


class SleepLogRepository:
    """sleep_logs (수면·기상 시간). 사용자·일어난 날마다 한 줄."""

    async def get_by_date(self, user_id: int, log_date: date) -> SleepLog | None:
        return await SleepLog.get_or_none(user_id=user_id, log_date=log_date)

    async def create(self, user_id: int, data: dict[str, Any]) -> SleepLog:
        return await SleepLog.create(user_id=user_id, **data)

    async def list_own(
        self, user_id: int, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> tuple[list[SleepLog], int]:
        qs = SleepLog.filter(user_id=user_id)
        if from_date:
            qs = qs.filter(log_date__gte=from_date)
        if to_date:
            qs = qs.filter(log_date__lte=to_date)
        total = await qs.count()
        items = await qs.order_by("-log_date").offset((page - 1) * size).limit(size)
        return list(items), total

    async def save(self, log: SleepLog, fields: list[str]) -> None:
        await log.save(update_fields=[*fields, "updated_at"])

    async def delete(self, log: SleepLog) -> None:
        await log.delete()


class RecordChangeLogRepository:
    """record_change_logs — 값은 남기지 않고 항목 이름만 (REQ-LOG-005)."""

    async def add(
        self, user_id: int, record_table: str, record_id: int, change_type: RecordChangeType, changed_fields: list[str]
    ) -> None:
        now = datetime.now(config.TIMEZONE).replace(tzinfo=None)
        await RecordChangeLog.create(
            user_id=user_id,
            record_table=record_table,
            record_id=record_id,
            change_type=change_type,
            changed_fields=",".join(changed_fields)[:255] if changed_fields else None,
            changed_at=now,
            expires_at=now + timedelta(days=CHANGE_LOG_RETENTION_DAYS),
        )


class QuestionnaireHeightRepository:
    async def latest_height(self, user_id: int) -> float | None:
        """키 교차검증용 — 키가 들어 있는 가장 최근 문진 (§3.6, IN-041)."""
        q = await Questionnaire.filter(user_id=user_id, height__isnull=False).order_by("-created_at", "-id").first()
        return float(q.height) if q and q.height is not None else None


class SafetyAlertRepository:
    """safety_alerts — 증상 내용·수치는 저장하지 않는다."""

    async def create(
        self, user_id: int, alert_type: AlertType, reason_code: str, source: AlertSource, restricts_challenge: bool
    ) -> SafetyAlert:
        return await SafetyAlert.create(
            user_id=user_id,
            alert_type=alert_type,
            reason_code=reason_code,
            source=source,
            restricts_challenge=restricts_challenge,
        )

    async def active_restricting(self, user_id: int) -> list[SafetyAlert]:
        return list(
            await SafetyAlert.filter(user_id=user_id, cleared_at__isnull=True, restricts_challenge=True).order_by(
                "created_at", "id"
            )
        )

    async def clear(self, alert_ids: list[int], reason: SafetyClearReason) -> None:
        if not alert_ids:
            return
        now = datetime.now(config.TIMEZONE).replace(tzinfo=None)
        await SafetyAlert.filter(id__in=alert_ids).update(cleared_at=now, cleared_reason=reason)
