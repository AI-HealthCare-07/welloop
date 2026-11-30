import pytest
from pydantic import ValidationError

from app.core.config import LOCAL_DEFAULT_SECRET_KEY, Config, Env


def test_local_uses_fixed_default_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("ENV", raising=False)

    first = Config(_env_file=None)
    second = Config(_env_file=None)

    # 프로세스(워커)마다 키가 달라지지 않아야 토큰 검증이 일관돼요.
    assert first.SECRET_KEY == second.SECRET_KEY == LOCAL_DEFAULT_SECRET_KEY


@pytest.mark.parametrize("secret_key", ["", "CHANGE_ME", LOCAL_DEFAULT_SECRET_KEY, "too-short"])
def test_prod_rejects_missing_or_weak_secret_key(monkeypatch: pytest.MonkeyPatch, secret_key: str) -> None:
    monkeypatch.setenv("ENV", Env.PROD.value)
    monkeypatch.setenv("SECRET_KEY", secret_key)

    with pytest.raises(ValidationError):
        Config(_env_file=None)


def test_prod_accepts_strong_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", Env.PROD.value)
    monkeypatch.setenv("SECRET_KEY", "x" * 64)

    assert Config(_env_file=None).SECRET_KEY == "x" * 64
