import os
import zoneinfo
from dataclasses import field
from enum import StrEnum
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Env(StrEnum):
    LOCAL = "local"
    DEV = "dev"
    PROD = "prod"


# 로컬·테스트 전용 고정 키. 운영(prod)에서는 사용할 수 없어요.
LOCAL_DEFAULT_SECRET_KEY = "local-dev-only-secret-key-do-not-use-in-prod"
SECRET_KEY_PLACEHOLDERS = {"", "CHANGE_ME", LOCAL_DEFAULT_SECRET_KEY}
MIN_PROD_SECRET_KEY_LENGTH = 32


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="allow")

    ENV: Env = Env.LOCAL
    SECRET_KEY: str = LOCAL_DEFAULT_SECRET_KEY
    TIMEZONE: zoneinfo.ZoneInfo = field(default_factory=lambda: zoneinfo.ZoneInfo("Asia/Seoul"))
    TEMPLATE_DIR: str = os.path.join(Path(__file__).resolve().parent.parent, "templates")

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "pw1234"
    DB_NAME: str = "ai_health"
    DB_CONNECT_TIMEOUT: int = 5
    DB_CONNECTION_POOL_MAXSIZE: int = 10

    COOKIE_DOMAIN: str = "localhost"

    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 14 * 24 * 60
    JWT_LEEWAY: int = 5

    @model_validator(mode="after")
    def validate_prod_secret_key(self) -> "Config":
        # 운영에서 키가 비었거나 예시 값이거나 너무 짧으면 서버를 띄우지 않아요.
        if self.ENV == Env.PROD and (
            self.SECRET_KEY in SECRET_KEY_PLACEHOLDERS or len(self.SECRET_KEY) < MIN_PROD_SECRET_KEY_LENGTH
        ):
            raise ValueError(
                "운영(ENV=prod)에서는 SECRET_KEY를 직접 생성해 .env에 설정해야 해요. "
                'python -c "import secrets; print(secrets.token_urlsafe(64))"'
            )
        return self
