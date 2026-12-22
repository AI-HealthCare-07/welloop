"""수면·기상 시간 건강 기록 서비스 (API 28-5·28-6, REQ-LOG-007, IN-067, 챌린지 설계서 v0.3 8장).

챌린지가 아니라 건강 기록이다: 목표 수면 시간·구슬·달성률을 두지 않는다.
사용자·일어난 날(log_date)마다 한 줄. "잘게요"는 slept_at만, "일어났어요"는 같은 날 줄에 woke_at을 채운다.
"""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.dtos.health_log import SleepLogListResponse, SleepLogResponse, SleepLogSaveRequest
from app.models.assessments import RecordChangeType
from app.models.health_logs import SleepLog
from app.models.users import User
from app.repositories.health_log_repository import RecordChangeLogRepository, SleepLogRepository
from app.services.health_log_consent import ensure_health_data_consent
from app.services.health_log_validation import (
    RECORD_LOOKBACK_DAYS,
    now_kst,
    raise_validation_error,
    to_db_naive,
    to_kst,
    today_kst,
)

SLEEP_LOG_TABLE = "sleep_logs"
FUTURE_TOLERANCE = timedelta(minutes=5)  # 기기 시계 차이 허용
MAX_SLEEP = timedelta(hours=24)  # sleep_hours DECIMAL(3,1). 화면은 16시간 넘으면 다시 확인을 받는다


def sleep_hours_of(slept_at: datetime | None, woke_at: datetime | None) -> Decimal | None:
    """둘 다 있을 때만 잔 시간(시간, 소수 첫째 자리 반올림)."""
    if slept_at is None or woke_at is None:
        return None
    hours = Decimal((to_kst(woke_at) - to_kst(slept_at)).total_seconds()) / Decimal(3600)
    return hours.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _response(log: SleepLog) -> SleepLogResponse:
    return SleepLogResponse(
        log_date=log.log_date,
        slept_at=to_kst(log.slept_at) if log.slept_at else None,
        woke_at=to_kst(log.woke_at) if log.woke_at else None,
        sleep_hours=float(log.sleep_hours) if log.sleep_hours is not None else None,
        created_at=to_kst(log.created_at),
        updated_at=to_kst(log.updated_at),
    )


def _check(log_date: date, slept_at: datetime | None, woke_at: datetime | None, *, is_new: bool) -> None:
    """최종(기존 줄과 합친) 값 검사. 시각은 KST naive."""
    today = today_kst()
    now = to_db_naive(now_kst())
    # 밤에 "잘게요"를 누르면 log_date가 내일(일어날 날)이 된다. 내일 줄은 아직 일어난 시각이 없어야 한다.
    if log_date > today + timedelta(days=1) or (log_date > today and woke_at is not None):
        raise_validation_error("미래 날짜로는 기록할 수 없어요.", ["log_date"])
    if is_new and log_date < today - timedelta(days=RECORD_LOOKBACK_DAYS):
        raise_validation_error("최근 1년 안의 수면만 새로 기록할 수 있어요.", ["log_date"])
    for name, value in (("slept_at", slept_at), ("woke_at", woke_at)):
        if value is not None and value > now + FUTURE_TOLERANCE:
            raise_validation_error("아직 오지 않은 시각은 넣을 수 없어요.", [name])
    if woke_at is not None and woke_at.date() != log_date:
        raise_validation_error("일어난 시각은 기록 날짜(일어난 날)와 같은 날이어야 해요.", ["woke_at", "log_date"])
    if slept_at is not None and slept_at.date() not in (log_date, log_date - timedelta(days=1)):
        raise_validation_error("잠든 시각은 일어난 날이나 그 전날이어야 해요.", ["slept_at", "log_date"])
    if slept_at is not None and woke_at is not None:
        if woke_at <= slept_at:
            raise_validation_error("일어난 시각이 잠든 시각보다 늦어야 해요.", ["slept_at", "woke_at"])
        if woke_at - slept_at > MAX_SLEEP:
            raise_validation_error("24시간 넘게 잔 것으로 나와요. 시각을 다시 확인해 주세요.", ["slept_at", "woke_at"])


class SleepLogService:
    def __init__(self) -> None:
        self.repo = SleepLogRepository()
        self.change_repo = RecordChangeLogRepository()

    async def save(self, user: User, data: SleepLogSaveRequest) -> tuple[SleepLogResponse, bool]:
        """같은 날 줄이 없으면 만들고(True), 있으면 보낸 시각만 바꾼다(False). 보내지 않은 시각은 그대로 둔다."""
        await ensure_health_data_consent(user)
        sent = data.model_fields_set & {"slept_at", "woke_at"}
        if data.slept_at is None and data.woke_at is None:
            raise_validation_error("잠든 시각이나 일어난 시각 중 하나는 넣어 주세요.", ["slept_at", "woke_at"])
        incoming = {
            name: to_db_naive(getattr(data, name)) if getattr(data, name) is not None else None for name in sent
        }
        log = await self.repo.get_by_date(user.id, data.log_date)
        if log is None:
            slept, woke = incoming.get("slept_at"), incoming.get("woke_at")
            _check(data.log_date, slept, woke, is_new=True)
            log = await self.repo.create(
                user.id,
                {
                    "log_date": data.log_date,
                    "slept_at": slept,
                    "woke_at": woke,
                    "sleep_hours": sleep_hours_of(slept, woke),
                },
            )
            return _response(log), True

        slept = incoming["slept_at"] if "slept_at" in incoming else log.slept_at
        woke = incoming["woke_at"] if "woke_at" in incoming else log.woke_at
        slept_n = to_db_naive(slept) if slept is not None else None
        woke_n = to_db_naive(woke) if woke is not None else None
        _check(data.log_date, slept_n, woke_n, is_new=False)
        changes = {
            name: value
            for name, value in (("slept_at", slept_n), ("woke_at", woke_n))
            if value != (to_db_naive(getattr(log, name)) if getattr(log, name) is not None else None)
        }
        if changes:
            async with in_transaction():
                for name, value in changes.items():
                    setattr(log, name, value)
                log.sleep_hours = sleep_hours_of(slept_n, woke_n)
                await self.repo.save(log, [*changes, "sleep_hours"])
                await self.change_repo.add(user.id, SLEEP_LOG_TABLE, log.id, RecordChangeType.UPDATE, sorted(changes))
            await log.refresh_from_db()
        return _response(log), False

    async def delete(self, user: User, log_date: date) -> None:
        """그날 줄을 지운다 ("잘게요" 취소 등). 다른 기록처럼 삭제 메타데이터만 남긴다 (REQ-LOG-005)."""
        log = await self.repo.get_by_date(user.id, log_date)
        if log is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "NOT_FOUND", "message": "수면 기록을 찾을 수 없어요."},
            )
        async with in_transaction():
            record_id = log.id
            await self.repo.delete(log)
            await self.change_repo.add(user.id, SLEEP_LOG_TABLE, record_id, RecordChangeType.DELETE, [])

    async def list(
        self, user: User, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> SleepLogListResponse:
        items, total = await self.repo.list_own(user.id, from_date, to_date, page, size)
        return SleepLogListResponse(items=[_response(i) for i in items], total=total, page=page, size=size)
