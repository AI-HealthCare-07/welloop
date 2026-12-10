from enum import StrEnum

from tortoise import fields, models

from app.models.users import User


class NotificationType(StrEnum):
    CHALLENGE_REMINDER = "CHALLENGE_REMINDER"  # 하루 1건으로 묶음
    HEALTH_RECORD = "HEALTH_RECORD"
    WEEKLY_SUMMARY = "WEEKLY_SUMMARY"
    CHECKUP = "CHECKUP"
    ACHIEVEMENT = "ACHIEVEMENT"
    SERVICE_NOTICE = "SERVICE_NOTICE"  # 끌 수 없음 — notification_settings에 행을 두지 않음


class NotificationSetting(models.Model):
    """ERD v3.0 notification_settings — 알림 종류별 켜기·끄기·요일·시각 (REQ-NOTI-001·006).

    빈도는 정책으로 고정(하루 최대 2건 등). ERD 복합 PK (user_id, ntf_type)는 대리 키 id + 고유 제약.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="notification_settings", source_field="user_id"
    )
    ntf_type = fields.CharEnumField(enum_type=NotificationType)
    ntf_enabled = fields.BooleanField(default=True)
    ntf_time = fields.TimeField(null=True)  # 실천 독려만 사용
    ntf_flg_mon = fields.BooleanField(default=True)
    ntf_flg_tue = fields.BooleanField(default=True)
    ntf_flg_wed = fields.BooleanField(default=True)
    ntf_flg_thu = fields.BooleanField(default=True)
    ntf_flg_fri = fields.BooleanField(default=True)
    ntf_flg_sat = fields.BooleanField(default=True)
    ntf_flg_sun = fields.BooleanField(default=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "notification_settings"
        unique_together = (("user_id", "ntf_type"),)


class Notification(models.Model):
    """ERD v3.0 notifications — 웹 내부 알림함 (REQ-NOTI-001·006·007).

    미리 정한 템플릿만 사용, 검사 수치·예측 결과 저장 안 함. 탈퇴 시 즉시 삭제.
    template_code는 message_templates(MVP 미구현) 참조 예정 — 테이블 추가 시 FK를 건다.
    """

    id = fields.BigIntField(primary_key=True)
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="notifications", source_field="user_id"
    )
    ntf_type = fields.CharEnumField(enum_type=NotificationType)
    template_code = fields.CharField(max_length=20)  # 문구 표준표 MSG-xxx
    link_target = fields.CharField(max_length=255, null=True)
    is_read = fields.BooleanField(default=False)
    resolved_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    expires_at = fields.DatetimeField()  # 기준안 생성 후 30일 (TBD-030)

    class Meta:
        table = "notifications"
        indexes = (("user_id", "is_read", "created_at"),)
