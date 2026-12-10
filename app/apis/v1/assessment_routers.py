"""assessment 영역 API — 동의(8·9), 초기 건강 평가(14~16), 검사 결과(16-1~19), 판정·예측(20~24), 복약(40·41)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi import Response as EmptyResponse
from fastapi.responses import ORJSONResponse as Response
from pydantic import BaseModel

from app.dependencies.security import get_request_user
from app.dtos.assessment import (
    CheckupCreateRequest,
    CheckupListResponse,
    CheckupSaveResponse,
    CheckupUpdateRequest,
    ConsentCreateRequest,
    ConsentListResponse,
    DeterminationHistoryResponse,
    DeterminationRequest,
    DeterminationResponse,
    MedicationStatusRequest,
    MedicationStatusResponse,
    QuestionnaireRequest,
    QuestionnaireResponse,
    QuestionnaireSaveResponse,
    RecheckRequest,
)
from app.models.predictions import DeterminationStatus, DeterminationTrigger
from app.models.users import User
from app.services.assessment_checkups import CheckupService
from app.services.assessment_consent import ConsentService, require_health_access
from app.services.assessment_errors import AssessmentApiError, validation_error
from app.services.assessment_questionnaires import QuestionnaireService
from app.services.prediction_determinations import DeterminationService

assessment_router = APIRouter(tags=["assessment"])

CurrentUser = Annotated[User, Depends(get_request_user)]
REEVALUATE_TRIGGERS = (
    DeterminationTrigger.CHECKUP_UPDATE,
    DeterminationTrigger.PROFILE_UPDATE,
    DeterminationTrigger.USER_REQUEST,
)


def _json(model: BaseModel, status_code: int = status.HTTP_200_OK) -> Response:
    return Response(model.model_dump(mode="json"), status_code=status_code)


# ---------- 동의 (8·9번) ----------


@assessment_router.post("/consents", response_model=ConsentListResponse, status_code=status.HTTP_201_CREATED)
async def create_consents(
    data: ConsentCreateRequest,
    user: CurrentUser,
    service: Annotated[ConsentService, Depends(ConsentService)],
) -> Response:
    return _json(await service.create(user, data), status.HTTP_201_CREATED)


@assessment_router.get("/consents", response_model=ConsentListResponse)
async def get_consents(user: CurrentUser, service: Annotated[ConsentService, Depends(ConsentService)]) -> Response:
    return _json(await service.list_latest(user))


# ---------- 초기 건강 평가 (14~16번) ----------


@assessment_router.post(
    "/questionnaires", response_model=QuestionnaireSaveResponse, status_code=status.HTTP_201_CREATED
)
async def save_questionnaire(
    data: QuestionnaireRequest,
    user: CurrentUser,
    service: Annotated[QuestionnaireService, Depends(QuestionnaireService)],
) -> Response:
    resp, created = await service.save(user, data)
    return _json(resp, status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@assessment_router.get("/questionnaires/draft")
async def get_questionnaire_draft(
    user: CurrentUser, service: Annotated[QuestionnaireService, Depends(QuestionnaireService)]
) -> Response:
    return Response(await service.draft(user), status_code=status.HTTP_200_OK)


@assessment_router.get("/questionnaires/latest", response_model=QuestionnaireResponse)
async def get_latest_questionnaire(
    user: CurrentUser, service: Annotated[QuestionnaireService, Depends(QuestionnaireService)]
) -> Response:
    return _json(await service.latest(user))


# ---------- 검사 결과 (16-1~19번) ----------


@assessment_router.post("/checkups/parse", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def parse_checkup(user: CurrentUser) -> Response:
    """검진 결과지 자동 인식 — OCR 미연결 (SR-041·042 검토 전). 직접 입력(17번)을 안내한다."""
    await require_health_access(user)
    raise AssessmentApiError(
        status.HTTP_501_NOT_IMPLEMENTED,
        "OCR_UNAVAILABLE",
        "검진 결과지 자동 인식은 준비 중이에요. 결과지를 보고 직접 입력해 주세요.",
    )


@assessment_router.post("/checkups", response_model=CheckupSaveResponse, status_code=status.HTTP_201_CREATED)
async def create_checkup(
    data: CheckupCreateRequest,
    user: CurrentUser,
    service: Annotated[CheckupService, Depends(CheckupService)],
) -> Response:
    return _json(await service.create(user, data), status.HTTP_201_CREATED)


@assessment_router.get("/checkups", response_model=CheckupListResponse)
async def list_checkups(
    user: CurrentUser,
    service: Annotated[CheckupService, Depends(CheckupService)],
    from_date: date | None = None,
    to_date: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> Response:
    return _json(await service.list_records(user, from_date, to_date, page, size))


@assessment_router.patch("/checkups/{record_id}", response_model=CheckupSaveResponse)
async def update_checkup(
    record_id: int,
    data: CheckupUpdateRequest,
    user: CurrentUser,
    service: Annotated[CheckupService, Depends(CheckupService)],
) -> Response:
    return _json(await service.update(user, record_id, data))


@assessment_router.delete("/checkups/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_checkup(
    record_id: int,
    user: CurrentUser,
    service: Annotated[CheckupService, Depends(CheckupService)],
) -> EmptyResponse:
    await service.delete(user, record_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


# ---------- 지질강하제 복용 여부 (40·41번) ----------


@assessment_router.get("/medication-status", response_model=MedicationStatusResponse)
async def get_medication_status(
    user: CurrentUser, service: Annotated[QuestionnaireService, Depends(QuestionnaireService)]
) -> Response:
    return _json(await service.medication_status(user))


@assessment_router.patch("/medication-status", response_model=MedicationStatusResponse)
async def update_medication_status(
    data: MedicationStatusRequest,
    user: CurrentUser,
    service: Annotated[QuestionnaireService, Depends(QuestionnaireService)],
) -> Response:
    return _json(await service.update_medication_status(user, data))


# ---------- 판정·예측 (20~24번) ----------


def _determination_status_code(resp: DeterminationResponse) -> int:
    # 처리 실패는 200 + status FAILED (REQ-PRED-012)
    return status.HTTP_200_OK if resp.status == DeterminationStatus.FAILED else status.HTTP_201_CREATED


@assessment_router.post("/determinations", response_model=DeterminationResponse, status_code=status.HTTP_201_CREATED)
async def create_determination(
    data: DeterminationRequest,
    user: CurrentUser,
    service: Annotated[DeterminationService, Depends(DeterminationService)],
) -> Response:
    await require_health_access(user)
    d = await service.determine(
        user, data.trigger_type or DeterminationTrigger.INITIAL, data.questionnaire_id, data.checkup_record_id
    )
    resp = await service.to_response(d)
    return _json(resp, _determination_status_code(resp))


@assessment_router.get("/determinations/latest", response_model=DeterminationResponse)
async def get_latest_determination(
    user: CurrentUser, service: Annotated[DeterminationService, Depends(DeterminationService)]
) -> Response:
    return _json(await service.latest(user))


@assessment_router.get("/determinations", response_model=DeterminationHistoryResponse)
async def list_determinations(
    user: CurrentUser,
    service: Annotated[DeterminationService, Depends(DeterminationService)],
    status_filter: Annotated[Literal["DONE", "FAILED", "ALL"], Query(alias="status")] = "ALL",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> Response:
    return _json(await service.history(user, status_filter, page, size))


@assessment_router.post(
    "/determinations/recheck", response_model=DeterminationResponse, status_code=status.HTTP_201_CREATED
)
async def recheck_determination(
    data: RecheckRequest,
    user: CurrentUser,
    service: Annotated[DeterminationService, Depends(DeterminationService)],
) -> Response:
    await require_health_access(user)
    resp = await service.recheck(user, data.trigger_type)
    return _json(resp, _determination_status_code(resp))


@assessment_router.post(
    "/predictions/reevaluate", response_model=DeterminationResponse, status_code=status.HTTP_201_CREATED
)
async def reevaluate_prediction(
    data: DeterminationRequest,
    user: CurrentUser,
    service: Annotated[DeterminationService, Depends(DeterminationService)],
) -> Response:
    """입력 변경 뒤 재판정·재산출, risk_predictions는 새 행 (REQ-DASH-004, REQ-PRED-011). 출시 시 제외 (SR-040)."""
    await require_health_access(user)
    trigger = data.trigger_type or DeterminationTrigger.USER_REQUEST
    if trigger not in REEVALUATE_TRIGGERS:
        raise validation_error("trigger_type은 CHECKUP_UPDATE, PROFILE_UPDATE, USER_REQUEST 중 하나여야 해요.")
    d = await service.determine(user, trigger, data.questionnaire_id, data.checkup_record_id)
    resp = await service.to_response(d)
    return _json(resp, _determination_status_code(resp))
