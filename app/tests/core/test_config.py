import pytest
from pydantic import ValidationError

from app.core.config import (
    LOCAL_DEFAULT_COOKIE_DOMAIN,
    LOCAL_DEFAULT_DB_PASSWORD,
    LOCAL_DEFAULT_SECRET_KEY,
    Config,
    Env,
)

# 운영에서 통과해야 하는 값. 각 테스트는 이 중 하나만 바꿔서 그 항목 때문에 실패하는지 확인해요.
VALID_PROD_ENV = {
    "ENV": Env.PROD.value,
    "SECRET_KEY": "x" * 64,
    "DB_PASSWORD": "prod-db-password",
    "COOKIE_DOMAIN": "welloop.example.com",
}


@pytest.fixture
def prod_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for key, value in VALID_PROD_ENV.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


def test_local_uses_fixed_default_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("ENV", raising=False)

    first = Config(_env_file=None)
    second = Config(_env_file=None)

    # 프로세스(워커)마다 키가 달라지지 않아야 토큰 검증이 일관돼요.
    assert first.SECRET_KEY == second.SECRET_KEY == LOCAL_DEFAULT_SECRET_KEY


def test_local_allows_local_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("ENV", "SECRET_KEY", "DB_PASSWORD", "COOKIE_DOMAIN"):
        monkeypatch.delenv(key, raising=False)

    config = Config(_env_file=None)

    assert config.DB_PASSWORD == LOCAL_DEFAULT_DB_PASSWORD
    assert config.COOKIE_DOMAIN == LOCAL_DEFAULT_COOKIE_DOMAIN


def test_prod_accepts_valid_settings(prod_env: pytest.MonkeyPatch) -> None:
    config = Config(_env_file=None)

    assert config.SECRET_KEY == VALID_PROD_ENV["SECRET_KEY"]
    assert config.DB_PASSWORD == VALID_PROD_ENV["DB_PASSWORD"]
    assert config.COOKIE_DOMAIN == VALID_PROD_ENV["COOKIE_DOMAIN"]


def test_prod_accepts_empty_cookie_domain(prod_env: pytest.MonkeyPatch) -> None:
    # 빈 값은 도메인 없이(host-only) 쿠키를 발급하는 정상 설정이에요.
    prod_env.setenv("COOKIE_DOMAIN", "")

    assert Config(_env_file=None).COOKIE_DOMAIN == ""


@pytest.mark.parametrize("secret_key", ["", "CHANGE_ME", LOCAL_DEFAULT_SECRET_KEY, "too-short"])
def test_prod_rejects_missing_or_weak_secret_key(prod_env: pytest.MonkeyPatch, secret_key: str) -> None:
    prod_env.setenv("SECRET_KEY", secret_key)

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Config(_env_file=None)


@pytest.mark.parametrize("db_password", ["", "CHANGE_ME", LOCAL_DEFAULT_DB_PASSWORD])
def test_prod_rejects_placeholder_db_password(prod_env: pytest.MonkeyPatch, db_password: str) -> None:
    prod_env.setenv("DB_PASSWORD", db_password)

    with pytest.raises(ValidationError, match="DB_PASSWORD"):
        Config(_env_file=None)


def test_prod_rejects_unset_db_password(prod_env: pytest.MonkeyPatch) -> None:
    # 설정하지 않으면 로컬 기본값이 들어가므로 운영에서는 막아야 해요.
    prod_env.delenv("DB_PASSWORD")

    with pytest.raises(ValidationError, match="DB_PASSWORD"):
        Config(_env_file=None)


@pytest.mark.parametrize("cookie_domain", ["CHANGE_ME", LOCAL_DEFAULT_COOKIE_DOMAIN])
def test_prod_rejects_placeholder_cookie_domain(prod_env: pytest.MonkeyPatch, cookie_domain: str) -> None:
    prod_env.setenv("COOKIE_DOMAIN", cookie_domain)

    with pytest.raises(ValidationError, match="COOKIE_DOMAIN"):
        Config(_env_file=None)


def test_prod_reports_all_problems_at_once(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("SECRET_KEY", "CHANGE_ME")
    prod_env.setenv("DB_PASSWORD", "CHANGE_ME")
    prod_env.setenv("COOKIE_DOMAIN", "CHANGE_ME")

    with pytest.raises(ValidationError) as exc_info:
        Config(_env_file=None)

    message = str(exc_info.value)
    assert "SECRET_KEY" in message
    assert "DB_PASSWORD" in message
    assert "COOKIE_DOMAIN" in message
