"""30일 지난 초기 평가 임시 저장본 파기 (REQ-ASMT-007).

서버가 켜질 때 한 번, 그 뒤로 1시간마다 지운다. 기준은 이어쓰기 조회와 같은 DRAFT_RETENTION_DAYS라서
이어쓰기에 나오는 초안은 지우지 않는다. 조건이 붙은 DELETE 한 번이라 워커 여러 개가 함께 돌아도 결과가 같다.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta

from fastapi import FastAPI

from app.core import config, default_logger
from app.repositories.assessment_repository import QuestionnaireRepository
from app.services.assessment_questionnaires import DRAFT_RETENTION_DAYS

PURGE_INTERVAL_SECONDS = 60 * 60


async def purge_expired_drafts(now: datetime | None = None) -> int:
    """마지막 수정일부터 30일이 지난 미완료 초안을 지우고, 지운 개수를 돌려준다."""
    cutoff = (now or datetime.now(config.TIMEZONE)) - timedelta(days=DRAFT_RETENTION_DAYS)
    return await QuestionnaireRepository().delete_drafts_before(cutoff)


async def _purge_forever() -> None:
    while True:
        try:
            deleted = await purge_expired_drafts()
            if deleted:  # 누구의 초안인지는 남기지 않는다
                default_logger.info("30일 지난 초기 평가 임시 저장본 %d건을 지웠어요.", deleted)
        except Exception as exc:  # DB가 잠시 끊겨도 서버와 다음 정리는 계속한다. 입력값이 섞일 수 있어 종류만 남긴다
            default_logger.error("초기 평가 임시 저장본 정리 실패: %s", type(exc).__name__)
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)


@asynccontextmanager
async def draft_retention_lifespan(_: FastAPI) -> AsyncGenerator[None]:
    """DB 연결은 register_tortoise가 이 바깥에서 먼저 열고 나중에 닫는다."""
    task = asyncio.create_task(_purge_forever())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
