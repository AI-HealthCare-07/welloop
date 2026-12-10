"""REQ-AUTH-004 미성년 정정 제한(RESTRICTED)·REQ-AUTH-005 회원 탈퇴(DELETE /users/me) 통합 테스트."""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.assessments import CheckupInputSource, CheckupRecord, Questionnaire
from app.models.challenges import ChallengeCategory, UserCategory
from app.models.consents import Consent, ConsentType
from app.models.health_logs import BloodPressureLog, BpMeasureTiming, HealthLog, MrsLog, SleepLog
from app.models.notifications import NotificationSetting, NotificationType
from app.models.users import User, UserStatus

PASSWORD = "Password123!"
BASE = "http://test"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url=BASE)


def _minor_birth_date() -> str:
    today = datetime.now(config.TIMEZONE).date()
    return date(today.year - 17, 1, 1).isoformat()


async def _signup_login(client: AsyncClient, email: str) -> tuple[User, dict[str, str], str]:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": PASSWORD, "sex": "FEMALE", "birth_date": "1975-03-03"},
    )
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    match = re.search(r"refresh_token=([^;]+)", login.headers.get("set-cookie", ""))
    user = await User.get(email=email)
    await Consent.create(
        user=user,
        consent_type=ConsentType.HEALTH_DATA,
        document_version="v1",
        agreed=True,
        agreed_at=datetime.now(config.TIMEZONE),
    )
    return user, {"Authorization": f"Bearer {login.json()['access_token']}"}, match.group(1) if match else ""


async def _seed_records(user: User) -> tuple[CheckupRecord, BloodPressureLog, HealthLog]:
    now = datetime.now(config.TIMEZONE)
    checkup = await CheckupRecord.create(
        user=user,
        checkup_date=now.date() - timedelta(days=30),
        ldl_cholesterol=138,
        waist_size=Decimal("81.0"),
        input_source=CheckupInputSource.DIRECT,
        confirmed_at=now,
    )
    bp = await BloodPressureLog.create(
        user=user,
        measured_at=now - timedelta(hours=1),
        pressure_systolic=124,
        pressure_diastolic=80,
        measure_timing=BpMeasureTiming.JUST_NOW,
    )
    hl = await HealthLog.create(user=user, log_date=now.date(), weight=Decimal("58.0"))
    return checkup, bp, hl


class TestMinorRestriction(TestCase):
    async def test_patch_birth_date_to_minor_restricts_health_features_but_keeps_rights(self):
        async with _client() as client:
            user, headers, _ = await _signup_login(client, "minor@example.com")
            checkup, bp, hl = await _seed_records(user)

            res = await client.patch("/api/v1/users/me", json={"birth_date": _minor_birth_date()}, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text
            assert res.json()["status"] == "RESTRICTED"
            assert res.json()["restriction_notice"]
            assert (await User.get(id=user.id)).status == UserStatus.RESTRICTED

            # 개인 건강 기능(추가 수집·이용) → 403 USER_RESTRICTED
            now = datetime.now(config.TIMEZONE)
            blocked = [
                (
                    "/api/v1/questionnaires",
                    {
                        "is_completed": True,
                        "height": 160.5,
                        "weight": 58.0,
                        "menstrual_confounder": "NO",
                        "menopause_status": "EARLY_PERI",
                        "high_ldl_diagnosed": "NO",
                        "lipid_lowering_med": "NO",
                        "smoking_status": "NEVER",
                        "exercise_restriction": "NONE",
                        "diet_restriction": "NO",
                    },
                ),
                (
                    "/api/v1/blood-pressure-logs",
                    {
                        "measured_at": now.isoformat(),
                        "pressure_systolic": 120,
                        "pressure_diastolic": 80,
                        "measure_timing": "JUST_NOW",
                    },
                ),
                ("/api/v1/challenges/active", {"selections": [{"challenge_id": 211}]}),
                (
                    "/api/v1/reports",
                    {
                        "period_start": (now.date() - timedelta(days=7)).isoformat(),
                        "period_end": now.date().isoformat(),
                    },
                ),
            ]
            for url, body in blocked:
                res = await client.post(url, json=body, headers=headers)
                assert res.status_code == status.HTTP_403_FORBIDDEN, (url, res.text)
                assert res.json()["code"] == "USER_RESTRICTED", url
            res = await client.get("/api/v1/dashboard", headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN

            # 정보주체 권리: 열람(GET)
            res = await client.get("/api/v1/users/me", headers=headers)
            assert res.status_code == status.HTTP_200_OK and res.json()["status"] == "RESTRICTED"
            res = await client.get("/api/v1/checkups", headers=headers)
            assert res.status_code == status.HTTP_200_OK
            assert res.json()["total"] == 1
            res = await client.get("/api/v1/blood-pressure-logs", headers=headers)
            assert res.status_code == status.HTTP_200_OK
            assert len(res.json()["items"]) == 1

            # 정정(PATCH)
            res = await client.patch(f"/api/v1/health-logs/{hl.id}", json={"weight": 57.5}, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text

            # 삭제(DELETE)
            res = await client.delete(f"/api/v1/blood-pressure-logs/{bp.id}", headers=headers)
            assert res.status_code == status.HTTP_204_NO_CONTENT
            res = await client.delete(f"/api/v1/checkups/{checkup.id}", headers=headers)
            assert res.status_code == status.HTTP_204_NO_CONTENT

            # 동의 철회는 허용, 재동의는 USER_RESTRICTED
            withdraw = {"consents": [{"consent_type": "HEALTH_DATA", "document_version": "v3.0", "agreed": False}]}
            res = await client.post("/api/v1/consents", json=withdraw, headers=headers)
            assert res.status_code == status.HTTP_201_CREATED, res.text
            agree = {"consents": [{"consent_type": "HEALTH_DATA", "document_version": "v3.0", "agreed": True}]}
            res = await client.post("/api/v1/consents", json=agree, headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN
            assert res.json()["code"] == "USER_RESTRICTED"

    async def test_adult_correction_restores_active_and_future_date_rejected(self):
        async with _client() as client:
            user, headers, _ = await _signup_login(client, "minor_fix@example.com")
            await client.patch("/api/v1/users/me", json={"birth_date": _minor_birth_date()}, headers=headers)
            res = await client.patch("/api/v1/users/me", json={"birth_date": "1976-05-14"}, headers=headers)
            assert res.json()["status"] == "ACTIVE"
            assert res.json()["restriction_notice"] is None
            future = (datetime.now(config.TIMEZONE).date() + timedelta(days=1)).isoformat()
            res = await client.patch("/api/v1/users/me", json={"birth_date": future}, headers=headers)
            assert res.status_code == status.HTTP_400_BAD_REQUEST
            assert res.json()["code"] == "VALIDATION_ERROR"
            res = await client.patch("/api/v1/users/me", json={}, headers=headers)
            assert res.status_code == status.HTTP_400_BAD_REQUEST

    async def test_restricted_user_can_withdraw(self):
        async with _client() as client:
            _, headers, _ = await _signup_login(client, "minor_bye@example.com")
            await client.patch("/api/v1/users/me", json={"birth_date": _minor_birth_date()}, headers=headers)
            res = await client.request("DELETE", "/api/v1/users/me", json={"password": PASSWORD}, headers=headers)
            assert res.status_code == status.HTTP_204_NO_CONTENT


class TestWithdrawal(TestCase):
    async def test_withdraw_purges_data_and_blocks_tokens(self):
        email = "bye@example.com"
        async with _client() as client:
            user, headers, refresh = await _signup_login(client, email)
            await _seed_records(user)
            await Questionnaire.create(user=user, is_completed=True, completed_at=datetime.now(config.TIMEZONE))
            await NotificationSetting.create(user=user, ntf_type=NotificationType.CHECKUP, ntf_enabled=True)
            await SleepLog.create(user=user, log_date=date.today())
            await MrsLog.create(user=user, recorded_at=datetime.now(config.TIMEZONE))
            await UserCategory.create(user=user, category=ChallengeCategory.DIET)

            res = await client.request(
                "DELETE", "/api/v1/users/me", json={"password": PASSWORD, "refresh_token": refresh}, headers=headers
            )
            assert res.status_code == status.HTTP_204_NO_CONTENT, res.text
            assert res.content == b""
            assert 'refresh_token=""' in res.headers.get("set-cookie", "")

            withdrawn = await User.get(id=user.id)
            assert withdrawn.status == UserStatus.WITHDRAWN
            assert withdrawn.withdrawn_at is not None
            assert withdrawn.email != email  # 이메일 익명화 → 같은 이메일로 다시 가입 가능
            for model in (
                CheckupRecord,
                BloodPressureLog,
                HealthLog,
                SleepLog,
                MrsLog,
                UserCategory,
                Questionnaire,
                Consent,
                NotificationSetting,
            ):
                assert await model.filter(user_id=user.id).count() == 0, model.__name__

            # 남은 access 토큰 → 401 ACCOUNT_NOT_FOUND
            res = await client.get("/api/v1/users/me", headers=headers)
            assert res.status_code == status.HTTP_401_UNAUTHORIZED
            assert res.json()["code"] == "ACCOUNT_NOT_FOUND"
            res = await client.request("DELETE", "/api/v1/users/me", json={"password": PASSWORD}, headers=headers)
            assert res.status_code == status.HTTP_401_UNAUTHORIZED
            # 남은 refresh 토큰 → 재발급 거절
            client.cookies["refresh_token"] = refresh
            res = await client.get("/api/v1/auth/token/refresh")
            assert res.status_code == status.HTTP_401_UNAUTHORIZED
            assert res.json()["code"] == "ACCOUNT_NOT_FOUND"
            client.cookies.clear()
            # 예전 이메일·비밀번호로 로그인 불가, 같은 이메일로 새로 가입 가능
            res = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
            assert res.status_code == status.HTTP_400_BAD_REQUEST
            res = await client.post(
                "/api/v1/auth/signup",
                json={"email": email, "password": PASSWORD, "sex": "FEMALE", "birth_date": "1975-03-03"},
            )
            assert res.status_code == status.HTTP_201_CREATED

    async def test_withdraw_requires_correct_password(self):
        async with _client() as client:
            user, headers, _ = await _signup_login(client, "bye_pw@example.com")
            res = await client.request("DELETE", "/api/v1/users/me", json={}, headers=headers)
            assert res.status_code == status.HTTP_400_BAD_REQUEST
            assert res.json()["code"] == "VALIDATION_ERROR"
            res = await client.request("DELETE", "/api/v1/users/me", json={"password": "Wrong123!"}, headers=headers)
            assert res.status_code == status.HTTP_401_UNAUTHORIZED
            assert res.json()["code"] == "UNAUTHORIZED"
            assert (await User.get(id=user.id)).status == UserStatus.ACTIVE
