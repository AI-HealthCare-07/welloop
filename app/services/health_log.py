"""건강지표 기록 서비스 — 체중·실측 허리둘레, 가정혈압 (REQ-LOG-002·005, NFR-103, §3.5·3.6, SR-035)."""

from datetime import date, datetime, timedelta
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
from app.models.health_logs import AlertType, BloodPressureLog, BpMeasureTiming, HealthLog, SafetyAlert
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
    bp_level,
    bp_mixed,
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


def _check_timing_date(
    measured_date: date, timing: BpMeasureTiming, *, enforce_lookback: bool, reference: date | None = None
) -> None:
    """측정 시점 분류와 측정일이 맞는지 (§3.5, IN-064). 방금·오늘=기준일, 1~2일 전, 3일 이상 전.

    reference: 시점 분류의 기준일. 신규 기록은 오늘, 기존 기록 정정은 기록 생성일(KST) — 분류는 기록한 때 기준이다.
    """
    today = reference or today_kst()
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


def _timing_for_correction(log: BloodPressureLog, measured: datetime) -> BpMeasureTiming:
    """정정한 측정 일시와 기록 생성일(KST)로 측정 시점 분류를 다시 정한다 (REQ-LOG-005, SR-035).

    정정은 새 측정이 아니므로 다른 분류를 '방금'으로 바꾸지 않는다. 생성일 당일이면 기존 '방금'·'오늘'은 유지한다.
    """
    created = to_kst(log.created_at)
    if measured > created + FUTURE_TOLERANCE:
        raise_validation_error("기록한 때보다 뒤의 일시로는 고칠 수 없어요.", ["measured_at"])
    days = (created.date() - measured.date()).days
    if days == 0:
        if log.measure_timing in (BpMeasureTiming.JUST_NOW, BpMeasureTiming.TODAY):
            return log.measure_timing
        return BpMeasureTiming.TODAY
    if days <= 2:
        return BpMeasureTiming.ONE_TWO_DAYS_AGO
    return BpMeasureTiming.THREE_PLUS_DAYS_AGO


async def _rejected_safety_extra(user: User, emergency: bool) -> dict[str, Any] | None:
    """입력을 거부해도 응급 의심이면 119 안내·응급 제한을 남기고 오류 본문에 붙인다 (NFR-103, §3.5)."""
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


CORRECTION_NOTICE = (
    "기록을 고쳤어요. 지난 기록을 고친 것으로는 지금 상태를 판단하지 않아요. 지금 혈압은 새로 재서 기록해 주세요."
)
CORRECTION_OUT_OF_RANGE_NOTICE = " 고친 값이 기준 밖 수치예요. 걱정되면 의료진과 상담해 보세요."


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
    """PATCH 본문에서 실제로 바뀐 컬럼만 모은다. 필수 항목을 null 로 비우는 것은 거부.

    재측정 여부(is_remeasure)는 정정 대상이 아니다 — 다른 값으로 바꾸려 하면 거부한다 (SR-035 재측정 판단).
    """
    sent = data.model_fields_set
    if "is_remeasure" in sent and data.is_remeasure != log.is_remeasure:
        raise_validation_error("재측정 여부는 고칠 수 없어요. 다시 잰 혈압은 새로 기록해 주세요.", ["is_remeasure"])
    changes: dict[str, Any] = {}
    for name in ("pressure_systolic", "pressure_diastolic", "measure_timing"):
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
        check_timing: bool = True,
        timing_reference: date | None = None,
        current_measurement: bool = True,
    ) -> list[str]:
        """NFR-103 검증. 거부·오타 확인이어도 응급 의심이면 119 안내와 제한을 함께 돌려준다 (§3.5).

        check_timing·timing_reference: 시점 분류 검사 여부와 기준일 (신규 기록은 오늘, 정정은 기록 생성일).
        current_measurement=False(기존 기록 정정): 저장된 '방금' 분류를 지금 측정으로 보지 않고 응급 여부를 본다.
        """
        emergency = is_emergency(sbp, dbp, timing if current_measurement else None, symptoms)

        async def safety_extra() -> dict[str, Any] | None:
            return await _rejected_safety_extra(user, emergency)

        out = validate_bp_values(sbp, dbp)
        if out.rejected:
            raise_validation_error(" ".join(out.messages), out.rejected, await safety_extra())
        if future:
            raise_validation_error("미래 일시로는 기록할 수 없어요.", ["measured_at"], await safety_extra())
        try:
            if check_timing:
                _check_timing_date(
                    measured_at_kst_date, timing, enforce_lookback=enforce_lookback, reference=timing_reference
                )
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

    async def _reject_mixed_remeasure(self, user: User, sbp: int, dbp: int, symptoms: BpSymptoms) -> None:
        """다시 재도 고·저혈압 동시 충족이면 저장하지 않는다 (§3.5, NFR-103). 수축기 ≥220·매우 높은 혈압이 섞인 값도 포함.

        입력·저장 제한과 의료적 안전 대응은 독립이다 (SR-035, #279 리뷰): 저장은 거부하되 그 값의 안전 판정
        (응급 의심 119, 극심한 고혈압 동시 충족은 긴급한 의료진 평가, 매우 높은 혈압은 증상별 안내, 일시 제한 유지)은
        그대로 적용하고 400 본문에 safety_alert 로 붙인다. 제한을 풀지는 않는다.
        """
        if not bp_mixed(sbp, dbp):
            return
        decision = evaluate_bp_safety(sbp, dbp, BpMeasureTiming.JUST_NOW, True, symptoms)
        alert, _ = await apply_bp_safety(user.id, decision, is_latest_record=False)
        message = "다시 재도 수축기압과 이완기압이 높은 쪽과 낮은 쪽 기준에 함께 걸려서 저장하지 않았어요."
        extra: dict[str, Any] | None = None
        if alert is not None and decision.alert_type is not None:
            # 저장 안내 문장("혈압 기록은 저장했고")이 섞이지 않게, 거부 본문의 안내는 따로 쓴다
            guide = (
                "응급 의심 증상이 있으니 즉시 119에 연락하세요. 몸을 움직이는 챌린지와 실천 독려는 멈춰요."
                if decision.alert_type == AlertType.EMERGENCY_119
                else decision.message or ""
            )
            message += " " + guide
            extra = {
                "safety_alert": {
                    "safety_alert_id": alert.id,
                    "alert_type": alert.alert_type.value,
                    "reason_code": alert.reason_code,
                    "restricts_challenge": alert.restricts_challenge,
                    "template_code": decision.template_code,
                    "title": decision.title,
                    "message": guide,
                }
            }
        else:
            message += " 혈압계와 재는 자세를 확인해 보시고, 의료진 상담이나 진료를 받아 보세요."
        raise_validation_error(message.strip(), ["pressure_systolic", "pressure_diastolic"], extra)

    async def _saved_response(
        self,
        user: User,
        log: BloodPressureLog,
        warnings: list[str],
        symptoms: BpSymptoms,
        evaluate: bool,
        *,
        correction: bool = False,
    ) -> BloodPressureLogSavedResponse:
        """correction=True(기존 기록 정정): 정정 안내를 붙이고, 판정은 지난 기록 기준으로만 한다 (SR-035, 명세 28-3).

        정정한 값은 지금 측정이 아니므로 저장된 '방금'·재측정 표시와 관계없이 '3일 이상 전' 값처럼 판정한다.
        그러면 현재 응급 의심 증상(119)만 대응하고, 수치로 제한을 새로 걸거나 재측정 정상으로 풀지 않는다.
        """
        alert: SafetyAlert | None = None
        decision: BpSafetyDecision | None = None
        released = False
        if evaluate:
            if correction:
                timing, is_remeasure = BpMeasureTiming.THREE_PLUS_DAYS_AGO, False
            else:
                timing, is_remeasure = log.measure_timing, log.is_remeasure
            decision = evaluate_bp_safety(log.pressure_systolic, log.pressure_diastolic, timing, is_remeasure, symptoms)
            is_latest = False if correction else (await self.repo.latest_id(user.id)) == log.id
            alert, released = await apply_bp_safety(user.id, decision, is_latest_record=is_latest)
        hold = await get_bp_hold(user.id)
        notice = decision.notice if decision else None
        if correction and alert is None:
            notice = CORRECTION_NOTICE
            if bp_level(log.pressure_systolic, log.pressure_diastolic) != "OK":
                notice += CORRECTION_OUT_OF_RANGE_NOTICE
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
        if data.measure_timing == BpMeasureTiming.JUST_NOW and data.is_remeasure:
            await self._reject_mixed_remeasure(user, data.pressure_systolic, data.pressure_diastolic, symptoms)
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
        """기존 기록 정정 (REQ-LOG-005). 정정은 새 측정·재측정이 아니다 (SR-035, 명세 28-3).

        - 기간 제한 없이 고칠 수 있다 (§3.6). 수치 검증·오타 확인·미래 일시 거부는 신규 기록과 같다 (NFR-103).
        - 측정 시점 분류는 정정한 측정 일시와 기록 생성일로 서버가 정한다. 따로 바꾸거나 '방금'으로 바꿀 수 없다.
        - 정정만으로 지금 상태를 판정하지 않는다: 안전 제한을 새로 걸거나 풀지 않는다.
          증상 답으로 응급 의심이 확인되면 수치·저장과 관계없이 119 안내·응급 제한을 적용한다.
        """
        await ensure_health_data_consent(user, allow_restricted=True)  # 정정 권리 (SR-037)
        log = await self.repo.get_own(user.id, bp_log_id)
        if log is None:
            _not_found("혈압 기록을 찾을 수 없어요.")
        sent = data.model_fields_set
        symptoms = _symptoms(data)
        # 정정 요청 거부(빈 값·재측정 여부 변경·시점 불일치 등)에도 현재 응급 의심 증상 대응은 빠뜨리지 않는다 (NFR-103).
        # 지난 기록이므로 저장된 '방금' 분류를 지금 측정으로 보지 않는다(timing=None).
        try:
            changes = _collect_bp_changes(log, data)
            measured = to_kst(changes.get("measured_at", log.measured_at))
            timing = _timing_for_correction(log, measured) if "measured_at" in changes else log.measure_timing
            if "measure_timing" in sent and data.measure_timing != timing:
                raise_validation_error(
                    "측정 시점은 측정 일시에 맞춰 정해져요. 지금 잰 혈압은 새로 기록해 주세요.", ["measure_timing"]
                )
        except HTTPException as e:
            sbp0 = data.pressure_systolic if data.pressure_systolic is not None else log.pressure_systolic
            dbp0 = data.pressure_diastolic if data.pressure_diastolic is not None else log.pressure_diastolic
            extra = await _rejected_safety_extra(user, is_emergency(sbp0, dbp0, None, symptoms))
            if extra and isinstance(e.detail, dict):
                e.detail.update(extra)
            raise
        sbp = changes.get("pressure_systolic", log.pressure_systolic)
        dbp = changes.get("pressure_diastolic", log.pressure_diastolic)
        changes.pop("measure_timing", None)
        if timing != log.measure_timing:
            changes["measure_timing"] = timing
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
                # 시점 분류는 기록한 때 기준 — 일시를 고친 경우에만 생성일 기준으로 다시 맞춰 본다
                check_timing="measured_at" in changes,
                timing_reference=to_kst(log.created_at).date(),
                current_measurement=False,  # 저장된 '방금'을 지금 측정으로 보지 않는다
            )
            async with in_transaction():
                for name, value in changes.items():
                    setattr(log, name, value)
                await self.repo.save(log, list(changes))
                await self.change_repo.add(user.id, BP_LOG_TABLE, log.id, RecordChangeType.UPDATE, sorted(changes))
            await log.refresh_from_db()
        # 증상 답으로 응급 의심이 확인될 때만 안전 대응을 적용한다. 수치 정정만으로는 판정하지 않는다 (SR-035)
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
        # 지난 기록이므로 저장된 '방금' 분류를 지금 측정으로 보지 않는다(timing=None)
        evaluate = symptom_sent and is_emergency(log.pressure_systolic, log.pressure_diastolic, None, symptoms)
        return await self._saved_response(user, log, warnings, symptoms, evaluate=evaluate, correction=True)

    async def delete(self, user: User, bp_log_id: int) -> None:
        """삭제해도 이미 남은 안전 제한(safety_alerts)은 풀지 않는다 — 해제는 재측정 정상 또는 재개 확인으로만."""
        log = await self.repo.get_own(user.id, bp_log_id)
        if log is None:
            _not_found("혈압 기록을 찾을 수 없어요.")
        async with in_transaction():
            record_id = log.id
            await self.repo.delete(log)
            await self.change_repo.add(user.id, BP_LOG_TABLE, record_id, RecordChangeType.DELETE, [])
