"""하루 영양소 합계 (REQ-FOOD-004, 챌린지 설계서 v0.3 5.1, TBD-036).

- 사용자가 확인한 음식 이름을 app/data/food_nutrients.json(식약처 자료)에서 찾아 1인분씩 더한다. 저장하지 않고 조회할 때 계산한다.
- 자료에 없는 음식은 0으로 더하지 않고 이름을 따로 알린다. 음식은 찾았지만 값이 없는 영양소도 개수를 따로 알린다.
- 부족·과다 판단과 안내 문장은 화면(frontend/src/logic/nutrition.ts)이 성별·나이 기준으로 만든다.
- 에너지는 포화지방 비율을 내는 데만 쓰고 응답에 넣지 않는다 (SR-018).
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from app.dtos.challenge_diet import DietNutritionResponse, NutrientMissing, NutrientTotals
from app.models.challenges import MealItem, MealType
from app.models.users import User
from app.services.challenge_consent import require_health_consent
from app.services.food_names import food_key

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "food_nutrients.json"
FAT_KCAL_PER_G = 9


class Food(NamedTuple):
    """1인분 값. 자료에 값이 없으면 None."""

    name: str
    serving: float
    energy_kcal: float | None
    protein_g: float | None
    fiber_g: float | None
    calcium_mg: float | None
    saturated_fat_g: float | None
    sodium_mg: float | None
    cholesterol_mg: float | None


class FoodTable(NamedTuple):
    foods: dict[str, Food]  # 자료의 음식 코드 → 1인분 값
    codes: dict[str, str]  # food_key(이름) → 음식 코드
    source: str
    data_version: str

    def find(self, name: str) -> Food | None:
        code = self.codes.get(food_key(name))
        return self.foods[code] if code else None


@lru_cache(maxsize=1)
def food_table() -> FoodTable:
    raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return FoodTable(
        foods={code: Food(*values) for code, values in raw["foods"].items()},
        codes=raw["index"],
        source=raw["source"],
        data_version=raw["data_version"],
    )


def _total(values: list[float | None], digits: int = 1) -> float:
    return round(sum(v for v in values if v is not None), digits)


def _lacking(values: list[float | None]) -> int:
    return sum(v is None for v in values)


def sum_nutrition(names: list[str]) -> tuple[NutrientTotals, NutrientMissing, int, list[str]]:
    """음식 이름마다 1인분을 더한다. (합계, 값이 없는 음식 수, 찾은 음식 수, 찾지 못한 이름)"""
    table = food_table()
    found = [(name, table.find(name)) for name in names]
    foods = [food for _, food in found if food]
    unknown = list(dict.fromkeys(name for name, food in found if food is None))

    # 비율은 두 값이 모두 있는 음식만으로 낸다
    fat = [(f.saturated_fat_g, f.energy_kcal) for f in foods]
    known_fat = [(s, e) for s, e in fat if s is not None and e is not None]
    energy = sum(e for _, e in known_fat)
    fat_pct = round(sum(s for s, _ in known_fat) * FAT_KCAL_PER_G / energy * 100, 1) if energy else None

    totals = NutrientTotals(
        fiber_g=_total([f.fiber_g for f in foods]),
        protein_g=_total([f.protein_g for f in foods]),
        calcium_mg=_total([f.calcium_mg for f in foods], 0),
        sodium_mg=_total([f.sodium_mg for f in foods], 0),
        saturated_fat_energy_pct=fat_pct,
        cholesterol_mg=_total([f.cholesterol_mg for f in foods], 0),
    )
    missing = NutrientMissing(
        fiber_g=_lacking([f.fiber_g for f in foods]),
        protein_g=_lacking([f.protein_g for f in foods]),
        calcium_mg=_lacking([f.calcium_mg for f in foods]),
        sodium_mg=_lacking([f.sodium_mg for f in foods]),
        saturated_fat_energy_pct=len(fat) - len(known_fat),
        cholesterol_mg=_lacking([f.cholesterol_mg for f in foods]),
    )
    return totals, missing, len(foods), unknown


async def day_nutrition(user: User, day: date) -> DietNutritionResponse:
    await require_health_consent(user)
    items = (
        await MealItem.filter(meal_log__user_id=user.id, meal_log__meal_date=day)
        .order_by("id")
        .values_list("meal_log__meal_type", "food_name")
    )
    # 화면은 한 끼에 같은 음식을 한 번만 보여 준다. 두 번 남겨도 한 번만 더해 화면과 맞춘다.
    eaten: dict[tuple[MealType, str], str] = {(meal, food_key(name)): name for meal, name in reversed(items)}
    totals, missing, found, unknown = sum_nutrition(list(reversed(eaten.values())))
    table = food_table()
    meals = {meal for meal, _ in eaten}
    return DietNutritionResponse(
        meal_date=day,
        recorded_meals=[m for m in MealType if m in meals],
        food_count=len(eaten),
        found_food_count=found,
        nutrients=totals,
        missing_values=missing,
        unknown_foods=unknown,
        source=table.source,
        data_version=table.data_version,
    )
