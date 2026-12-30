from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.health_logs import AlertType, BpMeasureTiming

# ---------- 체중·실측 허리둘레 (API 25~28, REQ-LOG-002, §3.6) ----------


class HealthLogCreateRequest(BaseModel):
    log_date: date = Field(..., description="측정일 YYYY-MM-DD — 최근 1년, 미래 불가")
    weight: Decimal | None = Field(None, description="kg, 소수 첫째 자리까지")
    waist_size: Decimal | None = Field(None, description="줄자로 잰 실측 허리둘레 cm (추정값 금지 DR-023)")
    confirm_extreme_value: bool = Field(False, description="오타 재확인 범위·키 교차검증 대상 값을 그대로 저장")


class HealthLogUpdateRequest(BaseModel):
    log_date: date | None = None
    weight: Decimal | None = None
    waist_size: Decimal | None = None
    confirm_extreme_value: bool = False


class HealthLogResponse(BaseModel):
    health_log_id: int
    log_date: date
    weight: float | None
    waist_size: float | None
    created_at: datetime
    updated_at: datetime
    warnings: list[str] = Field(default_factory=list)


class HealthLogListResponse(BaseModel):
    items: list[HealthLogResponse]
    total: int
    page: int
    size: int


# ---------- 수면·기상 시간 (API 28-5·28-6, REQ-LOG-007, IN-067) ----------


class SleepLogSaveRequest(BaseModel):
    log_date: date = Field(..., description="일어난 날 YYYY-MM-DD — '잘게요'만 누른 밤은 다음 날(내일)까지 허용")
    slept_at: datetime | None = Field(None, description="잠든 시각 (시간대 없으면 KST)")
    woke_at: datetime | None = Field(None, description="일어난 시각 — '잘게요'만 누르면 비움")


class SleepLogResponse(BaseModel):
    log_date: date
    slept_at: datetime | None
    woke_at: datetime | None
    sleep_hours: float | None
    created_at: datetime
    updated_at: datetime


class SleepLogListResponse(BaseModel):
    items: list[SleepLogResponse]
    total: int
    page: int
    size: int


# ---------- 가정혈압 (API 28-1~28-4, NFR-103, §3.5, SR-035) ----------


class BpSymptomFields(BaseModel):
    """증상 답은 판정에만 쓰고 저장하지 않는다. 답과 관계없이 혈압은 기록한다."""

    has_emergency_symptom: bool = Field(False, description="응급 의심 증상 — true면 수치·시점과 무관하게 119 최우선")
    high_bp_symptom: bool | None = Field(None, description="① 고혈압 관련 증상(가슴 통증·숨참·등 통증 등) 있음")
    high_bp_symptom_acute: bool | None = Field(None, description="① 증상이 새로 생겼거나 갑자기 심해짐")
    low_bp_symptom: bool | None = Field(None, description="② 저혈압 관련 증상(어지러움·메스꺼움·기절 등) 있음")
    low_bp_symptom_acute: bool | None = Field(None, description="② 기절·정신이 흐려짐·점점 심해짐")


class BloodPressureLogCreateRequest(BpSymptomFields):
    measured_at: datetime
    pressure_systolic: int
    pressure_diastolic: int
    measure_timing: BpMeasureTiming
    is_remeasure: bool = False
    confirm_extreme_value: bool = False


class BloodPressureLogUpdateRequest(BpSymptomFields):
    measured_at: datetime | None = None
    pressure_systolic: int | None = None
    pressure_diastolic: int | None = None
    measure_timing: BpMeasureTiming | None = None
    is_remeasure: bool | None = None
    confirm_extreme_value: bool = False


class SafetyAlertResponse(BaseModel):
    safety_alert_id: int | None
    alert_type: AlertType
    reason_code: str
    restricts_challenge: bool
    template_code: str | None
    title: str | None
    message: str | None


class BpHoldResponse(BaseModel):
    held: bool
    reason: Literal["HIGH", "LOW", "EMERGENCY"] | None
    since: datetime | None
    hold_physical_challenges: bool
    hold_all_challenges: bool


class BloodPressureLogResponse(BaseModel):
    bp_log_id: int
    measured_at: datetime
    pressure_systolic: int
    pressure_diastolic: int
    measure_timing: BpMeasureTiming
    is_remeasure: bool
    created_at: datetime


class BloodPressureLogSavedResponse(BloodPressureLogResponse):
    safety_alert: SafetyAlertResponse | None
    notice: str | None = None
    warnings: list[str] = Field(default_factory=list)  # 예: LOW_PULSE_PRESSURE (기록은 허용)
    hold_released: bool = False
    safety_hold: BpHoldResponse


class BloodPressureLogListResponse(BaseModel):
    items: list[BloodPressureLogResponse]
    total: int
    page: int
    size: int


# ---------- 안전 제한·안내 ----------


class EmergencySymptomRequest(BaseModel):
    source: Literal["BP_LOG", "EXERCISE_LOG"] = Field(..., description="응급 의심 증상을 고른 화면")


class ResumeConfirmRequest(BaseModel):
    confirmed: Literal[True] = Field(..., description="의료진에게 활동 재개 안내를 받았다는 사용자 표시")


class ResumeConfirmResponse(BpHoldResponse):
    cleared_count: int


class SafetyGuideResponse(BaseModel):
    alert_type: AlertType
    reason_code: str | None
    template_code: str
    title: str
    symptom_check_question: str
    primary_action: dict[str, Any] | None
    action_guides: list[str]
    disclaimer: str
