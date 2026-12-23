"""검사 결과 저장·수정·삭제·조회 (API 16-1·17·18·18-1·19번).

REQ-ASMT-004·008·009, REQ-LOG-003~006, REQ-PRED-005, DR-021, §3.6, SR-014·037·039.
TG는 상태만 저장, TC·HDL·TG 원시값·확인 전 값은 저장하지 않는다. 저장·수정·삭제 뒤 적용 조건을 재판정한다.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from tortoise.transactions import in_transaction

from app.core import config
from app.dtos.assessment import (
    CheckupCreateRequest,
    CheckupItemResponse,
    CheckupListResponse,
    CheckupSaveResponse,
    CheckupUpdateRequest,
    SafetyAlertResponse,
)
from app.models.assessments import CheckupRecord, RecordChangeType, TgStatus
from app.models.health_logs import AlertSource, AlertType
from app.models.predictions import DeterminationTrigger
from app.models.users import User
from app.repositories.assessment_repository import (
    CheckupRepository,
    QuestionnaireRepository,
    RecordChangeLogRepository,
    SafetyAlertRepository,
)
from app.services import prediction_policy as policy
from app.services.assessment_consent import require_health_access
from app.services.assessment_errors import not_found, validation_error
from app.services.assessment_validation import (
    DBP,
    LDL,
    SBP,
    WAIST,
    check_bp_pair,
    check_range,
    check_waist_height,
    raise_if_unconfirmed,
)
from app.services.prediction_determinations import DeterminationService, add_years

RECORD_TABLE = "checkup_records"
CHANGE_LOG_RETENTION_DAYS = 30  # REQ-LOG-005, TBD-018
NEW_ENTRY_YEARS = 2  # 신규 과거 입력은 LDL-C 최근 2년 (§3.6)
CHECKUP_DISCLAIMER = "내가 입력한 검사 결과이며 의학적 진단을 대체하지 않아요."
CONSULT_MESSAGES = {
    "LDL_TG_OVER_400": "같은 검사의 중성지방이 400 mg/dL 이상이에요. 의료진 상담을 권해요.",
    "LDL_OVER_190": "LDL 콜레스테롤이 190 mg/dL 이상이에요. 의료진 상담을 꼭 받아 보세요.",
    "LDL_OVER_160": "LDL 콜레스테롤이 160 mg/dL 이상이에요. 검사 결과는 의료진과 상의해 보세요.",
}
EDITABLE_FIELDS = (
    "checkup_date",
    "ldl_cholesterol",
    "tg_status",
    "waist_size",
    "pressure_systolic",
    "pressure_diastolic",
)
BP_FIELDS = ("pressure_systolic", "pressure_diastolic")


def _today() -> date:
    return datetime.now(config.TIMEZONE).date()


def _f(v: Decimal | float | None) -> float | None:
    return float(v) if v is not None else None


def item_response(r: CheckupRecord) -> CheckupItemResponse:
    return CheckupItemResponse(
        record_id=r.id,
        input_source=r.input_source,
        checkup_date=r.checkup_date,
        ldl_cholesterol=r.ldl_cholesterol,
        tg_status=r.tg_status,
        waist_size=_f(r.waist_size),
        pressure_systolic=r.pressure_systolic,
        pressure_diastolic=r.pressure_diastolic,
        confirmed_at=r.confirmed_at,
        created_at=r.created_at,
    )


def consult_reason(ldl: int | None, tg: TgStatus) -> str | None:
    """이상 소견 의료기관 안내 (SR-014). 모델 적용 여부와 별개이며 저장 자체는 거부하지 않는다."""
    if tg == TgStatus.OVER_400:
        return "LDL_TG_OVER_400"
    if ldl is not None and ldl >= policy.LDL_CONSULT_STRONG:
        return "LDL_OVER_190"
    if ldl is not None and ldl >= policy.LDL_MODEL_MAX_EXCL:
        return "LDL_OVER_160"
    return None


class CheckupService:
    def __init__(self) -> None:
        self.repo = CheckupRepository()
        self.q_repo = QuestionnaireRepository()
        self.log_repo = RecordChangeLogRepository()
        self.alert_repo = SafetyAlertRepository()
        self.determination_service = DeterminationService()

    async def _validate_values(
        self,
        user: User,
        ldl: float | None,
        waist: float | None,
        sbp: float | None,
        dbp: float | None,
        bp_pair: tuple[float | None, float | None] | None,
        confirmed: bool,
    ) -> None:
        """범위는 새로 보낸 값만 본다. bp_pair는 저장될 (수축기, 이완기) 쌍이고, 혈압을 건드리지 않는 수정이면 None."""
        height = None
        if waist is not None:
            q = await self.q_repo.latest_completed(user.id)
            height = float(q.height) if q and q.height is not None else None
        raise_if_unconfirmed(
            [
                check_range(LDL, ldl),
                check_range(WAIST, waist),
                check_range(SBP, sbp),
                check_range(DBP, dbp),
                check_bp_pair(*bp_pair) if bp_pair is not None else None,
                check_waist_height(waist, height),
            ],
            confirmed,
        )

    def _validate_date(self, checkup_date: date | None, is_new: bool) -> date:
        if checkup_date is None:
            raise validation_error("필수값 누락: checkup_date")
        today = _today()
        if checkup_date > today:
            raise validation_error("검사일이 오늘보다 뒤예요. 날짜를 확인해 주세요.")
        if is_new and checkup_date < add_years(today, -NEW_ENTRY_YEARS):
            raise validation_error("새로 넣는 검사 결과는 최근 2년 안의 검사만 넣을 수 있어요.")
        return checkup_date

    async def _consult_alert(self, user: User, record: CheckupRecord) -> SafetyAlertResponse | None:
        code = consult_reason(record.ldl_cholesterol, record.tg_status)
        if code is None:
            return None
        await self.alert_repo.create(user.id, AlertType.CONSULT, code, AlertSource.CHECKUP, restricts_challenge=False)
        return SafetyAlertResponse(alert_type="CONSULT", reason_code=code, message=CONSULT_MESSAGES[code])

    async def _save_response(
        self, user: User, record: CheckupRecord, alert: SafetyAlertResponse | None
    ) -> CheckupSaveResponse:
        triggered, summary = await self.determination_service.summary_after_change(
            user, DeterminationTrigger.CHECKUP_UPDATE
        )
        return CheckupSaveResponse(
            **item_response(record).model_dump(),
            tg_confirm_recommended=record.ldl_cholesterol is not None and record.tg_status == TgStatus.UNKNOWN,
            branch_recheck_triggered=triggered,
            determination=summary,
            safety_alert=alert,
            disclaimer=CHECKUP_DISCLAIMER,
            updated_at=record.updated_at,
        )

    async def create(self, user: User, data: CheckupCreateRequest) -> CheckupSaveResponse:
        await require_health_access(user)
        if not data.is_user_confirmed:
            raise validation_error("값을 확인한 뒤 저장해 주세요. 확인하지 않은 값은 저장하지 않아요.")
        checkup_date = self._validate_date(data.checkup_date, is_new=True)
        await self._validate_values(
            user,
            data.ldl_cholesterol,
            data.waist_size,
            data.pressure_systolic,
            data.pressure_diastolic,
            (data.pressure_systolic, data.pressure_diastolic),
            data.confirm_extreme_value,
        )
        fields = {
            "checkup_date": checkup_date,
            "ldl_cholesterol": int(data.ldl_cholesterol) if data.ldl_cholesterol is not None else None,
            "tg_status": data.tg_status,
            "waist_size": Decimal(str(data.waist_size)) if data.waist_size is not None else None,
            "pressure_systolic": int(data.pressure_systolic) if data.pressure_systolic is not None else None,
            "pressure_diastolic": int(data.pressure_diastolic) if data.pressure_diastolic is not None else None,
            "input_source": data.input_source,
            "confirmed_at": datetime.now(config.TIMEZONE),
        }
        async with in_transaction():
            record = await self.repo.create(user.id, fields)
            alert = await self._consult_alert(user, record)
        return await self._save_response(user, record, alert)

    def _changes(self, record: CheckupRecord, data: CheckupUpdateRequest) -> dict[str, Any]:
        sent = data.model_dump(exclude_unset=True, include=set(EDITABLE_FIELDS))
        if "tg_status" in sent and sent["tg_status"] is None:
            raise validation_error("tg_status는 UNDER_400, OVER_400, UNKNOWN 중 하나여야 해요.")
        converters = {
            "ldl_cholesterol": lambda v: int(v),
            "pressure_systolic": lambda v: int(v),
            "pressure_diastolic": lambda v: int(v),
            "waist_size": lambda v: Decimal(str(v)),
        }
        changes: dict[str, Any] = {}
        for name, value in sent.items():
            new = converters[name](value) if (value is not None and name in converters) else value
            old = getattr(record, name)
            if (float(old) if isinstance(old, Decimal) else old) != (float(new) if isinstance(new, Decimal) else new):
                changes[name] = new
        return changes

    async def update(self, user: User, record_id: int, data: CheckupUpdateRequest) -> CheckupSaveResponse:
        """기간 제한 없이 수정 (§3.6). 정정 권리 보장으로 동의·제한 여부와 관계없이 본인 기록이면 허용 (SR-037)."""
        record = await self.repo.get_own(record_id, user.id)
        if record is None:
            raise not_found("검사 결과를 찾을 수 없어요.")
        if not data.is_user_confirmed:
            raise validation_error("값을 확인한 뒤 저장해 주세요. 확인하지 않은 값은 저장하지 않아요.")
        if "checkup_date" in data.model_fields_set:
            self._validate_date(data.checkup_date, is_new=False)
        sent = data.model_fields_set
        # 혈압을 하나라도 보내면 보낸 값과 저장된 값을 합친 쌍으로 검사한다 (수축기만 남은 예전 기록도 여기서 걸러진다)
        bp_pair = (
            (
                data.pressure_systolic if "pressure_systolic" in sent else record.pressure_systolic,
                data.pressure_diastolic if "pressure_diastolic" in sent else record.pressure_diastolic,
            )
            if sent & set(BP_FIELDS)
            else None
        )
        await self._validate_values(
            user,
            data.ldl_cholesterol if "ldl_cholesterol" in sent else None,
            data.waist_size if "waist_size" in sent else None,
            data.pressure_systolic if "pressure_systolic" in sent else None,
            data.pressure_diastolic if "pressure_diastolic" in sent else None,
            bp_pair,
            data.confirm_extreme_value,
        )
        changes = self._changes(record, data)
        now = datetime.now(config.TIMEZONE)
        alert = None
        async with in_transaction():
            if changes:
                record = await self.repo.update(record, {**changes, "confirmed_at": now})
                await self.log_repo.create(
                    user.id,
                    RECORD_TABLE,
                    record.id,
                    RecordChangeType.UPDATE,
                    ",".join(changes),  # 항목 이름만, 이전 값은 남기지 않음 (REQ-LOG-005)
                    now,
                    now + timedelta(days=CHANGE_LOG_RETENTION_DAYS),
                )
                if {"ldl_cholesterol", "tg_status"} & changes.keys():
                    alert = await self._consult_alert(user, record)
        if not changes:
            return await self._unchanged_response(record)
        return await self._save_response(user, record, alert)

    async def _unchanged_response(self, record: CheckupRecord) -> CheckupSaveResponse:
        return CheckupSaveResponse(
            **item_response(record).model_dump(),
            tg_confirm_recommended=record.ldl_cholesterol is not None and record.tg_status == TgStatus.UNKNOWN,
            branch_recheck_triggered=False,
            determination=None,
            safety_alert=None,
            disclaimer=CHECKUP_DISCLAIMER,
            updated_at=record.updated_at,
        )

    async def delete(self, user: User, record_id: int) -> None:
        """기간 제한 없이 삭제, 삭제 메타데이터만 30일 보관 후 남은 기록으로 재판정 (REQ-LOG-005, SR-037)."""
        record = await self.repo.get_own(record_id, user.id)
        if record is None:
            raise not_found("검사 결과를 찾을 수 없어요.")
        now = datetime.now(config.TIMEZONE)
        async with in_transaction():
            await self.log_repo.create(
                user.id,
                RECORD_TABLE,
                record.id,
                RecordChangeType.DELETE,
                None,
                now,
                now + timedelta(days=CHANGE_LOG_RETENTION_DAYS),
            )
            await self.repo.delete(record)  # 연결된 판정은 checkup_record_id SET NULL (TBD-018)
        await self.determination_service.summary_after_change(user, DeterminationTrigger.CHECKUP_UPDATE)

    async def list_records(
        self, user: User, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> CheckupListResponse:
        """본인 열람 권리 — 동의 철회·제한 계정도 조회 가능 (SR-037)."""
        if from_date and to_date and from_date > to_date:
            raise validation_error("from_date가 to_date보다 뒤예요.")
        items, total = await self.repo.list_own(user.id, from_date, to_date, page, size)
        return CheckupListResponse(items=[item_response(r) for r in items], total=total, page=page, size=size)
