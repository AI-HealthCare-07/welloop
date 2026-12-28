"""30일 지난 초기 평가 임시 저장본 파기 테스트 (REQ-ASMT-007)."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from tortoise.contrib.test import TestCase

from app.core import config
from app.models.assessments import Questionnaire
from app.models.users import User
from app.services import draft_retention
from app.tests.assessment_apis.test_assessment_apis import client, consent, login, ready_user


async def draft_of(email: str) -> tuple[dict[str, str], int]:
    async with client() as c:
        headers = await login(c, email)
        await consent(c, headers)
        resp = await c.post("/api/v1/questionnaires", json={"height": 158.0}, headers=headers)
    return headers, resp.json()["questionnaire_id"]


async def set_updated(questionnaire_id: int, updated_at: datetime) -> None:
    # save()는 updated_at을 지금으로 바꾸므로 update()로 직접 넣는다
    await Questionnaire.filter(id=questionnaire_id).update(updated_at=updated_at)


class TestPurgeExpiredDrafts(TestCase):
    async def test_deletes_only_drafts_over_30_days(self) -> None:
        now = datetime.now(config.TIMEZONE)
        _, old = await draft_of("draft_old@example.com")
        headers, recent = await draft_of("draft_recent@example.com")
        await set_updated(old, now - timedelta(days=30, minutes=1))
        await set_updated(recent, now - timedelta(days=29, hours=23))

        assert await draft_retention.purge_expired_drafts(now) == 1

        assert not await Questionnaire.filter(id=old).exists()
        async with client() as c:
            draft = await c.get("/api/v1/questionnaires/draft", headers=headers)
        assert draft.json()["questionnaire_id"] == recent

    async def test_keeps_completed_assessment(self) -> None:
        async with client() as c:
            await ready_user(c, "draft_done@example.com")
        user = await User.get(email="draft_done@example.com")
        done = await Questionnaire.get(user_id=user.id, is_completed=True)
        await set_updated(done.id, datetime.now(config.TIMEZONE) - timedelta(days=400))

        assert await draft_retention.purge_expired_drafts() == 0
        assert await Questionnaire.filter(id=done.id).exists()

    async def test_editing_restarts_30_days(self) -> None:
        headers, qid = await draft_of("draft_edit@example.com")
        await set_updated(qid, datetime.now(config.TIMEZONE) - timedelta(days=29))
        async with client() as c:
            await c.post("/api/v1/questionnaires", json={"questionnaire_id": qid, "height": 159.0}, headers=headers)

        assert await draft_retention.purge_expired_drafts(datetime.now(config.TIMEZONE) + timedelta(days=29)) == 0
        assert await draft_retention.purge_expired_drafts(datetime.now(config.TIMEZONE) + timedelta(days=31)) == 1


class TestDraftRetentionLifespan(TestCase):
    async def test_keeps_running_after_failure_and_stops_with_server(self) -> None:
        twice = asyncio.Event()

        async def purge() -> int:
            if mock.await_count >= 2:
                twice.set()
                return 0
            raise RuntimeError("DB 연결 실패")

        mock = AsyncMock(side_effect=purge)
        with (
            patch.object(draft_retention, "purge_expired_drafts", mock),
            patch.object(draft_retention, "PURGE_INTERVAL_SECONDS", 0),
        ):
            async with draft_retention.draft_retention_lifespan(FastAPI()):
                await asyncio.wait_for(twice.wait(), timeout=5)
            count = mock.await_count
            await asyncio.sleep(0.05)
        assert count >= 2 and mock.await_count == count
