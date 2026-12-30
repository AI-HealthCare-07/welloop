from enum import StrEnum

from tortoise import fields, models

from app.models.users import User


class ReportSection(StrEnum):
    """include_sections JSON 배열 값 (API 48)."""

    LIPID_CHECKUPS = "LIPID_CHECKUPS"
    HEALTH_METRICS = "HEALTH_METRICS"
    MENOPAUSE_SYMPTOMS = "MENOPAUSE_SYMPTOMS"  # MRS 이용 허락 확인 후 (TBD-032)
    MEDICATIONS = "MEDICATIONS"
    LIFESTYLE_CHALLENGES = "LIFESTYLE_CHALLENGES"


class HealthReport(models.Model):
    """ERD v3.0 health_reports — 의료진 상담용 리포트 요청 조건 (P1, REQ-RPT-001~003, API 48~51).

    기간·섹션만 저장하고 요약·PDF는 조회 때마다 원본 기록으로 다시 계산(스냅샷·PDF 미보관).
    예측 결과·SHAP·목표 LDL·약물명은 넣지 않음. 탈퇴·동의 철회 시 파기 (TBD-030).
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="health_reports", source_field="user_id"
    )
    period_start = fields.DateField()
    period_end = fields.DateField()  # 미래 불가
    include_sections = fields.JSONField[list[str]](null=True)  # ReportSection 배열
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "health_reports"
        indexes = (("user_id", "created_at"),)
