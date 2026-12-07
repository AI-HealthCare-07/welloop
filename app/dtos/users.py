from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field

from app.core.validators import optional_after_validator, validate_birthday
from app.dtos.base import BaseSerializerModel
from app.models.users import Role, Sex, UserStatus


class UserUpdateRequest(BaseModel):
    email: Annotated[
        EmailStr | None,
        Field(None, max_length=40),
    ]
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
