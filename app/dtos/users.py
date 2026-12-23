from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.validators import optional_after_validator, validate_birth_date_correction
from app.dtos.base import BaseSerializerModel
from app.models.users import FontSize, Role, Sex, UserStatus


class UserUpdateRequest(BaseModel):
    # 이메일은 API 6번 수정 항목이 아니다. 토큰 탈취 시 계정 탈취 경로가 되므로 받지 않는다.
    # 생년월일은 가입용 연령 검증기로 거절하지 않는다 — 미성년이면 서비스에서 RESTRICTED 로 전환 (API 6, REQ-AUTH-004)
    birth_date: Annotated[
        date | None,
        Field(None, description="Date Format: YYYY-MM-DD"),
        optional_after_validator(validate_birth_date_correction),
    ]
    sex: Annotated[
        Sex | None,
        Field(None, description="'MALE' or 'FEMALE'"),
    ]
    font_size: Annotated[
        FontSize | None,
        Field(None, description="설정 > 글자 크기: 'NORMAL'(보통) · 'LARGE'(크게) · 'XLARGE'(아주 크게)"),
    ]


class UserInfoResponse(BaseSerializerModel):
    id: int
    email: str
    birth_date: date
    sex: Sex
    role: Role
    status: UserStatus
    font_size: FontSize
    created_at: datetime


class UserUpdateResponse(UserInfoResponse):
    # 미성년 정정으로 RESTRICTED 가 되면 탈퇴 안내 문구 (API 6 restriction_notice)
    restriction_notice: str | None = None


class UserWithdrawRequest(BaseModel):
    """회원 탈퇴 (API 7). 이메일 가입 계정은 비밀번호 확인 필수. refresh_token 은 선택(쿠키도 함께 지움)."""

    password: str | None = None
    refresh_token: str | None = None
