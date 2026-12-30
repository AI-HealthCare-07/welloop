from enum import StrEnum

from tortoise import fields, models

from app.models.users import User


class ConsentType(StrEnum):
    PRIVACY_GENERAL = "PRIVACY_GENERAL"  # IN-003, 필수
    HEALTH_DATA = "HEALTH_DATA"  # IN-004
    IMAGE_PROCESSING = "IMAGE_PROCESSING"  # IN-005, 검진 결과지 사진·PDF (서버 안에서만 처리)
    FOOD_PHOTO = "FOOD_PHOTO"  # IN-008, 음식 사진을 국외 외부 AI로 보내 음식명 찾기. IN-005와 따로 받는다
    PUSH_NOTIFICATION = "PUSH_NOTIFICATION"  # IN-006, P2
    EXTERNAL_AI = "EXTERNAL_AI"  # SR-041, 필요 여부 TBD-030


class Consent(models.Model):
    """ERD v3.0 consents. 덮어쓰지 않고 이력으로 쌓음 — 현재 상태 = 종류별 최신 행 (REQ-AUTH-003, SR-036)."""

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="consents", source_field="user_id"
    )
    consent_type = fields.CharEnumField(enum_type=ConsentType)
    document_version = fields.CharField(max_length=20)
    agreed = fields.BooleanField()  # 동의 true · 거부/철회 false
    agreed_at = fields.DatetimeField()

    class Meta:
        table = "consents"
        indexes = (("user_id", "consent_type", "agreed_at"),)
