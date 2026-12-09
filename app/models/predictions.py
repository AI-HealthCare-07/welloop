from enum import StrEnum
from typing import Any

from tortoise import fields, models

from app.models.assessments import CheckupRecord, Questionnaire
from app.models.users import User


class ModelName(StrEnum):
    MODEL_1 = "MODEL_1"  # 연구 이력 보존, 서비스 계산에 쓰지 않음
    MODEL_2 = "MODEL_2"  # 연구 이력 보존, 서비스 계산에 쓰지 않음
    UNIFIED = "UNIFIED"  # unified-pct-v0.2-candidate, B 분기 예측·SHAP (DR-030)


class ModelBranch(StrEnum):
    A = "A"  # LDL-C 외 조건 충족, 활용 가능한 LDL-C 없음
    B = "B"  # 교육 프로젝트는 예측·SHAP 제공, 실제 출시 시 제외 (SR-040)
    C = "C"  # 적용 조건 미충족 또는 확인 불가


class CareTrack(StrEnum):
    PREVENTION = "PREVENTION"
    MANAGEMENT = "MANAGEMENT"
    PENDING_VISIT = "PENDING_VISIT"


class DeterminationStatus(StrEnum):
    DONE = "DONE"
    INPUT_ERROR = "INPUT_ERROR"
    FAILED = "FAILED"  # 정상 결과로 표시하지 않음 (REQ-PRED-012)


class ProvisionStatus(StrEnum):
    NOT_APPROVED = "NOT_APPROVED"
    LEGAL_REVIEW_PENDING = "LEGAL_REVIEW_PENDING"
    APPROVED = "APPROVED"


class DeterminationTrigger(StrEnum):
    INITIAL = "INITIAL"
    CHECKUP_UPDATE = "CHECKUP_UPDATE"
    PROFILE_UPDATE = "PROFILE_UPDATE"
    LDL_EXPIRED = "LDL_EXPIRED"  # 검사일부터 2년 (DR-030)
    AGE_BOUNDARY = "AGE_BOUNDARY"
    USER_REQUEST = "USER_REQUEST"  # API 23 재판정·24 재평가


class ReasonCode(StrEnum):
    MALE = "MALE"
    OUT_OF_AGE_RANGE = "OUT_OF_AGE_RANGE"
    MENOPAUSE_UNKNOWN = "MENOPAUSE_UNKNOWN"
    MENSTRUAL_CONFOUNDER = "MENSTRUAL_CONFOUNDER"
    EXISTING_HIGH_LDL = "EXISTING_HIGH_LDL"
    LDL_OVER_160 = "LDL_OVER_160"
    LDL_OVER_190 = "LDL_OVER_190"
    LDL_TG_OVER_400 = "LDL_TG_OVER_400"
    TG_UNKNOWN = "TG_UNKNOWN"
    INPUT_OUT_OF_RANGE = "INPUT_OUT_OF_RANGE"
    REQUIRED_INPUT_MISSING = "REQUIRED_INPUT_MISSING"  # 통합 모델에서는 쓰지 않음, 값만 유지
    LDL_MISSING = "LDL_MISSING"  # [A]
    LDL_EXPIRED = "LDL_EXPIRED"  # [A]


class ModelVersion(models.Model):
    """ERD v3.0 model_versions — 모델 버전 관리 (DR-013, DR-030).

    계수·표준화 기준값·국건영 백분위 표가 버전에 묶임 — 하나라도 바뀌면 새 버전.
    """

    model_version = fields.CharField(max_length=50, primary_key=True)  # 예: unified-pct-v0.2-candidate
    model_name = fields.CharEnumField(enum_type=ModelName)
    description = fields.CharField(max_length=500, null=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "model_versions"


class ModelDetermination(models.Model):
    """ERD v3.0 model_determinations — 모델 적용 판정 이력 (REQ-PRED-001~002·005·011·012, NFR-107).

    재판정은 위험도 재산출이 아님. 가장 최근 시도가 FAILED면 과거 DONE 결과로 대체 표시하지 않음.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="model_determinations", source_field="user_id"
    )
    questionnaire: fields.ForeignKeyRelation[Questionnaire] = fields.ForeignKeyField(
        "models.Questionnaire", related_name="model_determinations", source_field="questionnaire_id"
    )
    # 검사 결과 삭제 시 처리(연계 파기·연결 해제)는 TBD-018 — 확정 전까지 연결만 해제(SET NULL)
    checkup_record: fields.ForeignKeyNullableRelation[CheckupRecord] = fields.ForeignKeyField(
        "models.CheckupRecord",
        related_name="model_determinations",
        source_field="checkup_record_id",
        null=True,
        on_delete=fields.SET_NULL,
    )
    trigger_type = fields.CharEnumField(enum_type=DeterminationTrigger)
    status = fields.CharEnumField(enum_type=DeterminationStatus)
    branch = fields.CharEnumField(enum_type=ModelBranch, null=True)  # status = DONE일 때만
    applied_model = fields.CharEnumField(enum_type=ModelName, null=True)  # B 분기일 때 (현재 UNIFIED만)
    care_track = fields.CharEnumField(enum_type=CareTrack, null=True)
    provision_status = fields.CharEnumField(enum_type=ProvisionStatus, default=ProvisionStatus.NOT_APPROVED)
    model_version: fields.ForeignKeyNullableRelation[ModelVersion] = fields.ForeignKeyField(
        "models.ModelVersion",
        related_name="model_determinations",
        source_field="model_version",
        null=True,
        on_delete=fields.RESTRICT,
    )
    policy_version = fields.CharField(max_length=20)  # 적용 조건 정책 버전 (예: elig-v3.0)
    determined_at = fields.DatetimeField()

    class Meta:
        table = "model_determinations"
        indexes = (("user_id", "determined_at"),)


class DeterminationReason(models.Model):
    """ERD v3.0 determination_reasons — 판정 사유 코드, 한 판정에 여러 개 (REQ-PRED-004, TBD-023).

    ERD 복합 PK (determination_id, reason_code)는 대리 키 id + 고유 제약으로 구현 (Tortoise 복합 PK 미지원).
    """

    id = fields.BigIntField(primary_key=True)
    determination: fields.ForeignKeyRelation[ModelDetermination] = fields.ForeignKeyField(
        "models.ModelDetermination", related_name="reasons", source_field="determination_id"
    )
    reason_code = fields.CharEnumField(enum_type=ReasonCode)

    class Meta:
        table = "determination_reasons"
        unique_together = (("determination_id", "reason_code"),)


class RiskPrediction(models.Model):
    """ERD v3.0 risk_predictions — B 분기 예측 이력 (REQ-PRED-006·009·011·013, REQ-DASH-003·004, SR-012·040).

    재산출은 새 판정·새 행. SHAP은 저장하지 않고 input_snapshot·model_version으로 다시 계산.
    probability는 본인 화면·대시보드에만 표시, 등급·점수로 바꾸지 않음. 실제 출시 시 행을 만들지 않음.
    """

    id = fields.BigIntField(primary_key=True)
    determination: fields.OneToOneRelation[ModelDetermination] = fields.OneToOneField(
        "models.ModelDetermination", related_name="risk_prediction", source_field="determination_id"
    )
    model_version: fields.ForeignKeyRelation[ModelVersion] = fields.ForeignKeyField(
        "models.ModelVersion",
        related_name="risk_predictions",
        source_field="model_version",
        on_delete=fields.RESTRICT,
    )
    probability = fields.DecimalField(max_digits=5, decimal_places=4, null=True)  # 0~1
    input_snapshot = fields.JSONField[dict[str, Any]]()  # LDL-C·백분위 z·검사일, 검사 당시 나이, 현재 폐경 단계·응답일
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "risk_predictions"
