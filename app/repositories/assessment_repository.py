from datetime import date, datetime
from typing import Any

from app.models.assessments import CheckupRecord, Questionnaire, RecordChangeLog, RecordChangeType
from app.models.challenges import (
    ExerciseLog,
    MealLog,
    UserCategory,
    UserChallenge,
    UserStreak,
    WeeklySummary,
)
from app.models.consents import Consent, ConsentType
from app.models.health_logs import AlertSource, AlertType, BloodPressureLog, HealthLog, MrsLog, SafetyAlert, SleepLog
from app.models.notifications import Notification
from app.models.predictions import (
    DeterminationReason,
    ModelDetermination,
    ModelName,
    ModelVersion,
    ReasonCode,
    RiskPrediction,
)
from app.models.reports import HealthReport


class ConsentRepository:
    async def latest_by_type(self, user_id: int) -> dict[ConsentType, Consent]:
        """종류별 최신 행 = 현재 상태 (REQ-AUTH-003). agreed_at 같으면 나중에 넣은 행(id 큰 쪽)."""
        rows = await Consent.filter(user_id=user_id).order_by("agreed_at", "id")
        latest: dict[ConsentType, Consent] = {}
        for row in rows:
            latest[row.consent_type] = row
        return latest

    async def latest_of(self, user_id: int, consent_type: ConsentType) -> Consent | None:
        return await Consent.filter(user_id=user_id, consent_type=consent_type).order_by("-agreed_at", "-id").first()

    async def create(
        self, user_id: int, consent_type: ConsentType, document_version: str, agreed: bool, agreed_at: datetime
    ) -> Consent:
        return await Consent.create(
            user_id=user_id,
            consent_type=consent_type,
            document_version=document_version,
            agreed=agreed,
            agreed_at=agreed_at,
        )


class QuestionnaireRepository:
    async def get_own(self, questionnaire_id: int, user_id: int) -> Questionnaire | None:
        return await Questionnaire.get_or_none(id=questionnaire_id, user_id=user_id)

    async def latest_completed(self, user_id: int) -> Questionnaire | None:
        return await Questionnaire.filter(user_id=user_id, is_completed=True).order_by("-completed_at", "-id").first()

    async def latest_draft(self, user_id: int, updated_since: datetime) -> Questionnaire | None:
        return (
            await Questionnaire.filter(user_id=user_id, is_completed=False, updated_at__gte=updated_since)
            .order_by("-updated_at", "-id")
            .first()
        )

    async def delete_drafts_before(self, cutoff: datetime) -> int:
        """cutoff보다 먼저 마지막으로 고친 미완료 초안을 지운다. 완료된 평가는 지우지 않는다 (REQ-ASMT-007)."""
        return await Questionnaire.filter(is_completed=False, updated_at__lt=cutoff).delete()

    async def create(self, user_id: int, data: dict[str, Any]) -> Questionnaire:
        return await Questionnaire.create(user_id=user_id, **data)

    async def update(self, questionnaire: Questionnaire, data: dict[str, Any]) -> Questionnaire:
        for key, value in data.items():
            setattr(questionnaire, key, value)
        await questionnaire.save()
        return questionnaire


class CheckupRepository:
    async def get_own(self, record_id: int, user_id: int) -> CheckupRecord | None:
        return await CheckupRecord.get_or_none(id=record_id, user_id=user_id)

    async def latest_with_ldl(self, user_id: int) -> CheckupRecord | None:
        """판정 기준 검사 = LDL-C가 있는 가장 최근 검사일 기록 (같은 날이면 나중에 넣은 기록)."""
        return (
            await CheckupRecord.filter(user_id=user_id, ldl_cholesterol__isnull=False)
            .order_by("-checkup_date", "-id")
            .first()
        )

    async def list_own(
        self, user_id: int, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> tuple[list[CheckupRecord], int]:
        qs = CheckupRecord.filter(user_id=user_id)
        if from_date:
            qs = qs.filter(checkup_date__gte=from_date)
        if to_date:
            qs = qs.filter(checkup_date__lte=to_date)
        total = await qs.count()
        items = await qs.order_by("-checkup_date", "-id").offset((page - 1) * size).limit(size)
        return items, total

    async def create(self, user_id: int, data: dict[str, Any]) -> CheckupRecord:
        return await CheckupRecord.create(user_id=user_id, **data)

    async def update(self, record: CheckupRecord, data: dict[str, Any]) -> CheckupRecord:
        for key, value in data.items():
            setattr(record, key, value)
        await record.save()
        return record

    async def delete(self, record: CheckupRecord) -> None:
        await record.delete()


class RecordChangeLogRepository:
    async def create(
        self,
        user_id: int,
        record_table: str,
        record_id: int,
        change_type: RecordChangeType,
        changed_fields: str | None,
        changed_at: datetime,
        expires_at: datetime,
    ) -> RecordChangeLog:
        return await RecordChangeLog.create(
            user_id=user_id,
            record_table=record_table,
            record_id=record_id,
            change_type=change_type,
            changed_fields=changed_fields,
            changed_at=changed_at,
            expires_at=expires_at,
        )


class SafetyAlertRepository:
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


class DeterminationRepository:
    async def create(self, data: dict[str, Any], reasons: list[ReasonCode]) -> ModelDetermination:
        determination = await ModelDetermination.create(**data)
        for code in reasons:
            await DeterminationReason.create(determination=determination, reason_code=code)
        return determination

    async def create_prediction(
        self, determination: ModelDetermination, model_version: str, probability: float, snapshot: dict[str, Any]
    ) -> RiskPrediction:
        return await RiskPrediction.create(
            determination=determination,
            model_version_id=model_version,
            probability=probability,
            input_snapshot=snapshot,
        )

    async def ensure_model_version(self, model_version: str, description: str) -> None:
        """시드 마이그레이션으로 들어가 있지만 테스트 DB(generate_schemas)에는 없으므로 없으면 만든다."""
        await ModelVersion.get_or_create(
            model_version=model_version, defaults={"model_name": ModelName.UNIFIED, "description": description}
        )

    async def latest(self, user_id: int) -> ModelDetermination | None:
        return await ModelDetermination.filter(user_id=user_id).order_by("-determined_at", "-id").first()

    async def list_own(
        self, user_id: int, status: str | None, page: int, size: int
    ) -> tuple[list[ModelDetermination], int]:
        qs = ModelDetermination.filter(user_id=user_id)
        if status:
            qs = qs.filter(status=status)
        total = await qs.count()
        items = await qs.order_by("-determined_at", "-id").offset((page - 1) * size).limit(size)
        return items, total

    async def reason_codes(self, determination_id: int) -> list[ReasonCode]:
        rows = await DeterminationReason.filter(determination_id=determination_id).order_by("id")
        return [r.reason_code for r in rows]

    async def prediction_of(self, determination_id: int) -> RiskPrediction | None:
        return await RiskPrediction.get_or_none(determination_id=determination_id)


class HealthDataPurgeRepository:
    """건강정보 동의 철회 시 건강정보·개인별 파생정보 파기 (REQ-AUTH-005). 계정·동의 이력·알림 설정은 유지.

    자식 행(판정 사유·예측·챌린지 로그·식단 항목 등)은 DB FK ON DELETE CASCADE로 함께 지운다.
    """

    async def purge(self, user_id: int) -> None:
        await ModelDetermination.filter(user_id=user_id).delete()  # determination_reasons·risk_predictions
        await UserChallenge.filter(user_id=user_id).delete()  # challenge_logs·items·weekly_challenge_results
        await ExerciseLog.filter(user_id=user_id).delete()
        await MealLog.filter(user_id=user_id).delete()  # meal_items
        await WeeklySummary.filter(user_id=user_id).delete()
        await UserStreak.filter(user_id=user_id).delete()
        await Notification.filter(user_id=user_id).delete()
        await HealthReport.filter(user_id=user_id).delete()
        await SafetyAlert.filter(user_id=user_id).delete()
        await BloodPressureLog.filter(user_id=user_id).delete()
        await HealthLog.filter(user_id=user_id).delete()
        await SleepLog.filter(user_id=user_id).delete()
        await MrsLog.filter(user_id=user_id).delete()
        await UserCategory.filter(user_id=user_id).delete()
        await CheckupRecord.filter(user_id=user_id).delete()
        await Questionnaire.filter(user_id=user_id).delete()
        await RecordChangeLog.filter(user_id=user_id).delete()
