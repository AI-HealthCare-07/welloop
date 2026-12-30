"""assessment 영역 요청·응답 DTO (API 명세서 v0.2 8·9·14~24·40·41번).

범위 검증(§3.6)은 400 VALIDATION_ERROR·CONFIRM_REQUIRED로 구분해야 하므로 서비스에서 한다.
여기서는 타입·Enum만 검사한다(형식 오류는 FastAPI 기본 422).
"""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.assessments import (
    CheckupInputSource,
    ExerciseRestriction,
    MenopauseStatus,
    SmokingStatus,
    TgStatus,
)
from app.models.consents import ConsentType
from app.models.enums import YesNoUnknown
from app.models.predictions import DeterminationTrigger

# ---------- 동의 (8·9번) ----------


class ConsentItemRequest(BaseModel):
    consent_type: ConsentType
    document_version: str = Field(min_length=1, max_length=20)
    agreed: bool


class ConsentCreateRequest(BaseModel):
    consents: list[ConsentItemRequest]


class ConsentItemResponse(BaseModel):
    id: int
    consent_type: ConsentType
    document_version: str
    agreed: bool
    agreed_at: datetime


class ConsentListResponse(BaseModel):
    items: list[ConsentItemResponse]


# ---------- 초기 건강 평가 (14~16번) ----------


class QuestionnaireRequest(BaseModel):
    questionnaire_id: int | None = None  # 기존 임시저장본 갱신 시
    is_completed: bool = False
    height: float | None = None
    weight: float | None = None
    menstrual_confounder: YesNoUnknown | None = None
    menopause_status: MenopauseStatus | None = None
    high_ldl_diagnosed: YesNoUnknown | None = None
    lipid_lowering_med: YesNoUnknown | None = None
    smoking_status: SmokingStatus | None = None
    exercise_restriction: ExerciseRestriction | None = None
    diet_restriction: YesNoUnknown | None = None
    has_emergency_symptom: bool = False
    confirm_extreme_value: bool = False


class SafetyAlertResponse(BaseModel):
    alert_type: str
    reason_code: str
    message: str | None = None


class QuestionnaireResponse(BaseModel):
    questionnaire_id: int
    is_completed: bool
    height: float | None
    weight: float | None
    bmi: float | None
    menstrual_confounder: YesNoUnknown | None
    menopause_status: MenopauseStatus | None
    high_ldl_diagnosed: YesNoUnknown | None
    lipid_lowering_med: YesNoUnknown | None
    smoking_status: SmokingStatus | None
    exercise_restriction: ExerciseRestriction | None
    diet_restriction: YesNoUnknown | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DeterminationSummary(BaseModel):
    status: str
    branch: str | None
    applied_model: str | None
    reason_codes: list[str]


class QuestionnaireSaveResponse(QuestionnaireResponse):
    branch_recheck_triggered: bool
    determination: DeterminationSummary | None = None
    safety_alert: SafetyAlertResponse | None = None


# ---------- 검사 결과 (16-1·17~19번) ----------

ExtractionStatusValue = Literal["extracted", "not_applicable", "not_performed", "not_found", "invalid_value"]


class CheckupParseExtracted(BaseModel):
    """16-1 인식 값. 인식하지 못한 항목은 null, TG는 확인하지 못하면 UNKNOWN."""

    checkup_date: date | None
    ldl_cholesterol: int | None
    tg_status: TgStatus
    waist_size: float | None
    pressure_systolic: int | None
    pressure_diastolic: int | None


class CheckupParseStatuses(BaseModel):
    checkup_date: ExtractionStatusValue
    ldl_cholesterol: ExtractionStatusValue
    tg_status: ExtractionStatusValue
    waist_size: ExtractionStatusValue
    pressure_systolic: ExtractionStatusValue
    pressure_diastolic: ExtractionStatusValue


class CheckupParseResponse(BaseModel):
    input_source: CheckupInputSource
    extracted: CheckupParseExtracted
    extraction_statuses: CheckupParseStatuses
    tg_confirm_recommended: bool
    notice: str


class CheckupCreateRequest(BaseModel):
    input_source: CheckupInputSource
    is_user_confirmed: bool = False
    checkup_date: date | None = None
    ldl_cholesterol: float | None = None  # 정수 여부는 서비스에서 검사 (400)
    tg_status: TgStatus = TgStatus.UNKNOWN
    waist_size: float | None = None
    pressure_systolic: float | None = None
    pressure_diastolic: float | None = None
    confirm_extreme_value: bool = False


class CheckupUpdateRequest(BaseModel):
    """보낸 필드만 수정. ldl_cholesterol·waist_size·검진 혈압은 null로 지울 수 있다 (혈압은 두 값을 함께)."""

    checkup_date: date | None = None
    ldl_cholesterol: float | None = None
    tg_status: TgStatus | None = None
    waist_size: float | None = None
    pressure_systolic: float | None = None
    pressure_diastolic: float | None = None
    is_user_confirmed: bool = False
    confirm_extreme_value: bool = False


class CheckupItemResponse(BaseModel):
    record_id: int
    input_source: CheckupInputSource
    checkup_date: date
    ldl_cholesterol: int | None
    lipid_unit: str = "mg/dL"
    tg_status: TgStatus
    waist_size: float | None
    pressure_systolic: int | None
    pressure_diastolic: int | None
    confirmed_at: datetime
    created_at: datetime


class CheckupSaveResponse(CheckupItemResponse):
    tg_confirm_recommended: bool
    branch_recheck_triggered: bool
    determination: DeterminationSummary | None
    safety_alert: SafetyAlertResponse | None
    disclaimer: str
    updated_at: datetime


class CheckupListResponse(BaseModel):
    items: list[CheckupItemResponse]
    total: int
    page: int
    size: int


# ---------- 지질강하제 복용 여부 (40·41번) ----------


class MedicationStatusRequest(BaseModel):
    lipid_lowering_med: YesNoUnknown


class MedicationStatusResponse(BaseModel):
    lipid_lowering_med: YesNoUnknown | None
    updated_at: datetime
    disclaimer: str
    branch_recheck_triggered: bool | None = None
    determination: DeterminationSummary | None = None


# ---------- 판정·예측 (20~24번) ----------


class DeterminationRequest(BaseModel):
    questionnaire_id: int | None = None
    checkup_record_id: int | None = None
    trigger_type: DeterminationTrigger | None = None


class RecheckRequest(BaseModel):
    trigger_type: DeterminationTrigger = DeterminationTrigger.USER_REQUEST


class ShapItem(BaseModel):
    feature: str
    label: str
    value: float
    direction: str  # INCREASE | DECREASE (계산값을 올렸는지 내렸는지, 인과 아님)
    is_modifiable: bool
    note: str


class ShapResponse(BaseModel):
    unit: str
    items: list[ShapItem]


class PredictionResponse(BaseModel):
    outcome_definition: str
    probability: float | None
    input_snapshot: dict[str, Any]
    shap: ShapResponse | None
    stage_uncertainty_notice: str | None


class DeterminationResponse(BaseModel):
    determination_id: int
    prediction_id: int | None
    questionnaire_id: int
    checkup_record_id: int | None
    trigger_type: DeterminationTrigger
    status: str
    branch: str | None
    care_track: str | None
    applied_model: str | None
    model_version: str | None
    prediction_horizon_years: int | None
    provision_status: str
    policy_version: str
    reason_codes: list[str]
    reason_messages: list[str]
    prediction: PredictionResponse | None
    notices: list[str]
    disclaimers: list[str]
    safety_alert: SafetyAlertResponse | None
    determined_at: datetime
    previous_branch: str | None = None
    branch_changed: bool | None = None


class DeterminationHistoryItem(BaseModel):
    determination_id: int
    prediction_id: int | None
    trigger_type: DeterminationTrigger
    status: str
    branch: str | None
    care_track: str | None
    applied_model: str | None
    model_version: str | None
    prediction_horizon_years: int | None
    provision_status: str
    policy_version: str
    reason_codes: list[str]
    probability: float | None
    determined_at: datetime


class DeterminationHistoryResponse(BaseModel):
    items: list[DeterminationHistoryItem]
    total: int
    page: int
    size: int
    disclaimer: str
