from typing import Any

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.health_logs import BloodPressureLog, SafetyAlert
from app.models.users import User
from app.services.bp_safety import get_bp_hold
from app.tests.health_log_apis.helpers import iso_days_ago, kst_now, signup_login

BASE = "http://test"
URL = "/api/v1/blood-pressure-logs"


def bp(sbp: int, dbp: int, timing: str = "JUST_NOW", **kw: Any) -> dict[str, Any]:
    measured = {"JUST_NOW": kst_now().isoformat(), "TODAY": kst_now().isoformat()}.get(timing)
    if measured is None:
        measured = iso_days_ago(1 if timing == "ONE_TWO_DAYS_AGO" else 5)
    return {
        "measured_at": measured,
        "pressure_systolic": sbp,
        "pressure_diastolic": dbp,
        "measure_timing": timing,
        **kw,
    }


class TestBloodPressureApis(TestCase):
    async def test_normal_create_list_patch_delete(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_crud@example.com")
            r = await client.post(URL, json=bp(126, 82), headers=h)
            assert r.status_code == status.HTTP_201_CREATED, r.text
            body = r.json()
            assert body["safety_alert"] is None
            assert body["safety_hold"]["held"] is False
            bp_id = body["bp_log_id"]

            listed = await client.get(URL, headers=h)
            assert listed.json()["total"] == 1

            p = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 130}, headers=h)
            assert p.status_code == status.HTTP_200_OK, p.text
            assert p.json()["pressure_systolic"] == 130

            d = await client.delete(f"{URL}/{bp_id}", headers=h)
            assert d.status_code == status.HTTP_204_NO_CONTENT
            assert (await client.get(URL, headers=h)).json()["total"] == 0

    async def test_validation_rules(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_valid@example.com")
            reject = await client.post(URL, json=bp(301, 80), headers=h)
            assert reject.status_code == status.HTTP_400_BAD_REQUEST
            swapped = await client.post(URL, json=bp(80, 120), headers=h)
            assert swapped.status_code == status.HTTP_400_BAD_REQUEST
            confirm = await client.post(URL, json=bp(260, 100), headers=h)
            assert confirm.status_code == status.HTTP_400_BAD_REQUEST
            assert confirm.json()["code"] == "CONFIRM_REQUIRED"
            ok = await client.post(URL, json=bp(260, 100, confirm_extreme_value=True), headers=h)
            assert ok.status_code == status.HTTP_201_CREATED
            low_pp = await client.post(URL, json=bp(105, 98), headers=h)
            assert low_pp.status_code == status.HTTP_201_CREATED
            assert "LOW_PULSE_PRESSURE" in low_pp.json()["warnings"]
            mismatch = await client.post(URL, json={**bp(120, 80), "measured_at": iso_days_ago(5)}, headers=h)
            assert mismatch.status_code == status.HTTP_400_BAD_REQUEST
            old = await client.post(
                URL, json={**bp(120, 80, "THREE_PLUS_DAYS_AGO"), "measured_at": iso_days_ago(400)}, headers=h
            )
            assert old.status_code == status.HTTP_400_BAD_REQUEST

    async def test_high_bp_hold_persists_until_normal_just_now(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_high@example.com")
            user = await User.get(email="bp_high@example.com")
            r = await client.post(URL, json=bp(182, 122), headers=h)
            assert r.status_code == status.HTTP_201_CREATED
            alert = r.json()["safety_alert"]
            assert alert["alert_type"] == "REMEASURE"
            assert alert["reason_code"] == "BP_HIGH_180_120"
            assert alert["restricts_challenge"] is True
            assert r.json()["safety_hold"] == {**r.json()["safety_hold"], "held": True, "reason": "HIGH"}

            # 오늘 잰 정상 값은 해제하지 않는다
            await client.post(URL, json=bp(120, 80, "TODAY"), headers=h)
            assert (await get_bp_hold(user.id))["held"] is True
            # 3일 이상 전 값은 기록만
            r3 = await client.post(URL, json=bp(200, 100, "THREE_PLUS_DAYS_AGO"), headers=h)
            assert r3.json()["safety_alert"] is None
            # 재측정도 높으면 의료진 연락
            again = await client.post(URL, json=bp(185, 100, is_remeasure=True), headers=h)
            assert again.json()["safety_alert"]["alert_type"] == "CONTACT_CLINICIAN"

            hold = await client.get("/api/v1/safety/hold", headers=h)
            assert hold.json()["held"] is True and hold.json()["hold_physical_challenges"] is True

            released = await client.post(URL, json=bp(125, 80, is_remeasure=True), headers=h)
            assert released.json()["hold_released"] is True
            assert released.json()["safety_hold"]["held"] is False
        assert (await get_bp_hold(user.id))["held"] is False
        cleared = await SafetyAlert.filter(user_id=user.id, cleared_reason="REMEASURE_NORMAL").count()
        assert cleared == 2

    async def test_past_abnormal_holds_and_low_bp(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_low@example.com")
            user = await User.get(email="bp_low@example.com")
            r = await client.post(URL, json=bp(85, 55, "ONE_TWO_DAYS_AGO"), headers=h)
            assert r.json()["safety_alert"]["alert_type"] == "REMEASURE"
            assert r.json()["safety_alert"]["template_code"] == "MSG-083"
            hold = await get_bp_hold(user.id)
            assert hold["held"] is True and hold["reason"] == "LOW"
            visit = await client.post(URL, json=bp(85, 55, is_remeasure=True, low_bp_symptom=True), headers=h)
            assert visit.json()["safety_alert"]["alert_type"] == "CLINIC_VISIT"
            # 정상 구간은 구간별 증상 문진을 생략한다 — 보낸 저혈압 증상 답은 무시하고 해제 (12/10 구조 변경)
            released = await client.post(URL, json=bp(120, 80, low_bp_symptom=True), headers=h)
            assert released.json()["safety_hold"]["held"] is False

    async def test_symptoms_only_count_in_matching_bp_range(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_range@example.com")
            # 정상 혈압 + 고혈압 증상(갑자기 심해짐) → 문진 대상 아님, 119 아님
            ok = await client.post(URL, json=bp(130, 85, high_bp_symptom=True, high_bp_symptom_acute=True), headers=h)
            assert ok.json()["safety_alert"] is None
            # 고혈압 구간 + 저혈압 증상 → 무시, 재측정 안내만
            high = await client.post(URL, json=bp(185, 100, low_bp_symptom=True, low_bp_symptom_acute=True), headers=h)
            assert high.json()["safety_alert"]["alert_type"] == "REMEASURE"
            # 저혈압 구간 + 저혈압 급성 증상 → 119
            low = await client.post(URL, json=bp(85, 55, low_bp_symptom=True, low_bp_symptom_acute=True), headers=h)
            assert low.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            # 공통 응급 플래그는 구간과 무관하게 119
            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            flag = await client.post(URL, json=bp(125, 80, has_emergency_symptom=True), headers=h)
            assert flag.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"

    async def test_emergency_saves_and_only_clinician_confirm_clears(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_emerg@example.com")
            user = await User.get(email="bp_emerg@example.com")
            r = await client.post(URL, json=bp(182, 122, high_bp_symptom=True), headers=h)
            assert r.status_code == status.HTTP_201_CREATED  # 증상과 관계없이 저장
            assert r.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            assert r.json()["safety_hold"]["hold_all_challenges"] is True

            # 방금 잰 정상 값으로는 응급 제한이 풀리지 않는다
            normal = await client.post(URL, json=bp(120, 80), headers=h)
            assert normal.json()["safety_hold"]["reason"] == "EMERGENCY"

            bad = await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": False}, headers=h)
            assert bad.status_code == 400  # confirmed는 true만 허용
            ok = await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            assert ok.status_code == status.HTTP_200_OK
            assert ok.json()["held"] is False and ok.json()["cleared_count"] >= 1
        assert await BloodPressureLog.filter(user_id=user.id).count() == 2

    async def test_emergency_flag_wins_even_for_old_or_rejected_values(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_flag@example.com")
            user = await User.get(email="bp_flag@example.com")
            old = await client.post(URL, json=bp(120, 80, "THREE_PLUS_DAYS_AGO", has_emergency_symptom=True), headers=h)
            assert old.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)

            # 입력 거부돼도 119 안내는 막지 않는다 (NFR-103)
            rejected = await client.post(URL, json=bp(320, 130, high_bp_symptom=True), headers=h)
            assert rejected.status_code == status.HTTP_400_BAD_REQUEST
            assert rejected.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
        assert (await get_bp_hold(user.id))["reason"] == "EMERGENCY"

    async def test_consent_and_ownership(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            nc = await signup_login(client, "bp_nc@example.com", consent=False)
            r = await client.post(URL, json=bp(120, 80), headers=nc)
            assert r.status_code == status.HTTP_403_FORBIDDEN
            owner = await signup_login(client, "bp_owner@example.com")
            other = await signup_login(client, "bp_other@example.com")
            bp_id = (await client.post(URL, json=bp(120, 80), headers=owner)).json()["bp_log_id"]
            p = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 130}, headers=other)
            d = await client.delete(f"{URL}/{bp_id}", headers=other)
        assert p.status_code == status.HTTP_404_NOT_FOUND
        assert d.status_code == status.HTTP_404_NOT_FOUND


class TestSafetyGuideAndPendingApis(TestCase):
    async def test_guide_without_auth(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            r = await client.get("/api/v1/safety/guides/EMERGENCY_119")
            assert r.status_code == status.HTTP_200_OK
            assert r.json()["primary_action"]["value"] == "119"
            low = await client.get("/api/v1/safety/guides/REMEASURE", params={"reason_code": "BP_LOW_90_60"})
            assert low.json()["template_code"] == "MSG-080"
            missing = await client.get("/api/v1/safety/guides/UNKNOWN")
            assert missing.status_code == status.HTTP_404_NOT_FOUND

    async def test_sleep_and_symptom_pending(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "pending@example.com")
            for method, path in (("post", "/api/v1/sleep-logs"), ("get", "/api/v1/symptom-logs")):
                r = await client.request(method.upper(), path, headers=h)
                assert r.status_code == status.HTTP_501_NOT_IMPLEMENTED
