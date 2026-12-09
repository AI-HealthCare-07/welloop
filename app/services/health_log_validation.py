"""건강지표 입력값 검증 (NFR-103, 요구사항 §3.5·§3.6).

입력 허용 경계는 서비스 자체 입력 품질 기준이며 임상적 정상/응급 기준이 아니다.
검증 결과는 안전 안내(SR-035)와 독립이다 — 거부·오타 확인이 119 안내를 막지 않는다.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any, NoReturn

from fastapi import HTTPException, status

from app.core import config

RECORD_LOOKBACK_DAYS = 365  # 키·체중·허리둘레·혈압 신규 과거 기록 최근 1년 (§3.6)


class RangeResult(StrEnum):
    OK = "OK"
    CONFIRM = "CONFIRM"  # 오타 재확인 후 허용
    REJECT = "REJECT"  # 입력 거부 (비수치·0·음수 포함)


@dataclass(frozen=True)
class Bound:
    """ok: 일반 허용 [min, max], hard: 오타 재확인 후 허용 경계 [min, max]. hard 밖은 거부."""

    label: str
    ok: tuple[float, float]
    hard: tuple[float, float]

    def check(self, value: float) -> RangeResult:
        if not value > 0:
            return RangeResult.REJECT
        if value < self.hard[0] or value > self.hard[1]:
            return RangeResult.REJECT
        if value < self.ok[0] or value > self.ok[1]:
            return RangeResult.CONFIRM
        return RangeResult.OK


# §3.5 / NFR-103 가정혈압 (정수 mmHg)
SBP_BOUND = Bound("수축기 혈압", ok=(70, 250), hard=(50, 300))
DBP_BOUND = Bound("이완기 혈압", ok=(30, 170), hard=(20, 200))
# §3.6 신체계측 (소수 첫째 자리)
WEIGHT_BOUND = Bound("체중", ok=(35, 150), hard=(20, 300))
WAIST_BOUND = Bound("허리둘레", ok=(55, 130), hard=(40, 200))

LOW_PULSE_PRESSURE = 10  # 맥압 10 미만 경고 후 허용


@dataclass
class ValidationOutcome:
    rejected: list[str] = field(default_factory=list)  # 거부 사유 (필드명)
    confirm: list[str] = field(default_factory=list)  # 오타 재확인 필요 (필드명)
    warnings: list[str] = field(default_factory=list)  # 기록은 허용하는 경고 코드
    messages: list[str] = field(default_factory=list)


def now_kst() -> datetime:
    return datetime.now(config.TIMEZONE)


def today_kst() -> date:
    return now_kst().date()


def to_kst(dt: datetime) -> datetime:
    """DB(use_tz=False)는 Asia/Seoul naive 값을 돌려준다. naive면 KST로 본다."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=config.TIMEZONE)
    return dt.astimezone(config.TIMEZONE)


def to_db_naive(dt: datetime) -> datetime:
    return to_kst(dt).replace(tzinfo=None)


def has_at_most_one_decimal(value: Decimal) -> bool:
    exponent = value.normalize().as_tuple().exponent
    return isinstance(exponent, int) and exponent >= -1


def raise_validation_error(message: str, fields: list[str], extra: dict[str, Any] | None = None) -> NoReturn:
    detail: dict[str, Any] = {"code": "VALIDATION_ERROR", "message": message, "fields": fields}
    if extra:
        detail.update(extra)
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def raise_confirm_required(message: str, fields: list[str], extra: dict[str, Any] | None = None) -> NoReturn:
    """오타 재확인 대상 — confirm_extreme_value: true 로 다시 보내면 저장한다 (NFR-103)."""
    detail: dict[str, Any] = {"code": "CONFIRM_REQUIRED", "message": message, "fields": fields}
    if extra:
        detail.update(extra)
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def check_record_date(log_date: date, *, enforce_lookback: bool, field_name: str) -> None:
    """미래 날짜 거부, 신규 기록은 최근 1년만 (§3.6). 기존 기록 수정에는 기간 제한을 두지 않는다."""
    today = today_kst()
    if log_date > today:
        raise_validation_error("미래 날짜로는 기록할 수 없어요.", [field_name])
    if enforce_lookback and log_date < today - timedelta(days=RECORD_LOOKBACK_DAYS):
        raise_validation_error("최근 1년 안에 잰 값만 새로 기록할 수 있어요.", [field_name])


def validate_body_measures(
    weight: Decimal | None,
    waist_size: Decimal | None,
    height_cm: float | None,
) -> ValidationOutcome:
    """체중·허리둘레 범위 + 키 교차검증 (§3.6). 키가 없으면 교차검증 생략."""
    out = ValidationOutcome()
    for name, value, bound in (("weight", weight, WEIGHT_BOUND), ("waist_size", waist_size, WAIST_BOUND)):
        if value is None:
            continue
        if not has_at_most_one_decimal(value):
            out.rejected.append(name)
            out.messages.append(f"{bound.label}은(는) 소수 첫째 자리까지 입력해 주세요.")
            continue
        result = bound.check(float(value))
        if result == RangeResult.REJECT:
            out.rejected.append(name)
            out.messages.append(f"{bound.label} 입력 범위를 벗어났어요 ({bound.hard[0]:g}~{bound.hard[1]:g}).")
        elif result == RangeResult.CONFIRM:
            out.confirm.append(name)
    if out.rejected or not height_cm:
        return out
    if weight is not None:
        bmi = float(weight) / (height_cm / 100) ** 2
        if bmi < 13 or bmi > 50:
            out.confirm.append("weight")
            out.warnings.append("BMI_CROSS_CHECK")
    if waist_size is not None and float(waist_size) > height_cm * 0.8:
        out.confirm.append("waist_size")
        out.warnings.append("WAIST_HEIGHT_CROSS_CHECK")
    out.confirm = sorted(set(out.confirm))
    return out


def validate_bp_values(sbp: int, dbp: int) -> ValidationOutcome:
    """§3.5 / NFR-103. 비수치·0·음수 거부, SBP ≤ DBP 거부(칸 바뀜), 맥압 < 10 경고."""
    out = ValidationOutcome()
    for name, value, bound in (("pressure_systolic", sbp, SBP_BOUND), ("pressure_diastolic", dbp, DBP_BOUND)):
        result = bound.check(value)
        if result == RangeResult.REJECT:
            out.rejected.append(name)
            out.messages.append(f"{bound.label} 입력 범위를 벗어났어요 ({bound.hard[0]:g}~{bound.hard[1]:g} mmHg).")
        elif result == RangeResult.CONFIRM:
            out.confirm.append(name)
    if out.rejected:
        return out
    if sbp <= dbp:
        out.rejected.extend(["pressure_systolic", "pressure_diastolic"])
        out.messages.append("수축기(위)가 이완기(아래)보다 커야 해요. 칸이 바뀌었을 수 있어요.")
        return out
    if sbp - dbp < LOW_PULSE_PRESSURE:
        out.warnings.append("LOW_PULSE_PRESSURE")
    return out
