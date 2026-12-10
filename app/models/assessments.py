from enum import StrEnum

from tortoise import fields, models

from app.models.enums import Intensity, YesNoUnknown
from app.models.users import User


class MenopauseStatus(StrEnum):
    PRE = "PRE"
    EARLY_PERI = "EARLY_PERI"
    LATE_PERI = "LATE_PERI"
    POST = "POST"
    UNDETERMINED = "UNDETERMINED"  # 판정 불가 → C 분기, 나이·증상으로 대체 판정하지 않음


class SmokingStatus(StrEnum):
    NEVER = "NEVER"
    FORMER = "FORMER"
    CURRENT = "CURRENT"


class ExerciseRestriction(StrEnum):
    NONE = "NONE"
    LIGHT_WALK_OK = "LIGHT_WALK_OK"  # LIGHT 챌린지 ACT-11·13만
    SEATED_ONLY = "SEATED_ONLY"  # ACT-13만
    PROHIBITED = "PROHIBITED"  # 신체활동 챌린지 추천·선택 차단
    UNKNOWN = "UNKNOWN"  # 신체활동 챌린지 추천·선택 차단 (SR-020)


class TgStatus(StrEnum):
    UNDER_400 = "UNDER_400"
    OVER_400 = "OVER_400"  # 모델 적용 제외, 진료 상담 안내
    UNKNOWN = "UNKNOWN"  # 400 미만으로 간주하지 않음 (DR-021)


class CheckupInputSource(StrEnum):
    DIRECT = "DIRECT"
    OCR_CONFIRMED = "OCR_CONFIRMED"  # 결과지 사진·PDF 인식 후 사용자 확인 (REQ-ASMT-008~009)


class RecordChangeType(StrEnum):
    UPDATE = "UPDATE"
    DELETE = "DELETE"


class Questionnaire(models.Model):
    """ERD v3.0 questionnaires — 초기 건강 평가·재평가 (REQ-ASMT-001·005·007, IN-016·021~049).

    모든 문항 nullable = 미응답. 모름·미응답은 미해당으로 처리하지 않음(3.3). 성별은 users.sex 재사용.
    중간 저장 초안은 마지막 수정일부터 30일 후 파기 (REQ-ASMT-007).
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="questionnaires", source_field="user_id"
    )
    menopause_status = fields.CharEnumField(enum_type=MenopauseStatus, null=True)  # Q0~Q2 산출 결과만 (IN-013·023)
    menstrual_confounder = fields.CharEnumField(enum_type=YesNoUnknown, null=True)  # Q0 통합 문항 (IN-024·025)
    high_ldl_diagnosed = fields.CharEnumField(enum_type=YesNoUnknown, null=True)  # IN-026
    lipid_lowering_med = fields.CharEnumField(enum_type=YesNoUnknown, null=True)  # IN-027, 변경 시 갱신 (REQ-LOG-008)
    smoking_status = fields.CharEnumField(enum_type=SmokingStatus, null=True)  # IN-016
    height = fields.DecimalField(max_digits=4, decimal_places=1, null=True)  # cm (IN-041)
    weight = fields.DecimalField(max_digits=4, decimal_places=1, null=True)  # kg (IN-042)
    exercise_days_per_week = fields.IntField(null=True)  # IN-044, 초기 문진 미수집(#104)
    exercise_minutes = fields.IntField(null=True)  # IN-045, 초기 문진 미수집(#104)
    exercise_intensity = fields.CharEnumField(enum_type=Intensity, null=True)  # IN-046, 초기 문진 미수집(#104)
    exercise_restriction = fields.CharEnumField(enum_type=ExerciseRestriction, null=True)  # IN-048, SR-020
    diet_restriction = fields.CharEnumField(enum_type=YesNoUnknown, null=True)  # IN-049
    is_completed = fields.BooleanField(default=False)
    completed_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)  # 작성 시작 일시
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "questionnaires"
        indexes = (("user_id", "created_at"),)


class CheckupRecord(models.Model):
    """ERD v3.0 checkup_records — 검사 결과 (REQ-ASMT-004·008·009, IN-012·017·018·031~034, DR-021).

    확인 전 값·사진·PDF 원본·인식 전체 텍스트는 저장하지 않음 (SR-039). 단위는 mg/dL 고정.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="checkup_records", source_field="user_id"
    )
    checkup_date = fields.DateField()  # 나이 산출·LDL 유효기간(2년) 기준 (IN-033)
    ldl_cholesterol = fields.IntField(null=True)  # mg/dL 정수, 허용 20~300 (§3.6)
    tg_status = fields.CharEnumField(enum_type=TgStatus, default=TgStatus.UNKNOWN)  # TG 수치는 저장하지 않음
    waist_size = fields.DecimalField(max_digits=4, decimal_places=1, null=True)  # cm 실측 (IN-012)
    # 건강검진 혈압 mmHg (IN-064). 선택 입력이지만 넣으면 두 값 모두 필수(서비스에서 검증), 측정일 = checkup_date.
    # 가정혈압(blood_pressure_logs)과 출처 구분, 혈압 추이에 쓰고 모델 입력·재판정에는 쓰지 않음. 이 값만으로 챌린지 제한은 하지 않음(SR-035)
    pressure_systolic = fields.IntField(null=True)
    pressure_diastolic = fields.IntField(null=True)
    input_source = fields.CharEnumField(enum_type=CheckupInputSource)
    confirmed_at = fields.DatetimeField()  # 사용자 확인 시각 (REQ-ASMT-009)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "checkup_records"
        indexes = (("user_id", "checkup_date"),)


class RecordChangeLog(models.Model):
    """ERD v3.0 record_change_logs — 건강기록 수정·삭제 메타데이터 (REQ-LOG-005, TBD-018).

    값은 남기지 않고 항목 이름만. changed_at + 30일(expires_at) 뒤 파기, 탈퇴·동의 철회 시 즉시 파기.
    record_id는 FK 없음(대상 행 삭제 후에도 유지).
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="record_change_logs", source_field="user_id"
    )
    record_table = fields.CharField(max_length=50)  # checkup_records, health_logs, blood_pressure_logs 등
    record_id = fields.BigIntField()
    change_type = fields.CharEnumField(enum_type=RecordChangeType)
    changed_fields = fields.CharField(max_length=255, null=True)  # 예: ldl_cholesterol,tg_status
    changed_at = fields.DatetimeField()
    expires_at = fields.DatetimeField()  # changed_at + 30일

    class Meta:
        table = "record_change_logs"
        indexes = (("user_id", "changed_at"), ("expires_at",))
