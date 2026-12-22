from datetime import timedelta

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.assessments import Questionnaire, RecordChangeLog
from app.models.users import User, UserStatus
from app.tests.health_log_apis.helpers import kst_now, signup_login

BASE = "http://test"


def today() -> str:
    return kst_now().date().isoformat()


class TestHealthLogApis(TestCase):
    async def test_create_list_update_delete(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_crud@example.com")
            created = await client.post(
                "/api/v1/health-logs", json={"log_date": today(), "weight": 57.8, "waist_size": 80.5}, headers=headers
            )
            assert created.status_code == status.HTTP_201_CREATED, created.text
            body = created.json()
            assert body["weight"] == 57.8 and body["waist_size"] == 80.5
            log_id = body["health_log_id"]

            listed = await client.get("/api/v1/health-logs", headers=headers)
            assert listed.status_code == status.HTTP_200_OK
            assert listed.json()["total"] == 1

            patched = await client.patch(f"/api/v1/health-logs/{log_id}", json={"waist_size": 80.0}, headers=headers)
            assert patched.status_code == status.HTTP_200_OK, patched.text
            assert patched.json()["waist_size"] == 80.0
            assert patched.json()["weight"] == 57.8

            deleted = await client.delete(f"/api/v1/health-logs/{log_id}", headers=headers)
            assert deleted.status_code == status.HTTP_204_NO_CONTENT
            listed = await client.get("/api/v1/health-logs", headers=headers)
            assert listed.json()["total"] == 0
        logs = await RecordChangeLog.filter(record_table="health_logs", record_id=log_id).order_by("id")
        assert [x.change_type for x in logs] == ["UPDATE", "DELETE"]
        assert logs[0].changed_fields == "waist_size"

    async def test_range_reject_confirm_and_decimals(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_range@example.com")
            reject = await client.post(
                "/api/v1/health-logs", json={"log_date": today(), "weight": 19.9}, headers=headers
            )
            assert reject.status_code == status.HTTP_400_BAD_REQUEST
            assert reject.json()["code"] == "VALIDATION_ERROR"

            two_dec = await client.post(
                "/api/v1/health-logs", json={"log_date": today(), "weight": 57.85}, headers=headers
            )
            assert two_dec.status_code == status.HTTP_400_BAD_REQUEST

            confirm = await client.post(
                "/api/v1/health-logs", json={"log_date": today(), "waist_size": 50}, headers=headers
            )
            assert confirm.status_code == status.HTTP_400_BAD_REQUEST
            assert confirm.json()["code"] == "CONFIRM_REQUIRED"
            ok = await client.post(
                "/api/v1/health-logs",
                json={"log_date": today(), "waist_size": 50, "confirm_extreme_value": True},
                headers=headers,
            )
            assert ok.status_code == status.HTTP_201_CREATED

            empty = await client.post("/api/v1/health-logs", json={"log_date": today()}, headers=headers)
            assert empty.status_code == status.HTTP_400_BAD_REQUEST

    async def test_date_limits(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_date@example.com")
            future = (kst_now().date() + timedelta(days=1)).isoformat()
            old = (kst_now().date() - timedelta(days=366)).isoformat()
            r1 = await client.post("/api/v1/health-logs", json={"log_date": future, "weight": 60}, headers=headers)
            r2 = await client.post("/api/v1/health-logs", json={"log_date": old, "weight": 60}, headers=headers)
        assert r1.status_code == status.HTTP_400_BAD_REQUEST
        assert r2.status_code == status.HTTP_400_BAD_REQUEST

    async def test_height_cross_check(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_height@example.com")
            user = await User.get(email="hl_height@example.com")
            await Questionnaire.create(user=user, height=150.0)
            # 허리둘레 125cm > 키 150 × 0.8 = 120 → 일반 범위여도 재확인
            r = await client.post("/api/v1/health-logs", json={"log_date": today(), "waist_size": 125}, headers=headers)
            assert r.status_code == status.HTTP_400_BAD_REQUEST
            assert r.json()["code"] == "CONFIRM_REQUIRED"
            assert "WAIST_HEIGHT_CROSS_CHECK" in r.json()["warnings"]

    async def test_consent_required_and_ownership(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            no_consent = await signup_login(client, "hl_noconsent@example.com", consent=False)
            r = await client.post("/api/v1/health-logs", json={"log_date": today(), "weight": 60}, headers=no_consent)
            assert r.status_code == status.HTTP_403_FORBIDDEN
            assert r.json()["code"] == "CONSENT_REQUIRED"

            owner = await signup_login(client, "hl_owner@example.com")
            other = await signup_login(client, "hl_other@example.com")
            created = await client.post("/api/v1/health-logs", json={"log_date": today(), "weight": 60}, headers=owner)
            log_id = created.json()["health_log_id"]
            patch = await client.patch(f"/api/v1/health-logs/{log_id}", json={"weight": 61}, headers=other)
            delete = await client.delete(f"/api/v1/health-logs/{log_id}", headers=other)
            listed = await client.get("/api/v1/health-logs", headers=other)
        assert patch.status_code == status.HTTP_404_NOT_FOUND
        assert delete.status_code == status.HTTP_404_NOT_FOUND
        assert listed.json()["total"] == 0

    async def test_log_date_correction_without_period_limit(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_fixdate@example.com")
            log_id = (
                await client.post("/api/v1/health-logs", json={"log_date": today(), "weight": 60}, headers=headers)
            ).json()["health_log_id"]
            old = (kst_now().date() - timedelta(days=400)).isoformat()
            future = (kst_now().date() + timedelta(days=1)).isoformat()
            fixed = await client.patch(f"/api/v1/health-logs/{log_id}", json={"log_date": old}, headers=headers)
            bad = await client.patch(f"/api/v1/health-logs/{log_id}", json={"log_date": future}, headers=headers)
        assert fixed.status_code == status.HTTP_200_OK, fixed.text
        assert fixed.json()["log_date"] == old  # 기존 기록 정정은 기간 제한 없음 (§3.6, REQ-LOG-005)
        assert bad.status_code == status.HTTP_400_BAD_REQUEST
        log = await RecordChangeLog.get(record_table="health_logs", record_id=log_id)
        assert log.changed_fields == "log_date"

    async def test_restricted_user_can_correct_and_delete(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_restricted@example.com")
            log_id = (
                await client.post("/api/v1/health-logs", json={"log_date": today(), "weight": 60}, headers=headers)
            ).json()["health_log_id"]
            await User.filter(email="hl_restricted@example.com").update(status=UserStatus.RESTRICTED)
            new = await client.post("/api/v1/health-logs", json={"log_date": today(), "weight": 61}, headers=headers)
            listed = await client.get("/api/v1/health-logs", headers=headers)
            patched = await client.patch(f"/api/v1/health-logs/{log_id}", json={"weight": 62}, headers=headers)
            deleted = await client.delete(f"/api/v1/health-logs/{log_id}", headers=headers)
        assert new.status_code == status.HTTP_403_FORBIDDEN
        assert listed.status_code == status.HTTP_200_OK and listed.json()["total"] == 1
        assert patched.status_code == status.HTTP_200_OK, patched.text
        assert deleted.status_code == status.HTTP_204_NO_CONTENT

    async def test_list_pagination(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            headers = await signup_login(client, "hl_page@example.com")
            ids = []
            for days in (0, 1, 2):
                d = (kst_now().date() - timedelta(days=days)).isoformat()
                r = await client.post("/api/v1/health-logs", json={"log_date": d, "weight": 60 + days}, headers=headers)
                ids.append(r.json()["health_log_id"])
            first = (await client.get("/api/v1/health-logs", params={"page": 1, "size": 2}, headers=headers)).json()
            second = (await client.get("/api/v1/health-logs", params={"page": 2, "size": 2}, headers=headers)).json()
        assert first["total"] == 3 and first["page"] == 1 and first["size"] == 2
        assert [i["health_log_id"] for i in first["items"]] == ids[:2]  # 최근 측정일순
        assert [i["health_log_id"] for i in second["items"]] == ids[2:]

    async def test_unauthorized(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            r = await client.get("/api/v1/health-logs")
        assert r.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
