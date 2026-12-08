from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.validators import optional_after_validator, validate_birthday
from app.dtos.base import BaseSerializerModel
from app.models.users import Role, Sex, UserStatus


class UserUpdateRequest(BaseModel):
    # 이메일은 API 6번 수정 항목이 아니다. 토큰 탈취 시 계정 탈취 경로가 되므로 받지 않는다.
    birth_date: Annotated[
        date | None,
        Field(None, description="Date Format: YYYY-MM-DD"),
        optional_after_validator(validate_birthday),
    ]
    sex: Annotated[
        Sex | None,
        Field(None, description="'MALE' or 'FEMALE'"),
    ]


class UserInfoResponse(BaseSerializerModel):
    id: int
    email: str
    birth_date: date
    sex: Sex
    role: Role
    status: UserStatus
    created_at: datetime
