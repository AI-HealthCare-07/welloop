"""식단 기록 — 음식명 직접 입력 (API 52~53-2, REQ-FOOD-002, SR-018·039).

사진·섭취량·칼로리·영양소·끼니 등급은 저장하거나 계산하지 않는다. 일반 식습관 안내는 고정 문구 규칙으로만
만든다(LLM 미사용). 식단 기록 저장만으로 DIT-10 확인 항목을 달성 처리하지 않는다(REQ-FOOD-003).
"""

from datetime import datetime, timedelta

from fastapi import status

from app.core import config
from app.dtos.challenge_diet import DietCreateRequest, DietListResponse, DietResponse, DietUpdateRequest, FoodItem
from app.models.assessments import RecordChangeType
from app.models.challenges import MealItem, MealLog, MealType
from app.models.users import User
from app.repositories.challenge_repository import ChallengeRepository
from app.services.challenge_consent import api_error, not_found, now_kst, require_health_consent, validation_error

PAST_DAYS_LIMIT = 7  # 신규 과거 기록은 최근 7일 (ERD meal_logs)
FUTURE_SKEW = timedelta(minutes=10)
DISCLAIMER = (
    "식단 기록 안내는 일반적인 식습관 참고 정보이며, 정밀 영양소 분석이나 의학적 식사 처방을 대체하지 않습니다."
)
DEFAULT_FEEDBACK = "오늘 드신 음식을 기록했어요. 일일 식사 확인 표에서 지킨 항목을 직접 체크해 보세요."

# 음식명 키워드 → 일반 식습관 안내 (설계서 5.1 확인 항목 근거 G1·G2). 등급·판정 표현 없음
FEEDBACK_RULES: list[tuple[tuple[str, ...], str]] = [
    (("고등어", "꽁치", "삼치", "연어", "정어리", "전갱이", "청어"), "등푸른 생선은 주 2회 정도 챙겨 보세요."),
    (("잡곡", "현미", "보리", "귀리", "통밀", "오트"), "잡곡·통곡물을 챙기셨네요."),
    (("나물", "샐러드", "채소", "쌈", "브로콜리", "시금치"), "채소 반찬을 함께 드셨네요."),
    (("찌개", "전골", "국밥"), "국물은 먹지 않거나 반만 드셔 보세요."),
    (("튀김", "과자", "빵", "치킨", "도넛"), "튀김·과자·빵은 쉬는 날을 정해 보세요."),
]
SOUP_SUFFIXES = ("국", "탕")  # 된장국·갈비탕 등 (설탕·사탕 같은 오탐을 줄이려고 끝 글자만 본다)
SOUP_MESSAGE = "국물은 먹지 않거나 반만 드셔 보세요."


def build_feedback(food_names: list[str]) -> str:
    messages = []
    for keywords, message in FEEDBACK_RULES:
        if any(k in name for name in food_names for k in keywords):
            messages.append(message)
    soup = any(name.endswith(SOUP_SUFFIXES) and not name.endswith(("사탕", "설탕")) for name in food_names)
    if soup and SOUP_MESSAGE not in messages:
        messages.append(SOUP_MESSAGE)
    return " ".join(messages) if messages else DEFAULT_FEEDBACK


def _to_kst(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=config.TIMEZONE)
    return dt.astimezone(config.TIMEZONE)


def _check_eaten_at(eaten_at: datetime) -> datetime:
    kst = _to_kst(eaten_at)
    now = now_kst()
    if kst > now + FUTURE_SKEW:
        raise validation_error("아직 오지 않은 시간은 기록할 수 없어요.")
    if kst.date() < now.date() - timedelta(days=PAST_DAYS_LIMIT):
        raise validation_error("식단은 최근 7일 안의 식사만 새로 기록할 수 있어요.")
    return kst


async def _response(log: MealLog) -> DietResponse:
    items = await MealItem.filter(meal_log_id=log.id).order_by("id")
    return DietResponse(
        diet_analysis_id=log.id,
        input_source=log.input_source,
        meal_date=log.meal_date,
        meal_type=log.meal_type,
        foods=[FoodItem(food_name=i.food_name) for i in items],
        feedback_content=log.feedback_content,
        eaten_at=_to_kst(log.eaten_at),
        disclaimer=DISCLAIMER,
        created_at=log.created_at,
        updated_at=log.updated_at,
    )


class DietService:
    def __init__(self) -> None:
        self.repo = ChallengeRepository()

    async def create(self, user: User, data: DietCreateRequest) -> DietResponse:
        await require_health_consent(user)
        if not data.is_user_confirmed:
            raise validation_error("음식명을 확인한 뒤 저장해 주세요.")
        eaten_at = _check_eaten_at(data.eaten_at)
        names = [f.food_name for f in data.foods]
        log = await MealLog.create(
            user_id=user.id,
            eaten_at=eaten_at,
            meal_date=eaten_at.date(),
            meal_type=data.meal_type,
            input_source=data.input_source,
            feedback_content=build_feedback(names),
        )
        for name in names:
            await MealItem.create(meal_log_id=log.id, food_name=name)
        return await _response(log)

    async def list(
        self,
        user: User,
        from_date,
        to_date,
        meal_type: MealType | None,
        page: int,
        size: int,
    ) -> DietListResponse:
        """동의 철회·제한 계정도 본인 기록은 볼 수 있다 (SR-037)."""
        if from_date and to_date and from_date > to_date:
            raise validation_error("시작일이 종료일보다 늦어요.")
        qs = MealLog.filter(user_id=user.id)
        if from_date:
            qs = qs.filter(meal_date__gte=from_date)
        if to_date:
            qs = qs.filter(meal_date__lte=to_date)
        if meal_type:
            qs = qs.filter(meal_type=meal_type)
        total = await qs.count()
        logs = await qs.order_by("-eaten_at", "-id").offset((page - 1) * size).limit(size)
        return DietListResponse(items=[await _response(m) for m in logs], total=total, page=page, size=size)

    async def _own(self, user: User, diet_analysis_id: int) -> MealLog:
        log = await MealLog.get_or_none(id=diet_analysis_id, user_id=user.id)
        if log is None:
            raise not_found("식단 기록을 찾을 수 없어요.")
        return log

    async def update(self, user: User, diet_analysis_id: int, data: DietUpdateRequest) -> DietResponse:
        await require_health_consent(user, allow_restricted=True)  # 정정 권리 (SR-037)
        log = await self._own(user, diet_analysis_id)
        sent = data.model_dump(exclude_unset=True)
        changed: list[str] = []
        if data.meal_type is not None and data.meal_type != log.meal_type:
            log.meal_type = data.meal_type
            changed.append("meal_type")
        if data.eaten_at is not None:
            eaten_at = _check_eaten_at(data.eaten_at)
            log.eaten_at = eaten_at
            log.meal_date = eaten_at.date()
            changed.append("eaten_at")
        if "foods" in sent and data.foods is None:
            raise validation_error("음식을 한 개 이상 입력해 주세요.")
        if data.foods is not None:
            names = [f.food_name for f in data.foods]
            await MealItem.filter(meal_log_id=log.id).delete()
            for name in names:
                await MealItem.create(meal_log_id=log.id, food_name=name)
            log.feedback_content = build_feedback(names)
            changed.append("foods")
        if changed:
            await log.save()
            await self.repo.add_change_log(user.id, "meal_logs", log.id, RecordChangeType.UPDATE, changed, now_kst())
        return await _response(log)

    async def delete(self, user: User, diet_analysis_id: int) -> None:
        """본인 기록 삭제 권리 행사 — 동의 확인 없이 허용 (SR-037)."""
        log = await self._own(user, diet_analysis_id)
        await MealItem.filter(meal_log_id=log.id).delete()
        await log.delete()
        await self.repo.add_change_log(user.id, "meal_logs", diet_analysis_id, RecordChangeType.DELETE, None, now_kst())

    @staticmethod
    def photo_recognize_not_ready() -> None:
        """식단 사진 인식(REQ-FOOD-001)은 P1·외부 서비스 검토(SR-041) 전이라 준비 중이다. 사진을 받지 않는다."""
        raise api_error(
            status.HTTP_501_NOT_IMPLEMENTED,
            "NOT_IMPLEMENTED",
            "식단 사진 인식은 준비 중이에요. 음식명을 직접 입력해 주세요.",
        )
