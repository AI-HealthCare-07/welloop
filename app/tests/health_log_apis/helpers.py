from datetime import datetime, timedelta

from httpx import AsyncClient

from app.core import config
from app.models.consents import Consent, ConsentType
from app.models.users import User

PASSWORD = "Password123!"


async def signup_login(client: AsyncClient, email: str, *, consent: bool = True) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": PASSWORD, "sex": "FEMALE", "birth_date": "1975-03-03"},
    )
    if consent:
        user = await User.get(email=email)
        await Consent.create(
            user=user,
            consent_type=ConsentType.HEALTH_DATA,
            document_version="v1",
            agreed=True,
            agreed_at=datetime.now(config.TIMEZONE).replace(tzinfo=None),
        )
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def kst_now() -> datetime:
    return datetime.now(config.TIMEZONE)


def iso_days_ago(days: int) -> str:
    return (kst_now() - timedelta(days=days)).isoformat()
