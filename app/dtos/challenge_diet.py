"""식단 기록 DTO (API 명세서 v0.2 05 구역 52~53-2, REQ-FOOD-002). 섭취량·칼로리·등급 없음 (IN-083 폐기)."""

from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.models.challenges import DietInputSource, MealType


def _strip_food_name(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("음식명을 입력해 주세요.")
    return v


FoodName = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_strip_food_name)]


class FoodItem(BaseModel):
    food_name: FoodName


class DietCreateRequest(BaseModel):
    input_source: DietInputSource = DietInputSource.DIRECT
    is_user_confirmed: bool
    meal_type: MealType
    eaten_at: datetime
    foods: Annotated[list[FoodItem], Field(min_length=1, max_length=30)]


class DietUpdateRequest(BaseModel):
    meal_type: MealType | None = None
    eaten_at: datetime | None = None
    foods: Annotated[list[FoodItem] | None, Field(min_length=1, max_length=30)] = None


class DietResponse(BaseModel):
    diet_analysis_id: int
    input_source: DietInputSource
    meal_date: date
    meal_type: MealType
    foods: list[FoodItem]
    feedback_content: str | None
    challenge_auto_completed: bool = False  # 식단 기록만으로 DIT-10 달성을 확정하지 않음 (REQ-FOOD-003)
    eaten_at: datetime
    disclaimer: str
    created_at: datetime
    updated_at: datetime


class DietListResponse(BaseModel):
    items: list[DietResponse]
    total: int
    page: int
    size: int
