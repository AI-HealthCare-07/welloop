from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.core.validators import validate_birthday, validate_password
from app.models.users import Sex


class SignUpRequest(BaseModel):
    email: Annotated[
        EmailStr,
        Field(None, max_length=40),
    ]
    password: Annotated[str, Field(min_length=8), AfterValidator(validate_password)]
    sex: Sex
    birth_date: Annotated[date, AfterValidator(validate_birthday)]


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=8)]


class LoginResponse(BaseModel):
    access_token: str


class TokenRefreshResponse(LoginResponse): ...


class OAuthStartResponse(BaseModel):
    authorize_url: str
    state: str


class OAuthLoginRequest(BaseModel):
    """API 4-3. 처음엔 인가 코드(authorization_code·state·redirect_uri)를, 202를 받은 뒤엔
    가입 토큰(oauth_signup_token)과 성별·생년월일을 보낸다."""

    authorization_code: Annotated[str | None, Field(None, max_length=512)]
    state: Annotated[str | None, Field(None, max_length=512)]
    redirect_uri: Annotated[str | None, Field(None, max_length=300)]
    oauth_signup_token: Annotated[str | None, Field(None, max_length=512)]
    sex: Sex | None = None
    birth_date: Annotated[date | None, AfterValidator(lambda d: validate_birthday(d) if d else d)] = None


class OAuthPendingResponse(BaseModel):
    requires_additional_info: bool = True
    missing_fields: list[str] = ["birth_date", "sex"]
    oauth_signup_token: str
    expires_in: int
