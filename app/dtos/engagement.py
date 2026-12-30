"""engagement 도메인 DTO — 알림 설정·알림함·대시보드·리포트 (API 10~13, 29, 48~51)."""

from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, Field

from app.models.notifications import NotificationType
from app.models.reports import ReportSection

# ── 알림 설정 (API 10·11, REQ-NOTI-002) ──


class NotificationSettingItem(BaseModel):
    ntf_type: NotificationType
    ntf_enabled: bool
    can_disable: bool
    ntf_time: time | None
    ntf_flg_mon: bool
    ntf_flg_tue: bool
    ntf_flg_wed: bool
    ntf_flg_thu: bool
    ntf_flg_fri: bool
    ntf_flg_sat: bool
    ntf_flg_sun: bool


class NotificationSettingListResponse(BaseModel):
    items: list[NotificationSettingItem]


class NotificationSettingUpdateItem(BaseModel):
    ntf_type: NotificationType
    ntf_enabled: bool
    ntf_time: time | None = None
    ntf_flg_mon: bool = True
    ntf_flg_tue: bool = True
    ntf_flg_wed: bool = True
    ntf_flg_thu: bool = True
    ntf_flg_fri: bool = True
    ntf_flg_sat: bool = True
    ntf_flg_sun: bool = True

    def weekday_flags(self) -> list[bool]:
        return [
            self.ntf_flg_mon,
            self.ntf_flg_tue,
            self.ntf_flg_wed,
            self.ntf_flg_thu,
            self.ntf_flg_fri,
            self.ntf_flg_sat,
            self.ntf_flg_sun,
        ]


class NotificationSettingUpdateRequest(BaseModel):
    settings: list[NotificationSettingUpdateItem] = Field(min_length=1)


class NotificationSettingUpdateResponse(BaseModel):
    updated_count: int
    updated_at: datetime


# ── 알림함 (API 12·13, REQ-NOTI-001·006·007) ──


class NotificationItem(BaseModel):
    notification_id: int
    ntf_type: NotificationType
    template_code: str
    content: str  # 템플릿 문구만 — 검사 수치·예측 결과 없음 (REQ-NOTI-007, REQ-PRED-013)
    link_target: str | None
    is_read: bool
    resolved_at: datetime | None
    created_at: datetime
    show_banner: bool  # 오늘 배너로 띄울 최대 2건 (REQ-NOTI-006). 나머지는 알림함에만


class NotificationListResponse(BaseModel):
    unread_count: int
    items: list[NotificationItem]
    total: int
    page: int
    size: int


class NotificationReadResponse(BaseModel):
    notification_id: int
    is_read: bool


# ── 건강관리 리포트 (API 48~50-1, REQ-RPT-001·002) ──


class ReportCreateRequest(BaseModel):
    period_start: date
    period_end: date
    include_sections: list[ReportSection] | None = None


class ReportListItem(BaseModel):
    report_id: int
    period_start: date
    period_end: date
    include_sections: list[ReportSection]
    created_at: datetime


class ReportListResponse(BaseModel):
    items: list[ReportListItem]
    total: int
    page: int
    size: int


class ReportDetailResponse(BaseModel):
    report_id: int
    period_start: date
    period_end: date
    include_sections: list[ReportSection]
    is_partial_report: bool
    recorded_sections: list[ReportSection]
    unrecorded_sections: list[ReportSection]
    unrecorded_label: str  # 화면 표시용 "미입력" — null 항목은 정상·0이 아님 (REQ-RPT-002)
    summary: dict[str, Any]
    computed_at: datetime
    disclaimer: str
    created_at: datetime
