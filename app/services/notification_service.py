"""알림 설정·웹 내부 알림함 (API 10~13, 요구사항 4.9 REQ-NOTI-001~004·006·007, SR-034·035).

알림은 접속 시 만드는 pull 방식이다: GET /notifications 가 generate_daily_notifications(user_id)를 먼저 부른다.
notifications 테이블에는 template_code·link_target만 저장하고 문구는 조회 때 템플릿으로 만든다.
검사 수치·예측 확률·등급은 어떤 알림에도 넣지 않는다 (REQ-NOTI-007, REQ-PRED-013).
문구는 문구표준표 v0.1 4.x 알림 행(MSG-060~065)과 프론트 logic/notiRules.ts·notiStreak.ts를 따른다.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from dateutil.relativedelta import relativedelta
from fastapi import status
from tortoise.transactions import in_transaction

from app.dtos.engagement import (
    NotificationItem,
    NotificationListResponse,
    NotificationReadResponse,
    NotificationSettingItem,
    NotificationSettingListResponse,
    NotificationSettingUpdateRequest,
    NotificationSettingUpdateResponse,
)
from app.models.challenges import UserChallenge, WeeklyResult
from app.models.health_logs import AlertType
from app.models.notifications import Notification, NotificationSetting, NotificationType
from app.models.users import User, UserStatus
from app.repositories.engagement_repository import EngagementReadRepository, NotificationRepository
from app.services.engagement_consent import (
    EngagementError,
    ensure_not_restricted,
    has_health_consent,
    not_found,
    now_kst,
    to_kst,
    validation_error,
    week_start_of,
)

logger = logging.getLogger(__name__)

# 혈압 안전 제한은 health_log 담당 모듈(app/services/bp_safety.py)이 계산한다. 없으면 제한 없음으로 본다.
BpHoldFn = Callable[[int], Awaitable[dict[str, Any]]]
try:
    from app.services.bp_safety import get_bp_hold as _imported_bp_hold

    _get_bp_hold: BpHoldFn | None = _imported_bp_hold
except ImportError:  # pragma: no cover - 다른 도메인 모듈이 아직 없을 때
    _get_bp_hold = None


async def _bp_hold(user_id: int) -> dict[str, Any]:
    if _get_bp_hold is None:
        return {"held": False, "reason": None, "since": None}
    try:
        return await _get_bp_hold(user_id)
    except Exception:  # 안전 판정 오류가 알림함 전체를 막지 않게 한다 — 이 경우 독려를 보내지 않는다
        logger.exception("get_bp_hold failed")
        return {"held": True, "reason": "EMERGENCY", "since": None}


# ── 상수 ──

SWITCHABLE_TYPES: tuple[NotificationType, ...] = (
    NotificationType.CHALLENGE_REMINDER,
    NotificationType.HEALTH_RECORD,
    NotificationType.WEEKLY_SUMMARY,
    NotificationType.CHECKUP,
    NotificationType.ACHIEVEMENT,
)
HEALTH_DERIVED_TYPES = list(SWITCHABLE_TYPES)  # 건강정보 동의 철회 시 중지 (REQ-NOTI-002)
WEEKDAY_FIELDS = (
    "ntf_flg_mon",
    "ntf_flg_tue",
    "ntf_flg_wed",
    "ntf_flg_thu",
    "ntf_flg_fri",
    "ntf_flg_sat",
    "ntf_flg_sun",
)

DEFAULT_REMINDER_TIME = time(9, 0)
_ALL_DAYS = dict.fromkeys(WEEKDAY_FIELDS, True)
_MONDAY_ONLY = {f: f == "ntf_flg_mon" for f in WEEKDAY_FIELDS}
# API 10번 응답 예시 기본값: 실천 독려 09:00 매일, 주간 요약·검진은 월요일, 나머지 매일
DEFAULT_SETTINGS: dict[NotificationType, dict[str, Any]] = {
    NotificationType.CHALLENGE_REMINDER: {"ntf_enabled": True, "ntf_time": DEFAULT_REMINDER_TIME, **_ALL_DAYS},
    NotificationType.HEALTH_RECORD: {"ntf_enabled": True, "ntf_time": None, **_ALL_DAYS},
    NotificationType.WEEKLY_SUMMARY: {"ntf_enabled": True, "ntf_time": None, **_MONDAY_ONLY},
    NotificationType.CHECKUP: {"ntf_enabled": True, "ntf_time": None, **_MONDAY_ONLY},
    NotificationType.ACHIEVEMENT: {"ntf_enabled": True, "ntf_time": None, **_ALL_DAYS},
}

# REQ-NOTI-006 배너 우선순위: 검진 > 주간 요약 > 실천 독려 > 건강 기록 > 성취
PRIORITY: dict[NotificationType, int] = {
    NotificationType.CHECKUP: 0,
    NotificationType.WEEKLY_SUMMARY: 1,
    NotificationType.CHALLENGE_REMINDER: 2,
    NotificationType.HEALTH_RECORD: 3,
    NotificationType.ACHIEVEMENT: 4,
    NotificationType.SERVICE_NOTICE: 9,
}
DAILY_BANNER_LIMIT = 2

# 알림을 누르면 이동할 화면 (REQ-NOTI-001, 프론트 라우트와 같게)
LINK_TARGETS: dict[NotificationType, str] = {
    NotificationType.CHALLENGE_REMINDER: "/challenges",
    NotificationType.HEALTH_RECORD: "/records",
    NotificationType.CHECKUP: "/checkup",
    NotificationType.WEEKLY_SUMMARY: "/challenges/report-card",
    NotificationType.ACHIEVEMENT: "/challenges",
    NotificationType.SERVICE_NOTICE: "/notifications",
}

# 템플릿 코드 (문구표준표 v0.1). 주간 요약(MSG-063)은 조회 때 직전 주 기록으로 문구를 채운다.
TPL_REMINDER = "MSG-060"
TPL_RESTART = "MSG-061"
TPL_CHECKUP = "MSG-062"
TPL_WEEKLY = "MSG-063"
TPL_WAIST = "MSG-065"
TEMPLATES: dict[str, str] = {
    TPL_REMINDER: "오늘 기록할 챌린지가 있어요. 1분이면 돼요.",
    TPL_RESTART: "다시 가볍게 시작해 볼까요?",
    TPL_CHECKUP: (
        "마지막 LDL 검사일로부터 12개월이 지나 지질검사를 받을 시기예요. "
        "결과가 나오면 등록해 주세요. 의료진 권고가 있으면 그에 따르세요."
    ),
    TPL_WAIST: "이번 주 허리둘레를 기록해 볼까요?",
}
WEEKLY_NO_RECORD_TEXT = "지난주 생활통지표가 나왔어요. 이번 주 기록이 없어요. 다음 주는 가볍게 다시 시작해요."
FALLBACK_TEXT = "새 알림이 있어요."

# 설계서 6.3 4단계 표시 (빨간색·"실패" 금지)
WEEK_STAGE_LABEL: dict[WeeklyResult, str] = {
    WeeklyResult.ACHIEVED: "달성",
    WeeklyResult.ALMOST: "거의 달성",
    WeeklyResult.STARTED: "시작함",
    WeeklyResult.RESTED: "쉬어 간 주",
    WeeklyResult.NO_RECORD: "이번 주 기록이 없어요",
}

INBOX_KEEP_DAYS = 30  # 알림함 보관 기준안 (TBD-030)
QUIET_WEEKLY_DAYS = 7  # 7일 이상 미기록 → 실천 독려 주 1회
QUIET_STOP_DAYS = 28  # 28일 이상 미기록 → 실천 독려 중지 + 복귀 안내 1회
CHECKUP_INTERVAL_MONTHS = 12
CHECKUP_MAX_SENDS = 4  # 시기 도래 1회 + 월 1회 이하 재안내 최대 3회 (REQ-NOTI-003)
CHECKUP_RESEND_DAYS = 30
# 허리둘레 주간 안내(MSG-065)는 카테고리 수락이 조건인데 user_categories 모델이 아직 없어 꺼 둔다 (TODO 참고)
WAIST_NOTIFICATION_ENABLED = False


def _as_time(value: time | timedelta | None) -> time | None:
    """MySQL TIME 컬럼은 드라이버가 timedelta로 돌려줄 수 있어 time으로 맞춘다."""
    if value is None or isinstance(value, time):
        return value
    seconds = int(value.total_seconds()) % 86400
    return time(seconds // 3600, (seconds % 3600) // 60, seconds % 60)


def _setting_to_dict(setting: NotificationSetting) -> dict[str, Any]:
    return {"ntf_enabled": setting.ntf_enabled, "ntf_time": _as_time(setting.ntf_time)} | {
        f: getattr(setting, f) for f in WEEKDAY_FIELDS
    }


class NotificationSettingService:
    def __init__(self) -> None:
        self.repo = NotificationRepository()

    async def get_settings_map(self, user_id: int) -> dict[NotificationType, dict[str, Any]]:
        """설정 행이 없으면 기본값으로 만든다 (SERVICE_NOTICE 행은 만들지 않음)."""
        rows = {s.ntf_type: s for s in await self.repo.get_settings(user_id)}
        result: dict[NotificationType, dict[str, Any]] = {}
        for ntf_type in SWITCHABLE_TYPES:
            row = rows.get(ntf_type)
            if row is None:
                row = await self.repo.create_setting(user_id, ntf_type, **DEFAULT_SETTINGS[ntf_type])
            result[ntf_type] = _setting_to_dict(row)
        return result

    async def list_settings(self, user: User) -> NotificationSettingListResponse:
        settings = await self.get_settings_map(user.id)
        items = [NotificationSettingItem(ntf_type=t, can_disable=True, **settings[t]) for t in SWITCHABLE_TYPES]
        # 서비스 공지는 끌 수 없는 고정 항목으로 함께 내려준다 (API 10번)
        items.append(
            NotificationSettingItem(
                ntf_type=NotificationType.SERVICE_NOTICE,
                can_disable=False,
                ntf_enabled=True,
                ntf_time=None,
                **_ALL_DAYS,
            )
        )
        return NotificationSettingListResponse(items=items)

    async def update_settings(
        self, user: User, data: NotificationSettingUpdateRequest
    ) -> NotificationSettingUpdateResponse:
        ensure_not_restricted(user)
        seen: set[NotificationType] = set()
        for item in data.settings:
            if item.ntf_type == NotificationType.SERVICE_NOTICE:
                raise EngagementError(
                    status.HTTP_400_BAD_REQUEST,
                    "CANNOT_DISABLE_SERVICE_NOTICE",
                    "서비스 공지 알림은 끄거나 바꿀 수 없어요.",
                )
            if item.ntf_type in seen:
                raise validation_error(f"같은 알림 종류가 두 번 들어왔어요: {item.ntf_type}")
            seen.add(item.ntf_type)
            if item.ntf_enabled and not any(item.weekday_flags()):
                raise validation_error("알림을 켜려면 요일을 하나 이상 골라 주세요.")
            if item.ntf_time is not None and item.ntf_type != NotificationType.CHALLENGE_REMINDER:
                raise validation_error("표시 시각은 챌린지 실천 독려 알림에만 정할 수 있어요.")

        async with in_transaction():
            for item in data.settings:
                values = item.model_dump(exclude={"ntf_type"})
                if item.ntf_type == NotificationType.CHALLENGE_REMINDER and values["ntf_time"] is None:
                    values["ntf_time"] = DEFAULT_REMINDER_TIME
                await self.repo.upsert_setting(user.id, item.ntf_type, values)
        return NotificationSettingUpdateResponse(updated_count=len(data.settings), updated_at=now_kst())


class NotificationService:
    def __init__(self) -> None:
        self.repo = NotificationRepository()
        self.read_repo = EngagementReadRepository()
        self.setting_service = NotificationSettingService()

    # ── 생성 (pull 방식) ──

    async def generate_daily_notifications(self, user_id: int, now: datetime | None = None) -> list[Notification]:
        """접속 시점 기준으로 오늘 보여줄 알림을 만든다. 같은 날·같은 주 중복은 만들지 않는다.

        - 탈퇴·미성년 제한 계정: 서비스 공지 외 생성 중지 (REQ-NOTI-002)
        - 건강정보 동의 없음: 건강정보 기반 알림 생성 안 함 (REQ-NOTI-002, REQ-AUTH-003)
        """
        now = to_kst(now) if now else now_kst()
        user = await User.get_or_none(id=user_id)
        if user is None or user.status != UserStatus.ACTIVE:
            return []
        if not await has_health_consent(user_id):
            return []

        settings = await self.setting_service.get_settings_map(user_id)
        created: list[Notification] = []
        for ntf_type, builder in (
            (NotificationType.CHECKUP, self._maybe_checkup),
            (NotificationType.WEEKLY_SUMMARY, self._maybe_weekly_summary),
            (NotificationType.CHALLENGE_REMINDER, self._maybe_challenge_reminder),
            (NotificationType.HEALTH_RECORD, self._maybe_health_record),
        ):
            setting = settings[ntf_type]
            if not setting["ntf_enabled"]:
                continue
            noti = await builder(user_id, now, setting)
            if noti is not None:
                created.append(noti)
        return created

    async def _create(
        self,
        user_id: int,
        ntf_type: NotificationType,
        template_code: str,
        now: datetime,
        expires_at: datetime | None = None,
    ) -> Notification:
        return await self.repo.create(
            user_id=user_id,
            ntf_type=ntf_type,
            template_code=template_code,
            link_target=LINK_TARGETS[ntf_type],
            expires_at=expires_at or now + timedelta(days=INBOX_KEEP_DAYS),
        )

    @staticmethod
    def _today_flag_on(setting: dict[str, Any], day: date) -> bool:
        return bool(setting[WEEKDAY_FIELDS[day.weekday()]])

    @staticmethod
    def _first_enabled_day_of_week(setting: dict[str, Any], week_start: date) -> date | None:
        for i, field in enumerate(WEEKDAY_FIELDS):
            if setting[field]:
                return week_start + timedelta(days=i)
        return None

    @staticmethod
    def _day_start(day: date, now: datetime) -> datetime:
        return datetime.combine(day, time.min, tzinfo=now.tzinfo)

    async def _created_this_week(self, user_id: int, ntf_type: NotificationType, now: datetime) -> bool:
        week_start = self._day_start(week_start_of(now.date()), now)
        return await self.repo.count_since(user_id, ntf_type, week_start) > 0

    async def _maybe_checkup(self, user_id: int, now: datetime, setting: dict[str, Any]) -> Notification | None:
        """검진 시기 = 마지막 LDL-C 검사일 + 12개월 (예정일 입력 항목 등재 전, REQ-NOTI-003).

        LDL-C 기록이 없으면 반복 알림 대신 화면 안내(REQ-PRED-003)라 만들지 않는다.
        시기 도래 1회 + 월 1회 이하 최대 3회 재안내 후 대시보드 안내로 전환한다.
        """
        # 요일 설정(기본 월요일) 이후 그 주 첫 접속 때 표시 — 월요일에 접속하지 않아도 놓치지 않게 (REQ-NOTI-002)
        first_day = self._first_enabled_day_of_week(setting, week_start_of(now.date()))
        if first_day is None or now.date() < first_day:
            return None
        latest = await self.read_repo.latest_ldl_checkup(user_id)
        if latest is None:
            return None
        due = latest.checkup_date + relativedelta(months=CHECKUP_INTERVAL_MONTHS)
        if due > now.date():
            return None
        due_start = self._day_start(due, now)
        if await self.repo.count_since(user_id, NotificationType.CHECKUP, due_start) >= CHECKUP_MAX_SENDS:
            return None
        last = await self.repo.latest_of(user_id, NotificationType.CHECKUP)
        if last is not None and to_kst(last.created_at) >= due_start:
            if now - to_kst(last.created_at) < timedelta(days=CHECKUP_RESEND_DAYS):
                return None
        return await self._create(user_id, NotificationType.CHECKUP, TPL_CHECKUP, now)

    async def _maybe_weekly_summary(self, user_id: int, now: datetime, setting: dict[str, Any]) -> Notification | None:
        """매주(기본 월요일) 직전 주 요약 1건 (REQ-NOTI-004). 그 주 첫 접속이 늦어도 한 번은 보여준다."""
        week_start = week_start_of(now.date())
        first_day = self._first_enabled_day_of_week(setting, week_start)
        if first_day is None or now.date() < first_day:
            return None
        # 직전 주 이전에 챌린지를 시작한 적이 없으면 요약할 주가 없다
        if not await self.read_repo.any_challenge_started_before(user_id, week_start):
            return None
        if await self._created_this_week(user_id, NotificationType.WEEKLY_SUMMARY, now):
            return None
        return await self._create(user_id, NotificationType.WEEKLY_SUMMARY, TPL_WEEKLY, now)

    async def _maybe_challenge_reminder(
        self, user_id: int, now: datetime, setting: dict[str, Any]
    ) -> Notification | None:
        """챌린지 실천 독려 하루 1건 (REQ-NOTI-001·002·006, SR-034·035)."""
        today = now.date()
        today_start = self._day_start(today, now)
        recorded_today = bool(
            await self.read_repo.challenge_log_dates(user_id, today, today)
            or await self.read_repo.exercise_log_dates(user_id, today, today)
        )
        if recorded_today:
            # 당일 기록을 마쳤으면 이미 만든 독려는 해소 상태로 바꾼다 (REQ-NOTI-001)
            await self.repo.resolve_open(user_id, NotificationType.CHALLENGE_REMINDER, today_start, now)
            return None
        if not self._today_flag_on(setting, today):
            return None
        reminder_time = setting["ntf_time"] or DEFAULT_REMINDER_TIME
        if now.timetz().replace(tzinfo=None) < reminder_time:
            return None  # 설정 시각 이후 첫 접속 때 (REQ-NOTI-002)

        challenges = await self._reminder_targets(user_id, now)
        if not challenges:
            return None
        if await self.repo.count_since(user_id, NotificationType.CHALLENGE_REMINDER, today_start) > 0:
            return None  # 하루 1건

        last_practice = await self.read_repo.last_practice_date(user_id)
        baseline = last_practice or min(uc.started_on for uc in challenges)
        template = await self._reminder_template(user_id, now, baseline)
        if template is None:
            return None
        # 지난 날짜 실천 독려는 다음 날 0시(KST)에 만료 (REQ-NOTI-006)
        return await self._create(
            user_id, NotificationType.CHALLENGE_REMINDER, template, now, today_start + timedelta(days=1)
        )

    async def _reminder_targets(self, user_id: int, now: datetime) -> list[UserChallenge]:
        """독려 대상 챌린지: 진행 중(ACTIVE·MAINTENANCE)만, SAFETY_HOLD·PAUSED 제외 (SR-035, REQ-NOTI-002).

        혈압 안전 제한이면 신체활동(is_physical) 챌린지를 빼고, 응급 의심이면 모두 뺀다.
        제한이 해제(REMEASURE_NORMAL·CLINICIAN_CONFIRMED)된 날은 아직 제한 중인 것처럼 보고,
        다음 날(KST 0시)부터 독려를 다시 시작한다 (REQ-NOTI-002).
        """
        challenges = await self.read_repo.ongoing_challenges(user_id)
        if not challenges:
            return []
        hold = await _bp_hold(user_id)
        if hold.get("reason") == "EMERGENCY" or await self.read_repo.has_open_emergency(user_id):
            return []
        today_start = self._day_start(now.date(), now)
        released_today = await self.read_repo.hold_alerts_cleared_between(
            user_id, today_start, today_start + timedelta(days=1)
        )
        if any(a.alert_type == AlertType.EMERGENCY_119 for a in released_today):
            return []
        if hold.get("held") or released_today:
            return [uc for uc in challenges if not uc.challenge.is_physical]
        return challenges

    async def _reminder_template(self, user_id: int, now: datetime, baseline: date) -> str | None:
        """미기록 기간에 따른 감쇠 (REQ-NOTI-006). 기간이 길어져도 횟수·강도를 높이지 않는다 (SR-034)."""
        quiet_days = (now.date() - baseline).days
        if quiet_days >= QUIET_STOP_DAYS:
            # 28일 이상 미기록: 독려를 멈추고, 그 기간에 복귀 안내를 아직 안 보였으면 1회만
            last_restart = await self.repo.latest_of(user_id, NotificationType.CHALLENGE_REMINDER, TPL_RESTART)
            if last_restart is not None and to_kst(last_restart.created_at).date() > baseline:
                return None
            return TPL_RESTART
        if quiet_days >= QUIET_WEEKLY_DAYS:
            last = await self.repo.latest_of(user_id, NotificationType.CHALLENGE_REMINDER)
            if last is not None and now - to_kst(last.created_at) < timedelta(days=7):
                return None  # 7일 이상 미기록이면 주 1회로 줄임
        return TPL_REMINDER

    async def _maybe_health_record(self, user_id: int, now: datetime, setting: dict[str, Any]) -> Notification | None:
        """허리둘레 주 1회 기록 안내 (요구사항 4.9 알림 유형표, 설계서 5.6.1).

        정책상 허리둘레 카테고리를 수락한 사용자에게만 보낸다. 수락 여부를 담을 user_categories 모델이
        아직 없어 WAIST_NOTIFICATION_ENABLED=False 로 생성을 끈다.
        TODO(user_categories): 모델이 생기면 아래 '기록 이력' 대신 WAIST 카테고리 수락 여부로 판정하고 켠다.
        """
        if not WAIST_NOTIFICATION_ENABLED:
            return None
        if not self._today_flag_on(setting, now.date()):
            return None
        week_start = week_start_of(now.date())
        if not await self.read_repo.has_health_log_since(user_id, date.min):
            return None
        if await self.read_repo.has_health_log_since(user_id, week_start):
            return None
        if await self._created_this_week(user_id, NotificationType.HEALTH_RECORD, now):
            return None
        return await self._create(user_id, NotificationType.HEALTH_RECORD, TPL_WAIST, now)

    # ── 문구 ──

    async def render_content(self, noti: Notification, user_id: int) -> str:
        if noti.template_code == TPL_WEEKLY:
            return await self._weekly_summary_text(user_id, to_kst(noti.created_at).date())
        return TEMPLATES.get(noti.template_code, FALLBACK_TEXT)

    async def _weekly_summary_text(self, user_id: int, created_on: date) -> str:
        """직전 주 4단계 표시 · 연속 주 · 기록한 날 수 (REQ-NOTI-004, notiRules.ts WEEKLY와 같은 문구).

        건강지표 수치·예측·위험 표현은 넣지 않는다.
        """
        last_week_start = week_start_of(created_on) - timedelta(days=7)
        last_week_end = last_week_start + timedelta(days=6)
        summary = await self.read_repo.weekly_summary(user_id, last_week_start)
        if summary is not None:
            days = summary.recorded_days
        else:
            dates = await self.read_repo.challenge_log_dates(
                user_id, last_week_start, last_week_end
            ) | await self.read_repo.exercise_log_dates(user_id, last_week_start, last_week_end)
            days = len(dates)
        if days == 0:
            return WEEKLY_NO_RECORD_TEXT

        results = await self.read_repo.weekly_challenge_results(user_id, last_week_start)
        stages = " · ".join(f"{r.user_challenge.challenge.title} {WEEK_STAGE_LABEL[r.result]}" for r in results)
        streak_weeks = summary.streak_weeks if summary is not None else 0
        streak = f"{streak_weeks}주째 이어가는 중" if streak_weeks > 0 else "다시 시작해요"
        body = " · ".join(p for p in (stages, streak, f"기록한 날 {days}일") if p)
        return f"지난주 생활통지표가 나왔어요. {body}"

    # ── 조회·읽음 ──

    async def list_notifications(
        self,
        user: User,
        unread_only: bool,
        ntf_type: NotificationType | None,
        page: int,
        size: int,
    ) -> NotificationListResponse:
        now = now_kst()
        await self.generate_daily_notifications(user.id, now)

        allowed: list[NotificationType] | None = None
        consent = await has_health_consent(user.id)
        if not consent or user.status != UserStatus.ACTIVE:
            allowed = [NotificationType.SERVICE_NOTICE]  # 건강정보 기반 알림은 보여주지 않음
        if ntf_type is not None:
            allowed = [ntf_type] if allowed is None or ntf_type in allowed else []

        rows = await self.repo.list_visible(user.id, now, allowed, unread_only=False)
        unread_count = sum(1 for r in rows if not r.is_read)
        banner_ids = self._banner_ids(rows, now)
        if unread_only:
            rows = [r for r in rows if not r.is_read]
        total = len(rows)
        page_rows = rows[(page - 1) * size : page * size]
        items = [
            NotificationItem(
                notification_id=r.id,
                ntf_type=r.ntf_type,
                template_code=r.template_code,
                content=await self.render_content(r, user.id),
                link_target=r.link_target,
                is_read=r.is_read,
                resolved_at=r.resolved_at,
                created_at=r.created_at,
                show_banner=r.id in banner_ids,
            )
            for r in page_rows
        ]
        return NotificationListResponse(unread_count=unread_count, items=items, total=total, page=page, size=size)

    @staticmethod
    def _banner_ids(rows: list[Notification], now: datetime) -> set[int]:
        """오늘 만든 안 읽은·미해소 알림 중 우선순위 순 최대 2건 (서비스 공지는 제한 밖, REQ-NOTI-006)."""
        today = now.date()
        todays = [r for r in rows if not r.is_read and r.resolved_at is None and to_kst(r.created_at).date() == today]
        notices = {r.id for r in todays if r.ntf_type == NotificationType.SERVICE_NOTICE}
        others = sorted(
            (r for r in todays if r.ntf_type != NotificationType.SERVICE_NOTICE),
            key=lambda r: (PRIORITY.get(r.ntf_type, 9), -r.id),
        )
        return notices | {r.id for r in others[:DAILY_BANNER_LIMIT]}

    async def mark_read(self, user: User, notification_id: int) -> NotificationReadResponse:
        noti = await self.repo.get_own(user.id, notification_id)
        if noti is None:
            raise not_found("알림을 찾을 수 없어요.")
        if not noti.is_read:
            noti.is_read = True
            await noti.save(update_fields=["is_read"])
        return NotificationReadResponse(notification_id=noti.id, is_read=True)
