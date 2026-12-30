"""입력값 검증 (§3.6, 명세서 14·17번). 범위는 데이터 품질용 자체 기준이며 임상 정상 범위가 아니다.

reject → 400 VALIDATION_ERROR, 오타 재확인 구간 → confirm_extreme_value 없으면 400 CONFIRM_REQUIRED.
"""

from dataclasses import dataclass

from app.services.assessment_errors import confirm_required, validation_error


@dataclass(frozen=True)
class Range:
    name: str
    ok: tuple[float, float]
    allowed: tuple[float, float]  # 이 밖은 입력 거부
    unit: str
    integer: bool = False


LDL = Range("LDL 콜레스테롤", (20, 300), (1, 1000), "mg/dL", integer=True)
HEIGHT = Range("키", (130, 210), (50, 250), "cm")
WEIGHT = Range("체중", (35, 150), (20, 300), "kg")
WAIST = Range("허리둘레", (55, 130), (40, 200), "cm")
SBP = Range("수축기 혈압", (70, 250), (50, 300), "mmHg", integer=True)  # TBD-021 결정분
DBP = Range("이완기 혈압", (30, 170), (20, 200), "mmHg", integer=True)  # 가정혈압(health_log_validation)과 같은 범위
LOW_PULSE_PRESSURE = 10


def check_range(r: Range, value: float | None) -> str | None:
    """거부면 예외, 재확인 필요하면 안내 문구, 아니면 None."""
    if value is None:
        return None
    if r.integer and value != int(value):
        raise validation_error(f"{r.name}는 정수({r.unit})로 적어 주세요.")
    if not r.integer and abs(round(value * 10) - value * 10) > 1e-9:
        raise validation_error(f"{r.name}는 소수 첫째 자리까지 적어 주세요.")
    if value < r.allowed[0] or value > r.allowed[1]:
        raise validation_error(f"{r.name} {value:g} {r.unit}는 입력할 수 없는 값이에요. 단위와 숫자를 확인해 주세요.")
    if value < r.ok[0] or value > r.ok[1]:
        return f"{r.name} {value:g} {r.unit}가 맞나요? 흔하지 않은 값이라 한 번 더 확인해 주세요."
    return None


def check_bp_pair(sbp: float | None, dbp: float | None) -> str | None:
    """검진 혈압 쌍 (명세서 17·18번, IN-064·NFR-103). 한쪽만 있거나 SBP ≤ DBP면 거부, 맥압 < 10이면 재확인."""
    if sbp is None and dbp is None:
        return None
    if sbp is None or dbp is None:
        raise validation_error("검진 혈압은 수축기와 이완기를 함께 적어 주세요.")
    if sbp <= dbp:
        raise validation_error("수축기 혈압이 이완기 혈압보다 커야 해요. 칸이 바뀌었을 수 있어요.")
    if sbp - dbp < LOW_PULSE_PRESSURE:
        return f"혈압 {sbp:g}/{dbp:g} mmHg가 맞나요? 두 값의 차이가 작아 한 번 더 확인해 주세요."
    return None


def check_bmi(height: float | None, weight: float | None) -> str | None:
    if height and weight:
        bmi = weight / (height / 100) ** 2
        if bmi < 13 or bmi > 50:
            return "키와 체중을 한 번 더 확인해 주세요. 두 값이 서로 잘 맞지 않아 보여요."
    return None


def check_waist_height(waist: float | None, height: float | None) -> str | None:
    if waist and height and waist > height * 0.8:
        return "허리둘레와 키를 한 번 더 확인해 주세요."
    return None


def raise_if_unconfirmed(messages: list[str | None], confirmed: bool) -> None:
    pending = [m for m in messages if m]
    if pending and not confirmed:
        raise confirm_required(" ".join(pending))


def bmi_of(height: float | None, weight: float | None) -> float | None:
    if not height or not weight:
        return None
    return round(weight / (height / 100) ** 2, 1)
