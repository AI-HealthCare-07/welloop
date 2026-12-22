import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.assessments import CheckupInputSource, CheckupRecord
from app.models.health_logs import BloodPressureLog, BpMeasureTiming, HealthLog
from app.services.engagement_consent import today_kst, week_start_of
from app.tests.engagement_apis.helpers import give_health_consent, signup_and_login

BASE = "http://test"


async def add_ldl(user: Any, months_ago: int, ldl: int) -> None:
    await CheckupRecord.create(
        user=user,
        checkup_date=today_kst() - relativedelta(months=months_ago),
        ldl_cholesterol=ldl,
        input_source=CheckupInputSource.DIRECT,
        confirmed_at=datetime.now(config.TIMEZONE),
    )


async def add_bp(user: Any, day_offset_from_last_monday: int, sbp: int, dbp: int, hour: int = 8) -> None:
    last_monday = week_start_of(today_kst()) - timedelta(days=7)
    day = last_monday + timedelta(days=day_offset_from_last_monday)
    await BloodPressureLog.create(
        user=user,
        measured_at=datetime.combine(day, time(hour, 0), tzinfo=config.TIMEZONE),
        pressure_systolic=sbp,
        pressure_diastolic=dbp,
        measure_timing=BpMeasureTiming.JUST_NOW,
    )


class TestDashboardApi(TestCase):
    async def test_requires_consent(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "dash1@example.com")
            response = await client.get("/api/v1/dashboard", headers=headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["code"] == "CONSENT_REQUIRED"

    async def test_invalid_period(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "dash2@example.com")
            await give_health_consent(user)
            response = await client.get("/api/v1/dashboard", params={"period": "2w"}, headers=headers)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    async def test_empty_states_are_null_not_zero(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "dash3@example.com")
            await give_health_consent(user)
            response = await client.get("/api/v1/dashboard", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["current_determination"] is None
        assert body["latest_prediction"] is None
        assert body["lipid_checkup_trends"]["has_records"] is False
        assert body["lipid_checkup_trends"]["latest"] is None
        assert body["lipid_checkup_trends"]["latest_change_from_previous"] is None
        assert body["health_metric_trends"]["home_bp_weekly_avg"]["has_records"] is False
        assert body["health_metric_trends"]["waist_size_trends"]["waist_change_cm"] is None
        assert body["challenge_achievement_trends"]["has_records"] is False

    async def test_trends(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "dash4@example.com")
            await give_health_consent(user)
            await add_ldl(user, 14, 150)
            await add_ldl(user, 2, 138)
            # 잰 날 5일, 그 주 첫날(120/80)은 평균에서 빼고 같은 날 두 번 잰 값(1일 차)은 모두 넣는다 (설계서 8장 G9)
            for offset, sbp, dbp, hour in (
                (0, 120, 80, 8),
                (1, 124, 78, 8),
                (1, 130, 82, 21),
                (2, 128, 82, 8),
                (3, 122, 80, 8),
                (4, 126, 78, 8),
            ):
                await add_bp(user, offset, sbp, dbp, hour)
            await HealthLog.create(user=user, log_date=today_kst() - timedelta(days=20), waist_size=Decimal("84.0"))
            await HealthLog.create(user=user, log_date=today_kst() - timedelta(days=1), weight=Decimal("60.2"))
            await HealthLog.create(user=user, log_date=today_kst(), waist_size=Decimal("82.5"))
            response = await client.get("/api/v1/dashboard", params={"period": "3m"}, headers=headers)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        lipid = body["lipid_checkup_trends"]
        assert [p["ldl_cholesterol"] for p in lipid["points"]] == [150, 138]
        assert lipid["latest_change_from_previous"] == -12
        bp = body["health_metric_trends"]["home_bp_weekly_avg"]
        assert len(bp["points"]) == 1
        assert bp["min_measured_days"] == 5
        assert bp["points"][0]["measured_days"] == 5
        assert bp["points"][0]["first_day_excluded"] is True
        assert bp["points"][0]["avg_systolic"] == 126.0
        assert bp["points"][0]["avg_diastolic"] == 80.0
        waist = body["health_metric_trends"]["waist_size_trends"]
        assert waist["reference_line_cm"] == 85.0
        assert waist["waist_change_cm"] == -1.5
        weight_only = [p for p in waist["points"] if p["weight"] is not None][0]
        assert weight_only["waist_size"] is None  # 미측정은 0이 아니라 null

    async def test_bp_week_with_four_days_has_no_average(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "dash5@example.com")
            await give_health_consent(user)
            for offset in range(4):  # 4일은 하루에 여러 번 재도 평균을 내지 않는다
                await add_bp(user, offset, 120, 80)
                await add_bp(user, offset, 122, 80, hour=21)
            response = await client.get("/api/v1/dashboard", headers=headers)
        bp = response.json()["health_metric_trends"]["home_bp_weekly_avg"]
        assert bp["has_records"] is True
        assert bp["points"] == []


class TestReportApis(TestCase):
    def _body(self, **overrides: Any) -> dict[str, Any]:
        today = today_kst()
        body: dict[str, Any] = {
            "period_start": (today - relativedelta(months=3)).isoformat(),
            "period_end": today.isoformat(),
            "include_sections": ["LIPID_CHECKUPS", "HEALTH_METRICS", "MENOPAUSE_SYMPTOMS", "MEDICATIONS"],
        }
        body.update(overrides)
        return body

    async def test_create_requires_consent(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "rpt1@example.com")
            response = await client.post("/api/v1/reports", json=self._body(), headers=headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["code"] == "CONSENT_REQUIRED"

    async def test_create_rejects_empty_period_and_bad_dates(self):
        today = today_kst()
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "rpt2@example.com")
            await give_health_consent(user)
            empty = await client.post("/api/v1/reports", json=self._body(), headers=headers)
            future = await client.post(
                "/api/v1/reports",
                json=self._body(period_end=(today + timedelta(days=1)).isoformat()),
                headers=headers,
            )
            reversed_ = await client.post(
                "/api/v1/reports",
                json=self._body(period_start=today.isoformat(), period_end=(today - timedelta(days=5)).isoformat()),
                headers=headers,
            )
        for response in (empty, future, reversed_):
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert response.json()["code"] == "VALIDATION_ERROR"

    async def test_report_lifecycle(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "rpt3@example.com")
            _, other_headers = await signup_and_login(client, "rpt3_other@example.com")
            await give_health_consent(user)
            await add_ldl(user, 1, 136)
            await add_bp(user, 0, 126, 81)

            created = await client.post("/api/v1/reports", json=self._body(), headers=headers)
            assert created.status_code == status.HTTP_201_CREATED
            report = created.json()
            report_id = report["report_id"]

            listed = await client.get("/api/v1/reports", headers=headers)
            detail = await client.get(f"/api/v1/reports/{report_id}", headers=headers)
            others = await client.get(f"/api/v1/reports/{report_id}", headers=other_headers)
            pdf = await client.get(f"/api/v1/reports/{report_id}/pdf", headers=headers)
            other_delete = await client.delete(f"/api/v1/reports/{report_id}", headers=other_headers)
            deleted = await client.delete(f"/api/v1/reports/{report_id}", headers=headers)
            after = await client.get(f"/api/v1/reports/{report_id}", headers=headers)

        assert report["recorded_sections"] == ["LIPID_CHECKUPS", "HEALTH_METRICS"]
        assert report["unrecorded_sections"] == ["MENOPAUSE_SYMPTOMS", "MEDICATIONS"]
        assert report["is_partial_report"] is True
        assert report["unrecorded_label"] == "미입력"
        assert report["summary"]["lipid_summary"]["ldl_cholesterol"] == 136
        assert report["summary"]["body_composition_summary"] is None
        assert report["summary"]["medication_summary"] is None
        dumped = json.dumps(report)
        assert "probability" not in dumped and "prediction" not in dumped  # REQ-PRED-013

        assert listed.json()["total"] == 1
        assert detail.status_code == status.HTTP_200_OK
        assert detail.json()["summary"]["home_bp_summary"]["measured_days"] == 1
        assert others.status_code == status.HTTP_404_NOT_FOUND
        assert pdf.status_code == status.HTTP_501_NOT_IMPLEMENTED
        assert other_delete.status_code == status.HTTP_404_NOT_FOUND
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert after.status_code == status.HTTP_404_NOT_FOUND

    async def test_list_allowed_without_consent(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "rpt4@example.com")
            response = await client.get("/api/v1/reports", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["items"] == []


class TestCategoryApis(TestCase):
    async def test_categories_not_ready(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "cat1@example.com")
            response = await client.get("/api/v1/users/me/categories", headers=headers)
        assert response.status_code == status.HTTP_501_NOT_IMPLEMENTED
