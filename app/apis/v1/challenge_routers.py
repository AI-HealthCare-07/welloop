"""챌린지·실천 기록·게이미피케이션·식단 기록 API (API 명세서 v0.2 04 구역 32~37·43·43-1, 05 구역 51-1~53-2).

모든 API는 로그인 필요, 본인 기록만 다룬다(남의 기록은 404, SR-003). 건강정보 입력·추천은 건강정보 처리 동의가
필요하고(REQ-AUTH-003), 조회·삭제는 본인 열람·삭제 권리로 동의 없이 허용한다(SR-037).
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import ORJSONResponse as Response
from fastapi.responses import Response as EmptyResponse
from pydantic import BaseModel

from app.dependencies.security import get_request_user
from app.dtos.challenge import (
    ActiveListResponse,
    ActivityLogRequest,
    ActivityLogResponse,
    ActivityLogUpdateRequest,
    AssignRequest,
    AssignResponse,
    ChecklistCloseRequest,
    ChecklistItemsRequest,
    ChecklistResponse,
    ExerciseTypeListResponse,
    GamificationSummaryResponse,
    MarblesResponse,
    ModifyRequest,
    ModifyResponse,
    RecommendationResponse,
    TransitionListResponse,
    TransitionRequest,
    TransitionResponse,
)
from app.dtos.challenge_diet import (
    DietCreateRequest,
    DietListResponse,
    DietNutritionResponse,
    DietResponse,
    DietUpdateRequest,
    PhotoRecognizeResponse,
)
from app.models.challenges import MealType
from app.models.users import User
from app.services.challenge_activity import ActivityLogService
from app.services.challenge_diet import DietService
from app.services.challenge_gamification import GamificationService
from app.services.challenge_service import ChallengeService
from app.services.diet_nutrition import day_nutrition
from app.services.food_recognition import recognize_food_photo

challenge_router = APIRouter(tags=["challenge"])

CurrentUser = Annotated[User, Depends(get_request_user)]
Challenges = Annotated[ChallengeService, Depends(ChallengeService)]
Activities = Annotated[ActivityLogService, Depends(ActivityLogService)]
Games = Annotated[GamificationService, Depends(GamificationService)]
Diets = Annotated[DietService, Depends(DietService)]
LogType = Literal["EXERCISE", "CHALLENGE"]


def _ok(model: BaseModel, code: int = status.HTTP_200_OK) -> Response:
    return Response(model.model_dump(mode="json"), status_code=code)


# ── 32~35 챌린지 ──


@challenge_router.get("/challenges/recommendations", response_model=RecommendationResponse)
async def get_recommendations(user: CurrentUser, service: Challenges) -> Response:
    """임상 지침 기반 추천 (REQ-CHAL-001~003·010). 운동 허용 범위·혈압 안전 제한 잠금 사유와 근거 키를 함께 준다."""
    return _ok(await service.recommendations(user))


@challenge_router.post("/challenges/active", response_model=AssignResponse, status_code=status.HTTP_201_CREATED)
async def assign_challenges(data: AssignRequest, user: CurrentUser, service: Challenges) -> Response:
    """수락한 챌린지 배정 (REQ-CHAL-002, IN-094). 안전 제외는 직접 선택에도 적용 (SR-020, SR-035)."""
    return _ok(await service.assign(user, data), status.HTTP_201_CREATED)


@challenge_router.get("/challenges/active", response_model=ActiveListResponse)
async def get_active_challenges(
    user: CurrentUser, service: Challenges, date_: Annotated[date | None, Query(alias="date")] = None
) -> Response:
    """진행 현황·주간 달성률(미집계 null)·금연 개근/정근 (REQ-CHAL-004·006, REQ-DASH-005)."""
    return _ok(await service.active_list(user, date_))


@challenge_router.patch("/challenges/active/{user_challenge_id}", response_model=ModifyResponse)
async def modify_active_challenge(
    user_challenge_id: int, data: ModifyRequest, user: CurrentUser, service: Challenges
) -> Response:
    """중단·잠시 쉬기·다시 시작·단계 변경·교체. 그만둔 챌린지는 미달성으로 치지 않는다 (REQ-CHAL-008)."""
    return _ok(await service.modify(user, user_challenge_id, data))


@challenge_router.get("/challenges/weekly-transition", response_model=TransitionListResponse)
async def get_weekly_transition(user: CurrentUser, service: Games) -> Response:
    """지난주 결과(4단계 + 기록 없음)와 단계 조정 제안 (설계서 6.3·7장, REQ-GAME-002)."""
    return _ok(await service.list_transitions(user))


@challenge_router.post("/challenges/weekly-transition", response_model=TransitionResponse)
async def post_weekly_transition(data: TransitionRequest, user: CurrentUser, service: Games) -> Response:
    """단계 조정 제안 수락·거절. 새 단계는 다음 주 월요일부터 (REQ-CHAL-002)."""
    return _ok(await service.decide(user, data))


# ── 36-1~36-3 식단 확인 (DIT-10) ──


@challenge_router.get("/challenges/active/{user_challenge_id}/checklist", response_model=ChecklistResponse)
async def get_checklist(
    user_challenge_id: int,
    user: CurrentUser,
    service: Challenges,
    date_: Annotated[date, Query(alias="date")],
) -> Response:
    return _ok(await service.get_checklist(user, user_challenge_id, date_))


@challenge_router.put("/challenges/active/{user_challenge_id}/checklist-items", response_model=ChecklistResponse)
async def put_checklist_items(
    user_challenge_id: int, data: ChecklistItemsRequest, user: CurrentUser, service: Challenges
) -> Response:
    return _ok(await service.save_checklist_items(user, user_challenge_id, data))


@challenge_router.post("/challenges/active/{user_challenge_id}/checklist/close", response_model=ChecklistResponse)
async def close_checklist(
    user_challenge_id: int, data: ChecklistCloseRequest, user: CurrentUser, service: Challenges
) -> Response:
    return _ok(await service.close_checklist(user, user_challenge_id, data))


# ── 35-1·36·37 운동·실천 기록 ──


@challenge_router.get("/exercise-types", response_model=ExerciseTypeListResponse)
async def get_exercise_types(user: CurrentUser, service: Activities) -> Response:
    return _ok(await service.exercise_types())


@challenge_router.post("/activity-logs", response_model=ActivityLogResponse, status_code=status.HTTP_201_CREATED)
async def create_activity_log(data: ActivityLogRequest, user: CurrentUser, service: Activities) -> Response:
    """카메라 게임 판·직접 입력·금연 출석. 응급 의심 증상이면 119 안내를 먼저 돌려준다 (SR-033·035)."""
    resp, code = await service.create(user, data)
    return _ok(resp, code)


@challenge_router.patch("/activity-logs/{log_id}", response_model=ActivityLogResponse)
async def update_activity_log(
    log_id: int,
    data: ActivityLogUpdateRequest,
    user: CurrentUser,
    service: Activities,
    log_type: LogType = "EXERCISE",
) -> Response:
    """log_type=EXERCISE(운동 기록, 기본) | CHALLENGE(금연 출석). 당일·전날만 (TBD-013)."""
    return _ok(await service.update(user, log_id, log_type, data))


@challenge_router.delete("/activity-logs/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_activity_log(
    log_id: int, user: CurrentUser, service: Activities, log_type: LogType = "EXERCISE"
) -> EmptyResponse:
    await service.delete(user, log_id, log_type)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


# ── 43·43-1 게이미피케이션 ──


@challenge_router.get("/gamification/summary", response_model=GamificationSummaryResponse)
async def get_gamification_summary(user: CurrentUser, service: Games) -> Response:
    return _ok(await service.summary(user))


@challenge_router.get("/marbles", response_model=MarblesResponse)
async def get_marbles(
    user: CurrentUser,
    service: Games,
    from_date: date | None = None,
    to_date: date | None = None,
) -> Response:
    return _ok(await service.marbles(user, from_date, to_date))


# ── 51-1~53-2 식단 기록 (REQ-FOOD-002) ──


PHOTO_RECOGNIZE_REQUEST_BODY = {  # 문서용 스키마. 실제 수신은 동의 확인 뒤 Request 스트림을 메모리로만 읽는다
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["image"],
                    "properties": {
                        "image": {"type": "string", "format": "binary", "description": "JPG·PNG·WebP 사진(최대 10MB)."}
                    },
                }
            }
        },
    }
}


@challenge_router.post(
    "/diet-analyses/photo-recognize",
    response_model=PhotoRecognizeResponse,
    openapi_extra=PHOTO_RECOGNIZE_REQUEST_BODY,
)
async def photo_recognize(user: CurrentUser, request: Request) -> Response:
    """식단 사진에서 음식 이름 후보만 찾는다 (미저장, REQ-FOOD-001·003).

    사진은 메타데이터를 지운 뒤 외부 인식에 한 번 보내고 바로 버린다. 결과는 확인 화면을 채우는 초안이고,
    저장은 사용자가 확인한 뒤 52번(input_source=PHOTO_CONFIRMED)으로 한다. 서버에 키가 없으면 501(직접 입력 안내).
    """
    return _ok(await recognize_food_photo(user, request))


@challenge_router.post("/diet-analyses", response_model=DietResponse, status_code=status.HTTP_201_CREATED)
async def create_diet(data: DietCreateRequest, user: CurrentUser, service: Diets) -> Response:
    return _ok(await service.create(user, data), status.HTTP_201_CREATED)


@challenge_router.get("/diet-analyses", response_model=DietListResponse)
async def list_diets(
    user: CurrentUser,
    service: Diets,
    from_date: date | None = None,
    to_date: date | None = None,
    meal_type: MealType | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Response:
    return _ok(await service.list(user, from_date, to_date, meal_type, page, size))


@challenge_router.get("/diet-analyses/nutrition", response_model=DietNutritionResponse)
async def diet_nutrition(user: CurrentUser, meal_date: date) -> Response:
    """그날 남긴 음식의 영양소 합계 (REQ-FOOD-004). 저장하지 않고 음식마다 1인분으로 어림한다."""
    return _ok(await day_nutrition(user, meal_date))


@challenge_router.patch("/diet-analyses/{diet_analysis_id}", response_model=DietResponse)
async def update_diet(diet_analysis_id: int, data: DietUpdateRequest, user: CurrentUser, service: Diets) -> Response:
    return _ok(await service.update(user, diet_analysis_id, data))


@challenge_router.delete("/diet-analyses/{diet_analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_diet(diet_analysis_id: int, user: CurrentUser, service: Diets) -> EmptyResponse:
    await service.delete(user, diet_analysis_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)
