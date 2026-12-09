"""engagement 테스트 공통 도우미 — 가입·로그인·동의·챌린지 마스터 준비."""

from datetime import date, datetime

from httpx import AsyncClient

from app.core import config
from app.models.challenges import Challenge, ChallengeCategory, GoalType, UserChallenge
from app.models.consents import Consent, ConsentType
from app.models.users import User

PASSWORD = "Password123!"


async def signup_and_login(client: AsyncClient, email: str, sex: str = "FEMALE") -> tuple[User, dict[str, str]]:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": PASSWORD, "sex": sex, "birth_date": "1975-03-03"},
    )
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    token = login.json()["access_token"]
    user = await User.get(email=email)
    return user, {"Authorization": f"Bearer {token}"}


async def give_health_consent(user: User, agreed: bool = True) -> None:
    await Consent.create(
        user=user,
        consent_type=ConsentType.HEALTH_DATA,
        document_version="v1",
        agreed=agreed,
        agreed_at=datetime.now(config.TIMEZONE),
    )


async def make_challenge(code: str, is_physical: bool, title: str) -> Challenge:
    existing = await Challenge.get_or_none(code=code)
    if existing:
        return existing
    return await Challenge.create(
        code=code,
        category=ChallengeCategory.ACTIVITY if is_physical else ChallengeCategory.DIET,
        title=title,
        description="테스트 챌린지",
        goal_type=GoalType.WEEKLY_DAYS,
        is_physical=is_physical,
    )


async def start_challenge(user: User, challenge: Challenge, started_on: date) -> UserChallenge:
    return await UserChallenge.create(user=user, challenge=challenge, started_on=started_on)
