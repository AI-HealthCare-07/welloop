"""게이미피케이션·단계 조정 제안·운동 종목·식단 기록 API (API 35·35-1·43·43-1·52~53-2). 51-1 사진 인식은 test_food_photo_recognize.py."""

from datetime import datetime, timedelta

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.assessments import ExerciseRestriction
from app.models.challenges import WeeklySummary
from app.tests.challenge_apis.helpers import TODAY, fixed_today, give_consent, make_questionnaire, seed_master, signup

BASE = "http://test"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url=BASE)


class TestGamification(TestCase):
    async def test_summary_marbles_and_transition(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "game@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            with fixed_today():
                res = await client.get("/api/v1/gamification/summary", headers=headers)
                assert res.status_code == status.HTTP_200_OK
                body = res.json()
                assert body["total_collected_marbles"] == 0
                assert body["current_week_report_card"]["result"] == "NO_RECORD"
                assert body["current_week_report_card"]["stamp_label"] is None
                assert body["earned_king_marbles"] == []

                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 211}]}, headers=headers
                )
                uc_id = res.json()["assigned_items"][0]["user_challenge_id"]
                await client.post(
                    "/api/v1/activity-logs",
                    json={
                        "log_date": str(TODAY),
                        "source": "TIMER",
                        "user_challenge_id": uc_id,
                        "exercise_type_id": 11,
                        "rounds": 50,
                        "minutes": 50,
                        "intensity": "LIGHT",
                    },
                    headers=headers,
                )
                res = await client.get("/api/v1/gamification/summary", headers=headers)
                card = res.json()["current_week_report_card"]
                assert card["overall_rate"] == 100 and card["result"] == "ACHIEVED"
                assert card["stamp_label"] == "참 잘했어요" and card["is_threshold_met"] is True
                assert res.json()["total_collected_marbles"] == 12  # 하루 상한

                res = await client.get(
                    "/api/v1/marbles",
                    params={"from_date": str(TODAY - timedelta(days=2)), "to_date": str(TODAY)},
                    headers=headers,
                )
                body = res.json()
                assert body["by_type"] == {"glass": 12, "cider_green": 0, "amber": 0, "king_marbles_p2": 0}
                assert body["today_glass_status"] == {"date": str(TODAY), "earned_today": 12, "daily_limit": 12}
                assert [d["date"] for d in body["daily_history"]] == [
                    str(TODAY),
                    str(TODAY - timedelta(days=1)),
                    str(TODAY - timedelta(days=2)),
                ]
                assert "교환되지 않습니다" in body["notice"]
                res = await client.get(
                    "/api/v1/marbles",
                    params={"from_date": str(TODAY), "to_date": str(TODAY - timedelta(days=1))},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST

                res = await client.get("/api/v1/challenges/weekly-transition", headers=headers)
                assert res.status_code == status.HTTP_200_OK
                body = res.json()
                assert body["effective_from_monday"] == "2026-12-14"
                assert body["items"][0]["suggestion_type"] is None  # 지난주 기록 없음
                res = await client.post(
                    "/api/v1/challenges/weekly-transition",
                    json={"decisions": [{"user_challenge_id": uc_id, "status": "ACCEPTED"}]},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.post(
                    "/api/v1/challenges/weekly-transition",
                    json={"decisions": [{"user_challenge_id": uc_id, "status": "DECLINED"}]},
                    headers=headers,
                )
                assert res.json() == {"processed_count": 1, "accepted_count": 0, "effective_from_monday": "2026-12-14"}

    async def test_level_up_suggestion_after_two_full_weeks(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "levelup@example.com")
            await give_consent(user)
            await make_questionnaire(user, ExerciseRestriction.NONE)
            start = TODAY - timedelta(days=16)  # 2주 전 월요일 (11/23)
            with fixed_today(start):
                res = await client.post(
                    "/api/v1/challenges/active", json={"selections": [{"challenge_id": 212}]}, headers=headers
                )
                uc_id = res.json()["assigned_items"][0]["user_challenge_id"]
            for day in (start, start + timedelta(days=7)):  # 두 주 모두 스쿼트 1판 (1단계 주 1일)
                with fixed_today(day):
                    res = await client.post(
                        "/api/v1/activity-logs",
                        json={
                            "log_date": str(day),
                            "source": "TIMER",
                            "user_challenge_id": uc_id,
                            "exercise_type_id": 12,
                            "rounds": 1,
                            "minutes": 1,
                            "intensity": "MODERATE",
                        },
                        headers=headers,
                    )
                    assert res.status_code == status.HTTP_201_CREATED, res.text
            with fixed_today():
                res = await client.get("/api/v1/challenges/weekly-transition", headers=headers)
                item = res.json()["items"][0]
                assert item["suggestion_type"] == "LEVEL_UP" and item["suggested_level"] == 2
                assert [w["result"] for w in item["recent_weeks"]] == ["ACHIEVED", "ACHIEVED"]
                res = await client.post(
                    "/api/v1/challenges/weekly-transition",
                    json={
                        "decisions": [{"user_challenge_id": uc_id, "status": "ACCEPTED", "suggestion_type": "LEVEL_UP"}]
                    },
                    headers=headers,
                )
                assert res.json()["accepted_count"] == 1
                res = await client.get("/api/v1/challenges/active", headers=headers)
                item = res.json()["items"][0]
                assert item["current_level"] == 2 and item["week_level"] == 1
                res = await client.get("/api/v1/gamification/summary", headers=headers)
                assert res.json()["challenge_streak"]["current_weeks"] == 2
                # 끝난 두 주의 주간 요약에 기록한 날(운동 기록 1일씩)이 남는다 (알림 「기록한 날 N일」)
                rows = await WeeklySummary.filter(user_id=user.id).order_by("week_start")
                assert [(r.week_start, r.recorded_days) for r in rows] == [(start, 1), (start + timedelta(days=7), 1)]


class TestExerciseTypes(TestCase):
    async def test_list(self) -> None:
        await seed_master()
        async with _client() as client:
            headers, _ = await signup(client, "types@example.com")
            res = await client.get("/api/v1/exercise-types", headers=headers)
        assert res.status_code == status.HTTP_200_OK
        items = res.json()["items"]
        assert items[0] == {
            "exercise_type_id": 11,
            "name": "제자리 걷기",
            "exercise_class": "AEROBIC",
            "default_intensity": "LIGHT",
            "is_seated": False,
        }
        assert any(i["is_seated"] for i in items)
        assert any(i["name"] == "기타" for i in items)

    async def test_other_exercise_requires_custom_name(self) -> None:
        """'기타(직접 입력)': 종목명·체감 강도 필수, 목록 종목에는 직접 입력 이름을 저장하지 않음."""
        await seed_master()
        async with _client() as client:
            headers, user = await signup(client, "types_other@example.com")
            await give_consent(user)
            with fixed_today():
                base = {"log_date": str(TODAY), "source": "MANUAL", "exercise_type_id": 19, "minutes": 20}
                for extra in ({"intensity": "MODERATE"}, {"intensity": "MODERATE", "custom_name": "  "}):
                    res = await client.post("/api/v1/activity-logs", json={**base, **extra}, headers=headers)
                    assert res.status_code == status.HTTP_400_BAD_REQUEST
                    assert res.json()["code"] == "VALIDATION_ERROR"
                res = await client.post(
                    "/api/v1/activity-logs", json={**base, "custom_name": " 파크골프 "}, headers=headers
                )
                assert res.status_code == status.HTTP_400_BAD_REQUEST  # 체감 강도 누락
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={**base, "custom_name": " 파크골프 ", "intensity": "MODERATE"},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_201_CREATED, res.text
                body = res.json()
                assert body["custom_name"] == "파크골프"
                assert body["intensity"] == "MODERATE"
                log_id = body["log_id"]
                res = await client.patch(f"/api/v1/activity-logs/{log_id}", json={"custom_name": ""}, headers=headers)
                assert res.status_code == status.HTTP_400_BAD_REQUEST
                res = await client.patch(
                    f"/api/v1/activity-logs/{log_id}", json={"custom_name": "줄넘기"}, headers=headers
                )
                assert res.json()["custom_name"] == "줄넘기"
                # 목록 종목: custom_name 은 무시
                res = await client.post(
                    "/api/v1/activity-logs",
                    json={**base, "exercise_type_id": 1, "custom_name": "아무거나", "intensity": "LIGHT"},
                    headers=headers,
                )
                assert res.status_code == status.HTTP_201_CREATED
                assert res.json()["custom_name"] is None


class TestDietAnalyses(TestCase):
    async def test_crud_and_rules(self) -> None:
        async with _client() as client:
            headers, user = await signup(client, "diet@example.com")
            now = datetime.now(config.TIMEZONE).replace(microsecond=0)
            payload = {
                "input_source": "DIRECT",
                "is_user_confirmed": True,
                "meal_type": "LUNCH",
                "eaten_at": now.isoformat(),
                "foods": [{"food_name": "고등어구이"}, {"food_name": " 잡곡밥 "}, {"food_name": "된장국"}],
            }
            res = await client.post("/api/v1/diet-analyses", json=payload, headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN
            await give_consent(user)
            res = await client.post("/api/v1/diet-analyses", json=payload, headers=headers)
            assert res.status_code == status.HTTP_201_CREATED, res.text
            body = res.json()
            assert [f["food_name"] for f in body["foods"]] == ["고등어구이", "잡곡밥", "된장국"]
            assert body["challenge_auto_completed"] is False
            assert "등푸른 생선" in body["feedback_content"] and "국물" in body["feedback_content"]
            diet_id = body["diet_analysis_id"]

            res = await client.post(
                "/api/v1/diet-analyses", json={**payload, "is_user_confirmed": False}, headers=headers
            )
            assert res.status_code == status.HTTP_400_BAD_REQUEST
            res = await client.post(
                "/api/v1/diet-analyses",
                json={**payload, "eaten_at": (now - timedelta(days=8)).isoformat()},
                headers=headers,
            )
            assert res.status_code == status.HTTP_400_BAD_REQUEST
            res = await client.post("/api/v1/diet-analyses", json={**payload, "foods": []}, headers=headers)
            assert res.status_code == 400  # 스키마 검증 (빈 foods)

            res = await client.get("/api/v1/diet-analyses", params={"meal_type": "LUNCH"}, headers=headers)
            assert res.json()["total"] == 1
            res = await client.patch(
                f"/api/v1/diet-analyses/{diet_id}",
                json={"meal_type": "DINNER", "foods": [{"food_name": "시금치나물"}]},
                headers=headers,
            )
            assert res.status_code == status.HTTP_200_OK
            assert res.json()["meal_type"] == "DINNER"
            assert res.json()["foods"] == [{"food_name": "시금치나물"}]

            headers2, user2 = await signup(client, "diet_other@example.com")
            await give_consent(user2)
            res = await client.delete(f"/api/v1/diet-analyses/{diet_id}", headers=headers2)
            assert res.status_code == status.HTTP_404_NOT_FOUND
            res = await client.delete(f"/api/v1/diet-analyses/{diet_id}", headers=headers)
            assert res.status_code == status.HTTP_204_NO_CONTENT
            res = await client.get("/api/v1/diet-analyses", headers=headers)
            assert res.json()["total"] == 0
