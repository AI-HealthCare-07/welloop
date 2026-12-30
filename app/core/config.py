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


# 로컬·테스트 전용 고정 값. 운영(prod)에서는 사용할 수 없어요.
LOCAL_DEFAULT_SECRET_KEY = "local-dev-only-secret-key-do-not-use-in-prod"
LOCAL_DEFAULT_DB_PASSWORD = "pw1234"
LOCAL_DEFAULT_COOKIE_DOMAIN = "localhost"

SECRET_KEY_PLACEHOLDERS = {"", "CHANGE_ME", LOCAL_DEFAULT_SECRET_KEY}
MIN_PROD_SECRET_KEY_LENGTH = 32
DB_PASSWORD_PLACEHOLDERS = {"", "CHANGE_ME", LOCAL_DEFAULT_DB_PASSWORD}
# 빈 값은 허용해요: 쿠키를 도메인 없이(host-only) 발급하는 정상 설정이에요.
COOKIE_DOMAIN_PLACEHOLDERS = {"CHANGE_ME", LOCAL_DEFAULT_COOKIE_DOMAIN}


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="allow")

    ENV: Env = Env.LOCAL
    SECRET_KEY: str = LOCAL_DEFAULT_SECRET_KEY
    TIMEZONE: zoneinfo.ZoneInfo = field(default_factory=lambda: zoneinfo.ZoneInfo("Asia/Seoul"))
    TEMPLATE_DIR: str = os.path.join(Path(__file__).resolve().parent.parent, "templates")

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = LOCAL_DEFAULT_DB_PASSWORD
    DB_NAME: str = "ai_health"
    DB_CONNECT_TIMEOUT: int = 5
    DB_CONNECTION_POOL_MAXSIZE: int = 10

    COOKIE_DOMAIN: str = LOCAL_DEFAULT_COOKIE_DOMAIN

    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 14 * 24 * 60
    JWT_LEEWAY: int = 5

    # 식단 사진 음식명 인식 (API 51-1, REQ-FOOD-001). 키가 비어 있으면 51-1은 501(직접 입력 안내)이다.
    # 키는 운영은 배포하는 PC의 envs/.prod.env(배포 때 서버 .env로 덮어씀), 로컬은 envs/.local.env에만 둔다. 서버 .env에만 넣으면 다음 배포 때 지워진다. 코드·프론트·레포에 넣지 않는다.
    OPENAI_API_KEY: str = ""
    FOOD_VISION_MODEL: str = "gpt-4.1-mini"
    FOOD_VISION_TIMEOUT_SECONDS: float = 20.0
    # 커뮤니티 API (REQ-COMM-002·SR-042). 기본은 닫고, 발표·시연 서버에서만 켠다. 실제 공개는 관리자 기능(REQ-ADMIN·COMM-004) 뒤로
    COMMUNITY_ENABLED: bool = False

    # 소셜 로그인 (REQ-AUTH-007, API 4-3·4-4). 비어 있으면 그 방식은 501 "준비 중".
    # 값은 운영은 배포하는 PC의 envs/.prod.env(배포 때 서버 .env로 덮어씀), 로컬은 envs/.local.env에만 둔다(레포 공개)
    KAKAO_CLIENT_ID: str = ""  # 카카오 디벨로퍼스 REST API 키
    KAKAO_CLIENT_SECRET: str = ""  # 카카오 REST API 키 > 클라이언트 시크릿 (새 키는 기본으로 켜져 있어 필요)
    NAVER_CLIENT_ID: str = ""
    NAVER_CLIENT_SECRET: str = ""
    # 카카오·네이버에서 돌아올 화면 주소 허용 목록(쉼표로 구분). 각 개발자 콘솔에 등록한 주소와 같아야 한다.
    # 운영에서 빠뜨리면 기본값(localhost)만 남아 400 "허용되지 않은 돌아올 주소"가 난다
    OAUTH_REDIRECT_URIS: str = "http://localhost:5173/oauth/callback"

    @model_validator(mode="after")
    def validate_prod_settings(self) -> "Config":
        # 운영에서 예시 값·로컬 기본값이 남아 있으면 서버를 띄우지 않아요. 문제를 한 번에 모두 알려줘요.
        if self.ENV != Env.PROD:
            return self

        problems = []
        if self.SECRET_KEY in SECRET_KEY_PLACEHOLDERS or len(self.SECRET_KEY) < MIN_PROD_SECRET_KEY_LENGTH:
            problems.append(
                'SECRET_KEY를 직접 생성해 설정하세요 (python -c "import secrets; print(secrets.token_urlsafe(64))")'
            )
        if self.DB_PASSWORD in DB_PASSWORD_PLACEHOLDERS:
            problems.append("DB_PASSWORD를 운영 DB 비밀번호로 설정하세요")
        if self.COOKIE_DOMAIN in COOKIE_DOMAIN_PLACEHOLDERS:
            problems.append(
                "COOKIE_DOMAIN을 운영 도메인(예: welloop.example.com)으로 설정하거나, "
                "도메인 없이 발급하려면 빈 값으로 두세요"
            )

        if problems:
            raise ValueError("운영(ENV=prod) 설정을 확인하세요: " + " / ".join(problems))
        return self
