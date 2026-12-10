"""챌린지 API 테스트 공통 준비 — 테스트 DB는 마이그레이션 초기 데이터가 없어 챌린지·운동 종목을 직접 넣는다."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import date, datetime
from typing import Any
from unittest.mock import patch

from httpx import AsyncClient

from app.core import config
from app.models.assessments import ExerciseRestriction, Questionnaire, SmokingStatus
from app.models.challenges import Challenge, ExerciseType
from app.models.consents import Consent, ConsentType
from app.models.enums import YesNoUnknown
from app.models.users import User

TODAY = date(2026, 12, 9)  # 수요일 (주 시작 2026-12-07)
PASSWORD = "Password123!"

CHALLENGES: list[dict[str, Any]] = [
    dict(
        id=110,
        code="DIT-10",
        category="DIET",
        title="식단 사진 기록",
        description="식습관 확인",
        challenge_cycle="WEEKLY",
        goal_type="DAILY_CHECKLIST",
        level_targets={"level_1": 3, "level_2": 5, "level_3": 7, "unit": "일"},
        intensity=None,
        clinical_guideline_ref="G1,G2",
        verify_method="PHOTO,BUTTON",
        is_physical=False,
    ),
    dict(
        id=211,
        code="ACT-11",
        category="ACTIVITY",
        title="제자리 걷기",
        description="1분 한 판",
        challenge_cycle="WEEKLY",
        goal_type="WEEKLY_TOTAL",
        level_targets={"level_1": 60, "level_2": 100, "level_3": 150, "unit": "분"},
        intensity="LIGHT",
        clinical_guideline_ref="G7,G1,G5,G6",
        verify_method="CAMERA,TIMER,BUTTON",
        is_physical=True,
    ),
    dict(
        id=212,
        code="ACT-12",
        category="ACTIVITY",
        title="스쿼트",
        description="1분 스쿼트",
        challenge_cycle="WEEKLY",
        goal_type="WEEKLY_DAYS",
        level_targets={"level_1": 1, "level_2": 2, "level_3": 3, "unit": "일"},
        intensity="MODERATE",
        clinical_guideline_ref="G5,G6,G1,R12",
        verify_method="CAMERA,TIMER,BUTTON",
        is_physical=True,
    ),
    dict(
        id=213,
        code="ACT-13",
        category="ACTIVITY",
        title="앉아서 팔 들기",
        description="앉아서 1분",
        challenge_cycle="WEEKLY",
        goal_type="WEEKLY_DAYS",
        level_targets={"level_1": 3, "level_2": 5, "level_3": 5, "unit": "일"},
        intensity="LIGHT",
        clinical_guideline_ref="G6",
        verify_method="CAMERA,TIMER,BUTTON",
        is_physical=True,
    ),
    dict(
        id=310,
        code="SMK-10",
        category="SMOKING",
        title="금연 연속 일수",
        description="출석부",
        challenge_cycle="DAILY",
        goal_type="STREAK",
        level_targets=None,
        intensity=None,
        clinical_guideline_ref="G1",
        verify_method="BUTTON",
        is_physical=False,
    ),
]

EXERCISE_TYPES: list[dict[str, Any]] = [
    dict(id=11, name="제자리 걷기", exercise_class="AEROBIC", default_intensity="LIGHT", is_seated=False, sort_order=1),
    dict(id=12, name="스쿼트", exercise_class="STRENGTH", default_intensity="MODERATE", is_seated=False, sort_order=2),
    dict(
        id=1, name="빠르게 걷기", exercise_class="AEROBIC", default_intensity="MODERATE", is_seated=False, sort_order=4
    ),
    dict(
        id=14,
        name="헬스 – 근력",
        exercise_class="STRENGTH",
        default_intensity="MODERATE",
        is_seated=False,
        sort_order=12,
    ),
    dict(
        id=13,
        name="앉아서 하는 운동",
        exercise_class="STRENGTH",
        default_intensity="LIGHT",
        is_seated=True,
        sort_order=18,
    ),
    # 마이그레이션 3_20261209230000_exercise_other 와 같은 "기타(직접 입력)" 행
    dict(id=19, name="기타", exercise_class="AEROBIC", default_intensity="LIGHT", is_seated=False, sort_order=19),
]


async def seed_master() -> None:
    for c in CHALLENGES:
        if not await Challenge.filter(id=c["id"]).exists():
            await Challenge.create(**c)
    for e in EXERCISE_TYPES:
        if not await ExerciseType.filter(id=e["id"]).exists():
            await ExerciseType.create(**e)


async def signup(client: AsyncClient, email: str, sex: str = "FEMALE") -> tuple[dict[str, str], User]:
    await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": PASSWORD, "sex": sex, "birth_date": "1975-03-03"},
    )
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    user = await User.get(email=email)
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user


async def give_consent(user: User, agreed: bool = True) -> None:
    await Consent.create(
        user_id=user.id,
        consent_type=ConsentType.HEALTH_DATA,
        document_version="v1",
        agreed=agreed,
        agreed_at=datetime.now(config.TIMEZONE),
    )


async def make_questionnaire(
    user: User,
    restriction: ExerciseRestriction | None = ExerciseRestriction.NONE,
    smoking: SmokingStatus = SmokingStatus.NEVER,
    diet_restriction: YesNoUnknown = YesNoUnknown.NO,
) -> Questionnaire:
    return await Questionnaire.create(
        user_id=user.id,
        exercise_restriction=restriction,
        smoking_status=smoking,
        diet_restriction=diet_restriction,
        is_completed=True,
        completed_at=datetime.now(config.TIMEZONE),
    )


@contextmanager
def fixed_today(d: date = TODAY) -> Iterator[None]:
    """서비스가 쓰는 '오늘(한국 시간)'을 고정한다. 주 중간 시작 비율 계산이 요일에 따라 달라지기 때문."""
    targets = [
        "app.services.challenge_service.today_kst",
        "app.services.challenge_activity.today_kst",
        "app.services.challenge_gamification.today_kst",
    ]
    with ExitStack() as stack:
        for t in targets:
            stack.enter_context(patch(t, return_value=d))
        yield
