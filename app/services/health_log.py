"""건강지표 기록 서비스 — 체중·실측 허리둘레, 가정혈압 (REQ-LOG-002·005, NFR-103, §3.5·3.6, SR-035)."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, NoReturn

from fastapi import HTTPException, status
from tortoise.transactions import in_transaction

from app.dtos.health_log import (
    BloodPressureLogCreateRequest,
    BloodPressureLogListResponse,
    BloodPressureLogResponse,
    BloodPressureLogSavedResponse,
    BloodPressureLogUpdateRequest,
    BpHoldResponse,
    BpSymptomFields,
    HealthLogCreateRequest,
    HealthLogListResponse,
    HealthLogResponse,
    HealthLogUpdateRequest,
    SafetyAlertResponse,
)
from app.models.assessments import RecordChangeType
from app.models.health_logs import BloodPressureLog, BpMeasureTiming, HealthLog, SafetyAlert
from app.models.users import User
from app.repositories.health_log_repository import (
    BloodPressureLogRepository,
    HealthLogRepository,
    QuestionnaireHeightRepository,
    RecordChangeLogRepository,
)
from app.services.bp_safety import (
    BpSafetyDecision,
    BpSymptoms,
    apply_bp_safety,
    evaluate_bp_safety,
    get_bp_hold,
    is_emergency,
    record_emergency_from_rejected_input,
)
from app.services.bp_safety_guides import get_guide
from app.services.health_log_consent import ensure_health_data_consent
from app.services.health_log_validation import (
    RECORD_LOOKBACK_DAYS,
    check_record_date,
    now_kst,
    raise_confirm_required,
    raise_validation_error,
    to_db_naive,
    to_kst,
    today_kst,
    validate_body_measures,
    validate_bp_values,
)

HEALTH_LOG_TABLE = "health_logs"
BP_LOG_TABLE = "blood_pressure_logs"
FUTURE_TOLERANCE = timedelta(minutes=5)  # 기기 시계 차이 허용


def _not_found(message: str) -> NoReturn:
    # 타인 소유 기록도 존재를 드러내지 않고 404 (SR-003)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "NOT_FOUND", "message": message})


def _one_decimal(v: Decimal | None) -> Decimal | None:
    return v.quantize(Decimal("0.1")) if v is not None else None


def hold_response(hold: dict[str, Any]) -> BpHoldResponse:
    return BpHoldResponse(
        held=hold["held"],
        reason=hold["reason"],
        since=hold["since"],
        hold_physical_challenges=hold["held"],
        hold_all_challenges=hold["reason"] == "EMERGENCY",
    )


# =====================================================================
# 체중·실측 허리둘레
# =====================================================================


def _health_log_response(log: HealthLog, warnings: list[str] | None = None) -> HealthLogResponse:
    return HealthLogResponse(
        health_log_id=log.id,
        log_date=log.log_date,
        weight=float(log.weight) if log.weight is not None else None,
        waist_size=float(log.waist_size) if log.waist_size is not None else None,
        created_at=to_kst(log.created_at),
        updated_at=to_kst(log.updated_at),
        warnings=warnings or [],
    )


class HealthLogService:
    def __init__(self) -> None:
        self.repo = HealthLogRepository()
        self.change_repo = RecordChangeLogRepository()
        self.height_repo = QuestionnaireHeightRepository()

    async def _check_measures(
        self, user: User, weight: Decimal | None, waist: Decimal | None, confirmed: bool
    ) -> list[str]:
        height = await self.height_repo.latest_height(user.id)
        out = validate_body_measures(weight, waist, height)
        if out.rejected:
            raise_validation_error(" ".join(out.messages), out.rejected)
        if out.confirm and not confirmed:
            msg = "키와 함께 보면 흔하지 않은 수치예요." if out.warnings else "흔하지 않은 수치예요."
            raise_confirm_required(
                f"{msg} 잘못 누르지 않았는지 확인해 주세요. 맞으면 confirm_extreme_value: true 로 다시 보내 주세요.",
                out.confirm,
                {"warnings": out.warnings},
            )
        return out.warnings

    async def create(self, user: User, data: HealthLogCreateRequest) -> HealthLogResponse:
        await ensure_health_data_consent(user)
        if data.weight is None and data.waist_size is None:
            raise_validation_error("체중이나 허리둘레 중 하나는 입력해 주세요.", ["weight", "waist_size"])
        check_record_date(data.log_date, enforce_lookback=True, field_name="log_date")
        warnings = await self._check_measures(user, data.weight, data.waist_size, data.confirm_extreme_value)
        log = await self.repo.create(
            user.id,
            {
                "log_date": data.log_date,
                "weight": _one_decimal(data.weight),
                "waist_size": _one_decimal(data.waist_size),
            },
        )
        return _health_log_response(log, warnings)

    async def list(
        self, user: User, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> HealthLogListResponse:
        items, total = await self.repo.list_own(user.id, from_date, to_date, page, size)
        return HealthLogListResponse(items=[_health_log_response(i) for i in items], total=total, page=page, size=size)

    async def update(self, user: User, health_log_id: int, data: HealthLogUpdateRequest) -> HealthLogResponse:
        await ensure_health_data_consent(user, allow_restricted=True)  # 정정 권리 (SR-037)
        log = await self.repo.get_own(user.id, health_log_id)
        if log is None:
            _not_found("체중·허리둘레 기록을 찾을 수 없어요.")
        sent = data.model_fields_set - {"confirm_extreme_value"}
        changes: dict[str, Any] = {}
        for name in ("log_date", "weight", "waist_size"):
            if name in sent and getattr(data, name) != getattr(log, name):
                changes[name] = getattr(data, name)
        if "log_date" in changes:
            if changes["log_date"] is None:
                raise_validation_error("측정일은 비울 수 없어요.", ["log_date"])
            # 기존 기록 수정에는 신규 입력 기간 제한(1년)을 적용하지 않는다 (§3.6)
            check_record_date(changes["log_date"], enforce_lookback=False, field_name="log_date")
        new_weight = changes["weight"] if "weight" in changes else log.weight
        new_waist = changes["waist_size"] if "waist_size" in changes else log.waist_size
        if new_weight is None and new_waist is None:
            raise_validation_error("체중이나 허리둘레 중 하나는 남겨 주세요.", ["weight", "waist_size"])
        warnings: list[str] = []
        if "weight" in changes or "waist_size" in changes:
            warnings = await self._check_measures(
                user,
                changes.get("weight") if "weight" in changes else None,
                changes.get("waist_size") if "waist_size" in changes else None,
                data.confirm_extreme_value,
            )
        if changes:
            async with in_transaction():
                for name, value in changes.items():
                    setattr(log, name, _one_decimal(value) if isinstance(value, Decimal) else value)
                await self.repo.save(log, list(changes))
                await self.change_repo.add(user.id, HEALTH_LOG_TABLE, log.id, RecordChangeType.UPDATE, sorted(changes))
            await log.refresh_from_db()
        return _health_log_response(log, warnings)

    async def delete(self, user: User, health_log_id: int) -> None:
        log = await self.repo.get_own(user.id, health_log_id)
        if log is None:
            _not_found("체중·허리둘레 기록을 찾을 수 없어요.")
        async with in_transaction():
            record_id = log.id
            await self.repo.delete(log)
            await self.change_repo.add(user.id, HEALTH_LOG_TABLE, record_id, RecordChangeType.DELETE, [])


# =====================================================================
# 가정혈압
# =====================================================================


def _symptoms(data: BpSymptomFields) -> BpSymptoms:
    return BpSymptoms(
        has_emergency_symptom=data.has_emergency_symptom,
        high_bp_symptom=data.high_bp_symptom,
        high_bp_symptom_acute=data.high_bp_symptom_acute,
        low_bp_symptom=data.low_bp_symptom,
        low_bp_symptom_acute=data.low_bp_symptom_acute,
    )


def _check_timing_date(measured_date: date, timing: BpMeasureTiming, *, enforce_lookback: bool) -> None:
    """측정 시점 분류와 측정일이 맞는지 (§3.5, IN-064). 방금·오늘=오늘, 1~2일 전, 3일 이상 전."""
    today = today_kst()
    ok = {
        BpMeasureTiming.JUST_NOW: measured_date == today,
        BpMeasureTiming.TODAY: measured_date == today,
        BpMeasureTiming.ONE_TWO_DAYS_AGO: today - timedelta(days=2) <= measured_date <= today - timedelta(days=1),
        BpMeasureTiming.THREE_PLUS_DAYS_AGO: measured_date <= today - timedelta(days=3),
    }[timing]
    if not ok:
        raise_validation_error("측정 시점과 측정 일시가 맞지 않아요.", ["measured_at", "measure_timing"])
    if enforce_lookback and measured_date < today - timedelta(days=RECORD_LOOKBACK_DAYS):
        raise_validation_error("최근 1년 안에 잰 혈압만 새로 기록할 수 있어요.", ["measured_at"])


def _alert_response(alert: SafetyAlert | None, decision: BpSafetyDecision | None) -> SafetyAlertResponse | None:
    if alert is None:
        return None
    return SafetyAlertResponse(
        safety_alert_id=alert.id,
        alert_type=alert.alert_type,
        reason_code=alert.reason_code,
        restricts_challenge=alert.restricts_challenge,
        template_code=decision.template_code if decision else None,
        title=decision.title if decision else None,
        message=decision.message if decision else None,
    )


def _bp_response(log: BloodPressureLog) -> BloodPressureLogResponse:
    return BloodPressureLogResponse(
        bp_log_id=log.id,
        measured_at=to_kst(log.measured_at),
        pressure_systolic=log.pressure_systolic,
        pressure_diastolic=log.pressure_diastolic,
        measure_timing=log.measure_timing,
        is_remeasure=log.is_remeasure,
        created_at=to_kst(log.created_at),
    )


def _collect_bp_changes(log: BloodPressureLog, data: BloodPressureLogUpdateRequest) -> dict[str, Any]:
    """PATCH 본문에서 실제로 바뀐 컬럼만 모은다. 필수 항목을 null 로 비우는 것은 거부."""
    sent = data.model_fields_set
    changes: dict[str, Any] = {}
    for name in ("pressure_systolic", "pressure_diastolic", "measure_timing", "is_remeasure"):
        if name in sent:
            value = getattr(data, name)
            if value is None:
                raise_validation_error("비울 수 없는 항목이에요.", [name])
            if value != getattr(log, name):
                changes[name] = value
    if "measured_at" in sent:
        if data.measured_at is None:
            raise_validation_error("측정 일시는 비울 수 없어요.", ["measured_at"])
        new_dt = to_db_naive(data.measured_at)
        if new_dt != to_db_naive(log.measured_at):
            changes["measured_at"] = new_dt
    return changes


class BloodPressureLogService:
    def __init__(self) -> None:
        self.repo = BloodPressureLogRepository()
        self.change_repo = RecordChangeLogRepository()

    async def _validate_or_raise(
        self,
        user: User,
        sbp: int,
        dbp: int,
        timing: BpMeasureTiming,
        measured_at_kst_date: date,
        future: bool,
        confirmed: bool,
        symptoms: BpSymptoms,
        *,
        enforce_lookback: bool,
    ) -> list[str]:
        """NFR-103 검증. 거부·오타 확인이어도 응급 의심이면 119 안내와 제한을 함께 돌려준다 (§3.5)."""
        emergency = is_emergency(sbp, dbp, timing, symptoms)

        async def safety_extra() -> dict[str, Any] | None:
            if not emergency:
                return None
            alert = await record_emergency_from_rejected_input(user.id)
            guide = get_guide(alert.alert_type, alert.reason_code)
            return {
                "safety_alert": {
                    "safety_alert_id": alert.id,
                    "alert_type": alert.alert_type.value,
                    "reason_code": alert.reason_code,
                    "restricts_challenge": True,
                    "template_code": guide["template_code"],
                    "title": guide["title"],
                    "message": "혈압 값은 저장하지 못했지만, 응급 의심 증상이 있으면 즉시 119에 연락하세요.",
                }
            }

        out = validate_bp_values(sbp, dbp)
        if out.rejected:
            raise_validation_error(" ".join(out.messages), out.rejected, await safety_extra())
        if future:
            raise_validation_error("미래 일시로는 기록할 수 없어요.", ["measured_at"], await safety_extra())
        try:
            _check_timing_date(measured_at_kst_date, timing, enforce_lookback=enforce_lookback)
        except HTTPException as e:
            extra = await safety_extra()
            if extra and isinstance(e.detail, dict):
                e.detail.update(extra)
            raise
        if out.confirm and not confirmed:
            raise_confirm_required(
                "흔하지 않은 수치예요. 잘못 누르지 않았는지 확인해 주세요. "
                "맞으면 confirm_extreme_value: true 로 다시 보내 주세요.",
                out.confirm,
                await safety_extra(),
            )
        return out.warnings

    async def _saved_response(
        self, user: User, log: BloodPressureLog, warnings: list[str], symptoms: BpSymptoms, evaluate: bool
    ) -> BloodPressureLogSavedResponse:
        alert: SafetyAlert | None = None
        decision: BpSafetyDecision | None = None
        released = False
        if evaluate:
            decision = evaluate_bp_safety(
                log.pressure_systolic, log.pressure_diastolic, log.measure_timing, log.is_remeasure, symptoms
            )
            latest_id = await self.repo.latest_id(user.id)
            alert, released = await apply_bp_safety(user.id, decision, is_latest_record=latest_id == log.id)
        hold = await get_bp_hold(user.id)
        notice = decision.notice if decision else None
        if released and not hold["held"]:
            notice = (notice or "혈압을 기록했어요.") + (
                " 다시 잰 혈압이 기준 안이라 몸을 움직이는 챌린지를 다시 할 수 있어요."
                " 증상이 이어지면 쉬고 진료를 받아 보세요."
            )
        elif hold["reason"] == "EMERGENCY" and (alert is None or alert.alert_type.value != "EMERGENCY_119"):
            notice = (notice or "") + " 응급 의심 증상으로 멈춘 챌린지는 의료진에게 재개를 확인한 뒤 다시 시작해요."
        base = _bp_response(log)
        return BloodPressureLogSavedResponse(
            **base.model_dump(),
            safety_alert=_alert_response(alert, decision),
            notice=notice.strip() if notice else None,
            warnings=warnings,
            hold_released=released and not hold["held"],
            safety_hold=hold_response(hold),
        )

    async def create(self, user: User, data: BloodPressureLogCreateRequest) -> BloodPressureLogSavedResponse:
        await ensure_health_data_consent(user)
        symptoms = _symptoms(data)
        measured = to_kst(data.measured_at)
        warnings = await self._validate_or_raise(
            user,
            data.pressure_systolic,
            data.pressure_diastolic,
            data.measure_timing,
            measured.date(),
            measured > now_kst() + FUTURE_TOLERANCE,
            data.confirm_extreme_value,
            symptoms,
            enforce_lookback=True,
        )
        log = await self.repo.create(
            user.id,
            {
                "measured_at": to_db_naive(data.measured_at),
                "pressure_systolic": data.pressure_systolic,
                "pressure_diastolic": data.pressure_diastolic,
                "measure_timing": data.measure_timing,
                "is_remeasure": data.is_remeasure,
            },
        )
        return await self._saved_response(user, log, warnings, symptoms, evaluate=True)

    async def list(
        self, user: User, from_date: date | None, to_date: date | None, page: int, size: int
    ) -> BloodPressureLogListResponse:
        items, total = await self.repo.list_own(user.id, from_date, to_date, page, size)
        return BloodPressureLogListResponse(items=[_bp_response(i) for i in items], total=total, page=page, size=size)

    async def update(
        self, user: User, bp_log_id: int, data: BloodPressureLogUpdateRequest
    ) -> BloodPressureLogSavedResponse:
        await ensure_health_data_consent(user, allow_restricted=True)  # 정정 권리 (SR-037)
        log = await self.repo.get_own(user.id, bp_log_id)
        if log is None:
            _not_found("혈압 기록을 찾을 수 없어요.")
        sent = data.model_fields_set
        changes = _collect_bp_changes(log, data)
        sbp = changes.get("pressure_systolic", log.pressure_systolic)
        dbp = changes.get("pressure_diastolic", log.pressure_diastolic)
        timing = changes.get("measure_timing", log.measure_timing)
        measured = to_kst(changes.get("measured_at", log.measured_at))
        symptoms = _symptoms(data)
        warnings: list[str] = []
        if changes:
            confirmed = data.confirm_extreme_value or not (
                "pressure_systolic" in changes or "pressure_diastolic" in changes
            )
            warnings = await self._validate_or_raise(
                user,
                sbp,
                dbp,
                timing,
                measured.date(),
                measured > now_kst() + FUTURE_TOLERANCE,
                confirmed,
                symptoms,
                enforce_lookback=False,  # 기존 기록 수정은 기간 제한 없음 (§3.6)
            )
            async with in_transaction():
                for name, value in changes.items():
                    setattr(log, name, value)
                await self.repo.save(log, list(changes))
                await self.change_repo.add(user.id, BP_LOG_TABLE, log.id, RecordChangeType.UPDATE, sorted(changes))
            await log.refresh_from_db()
        # 수치·시점이 바뀌었거나 증상 답을 새로 보낸 경우에만 안전 상태 재확인 (SR-035)
        symptom_sent = bool(
            sent
            & {
                "has_emergency_symptom",
                "high_bp_symptom",
                "high_bp_symptom_acute",
                "low_bp_symptom",
                "low_bp_symptom_acute",
            }
        )
        evaluate = symptom_sent or bool(
            set(changes) & {"pressure_systolic", "pressure_diastolic", "measure_timing", "is_remeasure"}
        )
        return await self._saved_response(user, log, warnings, symptoms, evaluate=evaluate)

    async def delete(self, user: User, bp_log_id: int) -> None:
        """삭제해도 이미 남은 안전 제한(safety_alerts)은 풀지 않는다 — 해제는 재측정 정상 또는 재개 확인으로만."""
        log = await self.repo.get_own(user.id, bp_log_id)
        if log is None:
            _not_found("혈압 기록을 찾을 수 없어요.")
        async with in_transaction():
            record_id = log.id
            await self.repo.delete(log)
            await self.change_repo.add(user.id, BP_LOG_TABLE, record_id, RecordChangeType.DELETE, [])
