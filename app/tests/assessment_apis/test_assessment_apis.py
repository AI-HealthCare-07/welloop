"""assessment 영역 API 테스트 — 동의, 초기 건강 평가, 검사 결과, 판정·예측, 복약 여부."""

from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.ai import unified_model
from app.main import app
from app.models.assessments import CheckupInputSource, CheckupRecord, Questionnaire, RecordChangeLog, TgStatus
from app.models.health_logs import SafetyAlert
from app.models.predictions import ModelDetermination, RiskPrediction
from app.models.users import User, UserStatus
from app.services.prediction_determinations import age_on

PASSWORD = "Password123!"
TODAY = date.today()
CHECKUP_DATE = TODAY - timedelta(days=30)
BIRTH_48 = date(CHECKUP_DATE.year - 48, 1, 15) if CHECKUP_DATE.month > 1 else date(CHECKUP_DATE.year - 49, 6, 15)

COMPLETE_Q: dict[str, Any] = {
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
}


def checkup_body(**kw: Any) -> dict[str, Any]:
    body = {
        "input_source": "DIRECT",
        "is_user_confirmed": True,
        "checkup_date": CHECKUP_DATE.isoformat(),
        "ldl_cholesterol": 138,
        "tg_status": "UNDER_400",
        "waist_size": 81.0,
        "pressure_systolic": 124,
        "pressure_diastolic": 78,
    }
    body.update(kw)
    return body


async def login(client: AsyncClient, email: str, sex: str = "FEMALE", birth: date = BIRTH_48) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": PASSWORD, "sex": sex, "birth_date": birth.isoformat()},
    )
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def consent(client: AsyncClient, headers: dict[str, str], agreed: bool = True) -> None:
    resp = await client.post(
        "/api/v1/consents",
        json={"consents": [{"consent_type": "HEALTH_DATA", "document_version": "v3.0", "agreed": agreed}]},
        headers=headers,
    )
    assert resp.status_code == status.HTTP_201_CREATED


async def ready_user(client: AsyncClient, email: str, **kw: Any) -> dict[str, str]:
    """가입 + 건강정보 동의 + 초기 평가 완료."""
    headers = await login(client, email, **kw)
    await consent(client, headers)
    resp = await client.post("/api/v1/questionnaires", json=COMPLETE_Q, headers=headers)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    return headers


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class TestConsentApis(TestCase):
    async def test_consent_history_and_latest(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_consent@example.com")
            assert (await c.get("/api/v1/consents", headers=headers)).json() == {"items": []}
            await consent(c, headers, True)
            await consent(c, headers, False)
            resp = await c.get("/api/v1/consents", headers=headers)
        items = resp.json()["items"]
        assert len(items) == 1
        assert items[0]["consent_type"] == "HEALTH_DATA" and items[0]["agreed"] is False

    async def test_consent_validation(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_consent_bad@example.com")
            empty = await c.post("/api/v1/consents", json={"consents": []}, headers=headers)
            privacy = await c.post(
                "/api/v1/consents",
                json={"consents": [{"consent_type": "PRIVACY_GENERAL", "document_version": "v3.0", "agreed": False}]},
                headers=headers,
            )
        assert empty.status_code == status.HTTP_400_BAD_REQUEST
        assert privacy.status_code == status.HTTP_400_BAD_REQUEST
        assert privacy.headers["X-Error-Code"] == "VALIDATION_ERROR"

    async def test_health_consent_withdrawal_purges_health_data(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_purge@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            user = await User.get(email="asmt_purge@example.com")
            assert await ModelDetermination.filter(user_id=user.id).count() == 2
            await consent(c, headers, False)
            listed = await c.get("/api/v1/checkups", headers=headers)
            blocked = await c.post("/api/v1/questionnaires", json=COMPLETE_Q, headers=headers)
        assert listed.json()["total"] == 0
        assert await Questionnaire.filter(user_id=user.id).count() == 0
        assert await ModelDetermination.filter(user_id=user.id).count() == 0
        assert await RiskPrediction.filter(determination__user_id=user.id).count() == 0
        assert await RecordChangeLog.filter(user_id=user.id).count() == 0
        assert blocked.status_code == status.HTTP_403_FORBIDDEN


class TestQuestionnaireApis(TestCase):
    async def test_requires_health_consent(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_noconsent@example.com")
            resp = await c.post("/api/v1/questionnaires", json=COMPLETE_Q, headers=headers)
        assert resp.status_code == status.HTTP_403_FORBIDDEN
        assert resp.headers["X-Error-Code"] == "CONSENT_REQUIRED"

    async def test_complete_then_latest_and_initial_determination_a(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_ok@example.com")
            await consent(c, headers)
            saved = await c.post("/api/v1/questionnaires", json=COMPLETE_Q, headers=headers)
            latest = await c.get("/api/v1/questionnaires/latest", headers=headers)
        body = saved.json()
        assert saved.status_code == status.HTTP_201_CREATED
        assert body["bmi"] == 22.5
        assert body["branch_recheck_triggered"] is True
        assert body["determination"] == {
            "status": "DONE",
            "branch": "A",
            "applied_model": None,
            "reason_codes": ["LDL_MISSING"],
        }
        assert latest.json()["height"] == 160.5

    async def test_q0_yes_saves_undetermined_and_goes_c(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_q0@example.com")
            await consent(c, headers)
            body = {**COMPLETE_Q, "menstrual_confounder": "YES", "menopause_status": None}
            resp = await c.post("/api/v1/questionnaires", json=body, headers=headers)
        assert resp.json()["menopause_status"] == "UNDETERMINED"
        assert resp.json()["determination"]["branch"] == "C"
        assert resp.json()["determination"]["reason_codes"] == ["MENSTRUAL_CONFOUNDER"]

    async def test_validation_missing_and_confirm(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_val@example.com")
            await consent(c, headers)
            missing = await c.post("/api/v1/questionnaires", json={**COMPLETE_Q, "height": None}, headers=headers)
            reject = await c.post("/api/v1/questionnaires", json={**COMPLETE_Q, "height": 40}, headers=headers)
            confirm = await c.post("/api/v1/questionnaires", json={**COMPLETE_Q, "height": 125.0}, headers=headers)
            confirmed = await c.post(
                "/api/v1/questionnaires",
                json={**COMPLETE_Q, "height": 125.0, "confirm_extreme_value": True},
                headers=headers,
            )
        assert missing.status_code == status.HTTP_400_BAD_REQUEST
        assert reject.headers["X-Error-Code"] == "VALIDATION_ERROR"
        assert confirm.headers["X-Error-Code"] == "CONFIRM_REQUIRED"
        assert confirmed.status_code == status.HTTP_201_CREATED

    async def test_draft_save_update_and_restore(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_draft@example.com")
            await consent(c, headers)
            empty = await c.get("/api/v1/questionnaires/draft", headers=headers)
            first = await c.post("/api/v1/questionnaires", json={"height": 158.0}, headers=headers)
            qid = first.json()["questionnaire_id"]
            second = await c.post(
                "/api/v1/questionnaires",
                json={"questionnaire_id": qid, "height": 158.0, "weight": 55.0},
                headers=headers,
            )
            draft = await c.get("/api/v1/questionnaires/draft", headers=headers)
            no_latest = await c.get("/api/v1/questionnaires/latest", headers=headers)
        assert empty.json() == {"draft": None}
        assert first.status_code == status.HTTP_201_CREATED
        assert first.json()["branch_recheck_triggered"] is False
        assert second.status_code == status.HTTP_200_OK
        assert draft.json()["questionnaire_id"] == qid and draft.json()["weight"] == 55.0
        assert no_latest.status_code == status.HTTP_404_NOT_FOUND

    async def test_emergency_symptom_creates_safety_alert(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_q_119@example.com")
            await consent(c, headers)
            resp = await c.post(
                "/api/v1/questionnaires", json={**COMPLETE_Q, "has_emergency_symptom": True}, headers=headers
            )
        assert resp.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
        user = await User.get(email="asmt_q_119@example.com")
        assert await SafetyAlert.filter(user_id=user.id, alert_type="EMERGENCY_119").exists()


class TestCheckupApis(TestCase):
    async def test_create_b_branch_and_list(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_c_b@example.com")
            resp = await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            listed = await c.get("/api/v1/checkups", headers=headers)
        body = resp.json()
        assert resp.status_code == status.HTTP_201_CREATED
        assert body["lipid_unit"] == "mg/dL"
        assert body["determination"]["branch"] == "B"
        assert body["determination"]["applied_model"] == "UNIFIED"
        assert body["tg_confirm_recommended"] is False
        assert body["safety_alert"] is None
        assert listed.json()["total"] == 1 and listed.json()["items"][0]["ldl_cholesterol"] == 138

    async def test_tg_unknown_and_high_ldl_go_c(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_c_c@example.com")
            tg = await c.post("/api/v1/checkups", json=checkup_body(tg_status="UNKNOWN"), headers=headers)
            high = await c.post("/api/v1/checkups", json=checkup_body(ldl_cholesterol=170), headers=headers)
        assert tg.json()["tg_confirm_recommended"] is True
        assert tg.json()["determination"]["reason_codes"] == ["TG_UNKNOWN"]
        assert high.json()["determination"]["reason_codes"] == ["LDL_OVER_160"]
        assert high.json()["safety_alert"]["alert_type"] == "CONSULT"

    async def test_validation(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_c_val@example.com")
            unconfirmed = await c.post("/api/v1/checkups", json=checkup_body(is_user_confirmed=False), headers=headers)
            zero = await c.post("/api/v1/checkups", json=checkup_body(ldl_cholesterol=0), headers=headers)
            frac = await c.post("/api/v1/checkups", json=checkup_body(ldl_cholesterol=130.5), headers=headers)
            future = await c.post(
                "/api/v1/checkups",
                json=checkup_body(checkup_date=(TODAY + timedelta(days=1)).isoformat()),
                headers=headers,
            )
            old = await c.post(
                "/api/v1/checkups",
                json=checkup_body(checkup_date=(TODAY - timedelta(days=800)).isoformat()),
                headers=headers,
            )
            low = await c.post("/api/v1/checkups", json=checkup_body(ldl_cholesterol=10), headers=headers)
            low_ok = await c.post(
                "/api/v1/checkups", json=checkup_body(ldl_cholesterol=10, confirm_extreme_value=True), headers=headers
            )
        for r in (unconfirmed, zero, frac, future, old):
            assert r.status_code == status.HTTP_400_BAD_REQUEST
            assert r.headers["X-Error-Code"] == "VALIDATION_ERROR"
        assert low.headers["X-Error-Code"] == "CONFIRM_REQUIRED"
        assert low_ok.status_code == status.HTTP_201_CREATED
        assert low_ok.json()["determination"]["reason_codes"] == ["INPUT_OUT_OF_RANGE"]

    async def test_update_logs_change_and_rechecks(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_c_upd@example.com")
            created = await c.post("/api/v1/checkups", json=checkup_body(tg_status="UNKNOWN"), headers=headers)
            rid = created.json()["record_id"]
            resp = await c.patch(
                f"/api/v1/checkups/{rid}", json={"tg_status": "UNDER_400", "is_user_confirmed": True}, headers=headers
            )
            other = await login(c, "asmt_c_other@example.com")
            await consent(c, other)
            forbidden = await c.patch(
                f"/api/v1/checkups/{rid}", json={"tg_status": "OVER_400", "is_user_confirmed": True}, headers=other
            )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["determination"]["branch"] == "B"
        log = await RecordChangeLog.get(record_id=rid, record_table="checkup_records")
        assert log.change_type == "UPDATE" and log.changed_fields == "tg_status"
        assert forbidden.status_code == status.HTTP_404_NOT_FOUND

    async def test_checkup_diastolic_saved_and_pair_checked(self) -> None:
        """검진 이완기 혈압 저장·쌍 검증 (명세서 17·18번, IN-064·NFR-103)."""
        async with client() as c:
            headers = await ready_user(c, "asmt_c_dbp@example.com")
            created = await c.post("/api/v1/checkups", json=checkup_body(pressure_diastolic=86), headers=headers)
            only_sbp = await c.post("/api/v1/checkups", json=checkup_body(pressure_diastolic=None), headers=headers)
            only_dbp = await c.post("/api/v1/checkups", json=checkup_body(pressure_systolic=None), headers=headers)
            swapped = await c.post(
                "/api/v1/checkups", json=checkup_body(pressure_systolic=80, pressure_diastolic=120), headers=headers
            )
            dbp_out = await c.post("/api/v1/checkups", json=checkup_body(pressure_diastolic=210), headers=headers)
            narrow = await c.post(
                "/api/v1/checkups", json=checkup_body(pressure_systolic=100, pressure_diastolic=95), headers=headers
            )
            no_bp = await c.post(
                "/api/v1/checkups",
                json=checkup_body(pressure_systolic=None, pressure_diastolic=None, checkup_date=TODAY.isoformat()),
                headers=headers,
            )
            listed = await c.get("/api/v1/checkups", headers=headers)
        assert created.status_code == status.HTTP_201_CREATED, created.text
        assert created.json()["pressure_systolic"] == 124 and created.json()["pressure_diastolic"] == 86
        assert (await CheckupRecord.get(id=created.json()["record_id"])).pressure_diastolic == 86
        for r in (only_sbp, only_dbp, swapped, dbp_out):
            assert r.status_code == status.HTTP_400_BAD_REQUEST, r.text
            assert r.headers["X-Error-Code"] == "VALIDATION_ERROR"
        assert narrow.headers["X-Error-Code"] == "CONFIRM_REQUIRED"
        assert no_bp.status_code == status.HTTP_201_CREATED
        assert no_bp.json()["pressure_diastolic"] is None
        assert any(i["pressure_diastolic"] == 86 for i in listed.json()["items"])

    async def test_legacy_systolic_only_record_update(self) -> None:
        """수축기만 저장된 예전 기록: 혈압을 고칠 땐 이완기도 함께, 다른 항목만 고칠 땐 그대로 (명세서 18번, #164)."""
        async with client() as c:
            headers = await ready_user(c, "asmt_c_legacy@example.com")
            rid = (await c.post("/api/v1/checkups", json=checkup_body(pressure_diastolic=80), headers=headers)).json()[
                "record_id"
            ]
            await CheckupRecord.filter(id=rid).update(pressure_diastolic=None)  # 이완기 저장 전 기록 재현
            ldl_only = await c.patch(
                f"/api/v1/checkups/{rid}", json={"ldl_cholesterol": 140, "is_user_confirmed": True}, headers=headers
            )
            sbp_only = await c.patch(
                f"/api/v1/checkups/{rid}", json={"pressure_systolic": 126, "is_user_confirmed": True}, headers=headers
            )
            both = await c.patch(
                f"/api/v1/checkups/{rid}",
                json={"pressure_systolic": 126, "pressure_diastolic": 82, "is_user_confirmed": True},
                headers=headers,
            )
            cleared = await c.patch(
                f"/api/v1/checkups/{rid}",
                json={"pressure_systolic": None, "pressure_diastolic": None, "is_user_confirmed": True},
                headers=headers,
            )
        assert ldl_only.status_code == status.HTTP_200_OK, ldl_only.text
        assert sbp_only.status_code == status.HTTP_400_BAD_REQUEST
        assert both.status_code == status.HTTP_200_OK, both.text
        assert both.json()["pressure_diastolic"] == 82
        assert cleared.status_code == status.HTTP_200_OK, cleared.text
        assert cleared.json()["pressure_systolic"] is None and cleared.json()["pressure_diastolic"] is None

    async def test_delete_logs_and_falls_back_to_a(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_c_del@example.com")
            rid = (await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)).json()["record_id"]
            resp = await c.delete(f"/api/v1/checkups/{rid}", headers=headers)
            latest = await c.get("/api/v1/determinations/latest", headers=headers)
            again = await c.delete(f"/api/v1/checkups/{rid}", headers=headers)
        assert resp.status_code == status.HTTP_204_NO_CONTENT
        assert await RecordChangeLog.filter(record_id=rid, change_type="DELETE").exists()
        assert latest.json()["branch"] == "A" and latest.json()["reason_codes"] == ["LDL_MISSING"]
        assert again.status_code == status.HTTP_404_NOT_FOUND

    async def test_ldl_correction_rechecks_to_c(self) -> None:
        """검진 LDL 정정 → 모델 적용 조건 재판정 (REQ-LOG-005, REQ-PRED-005)."""
        async with client() as c:
            headers = await ready_user(c, "asmt_c_ldlfix@example.com")
            created = await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            rid = created.json()["record_id"]
            resp = await c.patch(
                f"/api/v1/checkups/{rid}", json={"ldl_cholesterol": 170, "is_user_confirmed": True}, headers=headers
            )
        assert created.json()["determination"]["branch"] == "B"
        assert resp.status_code == status.HTTP_200_OK, resp.text
        assert resp.json()["branch_recheck_triggered"] is True
        det = resp.json()["determination"]
        assert det["branch"] == "C" and "LDL_OVER_160" in det["reason_codes"]

    async def test_delete_latest_falls_back_to_previous_checkup(self) -> None:
        """최신 검진 삭제 → 남은 이전 검진으로 재판정 (REQ-LOG-005)."""
        async with client() as c:
            headers = await ready_user(c, "asmt_c_delprev@example.com")
            older = (CHECKUP_DATE - timedelta(days=60)).isoformat()
            await c.post(
                "/api/v1/checkups", json=checkup_body(checkup_date=older, ldl_cholesterol=170), headers=headers
            )
            newer = await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            assert newer.json()["determination"]["branch"] == "B"
            await c.delete(f"/api/v1/checkups/{newer.json()['record_id']}", headers=headers)
            latest = await c.get("/api/v1/determinations/latest", headers=headers)
        assert latest.json()["branch"] == "C" and "LDL_OVER_160" in latest.json()["reason_codes"]

    async def test_restricted_user_checkup_delete_without_redetermination(self) -> None:
        """제한 계정도 검진 정정·삭제는 가능하지만 재판정은 하지 않는다 (REQ-AUTH-004, SR-037)."""
        async with client() as c:
            headers = await ready_user(c, "asmt_c_restricted@example.com")
            rid = (await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)).json()["record_id"]
            user = await User.get(email="asmt_c_restricted@example.com")
            before = await ModelDetermination.filter(user_id=user.id).count()
            await User.filter(id=user.id).update(status=UserStatus.RESTRICTED)
            patched = await c.patch(
                f"/api/v1/checkups/{rid}", json={"ldl_cholesterol": 140, "is_user_confirmed": True}, headers=headers
            )
            deleted = await c.delete(f"/api/v1/checkups/{rid}", headers=headers)
        assert patched.status_code == status.HTTP_200_OK, patched.text
        assert patched.json()["determination"] is None
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert await ModelDetermination.filter(user_id=user.id).count() == before

    async def test_parse_not_ready(self) -> None:
        # PDF 인식은 6-3에서 연결했고(test_checkup_parse_api.py), 사진 인식은 아직 501
        async with client() as c:
            headers = await ready_user(c, "asmt_c_parse@example.com")
            await c.post(
                "/api/v1/consents",
                json={"consents": [{"consent_type": "IMAGE_PROCESSING", "document_version": "v3.0", "agreed": True}]},
                headers=headers,
            )
            png = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
            resp = await c.post("/api/v1/checkups/parse", files={"file": ("x.png", png, "image/png")}, headers=headers)
        assert resp.status_code == status.HTTP_501_NOT_IMPLEMENTED
        assert resp.headers["X-Error-Code"] == "OCR_UNAVAILABLE"


class TestDeterminationApis(TestCase):
    async def test_profile_update_redetermines(self) -> None:
        # 초기 평가 다시 하기 0단계에서 성별만 바꾸고 그만둬도 예전 B 예측이 남지 않는다 (#220 리뷰)
        async with client() as c:
            headers = await ready_user(c, "asmt_d_profile@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            before = (await c.get("/api/v1/determinations/latest", headers=headers)).json()
            same = await c.patch("/api/v1/users/me", json={"sex": "FEMALE"}, headers=headers)
            unchanged = (await c.get("/api/v1/determinations/latest", headers=headers)).json()
            await c.patch("/api/v1/users/me", json={"sex": "MALE"}, headers=headers)
            after = (await c.get("/api/v1/determinations/latest", headers=headers)).json()
        assert before["branch"] == "B" and before["prediction"] is not None
        assert same.status_code == status.HTTP_200_OK
        assert unchanged["determination_id"] == before["determination_id"]  # 바뀐 게 없으면 재판정 안 함
        assert after["trigger_type"] == "PROFILE_UPDATE"
        assert after["branch"] == "C" and after["prediction"] is None

    async def test_b_prediction_matches_model_and_has_fixed_notices(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_b@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            resp = await c.post("/api/v1/determinations", json={"trigger_type": "USER_REQUEST"}, headers=headers)
            latest = await c.get("/api/v1/determinations/latest", headers=headers)
        body = resp.json()
        assert resp.status_code == status.HTTP_201_CREATED
        assert body["branch"] == "B" and body["care_track"] == "PREVENTION"
        assert body["model_version"] == "unified-pct-v0.2-candidate"
        assert body["prediction_horizon_years"] == 3
        age = age_on(BIRTH_48, CHECKUP_DATE)
        expected = unified_model.predict(138.0, age, "early")
        assert body["prediction"]["probability"] == expected.probability
        snap = body["prediction"]["input_snapshot"]
        assert snap["age_at_checkup"] == age and snap["checkup_date"] == CHECKUP_DATE.isoformat()
        shap = body["prediction"]["shap"]["items"]
        assert [i["feature"] for i in shap] == ["LDL_PERCENTILE", "AGE_AT_CHECKUP", "MENOPAUSE_STATUS"]
        assert shap[0]["value"] == round(expected.contributions["LDL_PERCENTILE"], 4)
        assert all(i["is_modifiable"] is False for i in shap)
        assert body["prediction"]["stage_uncertainty_notice"] is None
        assert len(body["disclaimers"]) == 4
        assert "baseline_probability" not in str(body)
        assert latest.json()["determination_id"] == body["determination_id"]

    async def test_male_goes_c(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_male@example.com", sex="MALE")
            resp = await c.post("/api/v1/determinations", json={}, headers=headers)
        assert resp.json()["branch"] == "C"
        assert "MALE" in resp.json()["reason_codes"]
        assert resp.json()["prediction"] is None

    async def test_expired_ldl_goes_a(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_exp@example.com", birth=date(TODAY.year - 50, 1, 1))
            user = await User.get(email="asmt_d_exp@example.com")
            await CheckupRecord.create(
                user_id=user.id,
                checkup_date=TODAY - timedelta(days=365 * 3),
                ldl_cholesterol=138,
                tg_status=TgStatus.UNKNOWN,
                input_source=CheckupInputSource.DIRECT,
                confirmed_at=datetime.now(),
            )
            resp = await c.post("/api/v1/determinations/recheck", json={}, headers=headers)
        body = resp.json()
        assert body["branch"] == "A" and body["reason_codes"] == ["LDL_EXPIRED"]
        assert body["previous_branch"] == "A" and body["branch_changed"] is False

    async def test_expired_checkup_ignores_tg_over_400(self) -> None:
        """만료 검사는 TG 400 이상이어도 LDL-C 미보유와 같게 A (2026-12-10 기획 결정, #137 리뷰).

        판정 응답의 safety_alert는 판정 사유에서 나오므로 없다. 검진 저장 때의 이상 소견 상담 안내(SR-014,
        assessment_checkups.consult_reason)는 모델 적용과 별개라 만료와 관계없이 유지한다.
        """
        async with client() as c:
            headers = await ready_user(c, "asmt_d_exp_tg@example.com", birth=date(TODAY.year - 50, 1, 1))
            user = await User.get(email="asmt_d_exp_tg@example.com")
            await CheckupRecord.create(
                user_id=user.id,
                checkup_date=TODAY - timedelta(days=365 * 3),
                ldl_cholesterol=138,
                tg_status=TgStatus.OVER_400,
                input_source=CheckupInputSource.DIRECT,
                confirmed_at=datetime.now(),
            )
            resp = await c.post("/api/v1/determinations/recheck", json={}, headers=headers)
        body = resp.json()
        assert body["branch"] == "A" and body["reason_codes"] == ["LDL_EXPIRED"]
        assert body["safety_alert"] is None

    async def test_valid_checkup_tg_over_400_goes_c(self) -> None:
        """유효한 검사의 TG 400 이상은 그대로 C + 상담 안내."""
        async with client() as c:
            headers = await ready_user(c, "asmt_d_tg400@example.com")
            resp = await c.post("/api/v1/checkups", json=checkup_body(tg_status="OVER_400"), headers=headers)
        det = resp.json()["determination"]
        assert det["branch"] == "C" and "LDL_TG_OVER_400" in det["reason_codes"]

    async def test_medication_update_rechecks_to_c(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_med@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            before = await c.get("/api/v1/medication-status", headers=headers)
            resp = await c.patch("/api/v1/medication-status", json={"lipid_lowering_med": "YES"}, headers=headers)
            latest = await c.get("/api/v1/determinations/latest", headers=headers)
        assert before.json()["lipid_lowering_med"] == "NO"
        assert resp.json()["lipid_lowering_med"] == "YES"
        assert resp.json()["determination"]["reason_codes"] == ["EXISTING_HIGH_LDL"]
        assert latest.json()["care_track"] == "MANAGEMENT"

    async def test_history_and_reevaluate(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_hist@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            re = await c.post("/api/v1/predictions/reevaluate", json={}, headers=headers)
            bad = await c.post("/api/v1/predictions/reevaluate", json={"trigger_type": "INITIAL"}, headers=headers)
            hist = await c.get("/api/v1/determinations", params={"status": "DONE", "size": 2}, headers=headers)
        assert re.status_code == status.HTTP_201_CREATED and re.json()["trigger_type"] == "USER_REQUEST"
        assert bad.status_code == status.HTTP_400_BAD_REQUEST
        body = hist.json()
        assert body["total"] == 3 and len(body["items"]) == 2
        assert body["items"][0]["probability"] == re.json()["prediction"]["probability"]
        user = await User.get(email="asmt_d_hist@example.com")
        assert await RiskPrediction.filter(determination__user_id=user.id).count() == 2  # 덮어쓰지 않고 새 행

    async def test_other_users_questionnaire_is_404(self) -> None:
        async with client() as c:
            await ready_user(c, "asmt_d_owner@example.com")
            owner = await User.get(email="asmt_d_owner@example.com")
            q = await Questionnaire.get(user_id=owner.id)
            headers = await ready_user(c, "asmt_d_intruder@example.com")
            resp = await c.post("/api/v1/determinations", json={"questionnaire_id": q.id}, headers=headers)
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_prediction_disabled_switch(self) -> None:
        async with client() as c:
            headers = await ready_user(c, "asmt_d_off@example.com")
            await c.post("/api/v1/checkups", json=checkup_body(), headers=headers)
            with patch("app.services.prediction_policy.PREDICTION_ENABLED", False):
                resp = await c.post("/api/v1/determinations/recheck", json={}, headers=headers)
        body = resp.json()
        assert body["branch"] == "B"
        assert body["prediction"] is None and body["prediction_id"] is None
        assert body["notices"]

    async def test_latest_without_determination_is_404(self) -> None:
        async with client() as c:
            headers = await login(c, "asmt_d_none@example.com")
            resp = await c.get("/api/v1/determinations/latest", headers=headers)
        assert resp.status_code == status.HTTP_404_NOT_FOUND
