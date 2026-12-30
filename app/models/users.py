from enum import StrEnum

from tortoise import fields, models


class Sex(StrEnum):
    FEMALE = "FEMALE"
    MALE = "MALE"


class Role(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    RESTRICTED = "RESTRICTED"  # 생년월일 수정 결과 미성년 (REQ-AUTH-004)
    WITHDRAWN = "WITHDRAWN"  # 탈퇴 처리 중 (REQ-AUTH-005, 파기 시점 TBD-030)


class FontSize(StrEnum):
    """설정 > 글자 크기. 화면 배율 NORMAL 1 · LARGE 1.15 · XLARGE 1.3 (frontend/src/logic/fontScale.ts)."""

    NORMAL = "NORMAL"
    LARGE = "LARGE"
    XLARGE = "XLARGE"


class User(models.Model):
    """ERD v3.0 users. 이름·전화번호는 수집하지 않음(SR-002)."""

    id = fields.BigIntField(primary_key=True, source_field="user_id")
    email = fields.CharField(max_length=40, unique=True)
    hashed_password = fields.CharField(max_length=128, source_field="password")
    birth_date = fields.DateField()
    sex = fields.CharEnumField(enum_type=Sex)
    nickname = fields.CharField(max_length=12, unique=True, null=True)  # 커뮤니티 표시 이름 (REQ-COMM-001)
    role = fields.CharEnumField(enum_type=Role, default=Role.USER)
    status = fields.CharEnumField(enum_type=UserStatus, default=UserStatus.ACTIVE)
    # 계정에 저장해 어느 기기에서 로그인해도 같은 크기로 보인다. 40~60대 기준 기본은 '크게' (멘토 피드백 12/23)
    font_size = fields.CharEnumField(enum_type=FontSize, default=FontSize.LARGE)
    failed_login_count = fields.IntField(default=0)
    locked_until = fields.DatetimeField(null=True)  # 임시 기준: 5회 실패 시 10분
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)
    last_login_at = fields.DatetimeField(null=True)  # 2년 미접속 삭제 기산일 (REQ-AUTH-005)
    withdrawn_at = fields.DatetimeField(null=True)

    class Meta:
        table = "users"
