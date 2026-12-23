"""하루 영양소 합계 (API 53-3, REQ-FOOD-004, 설계서 v0.3 5.1)."""

from datetime import datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.services.diet_nutrition import Food, FoodTable, food_table, sum_nutrition
from app.services.food_names import food_key
from app.tests.challenge_apis.helpers import give_consent, signup

URL = "/api/v1/diet-analyses/nutrition"


def test_same_food_written_differently_is_found() -> None:
    table = food_table()
    for a, b in [
        ("계란찜", "달걀 찜"),
        ("흰쌀밥", "쌀밥"),
        ("시금치 된장국", "시금치된장국"),
        ("김치", "배추김치"),
        ("소세지 볶음", "소시지볶음"),
        ("la갈비", "LA갈비"),
    ]:
        assert table.find(a) is not None
        assert table.find(a) == table.find(b)
    assert table.find("없는음식이름") is None


def test_every_name_points_to_a_food_with_a_serving() -> None:
    table = food_table()
    assert set(table.codes.values()) <= set(table.foods)
    assert all(0 < food.serving <= 1500 for food in table.foods.values())
    assert all(food_key(name) == name for name in table.codes)


def test_soup_keeps_its_serving_and_steamed_dish_is_reduced() -> None:
    """국물까지 잰 국·찌개·면은 자료의 1인분 중량을 쓰고, 여럿이 나눠 먹는 찜은 줄인다 (#300)."""
    table = food_table()
    names = ("울면", "연포탕", "부대찌개", "우럭매운탕", "대구탕", "삼계탕", "해물찜")
    servings = {name: food.serving for name in names if (food := table.find(name))}
    assert servings == {
        "울면": 1000,
        "연포탕": 1000,
        "부대찌개": 600,
        "우럭매운탕": 600,
        "대구탕": 760.5,
        "삼계탕": 900,
        "해물찜": 200,
    }


def test_milk_and_tofu_are_found() -> None:
    """칼슘 안내가 권하는 우유·두부를 남겨도 판단이 보류되지 않는다 (#300)."""
    totals, missing, found, unknown = sum_nutrition(["우유", "생두부", "두유", "플레인 요거트"])
    assert (found, unknown) == (4, [])
    assert set(missing.model_dump().values()) == {0}
    assert totals.calcium_mg > 400
    assert food_table().find("그릭요거트") != food_table().find("요거트")


def test_fruit_nuts_and_raw_vegetables_are_found() -> None:
    """과일·견과류·생채소를 남겨도 판단이 보류되지 않는다 (#300)."""
    names = ["사과", "감귤", "참외", "아몬드", "땅콩", "상추", "방울 토마토"]
    _, missing, found, unknown = sum_nutrition(names)
    assert (found, unknown) == (len(names), [])
    assert set(missing.model_dump().values()) == {0}
    servings = [food.serving for name in names if (food := food_table().find(name))]
    assert servings == [100, 100, 150, 10, 10, 70, 70]


def test_sum_adds_one_serving_each_and_reports_unknown_foods() -> None:
    rice, kimchi = food_table().find("잡곡밥"), food_table().find("배추김치")
    assert rice and kimchi and rice.sodium_mg is not None and kimchi.sodium_mg is not None
    totals, missing, found, unknown = sum_nutrition(["잡곡밥", "배추김치", "없는음식이름"])
    assert totals.sodium_mg == round(rice.sodium_mg + kimchi.sodium_mg)
    assert unknown == ["없는음식이름"]
    assert (found, missing.sodium_mg) == (2, 0)


def test_missing_value_is_counted_not_added_as_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    foods = {
        "A": Food("가", 100, 100, 5, 1, 10, 2, 100, 0),
        "B": Food("나", 100, 300, 5, None, 10, None, 100, 0),
    }
    table = FoodTable(foods=foods, codes={"가": "A", "나": "B"}, source="", data_version="")
    monkeypatch.setattr("app.services.diet_nutrition.food_table", lambda: table)
    totals, missing, _, _ = sum_nutrition(["가", "나"])
    assert (totals.fiber_g, missing.fiber_g) == (1, 1)
    # 포화지방 값이 없는 음식은 비율의 분모에서도 뺀다: 2g × 9kcal ÷ 100kcal
    assert (totals.saturated_fat_energy_pct, missing.saturated_fat_energy_pct) == (18.0, 1)


def test_no_known_food_has_no_fat_ratio() -> None:
    totals, _, found, unknown = sum_nutrition(["없는음식이름"])
    assert (found, totals.saturated_fat_energy_pct) == (0, None)
    assert unknown == ["없는음식이름"]


class TestDayNutritionApi(TestCase):
    async def test_day_total(self) -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers, user = await signup(client, "nutrition@example.com")
            now = datetime.now(config.TIMEZONE).replace(microsecond=0)
            params = {"meal_date": now.date().isoformat()}
            res = await client.get(URL, params=params, headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN
            await give_consent(user)

            async def eat(meal: str, at: datetime, *names: str) -> None:
                body = {
                    "input_source": "DIRECT",
                    "is_user_confirmed": True,
                    "meal_type": meal,
                    "eaten_at": at.isoformat(),
                    "foods": [{"food_name": n} for n in names],
                }
                created = await client.post("/api/v1/diet-analyses", json=body, headers=headers)
                assert created.status_code == status.HTTP_201_CREATED, created.text

            await eat("LUNCH", now, "잡곡밥", "된장국")
            await eat("LUNCH", now, "잡곡밥")  # 같은 끼니에 두 번 남겨도 화면처럼 한 번
            await eat("BREAKFAST", now, "잡곡밥", "없는음식이름")
            await eat("DINNER", now - timedelta(days=1), "라면")  # 다른 날

            res = await client.get(URL, params=params, headers=headers)
            assert res.status_code == status.HTTP_200_OK, res.text
            body = res.json()
            assert body["recorded_meals"] == ["BREAKFAST", "LUNCH"]
            assert (body["food_count"], body["found_food_count"]) == (4, 3)
            assert body["unknown_foods"] == ["없는음식이름"]
            expected, _, _, _ = sum_nutrition(["잡곡밥", "된장국", "잡곡밥"])
            assert body["nutrients"] == expected.model_dump()
            assert "kcal" not in res.text and "energy_kcal" not in res.text  # 칼로리는 내보내지 않는다 (SR-018)

            headers2, user2 = await signup(client, "nutrition_other@example.com")
            await give_consent(user2)
            res = await client.get(URL, params=params, headers=headers2)
            assert res.json()["food_count"] == 0
