"""식단 기록 DTO (API 명세서 v0.2 05 구역 52~53-2, REQ-FOOD-002). 섭취량·칼로리·등급 없음 (IN-083 폐기)."""

from datetime import date, datetime
from typing import Annotated, Literal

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


# ── 51-1 식단 사진 음식명 후보 인식 (미저장 · 확인 화면 프리필) ──


class FoodCandidate(BaseModel):
    food_name: str
    confidence: Literal["high", "medium", "low"]  # low면 화면에서 "이 음식이 맞나요?"로 따로 묻는다
    alternatives: list[str] = []  # 헷갈릴 때 고를 다른 후보(최대 3개)


class SuggestionBasis(BaseModel):
    item_code: str
    food_names: list[str]  # 이 음식을 보고 골랐어요


class PhotoRecognizeResponse(BaseModel):
    input_source: DietInputSource = DietInputSource.PHOTO_CONFIRMED
    detected_candidates: list[FoodCandidate]
    suggested_item_codes: list[str]
    suggestion_basis: list[SuggestionBasis]
    requires_user_confirmation: bool = True
    notice: str


# ── 53-3 하루 영양소 합계 (미저장 · 조회할 때 계산) ──


class NutrientTotals(BaseModel):
    """음식마다 1인분을 먹었다고 본 하루 합계. 에너지는 넣지 않는다 (SR-018)."""

    fiber_g: float
    protein_g: float
    calcium_mg: float
    sodium_mg: float
    saturated_fat_energy_pct: float | None  # 기록한 음식의 에너지 중 포화지방 비율(%). 계산할 음식이 없으면 null
    cholesterol_mg: float


class NutrientMissing(BaseModel):
    """음식은 찾았지만 그 영양소 값이 자료에 없는 음식 수."""

    fiber_g: int
    protein_g: int
    calcium_mg: int
    sodium_mg: int
    saturated_fat_energy_pct: int
    cholesterol_mg: int


class DietNutritionResponse(BaseModel):
    meal_date: date
    recorded_meals: list[MealType]
    food_count: int
    found_food_count: int  # 그중 자료에서 찾아 합계에 넣은 음식 수. 0이면 합계를 보여 주지 않는다
    nutrients: NutrientTotals
    missing_values: NutrientMissing
    unknown_foods: list[str]  # 자료에서 찾지 못해 합계에 없는 음식
    source: str
    data_version: str
