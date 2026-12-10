import re
from datetime import date, datetime

from dateutil.relativedelta import relativedelta

from app.core import config


def validate_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("비밀번호는 8자 이상이어야 합니다.")

    # 대문자를 포함하고 있는지
    if not re.search(r"[A-Z]", password):
        raise ValueError("비밀번호에는 대문자, 소문자, 특수문자, 숫자가 각 하나씩 포함되어야 합니다.")

    # 소문자를 포함하고 있는지
    if not re.search(r"[a-z]", password):
        raise ValueError("비밀번호에는 대문자, 소문자, 특수문자, 숫자가 각 하나씩 포함되어야 합니다.")

    # 숫자를 포함하고 있는지
    if not re.search(r"[0-9]", password):
        raise ValueError("비밀번호에는 대문자, 소문자, 특수문자, 숫자가 각 하나씩 포함되어야 합니다.")

    # 특수문자를 포함하고 있는지
    if not re.search(r"[^a-zA-Z0-9]", password):
        raise ValueError("비밀번호에는 대문자, 소문자, 특수문자, 숫자가 각 하나씩 포함되어야 합니다.")

    return password


def validate_birthday(birthday: date | str) -> date:
    if isinstance(birthday, str):
        try:
            birthday = date.fromisoformat(birthday)
        except ValueError as e:
            raise ValueError("올바르지 않은 날짜 형식입니다. format: YYYY-MM-DD") from e

    # 만 19세 이상만 가입 (REQ-AUTH-001, API 1 UNDERAGE_RESTRICTED)
    if is_minor(birthday):
        raise ValueError("만 19세 미만은 회원가입이 불가합니다.")

    return birthday


def is_minor(birthday: date) -> bool:
    """만 19세 미만 여부 (기준일: 오늘 KST)."""
    return birthday > datetime.now(tz=config.TIMEZONE).date() - relativedelta(years=19)


def validate_birth_date_correction(birthday: date | str) -> date:
    """회원정보 수정(API 6)용 생년월일 검증 — 형식·미래 날짜만 거절한다.

    미성년이어도 거절하지 않고 서비스에서 status=RESTRICTED 로 바꾼다 (REQ-AUTH-004).
    """
    if isinstance(birthday, str):
        try:
            birthday = date.fromisoformat(birthday)
        except ValueError as e:
            raise ValueError("올바르지 않은 날짜 형식입니다. format: YYYY-MM-DD") from e
    if birthday > datetime.now(tz=config.TIMEZONE).date():
        raise ValueError("생년월일은 미래 날짜일 수 없어요.")
    return birthday
