"""초기 건강 평가 저장·조회와 지질강하제 복용 여부 (API 14·15·16·40·41번).

REQ-ASMT-001~003·005~007, REQ-LOG-008, SR-035·037·043. 성별·생년월일은 users를 재사용한다.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.assessment import (
    MedicationStatusRequest,
    MedicationStatusResponse,
    QuestionnaireRequest,
    QuestionnaireResponse,
    QuestionnaireSaveResponse,
    SafetyAlertResponse,
)
from app.models.assessments import MenopauseStatus, Questionnaire
from app.models.enums import YesNoUnknown
from app.models.health_logs import AlertSource, AlertType
from app.models.predictions import DeterminationTrigger, ModelDetermination
from app.models.users import User
from app.repositories.assessment_repository import QuestionnaireRepository, SafetyAlertRepository
from app.services.assessment_consent import require_health_access
from app.services.assessment_errors import not_found, validation_error
from app.services.assessment_validation import (
    HEIGHT,
    WEIGHT,
    bmi_of,
    check_bmi,
    check_range,
    raise_if_unconfirmed,
)
from app.services.prediction_determinations import DeterminationService

DRAFT_RETENTION_DAYS = 30  # REQ-ASMT-007
MEDICATION_DISCLAIMER = "처방약·호르몬제·영양제의 복용 시작, 중단 또는 용량 변경은 반드시 담당 의료진과 상의하세요."
EMERGENCY_MESSAGE = (
    "지금 응급 의심 증상이 있다면 기다리지 말고 바로 119에 연락하거나 가까운 응급실을 이용하세요. "
    "이 서비스는 응급 상황을 판단하거나 대신하지 않아요."
)
REQUIRED_ON_COMPLETE = (
    "height",
    "weight",
    "menstrual_confounder",
    "high_ldl_diagnosed",
    "lipid_lowering_med",
    "smoking_status",
    "exercise_restriction",
    "diet_restriction",
)
ANSWER_FIELDS = (
    "menstrual_confounder",
    "menopause_status",
    "high_ldl_diagnosed",
    "lipid_lowering_med",
    "smoking_status",
    "exercise_restriction",
    "diet_restriction",
)


def _f(v: Decimal | float | None) -> float | None:
    return float(v) if v is not None else None


def questionnaire_response(q: Questionnaire) -> QuestionnaireResponse:
    return QuestionnaireResponse(
        questionnaire_id=q.id,
        is_completed=q.is_completed,
        height=_f(q.height),
        weight=_f(q.weight),
        bmi=bmi_of(_f(q.height), _f(q.weight)),
        menstrual_confounder=q.menstrual_confounder,
        menopause_status=q.menopause_status,
        high_ldl_diagnosed=q.high_ldl_diagnosed,
        lipid_lowering_med=q.lipid_lowering_med,
        smoking_status=q.smoking_status,
        exercise_restriction=q.exercise_restriction,
        diet_restriction=q.diet_restriction,
        completed_at=q.completed_at,
        created_at=q.created_at,
        updated_at=q.updated_at,
    )


class QuestionnaireService:
    def __init__(self) -> None:
        self.repo = QuestionnaireRepository()
        self.alert_repo = SafetyAlertRepository()
        self.determination_service = DeterminationService()

    def _validate(self, data: QuestionnaireRequest) -> dict[str, Any]:
        raise_if_unconfirmed(
            [check_range(HEIGHT, data.height), check_range(WEIGHT, data.weight), check_bmi(data.height, data.weight)],
            data.confirm_extreme_value,
        )
        fields: dict[str, Any] = {name: getattr(data, name) for name in ANSWER_FIELDS}
        fields["height"] = Decimal(str(data.height)) if data.height is not None else None
        fields["weight"] = Decimal(str(data.weight)) if data.weight is not None else None
        # Q0 해당·모름이면 폐경 단계는 판정 불가로만 저장 (REQ-ASMT-002·005, 나이·증상으로 대체하지 않음)
        if data.menstrual_confounder in (YesNoUnknown.YES, YesNoUnknown.UNKNOWN):
            fields["menopause_status"] = MenopauseStatus.UNDETERMINED
        if data.is_completed:
            missing = [n for n in REQUIRED_ON_COMPLETE if fields[n] is None]
            if fields["menopause_status"] is None:
                missing.append("menopause_status")
            if missing:
                raise validation_error(f"필수값 누락: {', '.join(missing)}")
        return fields

    async def save(self, user: User, data: QuestionnaireRequest) -> tuple[QuestionnaireSaveResponse, bool]:
        """최종 제출·중간 저장. 반환 bool = 새로 만들었는지(201) / 임시저장본 갱신(200)."""
        await require_health_access(user)
        fields = self._validate(data)
        now = datetime.now(config.TIMEZONE)
        fields["is_completed"] = data.is_completed
        fields["completed_at"] = now if data.is_completed else None
        had_determination = await ModelDetermination.filter(user_id=user.id).exists()

        async with in_transaction():
            if data.questionnaire_id is not None:
                q = await self.repo.get_own(data.questionnaire_id, user.id)
                if q is None:
                    raise not_found("초기 건강 평가를 찾을 수 없어요.")
                if q.is_completed:
                    raise validation_error("완료된 평가는 고칠 수 없어요. 새 평가로 제출해 주세요.")
                q = await self.repo.update(q, fields)
                created = False
            else:
                q = await self.repo.create(user.id, fields)
                created = True
            if data.is_completed:  # 완료하면 남은 초안은 지운다 (이어쓰기 대상 아님)
                await Questionnaire.filter(user_id=user.id, is_completed=False).exclude(id=q.id).delete()
            alert = await self._emergency_alert(user, data.has_emergency_symptom)

        triggered, summary = False, None
        if data.is_completed:
            trigger = DeterminationTrigger.PROFILE_UPDATE if had_determination else DeterminationTrigger.INITIAL
            triggered, summary = await self.determination_service.summary_after_change(user, trigger)
        resp = QuestionnaireSaveResponse(
            **questionnaire_response(q).model_dump(),
            branch_recheck_triggered=triggered,
            determination=summary,
            safety_alert=alert,
        )
        return resp, created

    async def _emergency_alert(self, user: User, has_symptom: bool) -> SafetyAlertResponse | None:
        """응급 의심 증상은 판정과 무관하게 119 안내 최우선. 증상 원문은 저장하지 않음 (SR-035)."""
        if not has_symptom:
            return None
        await self.alert_repo.create(
            user.id, AlertType.EMERGENCY_119, "EMERGENCY_SYMPTOM", AlertSource.QUESTIONNAIRE, restricts_challenge=True
        )
        return SafetyAlertResponse(
            alert_type="EMERGENCY_119", reason_code="EMERGENCY_SYMPTOM", message=EMERGENCY_MESSAGE
        )

    async def latest(self, user: User) -> QuestionnaireResponse:
        """본인 열람 권리 — 동의 철회·제한 계정도 조회 가능 (SR-037)."""
        q = await self.repo.latest_completed(user.id)
        if q is None:
            raise not_found("완료된 초기 건강 평가가 없어요.")
        return questionnaire_response(q)

    async def draft(self, user: User) -> dict[str, Any]:
        await require_health_access(user)
        since = datetime.now(config.TIMEZONE) - timedelta(days=DRAFT_RETENTION_DAYS)
        q = await self.repo.latest_draft(user.id, since)
        if q is None:
            return {"draft": None}
        return questionnaire_response(q).model_dump(mode="json")

    # ---------- 지질강하제 복용 여부 (REQ-LOG-008) ----------

    async def medication_status(self, user: User) -> MedicationStatusResponse:
        q = await self.repo.latest_completed(user.id)
        if q is None:
            raise not_found("초기 건강 평가를 먼저 완료해 주세요.")
        return MedicationStatusResponse(
            lipid_lowering_med=q.lipid_lowering_med, updated_at=q.updated_at, disclaimer=MEDICATION_DISCLAIMER
        )

    async def update_medication_status(self, user: User, data: MedicationStatusRequest) -> MedicationStatusResponse:
        await require_health_access(user)
        q = await self.repo.latest_completed(user.id)
        if q is None:
            raise not_found("초기 건강 평가를 먼저 완료해 주세요.")
        q = await self.repo.update(q, {"lipid_lowering_med": data.lipid_lowering_med})
        triggered, summary = await self.determination_service.summary_after_change(
            user, DeterminationTrigger.PROFILE_UPDATE
        )
        return MedicationStatusResponse(
            lipid_lowering_med=q.lipid_lowering_med,
            updated_at=q.updated_at,
            disclaimer=MEDICATION_DISCLAIMER,
            branch_recheck_triggered=triggered,
            determination=summary,
        )
