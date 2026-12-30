from datetime import datetime, time, timedelta

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.assessments import RecordChangeLog
from app.models.health_logs import SleepLog
from app.tests.health_log_apis.helpers import kst_now, signup_login

BASE = "http://test"
URL = "/api/v1/sleep-logs"


def at(days_ago: int, hh: int, mm: int = 0) -> str:
    d = kst_now().date() - timedelta(days=days_ago)
    return datetime.combine(d, time(hh, mm), tzinfo=config.TIMEZONE).isoformat()


def day(days_ago: int) -> str:
    return (kst_now().date() - timedelta(days=days_ago)).isoformat()


class TestSleepLogApis(TestCase):
    async def test_slept_then_woke_fills_same_row(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "sleep_flow@example.com")
            # "잘게요": 그저께 밤 23:30 → 일어날 날(log_date)은 어제
            slept = await client.post(URL, json={"log_date": day(1), "slept_at": at(2, 23, 30)}, headers=h)
            assert slept.status_code == status.HTTP_201_CREATED, slept.text
            assert slept.json()["woke_at"] is None and slept.json()["sleep_hours"] is None

            # "일어났어요": 같은 날 줄에 일어난 시각만 채운다 → 200, 잔 시간 자동 계산
            woke = await client.post(URL, json={"log_date": day(1), "woke_at": at(1, 7, 0)}, headers=h)
            assert woke.status_code == status.HTTP_200_OK, woke.text
            body = woke.json()
            assert body["sleep_hours"] == 7.5
            assert body["slept_at"].startswith(day(2)) and body["woke_at"].startswith(day(1))

            listed = await client.get(URL, headers=h)
            assert listed.status_code == status.HTTP_200_OK
            assert listed.json()["total"] == 1 and listed.json()["size"] == 14
            assert listed.json()["items"][0]["sleep_hours"] == 7.5

        assert await SleepLog.filter(log_date=day(1)).count() == 1
        changes = await RecordChangeLog.filter(record_table="sleep_logs").order_by("id")
        assert [(c.change_type, c.changed_fields) for c in changes] == [("UPDATE", "woke_at")]

    async def test_tonight_pending_row_is_tomorrow(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "sleep_tonight@example.com")
            tomorrow = day(-1)
            now = kst_now().replace(microsecond=0).isoformat()
            ok = await client.post(URL, json={"log_date": tomorrow, "slept_at": now}, headers=h)
            assert ok.status_code == status.HTTP_201_CREATED, ok.text
            # 내일 줄에 일어난 시각은 아직 넣을 수 없다
            bad = await client.post(URL, json={"log_date": tomorrow, "woke_at": at(-1, 7)}, headers=h)
            assert bad.status_code == status.HTTP_400_BAD_REQUEST
            assert bad.json()["code"] == "VALIDATION_ERROR"
            far = await client.post(URL, json={"log_date": day(-2), "slept_at": now}, headers=h)
            assert far.status_code == status.HTTP_400_BAD_REQUEST

    async def test_validation(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            h = await signup_login(client, "sleep_val@example.com")
            cases = [
                {"log_date": day(1)},  # 둘 다 없음
                {"log_date": day(1), "slept_at": at(1, 8), "woke_at": at(1, 7)},  # 일어난 시각이 더 이름
                {"log_date": day(1), "slept_at": at(2, 23), "woke_at": at(2, 23, 30)},  # 일어난 날 ≠ log_date
                {"log_date": day(1), "slept_at": at(5, 23), "woke_at": at(1, 7)},  # 잠든 날이 너무 이름
                {"log_date": day(400), "slept_at": at(401, 23), "woke_at": at(400, 7)},  # 1년 넘은 신규
            ]
            for body in cases:
                r = await client.post(URL, json=body, headers=h)
                assert r.status_code == status.HTTP_400_BAD_REQUEST, (body, r.text)
                assert r.json()["code"] == "VALIDATION_ERROR"

            # 이미 있는 줄과 합쳐서도 검사한다: 잠든 시각보다 이른 기상은 거부
            await client.post(URL, json={"log_date": day(1), "slept_at": at(1, 1)}, headers=h)
            early = await client.post(URL, json={"log_date": day(1), "woke_at": at(1, 0, 30)}, headers=h)
            assert early.status_code == status.HTTP_400_BAD_REQUEST

    async def test_cancel_pending_row(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            a = await signup_login(client, "sleep_cancel_a@example.com")
            b = await signup_login(client, "sleep_cancel_b@example.com")
            await client.post(URL, json={"log_date": day(0), "slept_at": at(1, 23)}, headers=a)
            # 남의 줄은 없는 것처럼 404 (SR-003)
            assert (await client.delete(f"{URL}/{day(0)}", headers=b)).status_code == status.HTTP_404_NOT_FOUND
            ok = await client.delete(f"{URL}/{day(0)}", headers=a)
            assert ok.status_code == status.HTTP_204_NO_CONTENT
            assert (await client.get(URL, headers=a)).json()["total"] == 0
            assert (await client.delete(f"{URL}/{day(0)}", headers=a)).status_code == status.HTTP_404_NOT_FOUND
        changes = await RecordChangeLog.filter(record_table="sleep_logs")
        assert [c.change_type for c in changes] == ["DELETE"]

    async def test_consent_and_ownership(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as client:
            no = await signup_login(client, "sleep_noconsent@example.com", consent=False)
            r = await client.post(URL, json={"log_date": day(1), "slept_at": at(2, 23)}, headers=no)
            assert r.status_code == status.HTTP_403_FORBIDDEN
            assert r.json()["code"] == "CONSENT_REQUIRED"

            a = await signup_login(client, "sleep_a@example.com")
            b = await signup_login(client, "sleep_b@example.com")
            await client.post(URL, json={"log_date": day(1), "slept_at": at(2, 23), "woke_at": at(1, 6)}, headers=a)
            await client.post(URL, json={"log_date": day(3), "slept_at": at(4, 23), "woke_at": at(3, 6)}, headers=a)
            assert (await client.get(URL, headers=b)).json()["total"] == 0
            ranged = await client.get(URL, params={"from_date": day(2)}, headers=a)
            assert [i["log_date"] for i in ranged.json()["items"]] == [day(1)]
            assert ranged.json()["items"][0]["sleep_hours"] == 7.0
