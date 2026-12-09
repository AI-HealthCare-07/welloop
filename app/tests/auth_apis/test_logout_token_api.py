import time

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.services.jwt import JwtService


class TestLogoutAndTokenExp(TestCase):
    async def test_login_cookie_and_token_lifetime(self):
        email = "exp@example.com"
        body = {"email": email, "password": "Password123!", "sex": "FEMALE", "birth_date": "1975-03-15"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=body)
            res = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            assert res.status_code == status.HTTP_200_OK
            cookie = res.headers["set-cookie"]
            assert f"Max-Age={config.REFRESH_TOKEN_EXPIRE_MINUTES * 60}" in cookie

            # access 토큰 만료가 설정값(분)과 맞는지 (KST 이중 적용 없음)
            exp = JwtService().verify_jwt(token=res.json()["access_token"], token_type="access").payload["exp"]
            remaining = exp - time.time()
            assert abs(remaining - config.ACCESS_TOKEN_EXPIRE_MINUTES * 60) < 120

            out = await client.post("/api/v1/auth/logout")
        assert out.status_code == status.HTTP_200_OK
        assert 'refresh_token=""' in out.headers["set-cookie"] or "Max-Age=0" in out.headers["set-cookie"]
