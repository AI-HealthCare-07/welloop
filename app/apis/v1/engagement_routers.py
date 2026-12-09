"""engagement 라우터 — 알림 설정·알림함·대시보드·건강관리 리포트 (API 10~13, 29, 30~31, 48~51)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from fastapi import Response as RawResponse
from fastapi.responses import ORJSONResponse as Response

from app.dependencies.security import get_request_user
from app.dtos.engagement import (
    NotificationListResponse,
    NotificationReadResponse,
    NotificationSettingListResponse,
    NotificationSettingUpdateRequest,
    NotificationSettingUpdateResponse,
    ReportCreateRequest,
    ReportDetailResponse,
    ReportListResponse,
)
from app.models.notifications import NotificationType
from app.models.users import User
from app.services.dashboard_service import DashboardService
from app.services.engagement_consent import EngagementError
from app.services.notification_service import NotificationService, NotificationSettingService
from app.services.report_service import ReportService

engagement_router = APIRouter(tags=["engagement"])

CurrentUser = Annotated[User, Depends(get_request_user)]


def _ok(model: Any, status_code: int = status.HTTP_200_OK) -> Response:
    return Response(model.model_dump(mode="json"), status_code=status_code)


# ── 알림 설정 (API 10·11) ──


@engagement_router.get(
    "/users/me/notification-settings", response_model=NotificationSettingListResponse, status_code=status.HTTP_200_OK
)
async def get_notification_settings(
    user: CurrentUser,
    service: Annotated[NotificationSettingService, Depends(NotificationSettingService)],
) -> Response:
    return _ok(await service.list_settings(user))


@engagement_router.put(
    "/users/me/notification-settings",
    response_model=NotificationSettingUpdateResponse,
    status_code=status.HTTP_200_OK,
)
async def update_notification_settings(
    data: NotificationSettingUpdateRequest,
    user: CurrentUser,
    service: Annotated[NotificationSettingService, Depends(NotificationSettingService)],
) -> Response:
    try:
        return _ok(await service.update_settings(user, data))
    except EngagementError as e:
        return e.to_response()


# ── 알림함 (API 12·13) ──


@engagement_router.get("/notifications", response_model=NotificationListResponse, status_code=status.HTTP_200_OK)
async def list_notifications(
    user: CurrentUser,
    service: Annotated[NotificationService, Depends(NotificationService)],
    unread_only: bool = False,
    ntf_type: NotificationType | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Response:
    return _ok(await service.list_notifications(user, unread_only, ntf_type, page, size))


@engagement_router.patch(
    "/notifications/{notification_id}/read", response_model=NotificationReadResponse, status_code=status.HTTP_200_OK
)
async def read_notification(
    notification_id: int,
    user: CurrentUser,
    service: Annotated[NotificationService, Depends(NotificationService)],
) -> Response:
    try:
        return _ok(await service.mark_read(user, notification_id))
    except EngagementError as e:
        return e.to_response()


# ── 대시보드 (API 29) ──


@engagement_router.get("/dashboard", status_code=status.HTTP_200_OK)
async def get_dashboard(
    user: CurrentUser,
    service: Annotated[DashboardService, Depends(DashboardService)],
    period: str | None = None,
) -> Response:
    try:
        data = await service.get_dashboard(user, period)
    except EngagementError as e:
        return e.to_response()
    return Response(data, status_code=status.HTTP_200_OK)


# ── 관리·기록 카테고리 (API 30·31) — user_categories 모델이 아직 없어 준비 중 ──


def _categories_not_ready() -> Response:
    return EngagementError(
        status.HTTP_501_NOT_IMPLEMENTED,
        "NOT_IMPLEMENTED",
        "관리·기록 카테고리 설정은 준비 중이에요.",
    ).to_response()


@engagement_router.get("/users/me/categories", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def get_my_categories(user: CurrentUser) -> Response:
    return _categories_not_ready()


@engagement_router.put("/users/me/categories", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def update_my_categories(user: CurrentUser) -> Response:
    return _categories_not_ready()


# ── 건강관리 리포트 (API 48~51) ──


@engagement_router.post("/reports", response_model=ReportDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_report(
    data: ReportCreateRequest,
    user: CurrentUser,
    service: Annotated[ReportService, Depends(ReportService)],
) -> Response:
    try:
        return _ok(await service.create_report(user, data), status.HTTP_201_CREATED)
    except EngagementError as e:
        return e.to_response()


@engagement_router.get("/reports", response_model=ReportListResponse, status_code=status.HTTP_200_OK)
async def list_reports(
    user: CurrentUser,
    service: Annotated[ReportService, Depends(ReportService)],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> Response:
    return _ok(await service.list_reports(user, page, size))


@engagement_router.get("/reports/{report_id}", response_model=ReportDetailResponse, status_code=status.HTTP_200_OK)
async def get_report(
    report_id: int,
    user: CurrentUser,
    service: Annotated[ReportService, Depends(ReportService)],
) -> Response:
    try:
        return _ok(await service.get_report(user, report_id))
    except EngagementError as e:
        return e.to_response()


@engagement_router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: int,
    user: CurrentUser,
    service: Annotated[ReportService, Depends(ReportService)],
) -> RawResponse:
    try:
        await service.delete_report(user, report_id)
    except EngagementError as e:
        return e.to_response()
    return RawResponse(status_code=status.HTTP_204_NO_CONTENT)


@engagement_router.get("/reports/{report_id}/pdf", status_code=status.HTTP_501_NOT_IMPLEMENTED)
async def download_report_pdf(
    report_id: int,
    user: CurrentUser,
    service: Annotated[ReportService, Depends(ReportService)],
) -> Response:
    # P2 — 서버 PDF 렌더링 미구현. 존재·소유 확인(404) 후 501 "준비 중" (REQ-RPT-003)
    try:
        not_ready = await service.pdf_not_ready(user, report_id)
    except EngagementError as e:
        return e.to_response()
    return not_ready.to_response()
