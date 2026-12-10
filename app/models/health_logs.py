from enum import StrEnum

from tortoise import fields, models

from app.models.users import User


class BpMeasureTiming(StrEnum):
    JUST_NOW = "JUST_NOW"  # 그 측정값으로 안전 프로토콜 적용
    TODAY = "TODAY"  # 현재 재측정 권고 후 새 값으로 적용
    ONE_TWO_DAYS_AGO = "ONE_TWO_DAYS_AGO"  # 현재 재측정 권고 후 새 값으로 적용
    THREE_PLUS_DAYS_AGO = "THREE_PLUS_DAYS_AGO"  # 기록만, 현재 응급 판정에 쓰지 않음


class AlertType(StrEnum):
    EMERGENCY_119 = "EMERGENCY_119"
    REMEASURE = "REMEASURE"
    CONTACT_CLINICIAN = "CONTACT_CLINICIAN"
    CLINIC_VISIT = "CLINIC_VISIT"
    CONSULT = "CONSULT"


class AlertSource(StrEnum):
    BP_LOG = "BP_LOG"
    CHECKUP = "CHECKUP"
    EXERCISE_LOG = "EXERCISE_LOG"
    QUESTIONNAIRE = "QUESTIONNAIRE"
    MRS_LOG = "MRS_LOG"
    CHALLENGE_LOG = "CHALLENGE_LOG"
    COACH = "COACH"


class SafetyClearReason(StrEnum):
    REMEASURE_NORMAL = "REMEASURE_NORMAL"
    CLINICIAN_CONFIRMED = "CLINICIAN_CONFIRMED"  # 사용자 표시 — 의학적 판정·면책 근거 아님 (SR-035)


class HealthLog(models.Model):
    """ERD v3.0 health_logs — 체중·허리둘레 기록 (REQ-LOG-002, IN-063, DR-023).

    하루 여러 번 기록해도 덮어쓰지 않음. 허리둘레는 실측만(추정값 저장 금지). 혈압은 blood_pressure_logs.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="health_logs", source_field="user_id"
    )
    log_date = fields.DateField()
    weight = fields.DecimalField(max_digits=4, decimal_places=1, null=True)  # kg
    waist_size = fields.DecimalField(max_digits=4, decimal_places=1, null=True)  # cm 실측만
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "health_logs"
        indexes = (("user_id", "log_date"),)


class BloodPressureLog(models.Model):
    """ERD v3.0 blood_pressure_logs — 가정혈압 (REQ-LOG-003, IN-064, SR-035, NFR-103, DR-014).

    모든 값 보존. 주간 평균은 첫날 제외 5일 이상일 때 계산(135/85). 모델 입력 혈압(검진기관)과 출처 구분.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="blood_pressure_logs", source_field="user_id"
    )
    measured_at = fields.DatetimeField()
    pressure_systolic = fields.IntField()  # 일반 70~250, 오타 재확인 50~69·251~300
    pressure_diastolic = fields.IntField()  # 일반 30~170, 오타 재확인 20~29·171~200, SBP ≤ DBP 거부
    measure_timing = fields.CharEnumField(enum_type=BpMeasureTiming)
    is_remeasure = fields.BooleanField(default=False)  # 이상 혈압 후 1~2분 뒤 재측정 값
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "blood_pressure_logs"
        indexes = (("user_id", "measured_at"),)


class SafetyAlert(models.Model):
    """ERD v3.0 safety_alerts — 입력 화면에서 바로 보여준 안전 안내 이력 (SR-014·033·035, REQ-NOTI-002).

    증상 내용·수치는 저장하지 않음. 미해제·restricts_challenge 행이 있으면 관련 챌린지 독려 중단,
    EMERGENCY_119면 모든 챌린지 독려 중단.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="safety_alerts", source_field="user_id"
    )
    alert_type = fields.CharEnumField(enum_type=AlertType)
    reason_code = fields.CharField(max_length=50)  # 예: BP_HIGH_180_120, BP_LOW_90_60, EMERGENCY_SYMPTOM
    source = fields.CharEnumField(enum_type=AlertSource)
    restricts_challenge = fields.BooleanField(default=False)  # true면 관련 user_challenges → SAFETY_HOLD
    cleared_at = fields.DatetimeField(null=True)
    cleared_reason = fields.CharEnumField(enum_type=SafetyClearReason, null=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "safety_alerts"
        indexes = (("user_id", "created_at"), ("user_id", "cleared_at"))
