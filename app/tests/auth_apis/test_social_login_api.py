"""소셜 로그인 (REQ-AUTH-007, API 4-3·4-4). 카카오·네이버 서버는 가짜 응답으로 바꿔 끼운다."""

from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import httpx
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.users import User
from app.services import social_auth

REDIRECT = "http://localhost:5173/oauth/callback"
KEYS = {
    "KAKAO_CLIENT_ID": "kakao-id",
    "KAKAO_CLIENT_SECRET": "",
    "NAVER_CLIENT_ID": "naver-id",
    "NAVER_CLIENT_SECRET": "naver-secret",
    "OAUTH_REDIRECT_URIS": REDIRECT,
}


def fake_provider(user_id: str = "12345", token_ok: bool = True, sent: list[httpx.Request] | None = None):
    def handler(req: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(req)
        if req.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "at"} if token_ok else {"error": "invalid_grant"})
        if "kakao" in req.url.host:
            return httpx.Response(200, json={"id": int(user_id)})
        return httpx.Response(200, json={"resultcode": "00", "response": {"id": user_id}})

    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))


class TestSocialLogin(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.patches = [patch.object(config, k, v) for k, v in KEYS.items()]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        super().tearDown()

    async def _start(self, client: AsyncClient, provider: str = "kakao") -> str:
        res = await client.get(f"/api/v1/auth/oauth/{provider}/start", params={"redirect_uri": REDIRECT})
        assert res.status_code == status.HTTP_200_OK
        body = res.json()
        q = parse_qs(urlparse(body["authorize_url"]).query)
        assert (
            q["client_id"] == [f"{provider}-id"] and q["redirect_uri"] == [REDIRECT] and q["state"] == [body["state"]]
        )
        return str(body["state"])

    async def test_new_user_signup_then_login(self):
        sent: list[httpx.Request] = []
        with patch.object(social_auth, "_http_client", fake_provider("777", sent=sent)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                state = await self._start(client)
                code = {"authorization_code": "c1", "state": state, "redirect_uri": REDIRECT}
                first = await client.post("/api/v1/auth/oauth/kakao", json=code)
                assert first.status_code == status.HTTP_202_ACCEPTED
                pending = first.json()
                assert pending["requires_additional_info"] and pending["missing_fields"] == ["birth_date", "sex"]
                assert await User.all().count() == 0  # 성별·생년월일을 받기 전에는 계정을 만들지 않는다

                done = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={
                        "oauth_signup_token": pending["oauth_signup_token"],
                        "sex": "FEMALE",
                        "birth_date": "1972-03-04",
                    },
                )
                assert done.status_code == status.HTTP_200_OK and "access_token" in done.json()
                assert any("refresh_token" in h for h in done.headers.get_list("set-cookie"))

                reused = await client.post(  # 가입 토큰은 한 번만
                    "/api/v1/auth/oauth/kakao",
                    json={
                        "oauth_signup_token": pending["oauth_signup_token"],
                        "sex": "FEMALE",
                        "birth_date": "1972-03-04",
                    },
                )
                assert reused.status_code == status.HTTP_400_BAD_REQUEST

                user = await User.get()
                assert user.email.endswith("@social.invalid") and len(user.email) <= 40
                assert social_auth.social_provider_of(user.email) == "KAKAO"

                # 다시 로그인하면 202 없이 바로 같은 계정으로
                again = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c2", "state": await self._start(client), "redirect_uri": REDIRECT},
                )
                assert again.status_code == status.HTTP_200_OK
                assert await User.all().count() == 1
        token_form = parse_qs(sent[0].content.decode())
        assert token_form["code"] == ["c1"] and "client_secret" not in token_form  # 카카오 Secret을 안 켰을 때

    async def test_naver_sends_secret_and_state(self):
        sent: list[httpx.Request] = []
        with patch.object(social_auth, "_http_client", fake_provider("naver-abc", sent=sent)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                state = await self._start(client, "naver")
                res = await client.post(
                    "/api/v1/auth/oauth/naver",
                    json={"authorization_code": "c", "state": state, "redirect_uri": REDIRECT},
                )
        assert res.status_code == status.HTTP_202_ACCEPTED
        form = parse_qs(sent[0].content.decode())
        assert form["client_secret"] == ["naver-secret"] and form["state"] == [state]
        assert sent[1].headers["authorization"] == "Bearer at"

    async def test_underage_is_rejected(self):
        with patch.object(social_auth, "_http_client", fake_provider()):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                state = await self._start(client)
                pending = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c", "state": state, "redirect_uri": REDIRECT},
                )
                res = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={
                        "oauth_signup_token": pending.json()["oauth_signup_token"],
                        "sex": "FEMALE",
                        "birth_date": "2015-01-01",
                    },
                )
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert await User.all().count() == 0

    async def test_rejects_bad_state_redirect_and_cross_provider_token(self):
        with patch.object(social_auth, "_http_client", fake_provider()):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                bad_redirect = await client.get(
                    "/api/v1/auth/oauth/kakao/start", params={"redirect_uri": "https://evil.example/cb"}
                )
                assert bad_redirect.status_code == status.HTTP_400_BAD_REQUEST

                naver_state = await self._start(client, "naver")
                wrong = await client.post(  # 네이버 state를 카카오에 쓰면 거절
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c", "state": naver_state, "redirect_uri": REDIRECT},
                )
                assert wrong.status_code == status.HTTP_400_BAD_REQUEST

                forged = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c", "state": naver_state[:-2] + "xx", "redirect_uri": REDIRECT},
                )
                assert forged.status_code == status.HTTP_400_BAD_REQUEST

    async def test_provider_failure_and_not_configured(self):
        with patch.object(social_auth, "_http_client", fake_provider(token_ok=False)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                state = await self._start(client)
                res = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c", "state": state, "redirect_uri": REDIRECT},
                )
                assert res.status_code == status.HTTP_502_BAD_GATEWAY
                with patch.object(config, "NAVER_CLIENT_SECRET", ""):
                    off = await client.get("/api/v1/auth/oauth/naver/start", params={"redirect_uri": REDIRECT})
                assert off.status_code == status.HTTP_501_NOT_IMPLEMENTED
                unknown = await client.get("/api/v1/auth/oauth/google/start", params={"redirect_uri": REDIRECT})
                assert unknown.status_code == status.HTTP_404_NOT_FOUND

    async def test_social_email_cannot_be_used_for_password_signup(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/v1/auth/signup",
                json={
                    "email": "k_abc@social.invalid",
                    "password": "Password123!",
                    "sex": "FEMALE",
                    "birth_date": "1970-01-01",
                },
            )
        assert res.status_code == status.HTTP_400_BAD_REQUEST

    async def test_social_account_withdraws_without_password(self):
        with patch.object(social_auth, "_http_client", fake_provider("555")):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                state = await self._start(client)
                pending = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={"authorization_code": "c", "state": state, "redirect_uri": REDIRECT},
                )
                login = await client.post(
                    "/api/v1/auth/oauth/kakao",
                    json={
                        "oauth_signup_token": pending.json()["oauth_signup_token"],
                        "sex": "MALE",
                        "birth_date": "1968-07-07",
                    },
                )
                token = login.json()["access_token"]
                res = await client.request(
                    "DELETE", "/api/v1/users/me", json={}, headers={"Authorization": f"Bearer {token}"}
                )
        assert res.status_code == status.HTTP_204_NO_CONTENT
        user = await User.get()
        assert user.email.endswith("@withdrawn.invalid")
