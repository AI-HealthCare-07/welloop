from datetime import datetime, timedelta
from typing import Any

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.health_logs import BloodPressureLog, BpMeasureTiming, SafetyAlert
from app.models.users import User, UserStatus
from app.services.bp_safety import BpSymptoms, bp_band, evaluate_bp_safety, get_bp_hold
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

    async def test_past_values_do_not_hold_and_low_bp(self):
        """오늘·1~2일 전 값은 기록만, 제한은 '방금' 값으로만. 비응급 제한은 다시 잰 값으로만 푼다 (SR-035, #275 후속)."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_low@example.com")
            user = await User.get(email="bp_low@example.com")
            past = await client.post(URL, json=bp(85, 55, "ONE_TWO_DAYS_AGO"), headers=h)
            assert past.json()["safety_alert"] is None
            assert "'지금 쟀어요'" in past.json()["notice"]
            assert (await get_bp_hold(user.id))["held"] is False

            first = await client.post(URL, json=bp(85, 55), headers=h)
            assert first.json()["safety_alert"]["alert_type"] == "REMEASURE"
            assert first.json()["safety_alert"]["reason_code"] == "BP_LOW_90_60"
            assert (await get_bp_hold(user.id))["reason"] == "LOW"
            visit = await client.post(URL, json=bp(85, 55, is_remeasure=True, low_bp_symptom=False), headers=h)
            assert visit.json()["safety_alert"]["alert_type"] == "CLINIC_VISIT"
            # 처음 잰 값(재측정 아님)은 정상이어도 풀지 않는다
            not_released = await client.post(URL, json=bp(120, 80, low_bp_symptom=True), headers=h)
            assert not_released.json()["hold_released"] is False
            assert not_released.json()["safety_hold"]["held"] is True
            released = await client.post(URL, json=bp(120, 80, is_remeasure=True), headers=h)
            assert released.json()["hold_released"] is True
            assert released.json()["safety_hold"]["held"] is False

    async def test_low_bp_symptom_on_remeasure_is_119(self):
        """다시 재도 저혈압이고 저혈압 관련 증상이 하나라도 있으면 119 (SR-035, 추가 문진 없음)."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_low119@example.com")
            await client.post(URL, json=bp(85, 55), headers=h)
            r = await client.post(URL, json=bp(86, 56, is_remeasure=True, low_bp_symptom=True), headers=h)
            assert r.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            assert r.json()["safety_hold"]["reason"] == "EMERGENCY"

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

    async def test_emergency_symptom_holds_without_saving_a_log(self):
        url = "/api/v1/safety/emergency-symptom"
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_symptom@example.com")
            user = await User.get(email="bp_symptom@example.com")
            r = await client.post(url, json={"source": "EXERCISE_LOG"}, headers=h)
            assert r.status_code == status.HTTP_200_OK, r.text
            assert r.json()["reason"] == "EMERGENCY" and r.json()["hold_physical_challenges"] is True
            # 두 번 알려도 제한은 하나, 정상 혈압으로는 풀리지 않는다
            await client.post(url, json={"source": "BP_LOG"}, headers=h)
            assert await SafetyAlert.filter(user_id=user.id).count() == 1
            normal = await client.post(URL, json=bp(120, 80, is_remeasure=True), headers=h)
            assert normal.json()["safety_hold"]["reason"] == "EMERGENCY"
            ok = await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            assert ok.json()["held"] is False

            nc = await signup_login(client, "bp_symptom_nc@example.com", consent=False)
            denied = await client.post(url, json={"source": "BP_LOG"}, headers=nc)
            assert denied.status_code == status.HTTP_403_FORBIDDEN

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


async def backdate(bp_id: int, days: int) -> datetime:
    """기록을 days일 전 정오에 넣은 것처럼 생성·측정 일시를 옮기고 그 일시(KST)를 돌려준다 (DB는 KST naive)."""
    at = (kst_now() - timedelta(days=days)).replace(hour=12, minute=0, second=0, microsecond=0)
    await BloodPressureLog.filter(id=bp_id).update(
        created_at=at.replace(tzinfo=None), measured_at=at.replace(tzinfo=None)
    )
    return at


class TestBloodPressureCorrection(TestCase):
    """기존 기록 정정 (REQ-LOG-005): 기간 제한 없음, 시점 분류는 생성일 기준, 정정만으로 안전 제한 불변 (SR-035)."""

    async def test_old_just_now_record_value_correction(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_old@example.com")
            bp_id = (await client.post(URL, json=bp(126, 82), headers=h)).json()["bp_log_id"]
            await backdate(bp_id, 10)
            p = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 128}, headers=h)
            assert p.status_code == status.HTTP_200_OK, p.text
            assert p.json()["pressure_systolic"] == 128
            assert p.json()["measure_timing"] == "JUST_NOW"  # 기록한 때 기준 분류 유지
            assert p.json()["safety_alert"] is None
            assert "지금 상태를 판단하지 않아요" in p.json()["notice"]
            # 오타 재확인 범위는 정정에서도 그대로 묻는다 (NFR-103)
            confirm = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 260}, headers=h)
            assert confirm.json()["code"] == "CONFIRM_REQUIRED"
            swapped = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 80}, headers=h)
            assert swapped.status_code == status.HTTP_400_BAD_REQUEST

    async def test_measured_at_correction_derives_timing(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_timing@example.com")
            bp_id = (await client.post(URL, json=bp(126, 82), headers=h)).json()["bp_log_id"]
            entry = await backdate(bp_id, 10)  # 10일 전에 '방금'으로 기록

            same_day = await client.patch(
                f"{URL}/{bp_id}", json={"measured_at": (entry - timedelta(minutes=30)).isoformat()}, headers=h
            )
            assert same_day.status_code == status.HTTP_200_OK, same_day.text
            assert same_day.json()["measure_timing"] == "JUST_NOW"

            day_before = await client.patch(
                f"{URL}/{bp_id}", json={"measured_at": (entry - timedelta(days=1)).isoformat()}, headers=h
            )
            assert day_before.json()["measure_timing"] == "ONE_TWO_DAYS_AGO"
            older = await client.patch(
                f"{URL}/{bp_id}", json={"measured_at": (entry - timedelta(days=400)).isoformat()}, headers=h
            )
            assert older.status_code == status.HTTP_200_OK  # 정정은 기간 제한 없음 (§3.6)
            assert older.json()["measure_timing"] == "THREE_PLUS_DAYS_AGO"
            # 기록한 날로 되돌려도 '방금'으로는 바뀌지 않는다
            back = await client.patch(f"{URL}/{bp_id}", json={"measured_at": entry.isoformat()}, headers=h)
            assert back.json()["measure_timing"] == "TODAY"

            to_now = await client.patch(f"{URL}/{bp_id}", json={"measure_timing": "JUST_NOW"}, headers=h)
            assert to_now.status_code == status.HTTP_400_BAD_REQUEST
            mismatch = await client.patch(
                f"{URL}/{bp_id}",
                json={"measured_at": (entry - timedelta(days=5)).isoformat(), "measure_timing": "TODAY"},
                headers=h,
            )
            assert mismatch.status_code == status.HTTP_400_BAD_REQUEST
            after_entry = await client.patch(
                f"{URL}/{bp_id}", json={"measured_at": (entry + timedelta(days=1)).isoformat()}, headers=h
            )
            assert after_entry.status_code == status.HTTP_400_BAD_REQUEST
            future = await client.patch(
                f"{URL}/{bp_id}", json={"measured_at": (kst_now() + timedelta(days=1)).isoformat()}, headers=h
            )
            assert future.status_code == status.HTTP_400_BAD_REQUEST

    async def test_correction_does_not_release_or_create_hold(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_hold@example.com")
            user = await User.get(email="bpc_hold@example.com")
            high = (await client.post(URL, json=bp(182, 122), headers=h)).json()
            assert high["safety_hold"]["held"] is True
            # 최신 '방금' 기록을 정상값으로 고쳐도 재측정이 아니므로 제한은 그대로 (SR-035, 명세 28-3)
            fixed = await client.patch(
                f"{URL}/{high['bp_log_id']}", json={"pressure_systolic": 120, "pressure_diastolic": 80}, headers=h
            )
            assert fixed.status_code == status.HTTP_200_OK, fixed.text
            assert fixed.json()["hold_released"] is False
            assert fixed.json()["safety_hold"]["held"] is True
            assert (await get_bp_hold(user.id))["reason"] == "HIGH"

            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            normal_id = (await client.post(URL, json=bp(120, 80), headers=h)).json()["bp_log_id"]
            alerts_before = await SafetyAlert.filter(user_id=user.id).count()
            # 정상 기록을 매우 높은 값으로 고쳐도 새 제한은 걸지 않고 안내만
            raised = await client.patch(
                f"{URL}/{normal_id}", json={"pressure_systolic": 190, "pressure_diastolic": 100}, headers=h
            )
            assert raised.status_code == status.HTTP_200_OK, raised.text
            assert raised.json()["safety_alert"] is None
            assert raised.json()["safety_hold"]["held"] is False
            assert "기준 밖" in raised.json()["notice"]
            assert await SafetyAlert.filter(user_id=user.id).count() == alerts_before

    async def test_correction_with_emergency_symptom_still_alerts(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_emerg@example.com")
            user = await User.get(email="bpc_emerg@example.com")
            bp_id = (await client.post(URL, json=bp(120, 80), headers=h)).json()["bp_log_id"]
            entry = await backdate(bp_id, 5)
            r = await client.patch(
                f"{URL}/{bp_id}", json={"pressure_systolic": 124, "has_emergency_symptom": True}, headers=h
            )
            assert r.status_code == status.HTTP_200_OK, r.text
            assert r.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            # 정정 입력이 거부돼도 응급 안내는 막지 않는다 (NFR-103)
            rejected = await client.patch(
                f"{URL}/{bp_id}",
                json={"measured_at": (entry + timedelta(days=1)).isoformat(), "has_emergency_symptom": True},
                headers=h,
            )
            assert rejected.status_code == status.HTTP_400_BAD_REQUEST
            assert rejected.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
        assert (await get_bp_hold(user.id))["reason"] == "EMERGENCY"

    async def test_is_remeasure_cannot_be_changed_by_patch(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_remeasure@example.com")
            bp_id = (await client.post(URL, json=bp(126, 82), headers=h)).json()["bp_log_id"]
            changed = await client.patch(f"{URL}/{bp_id}", json={"is_remeasure": True}, headers=h)
            same = await client.patch(f"{URL}/{bp_id}", json={"is_remeasure": False}, headers=h)
        assert changed.status_code == status.HTTP_400_BAD_REQUEST
        assert "is_remeasure" in changed.json()["fields"]
        assert same.status_code == status.HTTP_200_OK, same.text
        assert (await BloodPressureLog.get(id=bp_id)).is_remeasure is False

    async def test_past_just_now_is_not_treated_as_current(self):
        """지난 '방금' 기록 정정 + 고혈압 증상(급성 아님) → 지금 측정이 아니므로 119로 보지 않는다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_pastnow@example.com")
            user = await User.get(email="bpc_pastnow@example.com")
            bp_id = (await client.post(URL, json=bp(182, 122), headers=h)).json()["bp_log_id"]
            await backdate(bp_id, 5)
            r = await client.patch(
                f"{URL}/{bp_id}", json={"pressure_systolic": 185, "high_bp_symptom": True}, headers=h
            )
            assert r.status_code == status.HTTP_200_OK, r.text
            assert r.json()["safety_alert"] is None
            assert (await get_bp_hold(user.id))["reason"] == "HIGH"  # 처음 기록으로 걸린 제한은 그대로
            # 오타 확인으로 거부돼도 지난 '방금'을 지금 측정으로 보아 119를 붙이지 않는다
            confirm = await client.patch(
                f"{URL}/{bp_id}", json={"pressure_systolic": 260, "high_bp_symptom": True}, headers=h
            )
            assert confirm.json()["code"] == "CONFIRM_REQUIRED"
            assert "safety_alert" not in confirm.json()
            # 지금 증상이 새로 생겼거나 갑자기 심해졌다는 답은 그대로 119 (현재 증상)
            acute = await client.patch(
                f"{URL}/{bp_id}",
                json={"pressure_systolic": 186, "high_bp_symptom": True, "high_bp_symptom_acute": True},
                headers=h,
            )
            assert acute.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"

    async def test_rejected_correction_keeps_common_emergency_response(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_reject119@example.com")
            user = await User.get(email="bpc_reject119@example.com")
            bp_id = (await client.post(URL, json=bp(120, 80), headers=h)).json()["bp_log_id"]
            empty = await client.patch(
                f"{URL}/{bp_id}", json={"pressure_systolic": None, "has_emergency_symptom": True}, headers=h
            )
            assert empty.status_code == status.HTTP_400_BAD_REQUEST
            assert empty.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            remeasure = await client.patch(
                f"{URL}/{bp_id}", json={"is_remeasure": True, "has_emergency_symptom": True}, headers=h
            )
            assert remeasure.status_code == status.HTTP_400_BAD_REQUEST
            assert remeasure.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
        assert (await get_bp_hold(user.id))["reason"] == "EMERGENCY"
        assert (await BloodPressureLog.get(id=bp_id)).pressure_systolic == 120

    async def test_pagination_after_date_correction_over_one_page(self):
        """25건(쪽 크기 20)에서 측정일 정정 전후 1·2쪽을 합치면 빠짐·중복 없이 모두 보인다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_pagefix@example.com")
            for days in range(3, 28):
                body = {**bp(120, 80, "THREE_PLUS_DAYS_AGO"), "measured_at": iso_days_ago(days)}
                assert (await client.post(URL, json=body, headers=h)).status_code == status.HTTP_201_CREATED

            async def pages() -> list[int]:
                ids: list[int] = []
                for page in (1, 2):
                    r = (await client.get(URL, params={"page": page, "size": 20}, headers=h)).json()
                    assert r["total"] == 25
                    ids += [i["bp_log_id"] for i in r["items"]]
                return ids

            before = await pages()
            newest, oldest, twenty_first = before[0], before[-1], before[20]
            # 1쪽 맨 앞 기록을 가장 오래된 날로 정정 → 2쪽 맨 끝으로, 21번째 기록은 1쪽으로 당겨진다
            moved = await client.patch(f"{URL}/{newest}", json={"measured_at": iso_days_ago(400)}, headers=h)
            assert moved.status_code == status.HTTP_200_OK, moved.text
            after = await pages()
            assert len(after) == 25 and set(after) == set(before)
            assert after[-1] == newest and twenty_first in after[:20]
            # 2쪽 기록을 가장 최근으로 정정 → 1쪽 맨 앞
            back = await client.patch(f"{URL}/{oldest}", json={"measured_at": iso_days_ago(1)}, headers=h)
            assert back.status_code == status.HTTP_200_OK, back.text
            assert back.json()["measure_timing"] == "ONE_TWO_DAYS_AGO"
            again = await pages()
        assert len(again) == 25 and set(again) == set(before) and again[0] == oldest

    async def test_delete_keeps_hold(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_del@example.com")
            user = await User.get(email="bpc_del@example.com")
            low = (await client.post(URL, json=bp(85, 55), headers=h)).json()
            d = await client.delete(f"{URL}/{low['bp_log_id']}", headers=h)
            assert d.status_code == status.HTTP_204_NO_CONTENT
            hold = await client.get("/api/v1/safety/hold", headers=h)
        assert hold.json()["held"] is True and hold.json()["reason"] == "LOW"
        assert (await get_bp_hold(user.id))["held"] is True

    async def test_restricted_user_can_correct_and_delete(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_restricted@example.com")
            bp_id = (await client.post(URL, json=bp(126, 82), headers=h)).json()["bp_log_id"]
            await User.filter(email="bpc_restricted@example.com").update(status=UserStatus.RESTRICTED)
            new = await client.post(URL, json=bp(120, 80), headers=h)
            listed = await client.get(URL, headers=h)
            p = await client.patch(f"{URL}/{bp_id}", json={"pressure_systolic": 124}, headers=h)
            d = await client.delete(f"{URL}/{bp_id}", headers=h)
        assert new.status_code == status.HTTP_403_FORBIDDEN  # 새 기록은 막고
        assert listed.status_code == status.HTTP_200_OK  # 열람·정정·삭제는 허용 (SR-037)
        assert p.status_code == status.HTTP_200_OK, p.text
        assert d.status_code == status.HTTP_204_NO_CONTENT

    async def test_list_pagination(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bpc_page@example.com")
            ids = []
            for days in (3, 4, 5):
                body = {**bp(120 + days, 80, "THREE_PLUS_DAYS_AGO"), "measured_at": iso_days_ago(days)}
                ids.append((await client.post(URL, json=body, headers=h)).json()["bp_log_id"])
            first = (await client.get(URL, params={"page": 1, "size": 2}, headers=h)).json()
            second = (await client.get(URL, params={"page": 2, "size": 2}, headers=h)).json()
            too_big = await client.get(URL, params={"size": 101}, headers=h)
        assert first["total"] == 3 and first["page"] == 1 and first["size"] == 2
        assert [i["bp_log_id"] for i in first["items"]] == ids[:2]  # 최근 측정순
        assert [i["bp_log_id"] for i in second["items"]] == ids[2:]
        assert too_big.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY)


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

    async def test_symptom_pending(self):
        # 수면 기록(28-5·28-6)은 test_sleep_log_apis.py. MRS 증상만 아직 501 (TBD-032)
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "pending@example.com")
            r = await client.get("/api/v1/symptom-logs", headers=h)
            assert r.status_code == status.HTTP_501_NOT_IMPLEMENTED


class TestBpSafetySr035(TestCase):
    """SR-035 세부 구간 7개·고·저혈압 동시 충족 예외 (프론트 logic/challenges.ts bpBand 와 같은 규칙, #275 후속)."""

    async def test_band_boundaries_match_frontend(self):
        cases = {
            (220, 90): "EXTREME_HIGH",
            (225, 55): "MIXED_EXTREME_HIGH",
            (79, 50): "EXTREME_LOW",
            (181, 90): "VERY_HIGH",
            (170, 121): "VERY_HIGH",
            (190, 55): "VERY_HIGH",  # 매우 높은 혈압이 섞인 동시 충족은 VERY_HIGH
            (180, 120): "HIGH",
            (150, 55): "MIXED",
            (88, 86): "MIXED",
            (89, 70): "LOW",
            (120, 59): "LOW",
            (160, 90): "HIGH",
            (130, 100): "HIGH",
            (135, 80): "ELEVATED",
            (120, 85): "ELEVATED",
            (134, 84): "NORMAL",
            (90, 60): "NORMAL",
        }
        for (s, d), want in cases.items():
            assert bp_band(s, d) == want, (s, d)
        assert bp_band(80, 120) is None  # 칸 바뀜은 판정하지 않는다

    async def test_pure_decisions(self):
        none = BpSymptoms()
        just_now = BpMeasureTiming.JUST_NOW
        # 오늘 잰 매우 높은 값: 제한 없이 지금 다시 재기 안내
        today = evaluate_bp_safety(190, 100, BpMeasureTiming.TODAY, False, none)
        assert today.alert_type is None and today.restricts_challenge is False and today.template_code == "MSG-083"
        # 처음 잰 높은 혈압·일반 고혈압·정상: 제한도 해제도 없음
        for s, d in ((165, 95), (140, 80), (120, 80)):
            dec = evaluate_bp_safety(s, d, just_now, False, none)
            assert dec.alert_type is None and dec.release_hold is False
        # 다시 잰 값이 제한 대상이 아니면 해제 (높은 혈압·일반 고혈압 포함)
        for s, d in ((165, 95), (140, 80), (120, 80)):
            assert evaluate_bp_safety(s, d, just_now, True, none).release_hold is True
        # 일반 동시 충족은 다시 재도 해제하지 않는다
        assert evaluate_bp_safety(150, 55, just_now, True, none).release_hold is False
        # 매우 높은 혈압 다시 잰 값 + 증상 미응답: 음성으로 보지 않음(제한 유지, 119 조건 안내)
        unanswered = evaluate_bp_safety(185, 100, just_now, True, none)
        assert unanswered.alert_type is not None and unanswered.alert_type.value == "CONTACT_CLINICIAN"
        assert unanswered.message is not None and "119" in unanswered.message

    async def test_extreme_values_are_emergency_only_when_just_now(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_extreme@example.com")
            user = await User.get(email="bp_extreme@example.com")
            past = await client.post(URL, json=bp(225, 100, "TODAY"), headers=h)
            assert past.json()["safety_alert"] is None  # 오늘 값은 기록만
            high = await client.post(URL, json=bp(225, 100), headers=h)
            assert high.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            assert high.json()["safety_alert"]["reason_code"] == "BP_EXTREME_HIGH_220"
            assert high.json()["safety_hold"]["hold_all_challenges"] is True
            await client.post("/api/v1/safety/hold/resume-confirm", json={"confirmed": True}, headers=h)
            low = await client.post(URL, json=bp(75, 50), headers=h)
            assert low.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            assert low.json()["safety_alert"]["reason_code"] == "BP_EXTREME_LOW_80"
            # 극심한 값은 다시 재서 정상이어도 응급 제한을 풀지 않는다
            normal = await client.post(URL, json=bp(120, 80, is_remeasure=True), headers=h)
            assert normal.json()["safety_hold"]["reason"] == "EMERGENCY"
        assert (await get_bp_hold(user.id))["reason"] == "EMERGENCY"

    async def test_mixed_extreme_high_asks_symptoms_first(self):
        """수축기 ≥220 + 이완기 <60: 바로 119가 아니라 일시 제한 + 증상 확인. 다시 재도 동시 충족이면 저장 거부."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_mixext@example.com")
            user = await User.get(email="bp_mixext@example.com")
            no = await client.post(URL, json=bp(225, 55, high_bp_symptom=False), headers=h)
            assert no.json()["safety_alert"]["alert_type"] == "REMEASURE"
            assert no.json()["safety_hold"]["reason"] == "HIGH"
            unanswered = await client.post(URL, json=bp(225, 55), headers=h)
            assert unanswered.json()["safety_alert"]["alert_type"] == "CONTACT_CLINICIAN"
            # 다시 재도 동시 충족: 저장은 거부하되 안전 판정(오늘 바로 의료진 평가, 제한 유지)은 붙인다 (#279 리뷰)
            again = await client.post(URL, json=bp(226, 56, is_remeasure=True, high_bp_symptom=False), headers=h)
            assert again.status_code == status.HTTP_400_BAD_REQUEST
            assert again.json()["safety_alert"]["alert_type"] == "CONTACT_CLINICIAN"
            assert "의료진 평가" in again.json()["detail"]
            assert "저장했" not in again.json()["detail"]
            assert (await get_bp_hold(user.id))["reason"] == "HIGH"  # 저장하지 않아도 걸린 제한은 그대로
            yes = await client.post(URL, json=bp(225, 55, high_bp_symptom=True), headers=h)
            assert yes.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            # 다시 잰 동시 충족이 거부돼도 응급 의심이면 119 안내를 붙인다 (NFR-103)
            rejected = await client.post(URL, json=bp(225, 55, is_remeasure=True, high_bp_symptom=True), headers=h)
            assert rejected.status_code == status.HTTP_400_BAD_REQUEST
            assert rejected.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"

    async def test_very_high_mixed_remeasure_rejected_with_safety_guide(self):
        """190/55(매우 높은 혈압이 섞인 동시 충족)를 다시 재도 같으면 저장 거부 + 매우 높은 혈압의 다시 잰 뒤 안내."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_mixvh@example.com")
            user = await User.get(email="bp_mixvh@example.com")
            first = await client.post(URL, json=bp(190, 55), headers=h)
            assert first.json()["safety_alert"]["alert_type"] == "REMEASURE"
            no = await client.post(URL, json=bp(190, 55, is_remeasure=True, high_bp_symptom=False), headers=h)
            assert no.status_code == status.HTTP_400_BAD_REQUEST
            assert no.json()["safety_alert"]["alert_type"] == "CONTACT_CLINICIAN"
            assert "오늘 의료진 상담" in no.json()["detail"]
            yes = await client.post(URL, json=bp(190, 55, is_remeasure=True, high_bp_symptom=True), headers=h)
            assert yes.status_code == status.HTTP_400_BAD_REQUEST
            assert yes.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
            assert "저장했" not in yes.json()["safety_alert"]["message"]
        assert await BloodPressureLog.filter(user_id=user.id).count() == 1  # 처음 잰 값만 저장
        assert (await get_bp_hold(user.id))["reason"] == "EMERGENCY"

    async def test_general_mixed_neither_holds_nor_releases(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_mixed@example.com")
            user = await User.get(email="bp_mixed@example.com")
            first = await client.post(URL, json=bp(150, 55), headers=h)
            assert first.json()["safety_alert"] is None
            assert first.json()["safety_hold"]["held"] is False
            assert "함께 걸려요" in first.json()["notice"]
            await client.post(URL, json=bp(182, 122), headers=h)
            assert (await get_bp_hold(user.id))["reason"] == "HIGH"
            mixed_first = await client.post(URL, json=bp(150, 55), headers=h)
            assert mixed_first.json()["safety_hold"]["held"] is True  # 걸린 제한을 풀지 않는다
            mixed_again = await client.post(URL, json=bp(150, 55, is_remeasure=True), headers=h)
            assert mixed_again.status_code == status.HTTP_400_BAD_REQUEST  # 다시 재도 동시 충족이면 저장 거부
            assert "의료진" in mixed_again.json()["detail"]
            assert "safety_alert" not in mixed_again.json()  # 일반 동시 충족은 새 제한·경보 없음
        assert (await get_bp_hold(user.id))["reason"] == "HIGH"

    async def test_remeasure_to_high_or_elevated_releases(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "bp_relhigh@example.com")
            await client.post(URL, json=bp(182, 122), headers=h)
            high = await client.post(URL, json=bp(165, 95, is_remeasure=True), headers=h)
            assert high.json()["hold_released"] is True
            assert "진료" in high.json()["notice"]
            await client.post(URL, json=bp(85, 55), headers=h)
            elevated = await client.post(URL, json=bp(140, 80, is_remeasure=True), headers=h)
            assert elevated.json()["hold_released"] is True
            assert elevated.json()["safety_hold"]["held"] is False
