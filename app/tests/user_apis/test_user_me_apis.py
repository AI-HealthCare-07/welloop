from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app


class TestUserMeApis(TestCase):
    async def test_get_user_me_success(self):
        # 사용자 등록 및 로그인
        email = "me@example.com"
        signup_data = {
            "email": email,
            "password": "Password123!",
            "sex": "FEMALE",
            "birth_date": "1992-02-02",
        }
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)

            login_response = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            access_token = login_response.json()["access_token"]

            # 내 정보 조회
            headers = {"Authorization": f"Bearer {access_token}"}
            response = await client.get("/api/v1/users/me", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["email"] == email
        assert response.json()["sex"] == "FEMALE"
        assert response.json()["status"] == "ACTIVE"

    async def test_update_user_me_success(self):
        # 사용자 등록 및 로그인
        email = "update_me@example.com"
        signup_data = {
            "email": email,
            "password": "Password123!",
            "sex": "MALE",
            "birth_date": "1990-10-10",
        }
        update_data = {"sex": "FEMALE", "email": "hijack@example.com"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)

            login_response = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            access_token = login_response.json()["access_token"]

            # 내 정보 수정
            headers = {"Authorization": f"Bearer {access_token}"}
            response = await client.patch("/api/v1/users/me", json=update_data, headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["sex"] == "FEMALE"
        assert response.json()["email"] == email  # 이메일은 PATCH로 바뀌지 않는다

    async def test_get_user_me_unauthorized(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/users/me")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    async def test_font_size_default_and_update(self):
        # 글자 크기는 계정에 저장한다: 새 계정은 '크게'(LARGE)로 시작하고, 바꾼 값은 다시 불러와도 그대로다
        email = "font_size@example.com"
        signup_data = {"email": email, "password": "Password123!", "sex": "FEMALE", "birth_date": "1972-03-03"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)
            login_response = await client.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
            headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

            first = await client.get("/api/v1/users/me", headers=headers)
            updated = await client.patch("/api/v1/users/me", json={"font_size": "XLARGE"}, headers=headers)
            again = await client.get("/api/v1/users/me", headers=headers)
            invalid = await client.patch("/api/v1/users/me", json={"font_size": "HUGE"}, headers=headers)
        assert first.json()["font_size"] == "LARGE"
        assert updated.status_code == status.HTTP_200_OK
        assert updated.json()["font_size"] == "XLARGE"
        assert updated.json()["status"] == "ACTIVE"  # 글자 크기만 바꾸면 계정 상태는 그대로
        assert again.json()["font_size"] == "XLARGE"
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST  # 검증 오류는 400 VALIDATION_ERROR
