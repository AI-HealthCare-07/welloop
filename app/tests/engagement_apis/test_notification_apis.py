import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from unittest.mock import patch

from dateutil.relativedelta import relativedelta
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.assessments import CheckupInputSource, CheckupRecord
from app.models.challenges import (
    ChallengeLog,
    WeeklyChallengeResult,
    WeeklyResult,
    WeeklySummary,
)
from app.models.health_logs import AlertSource, AlertType, HealthLog, SafetyAlert, SafetyClearReason
from app.models.notifications import Notification, NotificationType
from app.services import notification_service as ns
from app.services.engagement_consent import today_kst, week_start_of
from app.tests.engagement_apis.helpers import give_health_consent, make_challenge, signup_and_login, start_challenge

BASE = "http://test"


def kst(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=config.TIMEZONE)


class TestNotificationSettingApis(TestCase):
    async def test_get_settings_creates_defaults(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "noti_set1@example.com")
            response = await client.get("/api/v1/users/me/notification-settings", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        items = {i["ntf_type"]: i for i in response.json()["items"]}
        assert len(items) == 6
        assert items["SERVICE_NOTICE"]["can_disable"] is False
        assert items["CHALLENGE_REMINDER"]["ntf_time"] == "09:00:00"
        assert items["WEEKLY_SUMMARY"]["ntf_flg_mon"] is True
        assert items["WEEKLY_SUMMARY"]["ntf_flg_tue"] is False

    async def test_update_settings(self):
        body = {
            "settings": [
                {
                    "ntf_type": "CHALLENGE_REMINDER",
                    "ntf_enabled": True,
                    "ntf_time": "20:30:00",
                    "ntf_flg_mon": True,
                    "ntf_flg_tue": False,
                    "ntf_flg_wed": True,
                    "ntf_flg_thu": False,
                    "ntf_flg_fri": True,
                    "ntf_flg_sat": False,
                    "ntf_flg_sun": False,
                },
                {"ntf_type": "CHECKUP", "ntf_enabled": False},
            ]
        }
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "noti_set2@example.com")
            response = await client.put("/api/v1/users/me/notification-settings", json=body, headers=headers)
            listed = await client.get("/api/v1/users/me/notification-settings", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["updated_count"] == 2
        items = {i["ntf_type"]: i for i in listed.json()["items"]}
        assert items["CHALLENGE_REMINDER"]["ntf_time"] == "20:30:00"
        assert items["CHALLENGE_REMINDER"]["ntf_flg_tue"] is False
        assert items["CHECKUP"]["ntf_enabled"] is False

    async def test_update_service_notice_rejected(self):
        body = {"settings": [{"ntf_type": "SERVICE_NOTICE", "ntf_enabled": False}]}
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "noti_set3@example.com")
            response = await client.put("/api/v1/users/me/notification-settings", json=body, headers=headers)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["code"] == "CANNOT_DISABLE_SERVICE_NOTICE"

    async def test_update_enabled_without_days_rejected(self):
        days_off = {f: False for f in ns.WEEKDAY_FIELDS}
        body = {"settings": [{"ntf_type": "HEALTH_RECORD", "ntf_enabled": True, **days_off}]}
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            _, headers = await signup_and_login(client, "noti_set4@example.com")
            response = await client.put("/api/v1/users/me/notification-settings", json=body, headers=headers)
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["code"] == "VALIDATION_ERROR"

    async def test_concurrent_default_settings_creation_no_500(self):
        """첫 로그인 시 두 요청이 동시에 '설정 없음'을 읽고 기본값 생성을 시도해도 500이 나지 않는다."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "noti_concurrent@example.com")
            await give_health_consent(user)

            orig_get_settings = ns.NotificationRepository.get_settings
            race_triggered = False

            async def get_settings_with_race(repo_self: ns.NotificationRepository, uid: int):
                nonlocal race_triggered
                rows = await orig_get_settings(repo_self, uid)
                if not rows and not race_triggered:
                    race_triggered = True
                    # 다른 동시 요청(예: GET /notifications)이 그사이 먼저 기본 행을 넣어버린 상황 재현
                    for ntf_type in ns.SWITCHABLE_TYPES:
                        await ns.NotificationSetting.create(
                            user_id=uid, ntf_type=ntf_type, **ns.DEFAULT_SETTINGS[ntf_type]
                        )
                return rows  # 현재 요청에는 여전히 빈 목록을 돌려줘 중복 생성을 유도

            with patch.object(ns.NotificationRepository, "get_settings", get_settings_with_race):
                response = await client.get("/api/v1/users/me/notification-settings", headers=headers)

        assert race_triggered is True
        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()["items"]) == 6


class TestNotificationApis(TestCase):
    async def _ldl_13_months_ago(self, user: Any) -> None:
        await CheckupRecord.create(
            user=user,
            checkup_date=today_kst() - relativedelta(months=13),
            ldl_cholesterol=147,
            waist_size=Decimal("82.0"),
            input_source=CheckupInputSource.DIRECT,
            confirmed_at=datetime.now(config.TIMEZONE),
        )

    async def test_checkup_notification_generated_once_without_numbers(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "noti1@example.com")
            await give_health_consent(user)
            await self._ldl_13_months_ago(user)
            first = await client.get("/api/v1/notifications", params={"ntf_type": "CHECKUP"}, headers=headers)
            second = await client.get("/api/v1/notifications", params={"ntf_type": "CHECKUP"}, headers=headers)
        assert first.status_code == status.HTTP_200_OK
        items = first.json()["items"]
        assert len(items) == 1
        assert items[0]["link_target"] == "/checkup"
        assert "의료진 권고가 있으면 그에 따르세요" in items[0]["content"]
        assert "147" not in items[0]["content"]  # 검사 수치 미포함 (REQ-NOTI-003·007)
        assert second.json()["total"] == 1  # 중복 생성 안 함

    async def test_no_health_notifications_without_consent(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "noti2@example.com")
            await self._ldl_13_months_ago(user)
            response = await client.get("/api/v1/notifications", headers=headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["items"] == []
        assert await Notification.filter(user_id=user.id).count() == 0

    async def test_mark_read_and_ownership(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, headers = await signup_and_login(client, "noti3@example.com")
            _, other_headers = await signup_and_login(client, "noti3_other@example.com")
            noti = await Notification.create(
                user=user,
                ntf_type=NotificationType.SERVICE_NOTICE,
                template_code="MSG-999",
                link_target="/notifications",
                expires_at=datetime.now(config.TIMEZONE) + timedelta(days=30),
            )
            other = await client.patch(f"/api/v1/notifications/{noti.id}/read", headers=other_headers)
            mine = await client.patch(f"/api/v1/notifications/{noti.id}/read", headers=headers)
            listed = await client.get("/api/v1/notifications", headers=headers)
        assert other.status_code == status.HTTP_404_NOT_FOUND
        assert mine.status_code == status.HTTP_200_OK
        assert mine.json() == {"notification_id": noti.id, "is_read": True}
        assert listed.json()["unread_count"] == 0

    async def test_unauthorized(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            response = await client.get("/api/v1/notifications")
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


class TestNotificationGeneration(TestCase):
    async def _user_with_challenge(self, email: str, started_days_ago: int = 3) -> Any:
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            user, _ = await signup_and_login(client, email)
        await give_health_consent(user)
        challenge = await make_challenge("ACT-11", True, "제자리 걷기")
        await start_challenge(user, challenge, today_kst() - timedelta(days=started_days_ago))
        return user

    async def _reminders(self, user: Any) -> list[Notification]:
        return await Notification.filter(user_id=user.id, ntf_type=NotificationType.CHALLENGE_REMINDER).all()

    async def test_reminder_after_set_time_once_per_day(self):
        user = await self._user_with_challenge("gen1@example.com")
        service = ns.NotificationService()
        today = today_kst()
        await service.generate_daily_notifications(user.id, kst(today, 8))
        assert await self._reminders(user) == []  # 설정 시각(09:00) 전
        await service.generate_daily_notifications(user.id, kst(today, 10))
        await service.generate_daily_notifications(user.id, kst(today, 11))
        reminders = await self._reminders(user)
        assert len(reminders) == 1
        assert reminders[0].template_code == ns.TPL_REMINDER
        assert reminders[0].link_target == "/challenges"

    async def test_reminder_suppressed_when_recorded_today(self):
        user = await self._user_with_challenge("gen2@example.com")
        uc = await user.user_challenges.all().first()
        await ChallengeLog.create(user_challenge=uc, log_date=today_kst(), is_done=True)
        await ns.NotificationService().generate_daily_notifications(user.id, kst(today_kst(), 10))
        assert await self._reminders(user) == []

    async def test_reminder_suppressed_on_bp_hold_for_physical_challenge(self):
        user = await self._user_with_challenge("gen3@example.com")

        async def held(_: int) -> dict[str, Any]:
            return {"held": True, "reason": "HIGH", "since": None}

        with patch.object(ns, "_get_bp_hold", held):
            await ns.NotificationService().generate_daily_notifications(user.id, kst(today_kst(), 10))
        assert await self._reminders(user) == []

    async def _cleared_alert(self, user: Any, alert_type: AlertType, cleared_at: datetime) -> None:
        emergency = alert_type == AlertType.EMERGENCY_119
        await SafetyAlert.create(
            user=user,
            alert_type=alert_type,
            reason_code="EMERGENCY_SYMPTOM" if emergency else "BP_HIGH_180_120",
            source=AlertSource.BP_LOG,
            restricts_challenge=True,
            cleared_at=cleared_at,
            cleared_reason=SafetyClearReason.CLINICIAN_CONFIRMED if emergency else SafetyClearReason.REMEASURE_NORMAL,
        )

    async def test_reminder_resumes_next_day_after_hold_release(self):
        """REQ-NOTI-002: 제한 해제 당일엔 독려하지 않고 다음 날부터 다시 시작."""
        user = await self._user_with_challenge("gen_rel1@example.com")
        today = today_kst()
        await self._cleared_alert(user, AlertType.REMEASURE, kst(today, 8))
        service = ns.NotificationService()
        await service.generate_daily_notifications(user.id, kst(today, 10))
        assert await self._reminders(user) == []  # 해제 당일
        await service.generate_daily_notifications(user.id, kst(today + timedelta(days=1), 10))
        assert len(await self._reminders(user)) == 1  # 다음 날 재개

    async def test_release_day_keeps_non_physical_reminder(self):
        user = await self._user_with_challenge("gen_rel2@example.com")
        diet = await make_challenge("DIET-01", False, "채소 먼저 먹기")
        await start_challenge(user, diet, today_kst() - timedelta(days=3))
        await self._cleared_alert(user, AlertType.REMEASURE, kst(today_kst(), 8))
        await ns.NotificationService().generate_daily_notifications(user.id, kst(today_kst(), 10))
        assert len(await self._reminders(user)) == 1  # 신체활동이 아닌 챌린지는 해제와 무관

    async def test_emergency_release_day_suppresses_all(self):
        user = await self._user_with_challenge("gen_rel3@example.com")
        diet = await make_challenge("DIET-01", False, "채소 먼저 먹기")
        await start_challenge(user, diet, today_kst() - timedelta(days=3))
        await self._cleared_alert(user, AlertType.EMERGENCY_119, kst(today_kst(), 8))
        service = ns.NotificationService()
        await service.generate_daily_notifications(user.id, kst(today_kst(), 10))
        assert await self._reminders(user) == []
        await service.generate_daily_notifications(user.id, kst(today_kst() + timedelta(days=1), 10))
        assert len(await self._reminders(user)) == 1

    async def test_no_waist_reminder(self):
        """허리둘레 측정 독려 알림은 기능 자체를 제외했다 (12/10 정책). 기록이 오래돼도 만들지 않는다."""
        user = await self._user_with_challenge("gen_waist@example.com")
        await HealthLog.create(user=user, log_date=today_kst() - timedelta(days=14), waist_size=Decimal("84.0"))
        await ns.NotificationService().generate_daily_notifications(user.id, kst(today_kst(), 10))
        assert await Notification.filter(user_id=user.id, ntf_type=NotificationType.HEALTH_RECORD).count() == 0
        assert not hasattr(ns, "TPL_WAIST")

    async def test_reminder_stops_after_28_days_and_restart_once(self):
        user = await self._user_with_challenge("gen4@example.com", started_days_ago=40)
        service = ns.NotificationService()
        today = today_kst()
        await service.generate_daily_notifications(user.id, kst(today, 10))
        await service.generate_daily_notifications(user.id, kst(today + timedelta(days=1), 10))
        reminders = await self._reminders(user)
        assert [r.template_code for r in reminders] == [ns.TPL_RESTART]  # 복귀 안내 1회만

    async def test_weekly_summary_wording(self):
        user = await self._user_with_challenge("gen5@example.com", started_days_ago=21)
        uc = await user.user_challenges.all().first()
        monday = week_start_of(today_kst())
        last_week = monday - timedelta(days=7)
        now = datetime.now(config.TIMEZONE)
        await WeeklySummary.create(
            user=user,
            week_start=last_week,
            overall_rate=80,
            result=WeeklyResult.ALMOST,
            recorded_days=4,
            streak_weeks=2,
            computed_at=now,
        )
        await WeeklyChallengeResult.create(
            user_challenge=uc,
            week_start=last_week,
            level=1,
            target_value=Decimal("60"),
            actual_value=Decimal("48"),
            achievement_rate=80,
            result=WeeklyResult.ALMOST,
            computed_at=now,
        )
        service = ns.NotificationService()
        await service.generate_daily_notifications(user.id, kst(monday, 10))
        noti = await Notification.get(user_id=user.id, ntf_type=NotificationType.WEEKLY_SUMMARY)
        text = await service.render_content(noti, user.id)
        assert text == "지난주 생활통지표가 나왔어요. 제자리 걷기 거의 달성 · 2주째 이어가는 중 · 기록한 날 4일"
        assert "%" not in text and not re.search(r"\d+%", text)

    async def test_weekly_summary_no_record_wording(self):
        user = await self._user_with_challenge("gen6@example.com", started_days_ago=21)
        service = ns.NotificationService()
        await service.generate_daily_notifications(user.id, kst(week_start_of(today_kst()), 10))
        noti = await Notification.get(user_id=user.id, ntf_type=NotificationType.WEEKLY_SUMMARY)
        text = await service.render_content(noti, user.id)
        assert text == ns.WEEKLY_NO_RECORD_TEXT
        assert "이번 주 기록이 없어요." in text and "다음 주" not in text
