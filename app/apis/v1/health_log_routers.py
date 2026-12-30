"""건강지표 기록·혈압 안전 API (명세 03 구역 25~28-6, 04 구역 38~39, 05 구역 47).

REQ-LOG-002·005·007, NFR-103, §3.5·3.6, SR-035, REQ-CHAL-002.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi import Response as EmptyResponse
from fastapi.responses import ORJSONResponse as Response

from app.dependencies.security import get_request_user
from app.dtos.health_log import (
    BloodPressureLogCreateRequest,
    BloodPressureLogListResponse,
    BloodPressureLogSavedResponse,
    BloodPressureLogUpdateRequest,
    BpHoldResponse,
    EmergencySymptomRequest,
    HealthLogCreateRequest,
    HealthLogListResponse,
    HealthLogResponse,
    HealthLogUpdateRequest,
    ResumeConfirmRequest,
    ResumeConfirmResponse,
    SafetyGuideResponse,
    SleepLogListResponse,
    SleepLogResponse,
    SleepLogSaveRequest,
)
from app.models.health_logs import AlertSource, AlertType
from app.models.users import User
from app.services.bp_safety import confirm_resume_with_clinician, get_bp_hold, record_emergency_symptom
from app.services.bp_safety_guides import get_guide
from app.services.health_log import BloodPressureLogService, HealthLogService, hold_response
from app.services.health_log_consent import ensure_health_data_consent
from app.services.sleep_log import SleepLogService

health_log_router = APIRouter(tags=["health_log"])

UserDep = Annotated[User, Depends(get_request_user)]
HealthLogServiceDep = Annotated[HealthLogService, Depends(HealthLogService)]
BpServiceDep = Annotated[BloodPressureLogService, Depends(BloodPressureLogService)]
SleepServiceDep = Annotated[SleepLogService, Depends(SleepLogService)]
FromDate = Annotated[date | None, Query(description="YYYY-MM-DD")]
ToDate = Annotated[date | None, Query(description="YYYY-MM-DD")]
PageQ = Annotated[int, Query(ge=1)]
SizeQ = Annotated[int, Query(ge=1, le=100)]


# ---------------- 체중·실측 허리둘레 (25~28) ----------------


@health_log_router.post("/health-logs", response_model=HealthLogResponse, status_code=status.HTTP_201_CREATED)
async def create_health_log(data: HealthLogCreateRequest, user: UserDep, service: HealthLogServiceDep) -> Response:
    result = await service.create(user, data)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_201_CREATED)


@health_log_router.get("/health-logs", response_model=HealthLogListResponse, status_code=status.HTTP_200_OK)
async def list_health_logs(
    user: UserDep,
    service: HealthLogServiceDep,
    from_date: FromDate = None,
    to_date: ToDate = None,
    page: PageQ = 1,
    size: SizeQ = 20,
) -> Response:
    result = await service.list(user, from_date, to_date, page, size)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.patch(
    "/health-logs/{health_log_id}", response_model=HealthLogResponse, status_code=status.HTTP_200_OK
)
async def update_health_log(
    data: HealthLogUpdateRequest,
    user: UserDep,
    service: HealthLogServiceDep,
    health_log_id: Annotated[int, Path(ge=1)],
) -> Response:
    result = await service.update(user, health_log_id, data)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.delete("/health-logs/{health_log_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_health_log(
    user: UserDep, service: HealthLogServiceDep, health_log_id: Annotated[int, Path(ge=1)]
) -> EmptyResponse:
    await service.delete(user, health_log_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- 가정혈압 (28-1~28-4) ----------------


@health_log_router.post(
    "/blood-pressure-logs", response_model=BloodPressureLogSavedResponse, status_code=status.HTTP_201_CREATED
)
async def create_blood_pressure_log(
    data: BloodPressureLogCreateRequest, user: UserDep, service: BpServiceDep
) -> Response:
    """증상 답과 관계없이 저장한다. 안전 안내는 safety_alert 로 따로 돌려준다 (SR-035)."""
    result = await service.create(user, data)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_201_CREATED)


@health_log_router.get(
    "/blood-pressure-logs", response_model=BloodPressureLogListResponse, status_code=status.HTTP_200_OK
)
async def list_blood_pressure_logs(
    user: UserDep,
    service: BpServiceDep,
    from_date: FromDate = None,
    to_date: ToDate = None,
    page: PageQ = 1,
    size: SizeQ = 20,
) -> Response:
    result = await service.list(user, from_date, to_date, page, size)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.patch(
    "/blood-pressure-logs/{bp_log_id}", response_model=BloodPressureLogSavedResponse, status_code=status.HTTP_200_OK
)
async def update_blood_pressure_log(
    data: BloodPressureLogUpdateRequest,
    user: UserDep,
    service: BpServiceDep,
    bp_log_id: Annotated[int, Path(ge=1)],
) -> Response:
    result = await service.update(user, bp_log_id, data)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.delete("/blood-pressure-logs/{bp_log_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blood_pressure_log(
    user: UserDep, service: BpServiceDep, bp_log_id: Annotated[int, Path(ge=1)]
) -> EmptyResponse:
    await service.delete(user, bp_log_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- 혈압 안전 제한 (SR-035, REQ-CHAL-002) ----------------


@health_log_router.get("/safety/hold", response_model=BpHoldResponse, status_code=status.HTTP_200_OK)
async def get_safety_hold(user: UserDep) -> Response:
    """현재 혈압 안전 제한 상태. 다음 날이 되어도 저절로 풀리지 않는다."""
    hold = await get_bp_hold(user.id)
    return Response(hold_response(hold).model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.post("/safety/emergency-symptom", response_model=BpHoldResponse, status_code=status.HTTP_200_OK)
async def report_emergency_symptom(data: EmergencySymptomRequest, user: UserDep) -> Response:
    """응급 의심 증상을 고른 즉시 응급 제한을 건다. 운동·혈압 기록의 저장 여부와 관계없다 (SR-035)."""
    await ensure_health_data_consent(user)
    hold = await record_emergency_symptom(user.id, AlertSource(data.source))
    return Response(hold_response(hold).model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.post(
    "/safety/hold/resume-confirm", response_model=ResumeConfirmResponse, status_code=status.HTTP_200_OK
)
async def confirm_safety_hold_resume(data: ResumeConfirmRequest, user: UserDep) -> Response:
    """'의료진에게 재개 확인했어요' 표시 — 의학적 판정·면책 근거가 아니다 (SR-035)."""
    result = await confirm_resume_with_clinician(user.id)
    body = ResumeConfirmResponse(cleared_count=result["cleared_count"], **hold_response(result).model_dump())
    return Response(body.model_dump(mode="json"), status_code=status.HTTP_200_OK)


@health_log_router.get(
    "/safety/guides/{alert_type}", response_model=SafetyGuideResponse, status_code=status.HTTP_200_OK
)
async def get_safety_guide(
    alert_type: str,
    reason_code: Annotated[str | None, Query(max_length=50)] = None,
) -> Response:
    """고정 안전 안내문 (API 47). 인증 불필요 — 세션 만료·동의 철회 상태에서도 열람 가능해야 한다."""
    try:
        parsed = AlertType(alert_type)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "정의되지 않은 안내 유형이에요."},
        ) from err
    return Response(get_guide(parsed, reason_code), status_code=status.HTTP_200_OK)


# ---------------- 수면·기상 시간 (28-5·28-6, REQ-LOG-007) ----------------


@health_log_router.post("/sleep-logs", response_model=SleepLogResponse, status_code=status.HTTP_201_CREATED)
async def save_sleep_log(data: SleepLogSaveRequest, user: UserDep, service: SleepServiceDep) -> Response:
    """28-5 — 같은 날(일어난 날) 줄이 없으면 201로 만들고, 있으면 보낸 시각만 채워 200 (기상 시각 보완)."""
    result, created = await service.save(user, data)
    return Response(
        result.model_dump(mode="json"), status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK
    )


@health_log_router.delete("/sleep-logs/{log_date}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sleep_log(log_date: date, user: UserDep, service: SleepServiceDep) -> EmptyResponse:
    """그날(일어난 날) 수면 줄 삭제 — 화면의 "잘게요" 취소."""
    await service.delete(user, log_date)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


@health_log_router.get("/sleep-logs", response_model=SleepLogListResponse, status_code=status.HTTP_200_OK)
async def list_sleep_logs(
    user: UserDep,
    service: SleepServiceDep,
    from_date: FromDate = None,
    to_date: ToDate = None,
    page: PageQ = 1,
    size: SizeQ = 14,
) -> Response:
    result = await service.list(user, from_date, to_date, page, size)
    return Response(result.model_dump(mode="json"), status_code=status.HTTP_200_OK)


# ---------------- MRS 증상 (P1, 이용허락 전 → 501) ----------------

_NOT_READY = {"code": "NOT_IMPLEMENTED", "message": "준비 중인 기능이에요."}


@health_log_router.post("/symptom-logs", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def create_symptom_log(user: UserDep) -> Response:
    """38 — MRS 이용허락 전 구현 제한 (TBD-032), mrs_logs 모델 없음."""
    return Response(
        {"detail": _NOT_READY["message"], "code": _NOT_READY["code"]}, status_code=status.HTTP_501_NOT_IMPLEMENTED
    )


@health_log_router.get("/symptom-logs", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def list_symptom_logs(user: UserDep) -> Response:
    return Response(
        {"detail": _NOT_READY["message"], "code": _NOT_READY["code"]}, status_code=status.HTTP_501_NOT_IMPLEMENTED
    )
