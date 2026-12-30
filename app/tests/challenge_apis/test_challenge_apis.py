"""챌린지 추천·배정·진행·중단·식단 확인 API (API 32~36-3)."""

from datetime import timedelta

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.assessments import ExerciseRestriction, SmokingStatus
from app.models.challenges import UserChallenge
from app.models.enums import YesNoUnknown
from app.models.health_logs import AlertSource, AlertType, SafetyAlert
from app.tests.challenge_apis.helpers import TODAY, fixed_today, give_consent, make_questionnaire, seed_master, signup

BASE = "http://test"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url=BASE)


class TestRecommendations(TestCase):
    async def test_requires_consent_and_questionnaire(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "rec_consent@example.com")
            res = await client.get("/api/v1/challenges/recommendations", headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN
            assert res.json()["code"] == "CONSENT_REQUIRED"
            await give_consent(user)
            res = await client.get("/api/v1/challenges/recommendations", headers=headers)
            assert res.status_code == status.HTTP_404_NOT_FOUND

    async def test_light_walk_smoker(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "rec_light@example.com")
            await give_consent(user)
            await make_questionnaire(
                user, ExerciseRestriction.LIGHT_WALK_OK, SmokingStatus.CURRENT, YesNoUnknown.UNKNOWN
            )
            res = await client.get("/api/v1/challenges/recommendations", headers=headers)
        assert res.status_code == status.HTTP_200_OK
        body = res.json()
        codes = [i["code"] for i in body["recommended_items"]]
        assert codes == ["DIT-10", "SMK-10", "ACT-11", "ACT-13"]
        dit, smk = body["recommended_items"][0], body["recommended_items"][1]
        assert dit["is_preselected"] is True and dit["notice"] == "의료진 안내를 먼저 따르세요"
        assert dit["evidence_refs"] == ["G1", "G2"] and dit["guide_anchor_key"] == "DIT-10"
        assert smk["is_preselected"] is False and smk["is_recommended"] is True
        assert body["max_selectable_count"] is None
        excluded = body["excluded_items"]
        assert [e["code"] for e in excluded] == ["ACT-12"]
        assert excluded[0]["excluded_reason_code"] == "LIGHT_WALK_OK"
        assert excluded[0]["lock_kind"] == "RESTRICTION"

    async def test_prohibited_non_smoker_and_bp_hold(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "rec_prohibited@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.PROHIBITED, SmokingStatus.NEVER)
            res = await client.get("/api/v1/challenges/recommendations", headers=headers)
            body = res.json()
            assert [i["code"] for i in body["recommended_items"]] == ["DIT-10"]  # 비흡연자는 SMK-10 안 보임
            assert {e["code"] for e in body["excluded_items"]} == {"ACT-11", "ACT-12", "ACT-13"}
            assert all(e["excluded_message"] == "운동 범위를 의료진과 상의해 보세요" for e in body["excluded_items"])

            headers2, user2 = await signup(client, "rec_bp@example.com")
            await give_consent(user2)
            await make_questionnaire(user2, ExerciseRestriction.NONE)
            await SafetyAlert.create(
                user_id=user2.id,
                alert_type=AlertType.REMEASURE,
                reason_code="BP_HIGH_180_120",
                source=AlertSource.BP_LOG,
                restricts_challenge=True,
            )
            res = await client.get("/api/v1/challenges/recommendations", headers=headers2)
            body = res.json()
            assert {e["code"] for e in body["excluded_items"]} == {"ACT-11", "ACT-12", "ACT-13"}
            assert all(e["lock_kind"] == "BP" for e in body["excluded_items"])


class TestAssignAndProgress(TestCase):
    async def test_assign_validation_and_conflict(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "assign@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.LIGHT_WALK_OK, SmokingStatus.CURRENT)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={"selections": [{"challenge_id": 310, "level": 1}]},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST  # 금연 의향 누락
                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 212}]}, headers=headers
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                assert res.json()["code"] == "SAFETY_EXCLUDED"
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={"selections": [{"challenge_id": 211, "level": 3}]},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST  # 운동 제한자는 2단계까지
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={
                        "selections": [
                            {"challenge_id": 110},
                            {"challenge_id": 211},
                            {"challenge_id": 310, "quit_intention": "NO"},
                        ]
                    },
                    headers=headers,
                )
                assert res.status_code == status.HTTP_201_CREATED
                items = {i["code"]: i for i in res.json()["assigned_items"]}
                # 수요일 시작: DIT-10 3 × 5/7 = 2.1 → 3, ACT-11 60 × 5/7 = 42.9 → 50
                assert items["DIT-10"]["adjusted_target_value"] == 3
                assert items["ACT-11"]["adjusted_target_value"] == 50
                assert items["SMK-10"]["quit_intention"] == "NO"
                assert items["SMK-10"]["adjusted_target_value"] is None
                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 110}]}, headers=headers
                )
                assert res.status_code == status.HTTP_409_CONFLICT

    async def test_exercise_logs_marbles_and_progress(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "progress@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={"selections": [{"challenge_id": 211}, {"challenge_id": 212}]},
                    headers=headers,
                )
                act11 = res.json()["assigned_items"][0]["user_challenge_id"]
                timer = {
                    "log_date": str(TODAY),
                    "source": "TIMER",
                    "user_challenge_id": act11,
                    "exercise_type_id": 11,
                    "rounds": 10,
                    "minutes": 10,
                    "intensity": "LIGHT",
                }
                res = await client.post("/api/v1/activity-logs", json=timer, headers=headers)
                assert res.status_code == status.HTTP_201_CREATED, res.text
                body = res.json()
                assert body["marbles_earned"] == {
                    "marble_type": "GLASS",
                    "earned_count": 10,
                    "today_glass_count": 10,
                    "today_glass_limit": 12,
                }
                assert body["weekly_total_added_minutes"] == 10
                timer_log_id = body["log_id"]
                # 하루 상한 12개 — 5판 더 해도 구슬은 2개만
                res = await client.post(
                    "/api/v1/activity-logs", json={**timer, "rounds": 5, "minutes": 5}, headers=headers
                )
                assert res.json()["marbles_earned"]["earned_count"] == 2
                # 직접 입력 유산소 30분: 챌린지 실적에는 더하고 구슬은 없음
                manual = {
                    "log_date": str(TODAY - timedelta(days=1)),
                    "source": "MANUAL",
                    "exercise_type_id": 1,
                    "minutes": 30,
                    "intensity": "VIGOROUS",
                }
                res = await client.post("/api/v1/activity-logs", json=manual, headers=headers)
                body = res.json()
                assert body["marbles_earned"] is None
                assert body["moderate_plus_aerobic_added_minutes"] == 60
                act11_progress = next(u for u in body["updated_challenges"] if u["code"] == "ACT-11")
                assert act11_progress["actual_value"] == 15.0  # 어제는 시작 전이라 제외
                # 근력 직접 입력 10분 → ACT-12 실천일
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={**manual, "log_date": str(TODAY), "exercise_type_id": 14, "minutes": 10},
                    headers=headers,
                )
                act12 = next(u for u in res.json()["updated_challenges"] if u["code"] == "ACT-12")
                assert act12["achievement_rate"] == 100

                # 검증: 수정 기간 밖, minutes ≠ rounds, TIMER 시간 수정
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={**timer, "log_date": str(TODAY - timedelta(days=2))},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.post("/api/v1/activity-logs", json={**timer, "minutes": 3}, headers=headers)
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.patch(f"/api/v1/activity-logs/{timer_log_id}", json={"minutes": 20}, headers=headers)
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.patch(
                    f"/api/v1/activity-logs/{timer_log_id}", json={"intensity": "MODERATE"}, headers=headers
                )
                assert res.status_code == status.HTTP_200_OK
                assert res.json()["intensity"] == "MODERATE"

                res = await client.get("/api/v1/challenges/active", headers=headers)
                assert res.status_code == status.HTTP_200_OK
                active = {i["code"]: i for i in res.json()["items"]}
                assert active["ACT-11"]["actual_value"] == 15.0
                assert active["ACT-11"]["target_value"] == 50.0
                assert active["ACT-11"]["achievement_rate"] == 30
                assert active["ACT-11"]["weekly_rounds"] == 15
                assert res.json()["overall_weekly_rate"] == 65  # (30 + 100) / 2

                # 다른 사용자는 남의 기록을 고치거나 지울 수 없다 (SR-003)
                headers2, user2 = await signup(client, "progress_other@example.com")
                await give_consent(user2)
                res = await client.delete(f"/api/v1/activity-logs/{timer_log_id}", headers=headers2)
                assert res.status_code == status.HTTP_404_NOT_FOUND
                res = await client.delete(f"/api/v1/activity-logs/{timer_log_id}", headers=headers)
                assert res.status_code == status.HTTP_204_NO_CONTENT

                res = await client.get("/api/v1/marbles", headers=headers)
                assert res.json()["by_type"]["glass"] == 5  # 지운 판의 구슬은 빠짐

    async def test_smoking_attendance(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "smoke@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE, SmokingStatus.CURRENT)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={
                        "selections": [
                            {"challenge_id": 310, "quit_intention": "YES", "started_on": str(TODAY - timedelta(days=1))}
                        ]
                    },
                    headers=headers,
                )
                uc_id = res.json()["assigned_items"][0]["user_challenge_id"]
                for d in (TODAY - timedelta(days=1), TODAY):
                    res = await client.post(
                        "/api/v1/activity-logs",
                        json={"log_date": str(d), "user_challenge_id": uc_id, "is_done": True},
                        headers=headers,
                    )
                    assert res.status_code == status.HTTP_201_CREATED, res.text
                body = res.json()
                assert body["log_type"] == "CHALLENGE"
                assert body["updated_challenges"][0]["streak_days"] == 2
                log_id = body["log_id"]
                res = await client.patch(
                    f"/api/v1/activity-logs/{log_id}?log_type=CHALLENGE", json={"is_done": False}, headers=headers
                )
                assert res.status_code == status.HTTP_200_OK
                assert res.json()["updated_challenges"][0]["streak_days"] == 0
                assert res.json()["updated_challenges"][0]["total_days"] == 1
                assert res.json()["coaching_notice"].startswith("괜찮아요")

                res = await client.get("/api/v1/challenges/active", headers=headers)
                smk = res.json()["items"][0]
                assert smk["total_days"] == 1 and smk["today_is_done"] is False
                assert smk["started_on"] == str(TODAY - timedelta(days=1))
                assert smk["recent_days"] == [
                    {"log_date": str(TODAY - timedelta(days=1)), "is_done": True},
                    {"log_date": str(TODAY), "is_done": False},
                ]
                assert smk["achievement_rate"] is None  # 기록 3일 미만 미집계
                assert smk["included_in_overall_avg"] is False

    async def test_emergency_symptom_first_and_safety_hold(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "emergency@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 211}]}, headers=headers
                )
                uc_id = res.json()["assigned_items"][0]["user_challenge_id"]
                # 1분 미완료(rounds 0)라도 119 안내가 먼저 (SR-033·035)
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={
                        "log_date": str(TODAY),
                        "source": "TIMER",
                        "user_challenge_id": uc_id,
                        "exercise_type_id": 11,
                        "rounds": 0,
                        "minutes": 0,
                        "intensity": "LIGHT",
                        "has_emergency_symptom": True,
                    },
                    headers=headers,
                )
                assert res.status_code == status.HTTP_200_OK
                assert res.json()["safety_alert"]["alert_type"] == "EMERGENCY_119"
                assert res.json()["log_id"] is None
                uc = await UserChallenge.get(id=uc_id)
                assert uc.status == "SAFETY_HOLD"
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={
                        "log_date": str(TODAY),
                        "source": "TIMER",
                        "exercise_type_id": 11,
                        "rounds": 2,
                        "minutes": 2,
                        "intensity": "LIGHT",
                    },
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.get("/api/v1/challenges/active", headers=headers)
                item = res.json()["items"][0]
                assert item["status"] == "SAFETY_HOLD"
                assert "미달성으로 치지 않아요" in item["status_notice"]

    async def test_modify_stop_pause_resume_level(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "modify@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active",
                    json={"selections": [{"challenge_id": 110}, {"challenge_id": 211}]},
                    headers=headers,
                )
                ids = {i["code"]: i["user_challenge_id"] for i in res.json()["assigned_items"]}
                url = f"/api/v1/challenges/active/{ids['ACT-11']}"
                res = await client.patch(url, json={"action": "CHANGE_LEVEL", "new_level": 2}, headers=headers)
                assert res.status_code == status.HTTP_200_OK, res.text
                assert res.json()["current_level"] == 2
                assert res.json()["effective_from"] == "2026-12-14"
                res = await client.get("/api/v1/challenges/active", headers=headers)
                act = next(i for i in res.json()["items"] if i["code"] == "ACT-11")
                assert act["week_level"] == 1 and act["current_level"] == 2  # 이번 주는 기존 목표

                res = await client.patch(url, json={"action": "PAUSE"}, headers=headers)
                assert res.json()["status"] == "PAUSED"
                res = await client.patch(url, json={"action": "RESUME"}, headers=headers)
                assert res.json()["status"] == "ACTIVE"
                res = await client.patch(url, json={"action": "REPLACE", "new_challenge_id": 213}, headers=headers)
                assert res.json()["status"] == "ENDED" and res.json()["end_reason"] == "USER_STOPPED"
                assert res.json()["new_assigned_item"]["code"] == "ACT-13"
                res = await client.patch(url, json={"action": "STOP"}, headers=headers)
                assert res.status_code == status.HTTP_404_NOT_FOUND  # 이미 끝난 챌린지

                headers2, user2 = await signup(client, "modify_other@example.com")
                await give_consent(user2)
                res = await client.patch(
                    f"/api/v1/challenges/active/{ids['DIT-10']}", json={"action": "STOP"}, headers=headers2
                )
                assert res.status_code == status.HTTP_404_NOT_FOUND

    async def test_restriction_change_pauses_challenge(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "restriction@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            with fixed_today():
                await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 212}]}, headers=headers
                )
                await make_questionnaire(user, ExerciseRestriction.SEATED_ONLY)  # 새 문진: 앉아서만
                res = await client.get("/api/v1/challenges/active", headers=headers)
        item = res.json()["items"][0]
        assert item["status"] == "PAUSED"
        assert item["lock_reason_code"] == "SEATED_ONLY"


class TestDietChecklist(TestCase):
    async def test_checklist_close_and_cider_marble(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "checklist@example.com")
            await give_consent(user)
            await make_questionnaire(user)
            with fixed_today():
                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 110}]}, headers=headers
                )
                uc_id = res.json()["assigned_items"][0]["user_challenge_id"]
                base = f"/api/v1/challenges/active/{uc_id}"
                res = await client.put(
                    f"{base}/checklist-items",
                    json={
                        "log_date": str(TODAY),
                        "kept_item_codes": ["DIT-01", "DIT-03", "DIT-05"],
                        "suggested_item_codes": ["DIT-03"],
                    },
                    headers=headers,
                )
                assert res.status_code == status.HTTP_200_OK, res.text
                assert res.json()["is_closed"] is False
                assert res.json()["daily_achievement_rate"] is None  # 확인 전은 계산하지 않음
                assert res.json()["weekly_fish_count"] == 1  # 생선(DIT-05)은 마치기 전에도 바로 센다
                res = await client.put(
                    f"{base}/checklist-items",
                    json={"log_date": str(TODAY), "kept_item_codes": ["DIT-99"]},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST

                res = await client.post(f"{base}/checklist/close", json={"log_date": str(TODAY)}, headers=headers)
                body = res.json()
                assert body["daily_achievement_rate"] == 40
                assert body["kept_count"] == 2
                assert body["weekly_fish_count"] == 1
                assert body["marble_earned"] == {
                    "marble_type": "CIDER_GREEN",
                    "earned_count": 1,
                    "today_glass_count": None,
                    "today_glass_limit": None,
                }
                assert len(body["items"]) == 6
                res = await client.post(f"{base}/checklist/close", json={"log_date": str(TODAY)}, headers=headers)
                assert res.json()["marble_earned"]["earned_count"] == 0

                res = await client.get(f"{base}/checklist", params={"date": str(TODAY)}, headers=headers)
                assert res.json()["is_closed"] is True
                assert res.json()["confirmed_meals"] == []

                res = await client.get("/api/v1/challenges/active", headers=headers)
                dit = res.json()["items"][0]
                assert dit["actual_value"] == 0.4
                assert dit["achievement_rate"] == 13  # 0.4 ÷ 3일
                assert dit["weekly_recorded_days"] == 1 and dit["is_today_closed"] is True

                res = await client.post(
                    f"{base}/checklist/close",
                    json={"log_date": str(TODAY - timedelta(days=3))},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST
