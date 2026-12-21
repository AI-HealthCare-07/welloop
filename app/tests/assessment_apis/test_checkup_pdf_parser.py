"""검진 결과지 PDF 파서 단위 테스트 (6-1, Issue #217) — 합성 PDF만 쓴다. 실제 결과지·실제 비밀번호는 다루지 않는다.

DB·네트워크·파일이 필요 없는 순수 함수 테스트다. 열 추정·머리글·조각 결합 기준값은 임시 구현값이며 실제 PDF 3건에 맞추지 않았다.

사례표(_normal_cases·_adversarial_cases)는 사례별·항목별 기대 동작을 명시한다.
- extract: 값(또는 비해당·미실시 상태)을 그대로 돌려줘야 하는 항목
- hold: 구조 근거가 부족하거나 오값 위험이 있어 not_found(TG는 UNKNOWN)로 보류해야 하는 항목(fail-closed)
- absent: 결과지에 값이 원래 없어 not_found가 정답인 항목
- risk: 텍스트에 잘못된 값이 나타나 그대로 받아들이면 오추출이 되는 항목(위험 항목)
"""

import contextlib
import io
import logging
import os
import re
import sys
import traceback
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cache

import pytest
from pypdf import PdfReader

from app.models.assessments import TgStatus
from app.services import checkup_pdf_parser
from app.services.checkup_pdf_parser import (
    ITEMS,
    MAX_RULES_PER_PAGE,
    CheckupPdfError,
    ExtractionStatus,
    HoldReason,
    ItemResult,
    ParseErrorCode,
    ParseResult,
    Piece,
    _bp_assess,
    _bp_layout_rescue,
    _bp_precheck,
    _bp_row_structure,
    _bp_tokens,
    _BpDetail,
    _BpRowStatus,
    _CellForm,
    _check_single_checkup,
    _collect_pieces,
    _collect_rules,
    _contained_output,
    _group_lines,
    _layout_bp_window,
    _normalize,
    _PrecheckCode,
    _RescueCode,
    _text_items,
    parse_checkup_pdf,
)
from app.tests.assessment_apis.synthetic_pdf import (
    Row,
    TextRun,
    bp_structure_page,
    build_checkup_pdf,
    build_pdf,
    default_rows,
    encrypt_pdf,
    four_column_page,
    stroke_line,
    table_runs,
)

PASSWORD = "synthetic-pw-6081"  # 합성 PDF 전용 가상 비밀번호
SASL_SECRET = "synthetic--pw"  # SASLprep 정규화가 실패하는 가상 비밀번호(사용자 정의 영역 문자)
EX = ExtractionStatus

EXPECTED = {
    "checkup_date": ItemResult(EX.EXTRACTED, date(2025, 3, 14)),
    "waist_size": ItemResult(EX.EXTRACTED, Decimal("78")),
    "pressure_systolic": ItemResult(EX.EXTRACTED, 118),
    "pressure_diastolic": ItemResult(EX.EXTRACTED, 76),
    "ldl_cholesterol": ItemResult(EX.EXTRACTED, 128),
    "tg_status": ItemResult(EX.EXTRACTED, TgStatus.UNDER_400),
}
NOT_FOUND = ItemResult(EX.NOT_FOUND)
TG_UNKNOWN = ItemResult(EX.NOT_FOUND, TgStatus.UNKNOWN)
COLUMN_KEYS = ("waist_size", "ldl_cholesterol", "tg_status")
BP_KEYS = ("pressure_systolic", "pressure_diastolic")
STD_HEADER = ((300, "결과"), (420, "참고치"))

Pieces = tuple[tuple[float, float, str], ...]  # 한 칸을 (dx, dy, 조각) 여러 텍스트 객체로 나눠 배치


# ---------------------------------------------------------------- 합성 배치 보조


def _runs(
    rows: Sequence[Row],
    *,
    value_x: float | Callable[[int, str], float] = 300,
    ref_x: float = 420,
    header: Sequence[tuple[float, str]] = (),
    pieces: dict[str, Pieces] | None = None,
    extra: Sequence[TextRun] = (),
    top: float = 760,
) -> list[TextRun]:
    """synthetic_pdf.table_runs와 같은 배치에 결과·참고치 열 위치, 머리글 줄, 칸 조각 분리, 추가 객체를 더한다."""
    runs = [TextRun(60, top + 30, "일반건강검진 결과 (합성 예시)", 12)]
    runs += [TextRun(x, top + 16, text) for x, text in header]
    for i, row in enumerate(rows):
        y = top - i * 22
        runs.append(TextRun(60, y, row.label))
        x = value_x(i, row.value or "") if callable(value_x) else value_x
        split = next((p for prefix, p in (pieces or {}).items() if row.label.startswith(prefix)), None)
        if split is not None:
            runs += [TextRun(x + dx, y + dy, text) for dx, dy, text in split]
        elif row.value is not None:
            runs.append(TextRun(x, y, row.value))
        if row.reference is not None:
            runs.append(TextRun(ref_x, y, row.reference))
    return [*runs, *extra]


def _pdf(rows: Sequence[Row] | None = None, **layout: object) -> bytes:
    return build_pdf([_runs(rows if rows is not None else default_rows(), **layout)])  # type: ignore[arg-type]


def _with(prefix: str, value: str | None, reference: str | None, label: str | None = None) -> list[Row]:
    return [Row(label or r.label, value, reference) if r.label.startswith(prefix) else r for r in default_rows()]


def _parse(raw: bytes, password: str | None = None) -> ParseResult:
    return parse_checkup_pdf(raw, password)


def _error(raw: bytes, password: str | None = None) -> CheckupPdfError:
    with pytest.raises(CheckupPdfError) as info:
        parse_checkup_pdf(raw, password)
    return info.value


def _texts(raw: bytes) -> tuple[str, str]:
    page = PdfReader(io.BytesIO(raw)).pages[0]
    return tuple(re.sub(r"\s+", " ", page.extract_text(extraction_mode=m)) for m in ("plain", "layout"))  # type: ignore[return-value]


TWO_ROWS = [
    Row("검진일", "2025.03.14"),
    Row("중성지방(mg/dL)", "142", "150 미만"),
    Row("저밀도 콜레스테롤(mg/dL)", "128", "130 미만"),
]
OTHER_TABLE = [
    TextRun(380, 560, "결과"),
    TextRun(470, 560, "참고치"),
    TextRun(60, 538, "요단백"),
    TextRun(380, 538, "12"),
    TextRun(470, 538, "10 미만"),
    TextRun(60, 516, "혈색소"),
    TextRun(380, 516, "13"),
    TextRun(470, 516, "12 이상"),
]


def _bp_glued(tail: str) -> bytes:
    # 혈압 값 객체 바로 뒤(40pt)에 참고치 객체를 둔다. 이 합성 PDF 조건에서 pypdf가 두 객체를 공백 없이 이어 붙임을 관찰했다.
    return _pdf(_with("혈압", "118 / 76", None), pieces={"혈압": ((0, 0, "118 / 76"), (40, 0, tail))})


# ---------------------------------------------------------------- 기본·암호화·오류 코드


def test_default_pdf_extracts_six_items() -> None:
    result = _parse(build_checkup_pdf())
    assert result.items == EXPECTED
    assert result.hold_reasons == {}
    assert result.recognized_any and not result.tg_confirm_recommended


def test_encrypted_pdf_password_paths() -> None:
    for algorithm in ("RC4-128", "AES-128", "AES-256"):
        raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, algorithm)
        assert _parse(raw, PASSWORD).items == EXPECTED, algorithm
        assert _error(raw).code == ParseErrorCode.PASSWORD_REQUIRED, algorithm
        assert _error(raw, "").code == ParseErrorCode.PASSWORD_REQUIRED, algorithm
        assert _error(raw, "wrong-password").code == ParseErrorCode.INVALID_PASSWORD, algorithm


def test_password_is_passed_unchanged() -> None:
    # 앞뒤 공백·한글이 있는 비밀번호: 서비스가 자르거나 공백을 지우면 인증에 실패해야 한다
    password = " 합성 비밀 번호 "
    for algorithm in ("RC4-128", "AES-256"):
        raw = encrypt_pdf(build_checkup_pdf(), password, algorithm)
        assert _parse(raw, password).items == EXPECTED, algorithm
        assert _error(raw, password.strip()).code == ParseErrorCode.INVALID_PASSWORD, algorithm


def test_unencrypted_pdf_ignores_password() -> None:
    assert _parse(build_checkup_pdf(), PASSWORD).items == EXPECTED


def test_invalid_and_textless_pdf() -> None:
    assert _error(os.urandom(1024)).code == ParseErrorCode.INVALID_PDF
    assert _error(b"%PDF-1.7\n").code == ParseErrorCode.INVALID_PDF
    assert _error(build_checkup_pdf()[:300]).code == ParseErrorCode.INVALID_PDF
    assert _error(build_pdf([[]])).code == ParseErrorCode.NO_TEXT_LAYER


# ---------------------------------------------------------------- 라벨·값 규칙 (기존 요구사항 유지)


def test_ldl_label_variants() -> None:
    for label in ("저밀도 콜레스트롤(mg/dL)", "저밀도콜레스트롤 ( mg / dL )", "저밀도 콜레스테롤(mg/dL)"):
        assert _parse(build_checkup_pdf(_with("저밀도", "128", "130 미만", label))).items == EXPECTED, label


def test_hdl_row_is_not_read_as_ldl() -> None:
    rows = [r for r in default_rows() if not r.label.startswith("저밀도")]
    result = _parse(build_checkup_pdf(rows))
    assert result.items["ldl_cholesterol"] == NOT_FOUND
    assert "ldl_cholesterol" not in result.hold_reasons


def test_split_label_is_held_not_misread() -> None:
    rows = _with("저밀도", "128", "130 미만", "저밀도 콜레스트롤(mg/dL)")
    runs: list[TextRun] = []
    for run in _runs(rows):
        if run.text == "저밀도 콜레스트롤(mg/dL)":
            runs += [TextRun(run.x, run.y + 4, "저밀도"), TextRun(run.x, run.y - 6, "콜레스트롤(mg/dL)")]
        else:
            runs.append(run)
    result = _parse(build_pdf([runs]))
    assert result.items["ldl_cholesterol"] == NOT_FOUND
    assert result.hold_reasons["ldl_cholesterol"] == HoldReason.COLUMN_UNRESOLVED


def test_waist_keeps_one_decimal_place() -> None:
    cases = {
        "78": ItemResult(EX.EXTRACTED, Decimal("78")),
        "81.0": ItemResult(EX.EXTRACTED, Decimal("81.0")),
        "81.5": ItemResult(EX.EXTRACTED, Decimal("81.5")),
        "81.55": ItemResult(EX.INVALID_VALUE),  # 반올림하지 않는다
    }
    for token, expected in cases.items():
        result = _parse(build_checkup_pdf(default_rows(waist=token)))
        assert result.items["waist_size"] == expected, token
        assert "waist_size" not in result.hold_reasons, token


def test_ldl_and_blood_pressure_integer_rules() -> None:
    ldl = {"120.0": ItemResult(EX.EXTRACTED, 120), "120.5": ItemResult(EX.INVALID_VALUE)}
    for token, expected in ldl.items():
        assert _parse(build_checkup_pdf(default_rows(ldl=token))).items["ldl_cholesterol"] == expected, token
    bp = _parse(build_checkup_pdf(default_rows(blood_pressure="120.5 / 80"))).items
    assert bp["pressure_systolic"] == ItemResult(EX.INVALID_VALUE)
    assert bp["pressure_diastolic"] == ItemResult(EX.EXTRACTED, 80)
    bp = _parse(build_checkup_pdf(default_rows(blood_pressure="120.0 / 80"))).items
    assert bp["pressure_systolic"] == ItemResult(EX.EXTRACTED, 120)


def test_not_applicable_not_performed_and_tg_unknown() -> None:
    result = _parse(build_checkup_pdf(default_rows(ldl="비해당", tg="비해당", waist="미실시")))
    assert result.items["ldl_cholesterol"] == ItemResult(EX.NOT_APPLICABLE)
    assert result.items["waist_size"] == ItemResult(EX.NOT_PERFORMED)
    assert result.items["tg_status"] == ItemResult(EX.NOT_APPLICABLE, TgStatus.UNKNOWN)
    assert result.tg_confirm_recommended
    assert _parse(build_checkup_pdf(default_rows(tg="미실시"))).items["tg_status"] == ItemResult(
        EX.NOT_PERFORMED, TgStatus.UNKNOWN
    )


def test_tg_threshold() -> None:
    for token, level in (("399", TgStatus.UNDER_400), ("400", TgStatus.OVER_400)):
        assert _parse(build_checkup_pdf(default_rows(tg=token))).items["tg_status"] == ItemResult(EX.EXTRACTED, level)


# ---------------------------------------------------------------- 참고치 오인식·교차 검증


def test_reference_without_symbol_is_not_extracted() -> None:
    # P-06e: 결과 칸이 비고 참고치 칸에 기호 없는 숫자 → plain은 130을 읽지만 값으로 쓰지 않는다
    for header in ((), STD_HEADER):
        result = _parse(_pdf(_with("저밀도", None, "130"), header=header))
        assert result.items["ldl_cholesterol"] == NOT_FOUND
        assert result.hold_reasons["ldl_cholesterol"] == HoldReason.REFERENCE_SUSPECTED


def test_missing_value_and_reference_only_rows_are_not_found() -> None:
    for header in ((), STD_HEADER):
        ldl = _parse(_pdf(_with("저밀도", None, "130 미만"), header=header))
        assert ldl.items["ldl_cholesterol"] == NOT_FOUND and "ldl_cholesterol" not in ldl.hold_reasons
        tg = _parse(_pdf(_with("중성지방", None, "50~149"), header=header))
        assert tg.items["tg_status"] == TG_UNKNOWN
        bp = _parse(_pdf(_with("혈압", None, "120/80 미만"), header=header))
        assert bp.items["pressure_systolic"] == NOT_FOUND and bp.items["pressure_diastolic"] == NOT_FOUND


def test_column_items_compare_raw_tokens_not_statuses() -> None:
    # P-02b: plain이 TG 자리에서 아래 행 값(128)을 읽는다. 상태(UNDER_400)는 우연히 같지만 원문 토큰이 달라 보류해야 한다
    result = _parse(build_checkup_pdf(value_first=True))
    assert result.items["tg_status"] == TG_UNKNOWN
    assert result.hold_reasons["tg_status"] == HoldReason.MODE_MISMATCH


# ---------------------------------------------------------------- 열 추정·머리글 (fail-closed)


def test_column_estimation_failures_hold_without_plain_fallback() -> None:
    no_reference = _parse(build_checkup_pdf([Row(r.label, r.value, None) for r in default_rows()]))
    narrow = _parse(_pdf(ref_x=310))
    spread = (230, 250, 260, 300, 330, 360, 270, 390)
    dispersed = _parse(_pdf(value_x=lambda i, _t: spread[i], ref_x=450))
    for result in (no_reference, narrow, dispersed):
        for key in COLUMN_KEYS:
            assert result.hold_reasons.get(key) == HoldReason.COLUMN_UNRESOLVED, key
            assert result.items[key] == (TG_UNKNOWN if key == "tg_status" else NOT_FOUND), key
    assert no_reference.items["checkup_date"] == EXPECTED["checkup_date"]  # 텍스트 교차 검증 항목은 영향 없음


def test_header_order_and_position_are_checked() -> None:
    cases = {
        HoldReason.HEADER_REVERSED: ((300, "참고치"), (420, "결과")),
        HoldReason.HEADER_AMBIGUOUS: ((300, "결과"),),
        HoldReason.HEADER_MISALIGNED: ((150, "결과"), (220, "참고치")),
    }
    for reason, header in cases.items():
        result = _parse(_pdf(header=header))
        for key in COLUMN_KEYS:
            assert result.hold_reasons.get(key) == reason, (reason, key)
    duplicated = _parse(_pdf(header=(*STD_HEADER, (480, "결과"), (540, "참고치"))))
    assert duplicated.hold_reasons.get("ldl_cholesterol") == HoldReason.HEADER_AMBIGUOUS


def test_header_variants_are_recognized() -> None:
    for header in (STD_HEADER, ((300, "검사결과"), (420, "참고 범위")), ((300, "결과값"), (420, "정상치"))):
        result = _parse(_pdf(header=header))
        assert result.items == EXPECTED and result.hold_reasons == {}, header


def test_reversed_table_never_returns_reference_values() -> None:
    # 참고치 열이 왼쪽, 결과 열이 오른쪽(머리글도 그 순서) → 결과 → 참고치 순서 가정이 깨지므로 보류
    result = _parse(_pdf(value_x=420, ref_x=300, header=((300, "참고치"), (420, "결과"))))
    for key in COLUMN_KEYS:
        assert result.hold_reasons.get(key) == HoldReason.HEADER_REVERSED, key
    for key in BP_KEYS:
        assert result.items[key] == NOT_FOUND, key


def test_header_absent_requires_more_samples() -> None:
    without = _parse(_pdf(TWO_ROWS))
    assert without.hold_reasons.get("ldl_cholesterol") == HoldReason.COLUMN_UNRESOLVED
    assert without.items["tg_status"] == TG_UNKNOWN
    with_header = _parse(_pdf(TWO_ROWS, header=STD_HEADER))
    assert with_header.items["ldl_cholesterol"] == EXPECTED["ldl_cholesterol"]
    assert with_header.items["tg_status"] == EXPECTED["tg_status"]


def test_other_table_is_excluded_by_header_boundary() -> None:
    result = _parse(_pdf(header=STD_HEADER, extra=OTHER_TABLE))
    assert result.items == EXPECTED and result.hold_reasons == {}


def test_unrelated_table_without_header_does_not_affect_columns() -> None:
    other = [run for run in OTHER_TABLE if run.text not in ("결과", "참고치")]
    result = _parse(_pdf(extra=other))
    assert result.items == EXPECTED and result.hold_reasons == {}


def test_columns_are_estimated_per_page() -> None:
    rows = default_rows()
    first = [r for r in rows if not r.label.startswith(("저밀도", "중성지방"))]
    second = [r for r in rows if r.label.startswith(("저밀도", "중성지방", "공복혈당", "총콜레스테롤"))]
    result = _parse(build_pdf([_runs(first), _runs(second, value_x=250, ref_x=330)]))
    assert result.items == EXPECTED and result.hold_reasons == {}


def test_minority_displaced_tokens_are_not_read_as_results() -> None:
    # MAD는 중앙값 기반이라 일부 행만 어긋나면 열 추정은 유지된다. 어긋난 행(참고치 열 쪽)은 결과로 읽지 않는다
    result = _parse(_pdf(value_x=lambda i, _t: 300 if i % 2 else 370))
    assert result.items["waist_size"] == EXPECTED["waist_size"]
    assert result.items["ldl_cholesterol"] == EXPECTED["ldl_cholesterol"]
    assert result.items["tg_status"] == TG_UNKNOWN
    assert result.hold_reasons["tg_status"] == HoldReason.REFERENCE_SUSPECTED
    # 이 합성 배치(혈압 값 x=370, 참고치 x=420)에서는 '76120/80'으로 결합됨을 관찰했다 → 텍스트 규칙에서 거부
    assert result.items["pressure_systolic"] == NOT_FOUND and result.items["pressure_diastolic"] == NOT_FOUND


# ---------------------------------------------------------------- 결과 칸 조각 결합


def test_split_at_decimal_point_is_merged() -> None:
    for split in (((0, 0, "81"), (18, 0, ".5")), ((0, 0, "81."), (27, 0, "5"))):
        result = _parse(_pdf(pieces={"허리": split}))
        assert result.items["waist_size"] == ItemResult(EX.EXTRACTED, Decimal("81.5")), split
        assert "waist_size" not in result.hold_reasons, split


def test_unsafe_splits_are_held_not_merged() -> None:
    cases = {
        "숫자 중간 분리": ("저밀도", ((0, 0, "1"), (9, 0, "28"))),
        "서로 다른 두 값": ("저밀도", ((0, 0, "128"), (40, 0, "130"))),
        "소수 조각이 멂": ("허리", ((0, 0, "81"), (45, 0, ".5"))),
        "기준선 다름": ("허리", ((0, 0, "81"), (18, 1.5, ".5"))),
        "소수점 없이 두 조각": ("허리", ((0, 0, "81"), (18, 0, "5"))),
        "세 조각": ("허리", ((0, 0, "8"), (9, 0, "1"), (18, 0, ".5"))),
    }
    for name, (prefix, split) in cases.items():
        key = "ldl_cholesterol" if prefix == "저밀도" else "waist_size"
        result = _parse(_pdf(pieces={prefix: split}))
        assert result.items[key] == NOT_FOUND, name
        assert result.hold_reasons.get(key) == HoldReason.CELL_AMBIGUOUS, name


# ---------------------------------------------------------------- 값·참고치 결합 방어 (혈압·검진일)


def test_glued_blood_pressure_is_held_even_when_text_modes_agree() -> None:
    # 기호 없는 참고치·앞 숫자 결합: plain과 layout이 같은 오값(7680, 2118)을 낸다 → 교차 검증만으로는 못 막는다
    same_wrong = {
        "80": (_bp_glued("80"), "118 / 7680"),
        "앞 숫자": (_pdf(pieces={"혈압": ((-9, 0, "2"), (0, 0, "118 / 76"))}), "2118 / 76"),
    }
    for name, (raw, glued) in same_wrong.items():
        plain, layout = _texts(raw)
        assert glued in plain and glued in layout, name  # 전제: 두 방식이 같은 오값을 낸다
        result = _parse(raw)
        for key in BP_KEYS:
            assert result.items[key] == NOT_FOUND, (name, key)
            assert result.hold_reasons.get(key) == HoldReason.VALUE_SPANS_OBJECTS, (name, key)


def test_glued_reference_symbols_reject_blood_pressure() -> None:
    for tail in ("120/80 미만", "120 미만", "90~120"):
        result = _parse(_bp_glued(tail))
        for key in BP_KEYS:
            assert result.items[key] == NOT_FOUND, (tail, key)


def test_blood_pressure_in_separate_objects_is_extracted() -> None:
    result = _parse(_pdf(pieces={"혈압": ((0, 0, "118"), (36, 0, "/"), (54, 0, "76"))}))
    assert result.items == EXPECTED and result.hold_reasons == {}


def _date_with_digit(x: float) -> bytes:
    """콘텐츠 스트림에서 검진일 값 객체 바로 다음에 숫자 '1' 객체를 같은 줄 x 위치에 둔다."""
    runs = _runs(default_rows())
    i = next(k for k, r in enumerate(runs) if r.text == "2025.03.14")
    return build_pdf([[*runs[: i + 1], TextRun(x, runs[i].y, "1"), *runs[i + 1 :]]])


def test_glued_checkup_date_is_not_extracted() -> None:
    # 문서 끝에 추가: 이 합성 조건에서 layout만 결합 → 두 방식 불일치로 보류
    result = _parse(_pdf(extra=[TextRun(340, 760, "1")]))
    assert result.items["checkup_date"] == NOT_FOUND
    # 날짜 바로 뒤(스트림 연속): 이 합성 조건에서 두 방식 모두 '2025.03.141'로 결합 → 두 방식 모두 not_found
    raw = _date_with_digit(340)
    assert all("2025.03.141" in text for text in _texts(raw))  # 입력 조건
    result = _parse(raw)
    assert result.items == EXPECTED | {"checkup_date": NOT_FOUND}
    assert "checkup_date" not in result.hold_reasons


def test_separated_digit_after_checkup_date_keeps_date() -> None:
    raw = _date_with_digit(420)
    assert all("2025.03.14 1" in text for text in _texts(raw))  # 입력 조건: 공백으로 분리
    result = _parse(raw)
    assert result.items == EXPECTED and result.hold_reasons == {}


# ---------------------------------------------------------------- 혈압 라벨 행·결과 칸 연관 (참고치 채택 방지)


def _bp_row(dy: float, *, value: str | None = "118 / 76", reference: str | None = "120/80 미만") -> bytes:
    """혈압 행의 결과값·참고치 객체를 라벨 줄보다 dy(pt) 위(+)·아래(-)로 옮긴다. 라벨은 그대로 둔다."""
    moved = {t for t in (value, reference) if t is not None}
    runs = [
        TextRun(r.x, r.y + dy, r.text) if r.text in moved and r.x >= 300 else r
        for r in _runs(_with("혈압", value, reference))
    ]
    return build_pdf([runs])


def test_blood_pressure_reference_only_is_not_extracted() -> None:
    # 결과 칸이 비고 참고치 칸에 기호 없는 '120/80'만 있다. plain·layout이 모두 120/80을 읽는다(입력 조건)
    for dy in (0, -5):
        raw = _bp_row(dy, value=None, reference="120/80")
        assert all("(수축기/이완기) 120/80" in text for text in _texts(raw)), dy
        result = _parse(raw)
        for key in BP_KEYS:
            assert result.items[key] == NOT_FOUND, (dy, key)
            assert result.hold_reasons.get(key) == HoldReason.REFERENCE_SUSPECTED, (dy, key)


def test_blood_pressure_near_label_row_is_extracted() -> None:
    # 결과값이 라벨과 다른 줄(세로로 조금 어긋남)에 있어도 같은 행·결과 열이면 추출한다
    for dy in (-5, 5, -8):
        result = _parse(_bp_row(dy))
        assert result.items == EXPECTED and result.hold_reasons == {}, dy


def test_blood_pressure_outside_label_row_is_held() -> None:
    result = _parse(_bp_row(-15))
    for key in BP_KEYS:
        assert result.items[key] == NOT_FOUND, key
        assert result.hold_reasons.get(key) == HoldReason.VALUE_NOT_IN_RESULT_CELL, key


def _bp_reference_without_columns() -> bytes:
    """혈압 결과 칸 빈 칸+참고치 '120/80'. 다른 행에는 참고치가 없어 표의 결과·참고치 열을 추정할 수 없다."""
    rows = [
        Row(r.label, None, "120/80") if r.label.startswith("혈압") else Row(r.label, r.value) for r in default_rows()
    ]
    return _pdf(rows)


def test_blood_pressure_without_reliable_result_column_is_held() -> None:
    # 실행 전 확정: 결과 열을 신뢰할 수 없으면 참고치를 값으로 받지 않고 두 항목 모두 보류
    raw = _bp_reference_without_columns()
    assert all("(수축기/이완기) 120/80" in text for text in _texts(raw))  # 입력 조건: 두 방식 모두 120/80을 읽음
    result = _parse(raw)
    for key in BP_KEYS:
        assert result.items[key] == NOT_FOUND, key
        assert result.hold_reasons.get(key) == HoldReason.VALUE_NOT_IN_RESULT_CELL, key


# ---------------------------------------------------------------- 혈압 세부 판정(진단 코드)·머리글·다중 후보

BP_ROW_Y = 716  # _runs 기본 배치에서 혈압 행(세 번째 행)의 y


def _assess(raw: bytes, systolic: str = "118", diastolic: str = "76") -> checkup_pdf_parser._BpAssessment:
    return _bp_assess(_group_lines(_collect_pieces(PdfReader(io.BytesIO(raw)))), systolic, diastolic)


def _bp_label_split() -> bytes:
    """혈압 라벨이 패턴 중간에서 두 줄로 나뉜다('…(수축기/' 위 5pt, '이완기)' 아래 5pt). 값·참고치는 행 기준선에 둔다."""
    runs = []
    for run in _runs(default_rows()):
        if run.text.endswith("(수축기/이완기)"):
            runs += [TextRun(60, BP_ROW_Y + 5, "혈압(mmHg) (수축기/"), TextRun(60, BP_ROW_Y - 5, "이완기)")]
        else:
            runs.append(run)
    return build_pdf([runs])


def _bp_second_value(text: str) -> bytes:
    """혈압 결과 열(x=300)의 행 기준선 6pt 아래에 혈압 형태 값을 하나 더 둔다."""
    return _pdf(extra=[TextRun(300, BP_ROW_Y - 6, text)])


def test_blood_pressure_assessment_details() -> None:
    # 실행 전 확정한 기대(E1~E11). 세부 코드는 진단용이며 응답에는 쓰지 않는다
    spread = (230, 250, 260, 300, 330, 360, 270, 390)
    cases = {
        "E1 기본": (build_checkup_pdf(), None, _BpDetail.OK),
        "E2 라벨 두 줄": (_bp_label_split(), HoldReason.VALUE_NOT_IN_RESULT_CELL, _BpDetail.LABEL_NOT_IN_LINE),
        "E3 행 밖": (_bp_row(-15), HoldReason.VALUE_NOT_IN_RESULT_CELL, _BpDetail.OUTSIDE_ROW),
        "E4 참고치 열 없음": (
            build_checkup_pdf([Row(r.label, r.value, None) for r in default_rows()]),
            HoldReason.VALUE_NOT_IN_RESULT_CELL,
            _BpDetail.COLUMNS_UNRESOLVED,
        ),
        "E5 열 흩어짐": (
            _pdf(value_x=lambda i, _t: spread[i], ref_x=450),
            HoldReason.VALUE_NOT_IN_RESULT_CELL,
            _BpDetail.COLUMNS_UNRESOLVED,
        ),
        "E6 결과 열 밖": (
            _pdf(value_x=lambda _i, t: 235 if "/" in t else 300),
            HoldReason.VALUE_NOT_IN_RESULT_CELL,
            _BpDetail.NOT_IN_RESULT_COLUMN,
        ),
        "E7 세 객체": (_pdf(pieces={"혈압": ((0, 0, "118"), (36, 0, "/"), (54, 0, "76"))}), None, _BpDetail.OK),
        "E8 같은 값 두 번": (
            _bp_second_value("118 / 76"),
            HoldReason.VALUE_NOT_IN_RESULT_CELL,
            _BpDetail.MULTIPLE_IN_RESULT,
        ),
        "E9 다른 값": (
            _bp_second_value("130 / 85"),
            HoldReason.CELL_AMBIGUOUS,
            _BpDetail.RESULT_CELL_MULTIPLE_VALUES,
        ),
        "E10 머리글 역순": (
            _pdf(header=((300, "참고치"), (420, "결과"))),
            HoldReason.HEADER_REVERSED,
            _BpDetail.HEADER_PROBLEM,
        ),
    }
    results = {name: _assess(raw) for name, (raw, _, _) in cases.items()}
    for name, (_, reason, detail) in cases.items():
        assert (results[name].reason, results[name].detail) == (reason, detail), name
    assert results["E2 라벨 두 줄"].label_join_dy == 10
    assert results["E3 행 밖"].nearest_dy == -15
    assert results["E4 참고치 열 없음"].column_problem == "samples"
    assert results["E5 열 흩어짐"].column_problem == "spread"
    assert results["E6 결과 열 밖"].systolic_offset >= 1
    assert results["E7 세 객체"].same_piece is False and results["E1 기본"].same_piece is True
    assert results["E9 다른 값"].result_values == 2
    reference = _assess(_pdf(_with("혈압", None, "120/80")), "120", "80")
    assert (reference.reason, reference.detail) == (HoldReason.REFERENCE_SUSPECTED, _BpDetail.REFERENCE_COLUMN)  # E11


def test_blood_pressure_header_and_multiple_candidates_are_held() -> None:
    for text, reason in (("118 / 76", HoldReason.VALUE_NOT_IN_RESULT_CELL), ("130 / 85", HoldReason.CELL_AMBIGUOUS)):
        raw = _bp_second_value(text)
        # 입력 조건: 두 방식 모두 라벨 뒤 혈압을 118 / 76으로 읽는다(텍스트 교차 검증만으로는 막히지 않음)
        assert all("(수축기/이완기) 118 / 76" in t for t in _texts(raw)), text
        result = _parse(raw)
        for key in BP_KEYS:
            assert result.items[key] == NOT_FOUND and result.hold_reasons.get(key) == reason, (text, key)
    reversed_header = _parse(_pdf(header=((300, "참고치"), (420, "결과"))))
    for key in BP_KEYS:
        assert reversed_header.items[key] == NOT_FOUND, key
        assert reversed_header.hold_reasons.get(key) == HoldReason.HEADER_REVERSED, key


# ---------------------------------------------------------------- 혈압 행 구조 진단 (1단계: 진단 전용, 판정 불변)


def _structure_of(raw: bytes) -> tuple[checkup_pdf_parser._BpRowStructure, tuple[str, str] | None]:
    reader = PdfReader(io.BytesIO(raw))
    text_pair = _bp_tokens(_normalize("\n".join(p.extract_text(extraction_mode="plain") for p in reader.pages)))
    rules, filled = _collect_rules(reader)
    return _bp_row_structure(_group_lines(_collect_pieces(reader)), rules, filled, text_pair), text_pair


def _structure_pdf(**layout: object) -> bytes:
    runs, ops = bp_structure_page(**layout)
    return build_pdf([runs], [ops])


R = _BpRowStatus
F = _CellForm
SEPARATE = ((10, 0, "118"), (40, 0, "/"), (50, 0, "76"), (75, 0, "mmHg"))
SHIFTED = {"x0": 70, "label_right": 230, "result_right": 380, "x1": 570, "half_height": 13}


def test_bp_row_structure_resolves_result_cell() -> None:
    # 실행 전 확정(S1~S7): 구조 확정·결과 칸 형식·텍스트 값 일치
    cases = {
        "S1 표준": ({}, F.PAIR_UNIT),
        "S2 별도 객체": ({"values": SEPARATE}, F.PAIR_UNIT),
        "S3 mmHg 없음": ({"values": ((10, 0, "118 / 76"),)}, F.PAIR),
        "S4 행 안 위 5pt": ({"values": ((10, 5, "118 / 76 mmHg"),)}, F.PAIR_UNIT),
        "S5 배치 이동": (SHIFTED, F.PAIR_UNIT),
        "S6 얇은 채운 사각형": ({"style": "thin"}, F.PAIR_UNIT),
        "S7 cm 변환": ({"style": "cm"}, F.PAIR_UNIT),
    }
    for name, (layout, form) in cases.items():
        structure, text_pair = _structure_of(_structure_pdf(**layout))
        assert text_pair == ("118", "76"), name  # 입력 조건: 텍스트에서 읽은 혈압
        assert (structure.status, structure.form, structure.matches_text) == (R.RESOLVED, form, True), name
        assert (structure.crossing, structure.uncertain) == (0, 0), name
    s1, _ = _structure_of(_structure_pdf())
    s2, _ = _structure_of(_structure_pdf(values=SEPARATE))
    assert s1.judgment_pieces == 2 and s1.pieces == 1 and s2.pieces == 4


def test_bp_row_structure_unresolved_and_cell_problems() -> None:
    # 실행 전 확정(A1~A12, A4b): 선 없음과 구조 미확정을 구분하고, 칸 내용·경계 침범을 분류한다
    other_rules = build_pdf([bp_structure_page(frame_only=True)[0]], [stroke_line(400, 100, 560, 100)])
    statuses = {
        "A4 결과 칸 오른쪽 세로선 없음": (_structure_pdf(omit=frozenset({"result_right", "x1"})), R.RESULT_CELL_OPEN),
        "A5 아래 가로선 없음": (_structure_pdf(omit=frozenset({"bottom"})), R.ROW_BAND_UNRESOLVED),
        "A6 바깥 테두리만": (_structure_pdf(frame_only=True), R.ROW_BAND_TOO_TALL),
        "A7 벡터 선 없음": (build_checkup_pdf(), R.NO_RULES_ON_PAGE),
        "A8 행 주변에 선 없음": (other_rules, R.NO_RULES_NEAR_ROW),
    }
    for name, (raw, status) in statuses.items():
        assert _structure_of(raw)[0].status == status, name
    forms = {
        "A1 결과 칸 빈 칸": ({"values": ()}, F.EMPTY),
        "A2 결과 칸 두 줄": ({"values": ((10, 5, "118 / 76 mmHg"), (10, -5, "130 / 85 mmHg"))}, F.MULTI_LINE),
        "A3 mmHg만": ({"values": ((10, 0, "mmHg"),)}, F.UNIT_ONLY),
        "A4b 결과·판정 칸 사이 세로선만 없음": ({"omit": frozenset({"result_right"})}, F.MULTI_LINE),
        "A9 숫자 중간 분리": ({"values": ((10, 0, "1"), (19, 0, "18 / 76 mmHg"))}, F.SPLIT_NUMBER),
        # A10a: 실제 합성 글꼴 폭으로는 판정 칸까지 넘어가지만(약 434pt), 최소 추정 폭(약 333pt)은 경계 안이라 '불확실'로 센다
        "A10a 판정 칸까지 이어진 객체(최소 폭으로는 경계 안)": ({"values": ((90, 0, "118 / 76 mmHg 정상"),)}, F.OTHER),
        "A10b 최소 폭으로도 경계를 넘는 객체": ({"values": ((130, 0, "118 / 76 mmHg 정상"),)}, F.OTHER),
        "A11 오른쪽 경계 근처 객체": ({"values": ((100, 0, "118 / 76 mmHg"),)}, F.PAIR_UNIT),
        "A12 라벨 객체가 결과 칸 침범": ({"label_x": 180}, F.PAIR_UNIT),
    }
    found = {name: _structure_of(_structure_pdf(**layout))[0] for name, (layout, _) in forms.items()}
    for name, (_, form) in forms.items():
        assert (found[name].status, found[name].form) == (R.RESOLVED, form), name
    a10a = found["A10a 판정 칸까지 이어진 객체(최소 폭으로는 경계 안)"]
    assert (a10a.crossing, a10a.uncertain >= 1) == (0, True)
    assert found["A10b 최소 폭으로도 경계를 넘는 객체"].crossing >= 1
    assert (found["A11 오른쪽 경계 근처 객체"].crossing, found["A11 오른쪽 경계 근처 객체"].uncertain) == (0, 1)
    assert found["A12 라벨 객체가 결과 칸 침범"].crossing >= 1


def test_bp_row_structure_missing_separator_takes_judgment_pair() -> None:
    # 실행 전 확정(A4c, 2단계 위험 기록): 결과·판정 칸 사이 세로선 없음 + 결과 칸 빈 칸 + 판정 칸에 혈압 형태 숫자 쌍만.
    # 결과 칸이 표 오른쪽 끝까지 넓어져 판정 칸의 숫자 쌍을 결과 칸 값으로 보게 된다(구조 진단만으로는 막지 못함).
    raw = _structure_pdf(omit=frozenset({"result_right"}), values=(), judgment=("120/80",))
    structure, text_pair = _structure_of(raw)
    assert (structure.status, structure.form, structure.matches_text) == (R.RESOLVED, F.PAIR, True)
    assert text_pair == ("120", "80")
    held = _parse(raw)  # 현재 서비스 판정: layout 방식과 불일치로 보류(실행 전 예측, 판정 변경 없음)
    assert {k: held.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)


def _four_column(**layout: object) -> bytes:
    runs, ops = four_column_page(**layout)
    return build_pdf([runs], [ops])


def test_bp_row_structure_on_four_column_layout() -> None:
    # 실행 전 확정(T1~T5): 실제 표와 비슷한 4열 구조(합성 좌표). 혈압 값은 라벨 오른쪽 검사항목 칸에 있다.
    cases = {
        "T1 4열·통합 머리글": ({}, R.RESOLVED, F.PAIR_UNIT),
        "T2b 머리글 분리": ({"header_split": True}, R.RESOLVED, F.PAIR_UNIT),
        "T3a 목표질환 칸 병합(세로선 연속)": ({"merge": "continuous"}, R.RESOLVED, F.MULTI_LINE),
        "T3b 목표질환 칸 병합(나머지 세로선 행마다)": ({"merge": "per_row"}, R.RESULT_CELL_OPEN, None),
        "T4 벡터 체크박스": ({"checkboxes": True}, R.RESOLVED, F.PAIR_UNIT),
        "T5 배경 채우기만": ({"fill_only": True}, R.NO_RULES_ON_PAGE, None),
    }
    found = {name: _structure_of(_four_column(**layout)) for name, (layout, _, _) in cases.items()}
    for name, (_, status, form) in cases.items():
        assert (found[name][0].status, found[name][0].form) == (status, form), name
    t1 = found["T1 4열·통합 머리글"][0]
    assert found["T1 4열·통합 머리글"][1] == ("118", "76")
    assert (t1.matches_text, t1.crossing, t1.uncertain, t1.judgment_pieces) == (True, 0, 0, 2)
    t4 = found["T4 벡터 체크박스"][0]
    assert (t4.h_rules - t1.h_rules, t4.v_rules - t1.v_rules, t4.matches_text) == (6, 6, True)
    assert found["T5 배경 채우기만"][0].filled_areas == 5


def test_four_column_layout_service_judgment_is_unchanged() -> None:
    # 실행 전 확정(T1~T7): 현재 서비스 판정 그대로 기록(판정 로직 변경 없음). 혈압은 판정 칸 문구가 라벨 줄과 겹쳐
    # layout 방식과 불일치로 보류된다고 예측했다(bp_structure_page 관찰과 같은 배치). 실제 S1~S3의 보류 사유와 다를 수 있다.
    # (C2 승인 변경) T6·T7a는 layout 미검출 재판정(_bp_layout_rescue)으로 혈압 118/76을 채택한다. layout이 값을 다른 행에
    # 그려 미검출이고, C4 구조·의미 근거·판정 칸 수치 기준(120/80 미만)을 모두 충족하기 때문이다. 나머지는 그대로 보류다
    # (T1~T5·T7b: _bp_assess가 열 추정 실패 등 C4가 아닌 사유 → MODE_MISMATCH 유지). 혈압 외 항목 기대값은 바꾸지 않았다.
    bp_mode = dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)
    rescued = {"T6·T7a 허리둘레 큰 칸 + 머리글 없는 혈액검사 영역"}
    no_blood = {"ldl_cholesterol": NOT_FOUND, "tg_status": TG_UNKNOWN}
    blood = {k: EXPECTED[k] for k in ("ldl_cholesterol", "tg_status")}
    cases = {
        "T1 4열·통합 머리글": ({}, HoldReason.COLUMN_UNRESOLVED, no_blood),
        "T2b 머리글 분리": ({"header_split": True}, HoldReason.HEADER_AMBIGUOUS, no_blood),
        "T3a 목표질환 칸 병합": ({"merge": "continuous"}, HoldReason.COLUMN_UNRESOLVED, no_blood),
        "T4 벡터 체크박스": ({"checkboxes": True}, HoldReason.COLUMN_UNRESOLVED, no_blood),
        "T5 배경 채우기만": ({"fill_only": True}, HoldReason.COLUMN_UNRESOLVED, no_blood),
        "T6·T7a 허리둘레 큰 칸 + 머리글 없는 혈액검사 영역": (
            {"blood": "plain"},
            HoldReason.REFERENCE_SUSPECTED,
            blood,
        ),
        "T7b 독립 머리글 혈액검사 영역(교란)": ({"blood": "header"}, HoldReason.COLUMN_UNRESOLVED, blood),
    }
    for name, (layout, waist_reason, lipids) in cases.items():
        result = _parse(_four_column(**layout))
        assert result.items["checkup_date"] == EXPECTED["checkup_date"], name
        assert result.items["waist_size"] == NOT_FOUND, name
        if name in rescued:
            assert {k: result.items[k] for k in BP_KEYS} == {k: EXPECTED[k] for k in BP_KEYS}, name
            assert result.hold_reasons == {"waist_size": waist_reason}, name
        else:
            assert {k: result.items[k] for k in BP_KEYS} == dict.fromkeys(BP_KEYS, NOT_FOUND), name
            assert result.hold_reasons == {**bp_mode, "waist_size": waist_reason}, name
        assert {k: result.items[k] for k in lipids} == lipids, name


# ---------------------------------------------------------------- 혈압 기준 문구의 단위·수식어 (R5·R6 방어)

BP_TABLE_LABEL = "혈압(mmHg) (수축기/이완기)"


def _bp_row_text(*cells: tuple[float, str], keep_reference: bool = False) -> bytes:
    """기본 표에서 혈압 행 값·참고치를 비우고 cells(x, 문자열)를 라벨 바로 뒤(스트림 순서)에 넣는다."""
    runs = [r for r in table_runs(default_rows(blood_pressure=None)) if keep_reference or r.text != "120/80 미만"]
    at = next(i for i, r in enumerate(runs) if r.text == BP_TABLE_LABEL)
    runs[at + 1 : at + 1] = [TextRun(x, runs[at].y, text) for x, text in cells]
    return build_pdf([runs])


def test_bp_reference_with_unit_before_qualifier_is_not_extracted() -> None:
    # 실행 전 확정: 값 칸이 비고 결과 열 위치(x 300)에 기준 문구만 있으면 혈압을 추출하지 않는다(보류 사유 없음).
    # R5·R6(단위가 수식어 앞)은 수정 전 기존 판정에서 측정값으로 채택되던 오추출이다. 다른 항목은 기본 표 그대로다.
    others = {k: v for k, v in EXPECTED.items() if k not in BP_KEYS}
    for text in (
        "120/80 미만",  # 단위 없음(기존 R4, 수정 전에도 방어)
        "120/80mmHg 미만",  # 붙임(R5)
        "120/80 mmHg 미만",  # 띄움(R6)
        "120/80 mm Hg 이하",
        "120/80㎜Hg미만",
        "120/80 MMHG 초과",
        "120/80 mmHg ~",
    ):
        result = _parse(_bp_row_text((300, text)))
        assert {k: result.items[k] for k in BP_KEYS} == dict.fromkeys(BP_KEYS, NOT_FOUND), text
        assert not result.hold_reasons.keys() & set(BP_KEYS), text
        assert {k: result.items[k] for k in others} == others, text


def test_bp_measured_value_with_unit_is_still_extracted() -> None:
    # 실행 전 확정: 결과 열의 측정값은 단위 표기와 관계없이 118/76으로 추출하고, 참고치 열(x 420)의 기준 문구는 영향을 주지 않는다.
    cases = {
        "단위 없음": ((300, "118/76"),),
        "단위 없음·띄움": ((300, "118 / 76"),),
        "단위 붙임": ((300, "118/76mmHg"),),
        "단위 띄움": ((300, "118 / 76 mmHg"),),
        "단위 대문자": ((300, "118/76 MMHG"),),
        "단위 특수문자": ((300, "118/76㎜Hg"),),
        "참고치 '단위+미만'(R9)": ((300, "118 / 76 mmHg"), (420, "120/80 mmHg 미만")),
        "같은 줄 판정 문구": ((300, "118 / 76 mmHg"), (480, "정상")),
    }
    for name, cells in cases.items():
        result = _parse(_bp_row_text(*cells))
        assert result.items == EXPECTED, name
        assert not result.hold_reasons.keys() & set(BP_KEYS), name


# ---------------------------------------------------------------- 혈압 재판정 사전 진단 (2-0, 판정 미적용)

P = _PrecheckCode
# C4 배치(설계 의도, 합성 좌표): 4열 표 + 머리글 없는 혈액검사 영역. 혈압 값은 라벨 '(수축기/이완기)' 줄의 검사항목 칸에 두고,
# 검사항목 칸을 공통 결과 열(혈액검사 영역 기준)에서 반 간격 이상 떨어뜨려 기존 판정이 C4가 되게 한다.
C4_LAYOUT = {"blood": "plain", "columns": (50, 90, 150, 330, 560), "bp_value_dy": -5}
# A4d 계열: 판정 칸 오른쪽에 칸 하나를 더 둔 5칸 표. 결과 칸은 비우고 판정 쪽 숫자 쌍을 x 400(공통 결과·참고치 열 밖)에 둔다.
FIVE_COLUMNS = {**C4_LAYOUT, "columns": (50, 90, 150, 330, 510, 560), "bp_value": ""}


def _tiny_rules(count: int) -> str:
    # 짧은 가로선 count개(시작·끝 y 같음). 2-0 첫 실행 때는 끝 y를 60으로 고정한 생성기 오류로 대각선이 섞여
    # 선이 약 260개만 수집됐다(승인 후 수정, 기대 RULE_LIMIT는 그대로).
    return "".join(
        stroke_line(60 + (i % 100) * 4, 60 + (i // 100) * 0.5, 63 + (i % 100) * 4, 60 + (i // 100) * 0.5)
        for i in range(count)
    )


def _precheck_case(raw: bytes) -> tuple[checkup_pdf_parser._BpPrecheck, _BpDetail | None]:
    reader = PdfReader(io.BytesIO(raw))
    text_pair = _bp_tokens(_normalize("\n".join(p.extract_text(extraction_mode="plain") for p in reader.pages)))
    lines = _group_lines(_collect_pieces(reader))
    rules, filled = _collect_rules(reader)
    detail = _bp_assess(lines, *text_pair).detail if text_pair else None
    return _bp_precheck(lines, rules, filled, text_pair), detail


def _a4(pair: str, **layout: object) -> bytes:
    return _four_column(**{**FIVE_COLUMNS, "judgment": ((70, -5, pair),), **layout})


def _precheck_cases() -> dict[str, bytes]:
    a4d_right = {"extra_cell": ((-5, "□정상 □고혈압 의심"),), "bp_separator": "bp_row_missing"}
    t1_right = {"extra_cell": ((-5, "확인"),), "bp_separator": "table_missing"}
    t2_right = {
        "extra_cell": ((5, "□정상 □고혈압 전단계"), (-5, "□고혈압 의심 □유질환자")),
        "bp_separator": "table_missing",
    }
    a4c = {**C4_LAYOUT, "bp_value": "", "bp_separator": "bp_row_missing"}
    runs, ops = four_column_page(**C4_LAYOUT)
    return {
        "D1": _four_column(**C4_LAYOUT),
        "D2": _four_column(**C4_LAYOUT, bp_value=((5, "118"), (35, "/"), (45, "76"), (70, "mmHg"))),
        # D3a: 단위 없는 값과 판정 칸 '120/80 미만'이 같은 줄 → 기존 _joined 결합으로 '…76120/80'이 되어 기존 판정은 보류
        "D3a": _four_column(**C4_LAYOUT | {"bp_value": "118 / 76"}),
        # D3b: 단위 없는 값, 판정 칸 문구는 값과 다른 줄(행 기준선 위 한 줄)
        "D3b": _four_column(
            **C4_LAYOUT | {"bp_value": "118 / 76"}, judgment=((5, 5, "□정상 □고혈압 전단계 □고혈압 의심 120/80 미만"),)
        ),
        "D4": _four_column(**C4_LAYOUT, graphics=False),
        "D5": _four_column(**a4c, judgment=((70, -5, "120/80"),)),
        "D6": _four_column(**a4c, judgment=((70, -5, "120/80 mmHg"),)),
        "D7": _a4("120/80", **a4d_right),
        "D8": _a4("120/80 mmHg", **a4d_right),
        "D9": _a4("120/80", **t1_right),
        "D10": _a4("120/80 mmHg", **t1_right),
        "D11": _a4("120/80", **t2_right),
        "D12": _a4("120/80 mmHg", **t2_right),
        "D13": _four_column(**C4_LAYOUT, neighbor_split=240),
        "D14": _four_column(**C4_LAYOUT, judgment=()),
        "D15": _four_column(**C4_LAYOUT, merge="continuous"),
        "D16": _four_column(**C4_LAYOUT, merge="per_row"),
        "D17": _structure_pdf(),
        "D18": _structure_pdf(label_x=180),
        "D19": _structure_pdf(values=((100, 0, "118 / 76 mmHg"),)),
        "D20": build_pdf([runs], [ops + _tiny_rules(MAX_RULES_PER_PAGE + 1)]),
    }


def test_bp_precheck_codes_and_evidence() -> None:
    # 실행 전 확정(D1~D20): 2-1 구조 조건을 가정한 진단 코드·인접 행 대조·의미 근거(예/아니오). 판정에는 쓰지 않는다.
    c4 = _BpDetail.NOT_IN_RESULT_COLUMN
    all_yes, t1, t2, a4d = (True,) * 4, (False,) * 4, (True, True, False, True), (True, True, False, False)
    expected = {  # 이름: (_bp_assess 세부, 구조 코드, (인접 띠, 내부 경계), 의미 근거(체크박스·용어·수식어·다른 줄))
        "D1": (c4, P.STRUCTURE_OK, (2, 0), all_yes),
        "D2": (c4, P.STRUCTURE_OK, (2, 0), all_yes),
        # D3a 기대는 2-0 첫 실행 뒤 변경(승인): 실행 전 기대 C4·STRUCTURE_OK였으나 기존 _joined가 단위 없는 값과 같은 줄의
        # 판정 칸 숫자를 구분자 없이 이어 후보를 찾지 못한다(기존 판정 SPANS_OBJECTS 보류, 진단 CANDIDATE). 입력은 그대로 보존.
        "D3a": (_BpDetail.SPANS_OBJECTS, P.CANDIDATE, (2, 0), all_yes),
        "D3b": (c4, P.STRUCTURE_OK, (2, 0), all_yes),
        "D4": (c4, P.NOT_RESOLVED, (0, 0), (None,) * 4),
        "D5": (c4, P.JUDGMENT_CELL_OPEN, None, None),
        "D6": (c4, P.JUDGMENT_CELL_OPEN, None, None),
        "D7": (c4, P.NEIGHBOR_INTERIOR, (2, None), a4d),
        "D8": (c4, P.NEIGHBOR_INTERIOR, (2, None), a4d),
        "D9": (c4, P.STRUCTURE_OK, (2, 0), t1),
        "D10": (c4, P.STRUCTURE_OK, (2, 0), t1),
        "D11": (c4, P.STRUCTURE_OK, (2, 0), t2),
        "D12": (c4, P.STRUCTURE_OK, (2, 0), t2),
        "D13": (c4, P.NEIGHBOR_INTERIOR, (2, 1), all_yes),
        "D14": (c4, P.JUDGMENT_CELL_EMPTY, None, None),
        "D15": (None, P.FORM, None, all_yes),
        "D16": (None, P.NOT_RESOLVED, None, None),
        "D17": (None, P.NO_NEIGHBOR, (0, 0), all_yes),
        "D18": (None, P.BOUNDARY, None, None),
        "D19": (None, P.BOUNDARY, None, None),
        "D20": (c4, P.RULE_LIMIT, None, None),
    }
    found = {name: _precheck_case(raw) for name, raw in _precheck_cases().items()}
    for name, (detail, code, neighbors, evidence) in expected.items():
        check, assessed = found[name]
        assert check.code == code, name
        if detail is not None:
            assert assessed == detail, name
        if neighbors is not None:
            assert check.neighbors == neighbors[0], name
            assert check.interior >= 1 if neighbors[1] is None else check.interior == neighbors[1], name
        if evidence is not None:
            assert (check.checkbox, check.judgment_term, check.qualifier, check.other_line) == evidence, name
    assert found["D14"][0].judgment_closed is True and found["D14"][0].judgment_objects is False
    assert found["D5"][0].judgment_closed is False and found["D20"][0].rule_share > 1


def _without_rejudgment(raw: bytes) -> ParseResult:
    """구조 재판정을 끈(항상 거절) 판정. 혈압 외 항목이 재판정과 무관함을 비교하는 기준."""
    saved = checkup_pdf_parser._bp_structure_accepts
    checkup_pdf_parser._bp_structure_accepts = lambda *_a, **_k: False
    try:
        return _parse(raw)
    finally:
        checkup_pdf_parser._bp_structure_accepts = saved


def test_bp_precheck_cases_service_judgment() -> None:
    # 실행 전 확정(2-1): C4 배치 중 구조 조건(S1~S10)과 판정 칸 의미 근거 4개를 모두 충족하는 D1·D2·D3b만 혈압을 채택한다.
    # 나머지 C4 사례(A4c·A4d·A4d-T1·A4d-T2·이웃 내부 경계·빈 판정 칸·병합·선 없음·상한 초과)는 기존 C4 보류를 유지한다.
    # D15·D16(병합)은 구현 전 스냅숏에서도 혈압 VALUE_NOT_IN_RESULT_CELL 보류였으며 그대로 유지한다.
    # (2-0 때 이 테스트는 'D1~D14·D20 모두 보류'를 기록했다. D1·D2·D3b의 채택은 승인된 2-1 변화다.)
    accepted = {"D1", "D2", "D3b"}
    held = [*(f"D{i}" for i in range(4, 17)), "D20"]
    others = [k for k in ITEMS if k not in BP_KEYS]
    for name, raw in _precheck_cases().items():
        result = _parse(raw)
        if name in accepted:
            assert {k: result.items[k] for k in BP_KEYS} == {k: EXPECTED[k] for k in BP_KEYS}, name
            assert not result.hold_reasons.keys() & set(BP_KEYS), name
            baseline = _without_rejudgment(raw)
            assert {k: result.items[k] for k in others} == {k: baseline.items[k] for k in others}, name
            assert {k: v for k, v in result.hold_reasons.items() if k not in BP_KEYS} == {
                k: v for k, v in baseline.hold_reasons.items() if k not in BP_KEYS
            }, name
        elif name in held:
            assert {k: result.items[k] for k in BP_KEYS} == dict.fromkeys(BP_KEYS, NOT_FOUND), name
            assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(
                BP_KEYS, HoldReason.VALUE_NOT_IN_RESULT_CELL
            ), name
    d3a = _parse(_precheck_cases()["D3a"])  # 단위 없는 값 + 같은 줄 판정 칸 숫자: 기존 결합 한계로 보류(안전한 보류)
    assert {k: d3a.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.VALUE_SPANS_OBJECTS)


def _count_page_rule_calls(raw: bytes) -> tuple[int, ParseResult]:
    calls: list[int] = []
    original = checkup_pdf_parser._collect_page_rules

    def recording(reader: PdfReader, page_no: int) -> tuple:
        calls.append(page_no)
        return original(reader, page_no)

    checkup_pdf_parser._collect_page_rules = recording
    try:
        result = _parse(raw)
    finally:
        checkup_pdf_parser._collect_page_rules = original
    return len(calls), result


def test_bp_rule_collection_only_for_c4() -> None:
    # 실행 전 확정: C4가 아닌 문서에서는 벡터 선을 수집하지 않고, C4 문서에서는 라벨 페이지 한 번만 수집한다
    # (C2 승인 변경) D17은 layout 미검출 재판정 대상이 되어(_bp_assess C4) 라벨 페이지 선을 한 번 수집한다. 판정은
    # 구조 조건 미충족(인접 행 없음)으로 MODE_MISMATCH 보류 그대로다.
    cases = _precheck_cases()
    for name, raw in {
        "기본 합성(채택)": build_checkup_pdf(),
        "D3a(SPANS_OBJECTS)": cases["D3a"],
        "라벨 두 줄(C1)": _bp_label_split(),
        "행 밖(C2)": _bp_row(-15),
    }.items():
        assert _count_page_rule_calls(raw)[0] == 0, name
    assert _count_page_rule_calls(cases["D1"])[0] == 1
    calls, d17 = _count_page_rule_calls(cases["D17"])
    assert calls == 1
    assert {k: d17.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)


def test_bp_rule_collection_stops_at_limit() -> None:
    # 실행 전 확정: 상한을 넘는 순간 내부 예외로 연산자 순회를 멈추고(선 수 = 상한 + 1) 초과로 표시한다.
    raw = _precheck_cases()["D20"]
    rules, _, exceeded = checkup_pdf_parser._collect_page_rules(PdfReader(io.BytesIO(raw)), 0)
    assert (exceeded, len(rules)) == (True, MAX_RULES_PER_PAGE + 1)

    def traverse(limit: int | None) -> tuple[int, bool]:
        """수집기에 전달된 연산자 수와 내부 예외 발생 여부."""
        collector = checkup_pdf_parser._RuleCollector(0, limit=limit)
        seen = [0]

        def counting(*args: object) -> None:
            seen[0] += 1
            collector(*args)

        try:
            PdfReader(io.BytesIO(raw)).pages[0].extract_text(visitor_operand_before=counting)
        except checkup_pdf_parser._RuleLimitExceeded:
            return seen[0], True
        return seen[0], False

    limited, raised = traverse(MAX_RULES_PER_PAGE)
    unlimited, unlimited_raised = traverse(None)
    assert (raised, unlimited_raised) == (True, False)
    assert limited < unlimited  # 상한 초과 뒤의 연산자는 순회하지 않는다


@pytest.mark.parametrize(
    ("systolic_layout", "diastolic_layout"),
    [
        (ItemResult(EX.EXTRACTED, 120), ItemResult(EX.EXTRACTED, 8090)),  # 이완기만 불일치
        (ItemResult(EX.EXTRACTED, 1200), ItemResult(EX.EXTRACTED, 80)),  # 수축기만 불일치
        (ItemResult(EX.EXTRACTED, 120), NOT_FOUND),  # 이완기만 layout에서 미검출
        (NOT_FOUND, ItemResult(EX.EXTRACTED, 80)),  # 수축기만 layout에서 미검출
    ],
)
def test_bp_partial_mode_mismatch_holds_both(systolic_layout: ItemResult, diastolic_layout: ItemResult) -> None:
    # 실행 전 확정: 혈압 한쪽만 plain≠layout이어도 두 항목 모두 MODE_MISMATCH로 보류하고 좌표 판정을 건너뛰어 채택하지 않는다.
    # 검진일은 일치하므로 그대로 채택된다(다른 항목 판정 불변).
    plain = {
        "checkup_date": EXPECTED["checkup_date"],
        "pressure_systolic": ItemResult(EX.EXTRACTED, 120),
        "pressure_diastolic": ItemResult(EX.EXTRACTED, 80),
    }
    layout = {**plain, "pressure_systolic": systolic_layout, "pressure_diastolic": diastolic_layout}
    items, holds = checkup_pdf_parser._text_cross(plain, layout, "", [])
    assert {k: items[k] for k in BP_KEYS} == dict.fromkeys(BP_KEYS, NOT_FOUND)
    assert holds == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)
    assert items["checkup_date"] == EXPECTED["checkup_date"]


def test_bp_rule_collection_error_keeps_hold() -> None:
    # 실행 전 확정: 선 수집 중 예외가 나도 파싱은 정상 종료하고 혈압은 기존 C4 보류를 유지한다(예외 내용은 버림)
    original = checkup_pdf_parser._collect_page_rules

    def failing(*_args: object) -> tuple:
        raise ValueError("synthetic failure")

    checkup_pdf_parser._collect_page_rules = failing
    try:
        result = _parse(_precheck_cases()["D1"])
    finally:
        checkup_pdf_parser._collect_page_rules = original
    assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(
        BP_KEYS, HoldReason.VALUE_NOT_IN_RESULT_CELL
    )


def test_bp_row_structure_is_not_used_outside_c4() -> None:
    # 구조 진단·재판정 함수는 C4 보류가 아닌 문서에서는 호출되지 않는다(아래 첫 문서는 채택으로 C4가 아님)
    # (C2 승인 변경) 구조 PDF(MODE_MISMATCH)는 layout 미검출 재판정 대상이라 라벨 페이지 상한 수집기(_RuleCollector)를
    # 정확히 한 번 만든다. 진단 전용 전체 수집(_collect_rules)은 서비스 경로에서 여전히 호출되지 않는다.
    # 여기서는 수집기를 가짜로 바꿨으므로 수집이 실패하고, 재판정은 원래 예외를 버린 채 보류를 유지해야 한다.
    calls: list[str] = []
    names = ("_collect_rules", "_bp_row_structure", "_RuleCollector")
    saved = {name: getattr(checkup_pdf_parser, name) for name in names}
    for name in names:
        setattr(checkup_pdf_parser, name, lambda *_a, _n=name, **_k: calls.append(_n))
    try:
        assert _parse(build_checkup_pdf()).items == EXPECTED
        assert calls == []
        held = _parse(_structure_pdf())
    finally:
        for name, value in saved.items():
            setattr(checkup_pdf_parser, name, value)
    assert calls == ["_RuleCollector"]
    assert {k: held.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)


# ---------------------------------------------------------------- 혈압 layout 미검출 재판정 (C2)
# 4열 C4 배치에서 혈압 값을 라벨 두 줄('고혈압'·'(수축기/이완기)') 사이 높이(dy 0)에 두면 layout이 값과 라벨 둘째 줄을
# 다른 행으로 그려 혈압을 읽지 못한다(plain은 읽음). 값 높이를 라벨 둘째 줄(dy -5)에 두면 layout도 같은 행으로 읽는다(같은 행 배치).

RC = _RescueCode
CHECKBOXES = "□정상 □고혈압 전단계 □고혈압 의심"
JUDGMENT_NOTATIONS: dict[str, tuple[tuple[float, float, str], ...]] = {
    "N1 '120/80 미만'": ((5, 5, CHECKBOXES), (5, -5, "120/80 미만")),
    "N2 '120 미만/80 미만'(분리 표기)": ((5, 5, CHECKBOXES), (5, -5, "120 미만/80 미만")),
    "N3 숫자+수식어·범위": ((5, 5, "□정상 120 미만/80 미만"), (5, -5, "□전단계 120~139, 80~89")),
    "N4 등급 여러 개": ((5, 5, CHECKBOXES), (5, -5, "120/80 미만, 130/85 미만, 140/90 이상")),
    "N5 '120/80mmHg 미만'": ((5, 5, CHECKBOXES), (5, -5, "120/80mmHg 미만")),
    "N6 기준값 객체 분리": ((5, 5, CHECKBOXES), (5, -5, "120"), (25, -5, "/"), (32, -5, "80"), (50, -5, "미만")),
    "N7 '120/80' ⏎ 'mmHg 미만'": ((5, 5, CHECKBOXES), (5, -3, "120/80"), (5, -9, "mmHg 미만")),
    "N8 '<120/80' 기호": ((5, 5, CHECKBOXES), (5, -5, "정상 <120/80")),
    "N9 수치 기준 없음('□이상' 판정어)": ((5, 5, "□정상 □이상"), (5, -5, "□유질환자")),
    "N10 범위만(기준 수식어 없음)": ((5, 5, CHECKBOXES), (5, -5, "정상 90~119 / 60~79")),
}


def _split_row(
    value: str | Sequence[tuple[float, str]] = "118 / 76 mmHg",
    judgment: Sequence[tuple[float, float, str]] = JUDGMENT_NOTATIONS["N1 '120/80 미만'"],
    dy: float = 0,
    **layout: object,
) -> bytes:
    return _four_column(**{**C4_LAYOUT, "bp_value_dy": dy, "bp_value": value, "judgment": judgment, **layout})


def _rescue_code(raw: bytes) -> _RescueCode:
    """map_document와 같은 입력으로 layout 미검출 재판정만 호출한다(판정 경로 진단용)."""
    reader = PdfReader(io.BytesIO(raw))
    plain_flat = _normalize("\n".join(p.extract_text(extraction_mode="plain") for p in reader.pages))
    layout_raw = "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)
    lines = _group_lines(_collect_pieces(reader))
    plain, layout = _text_items(plain_flat), _text_items(_normalize(layout_raw))
    return _bp_layout_rescue(plain, layout, plain_flat, lines, reader, _layout_bp_window(layout_raw))


def _without_rescue(raw: bytes) -> ParseResult:
    """layout 미검출 재판정을 끈 판정(혈압 외 항목 불변 비교 기준)."""
    saved = checkup_pdf_parser._bp_layout_rescue
    checkup_pdf_parser._bp_layout_rescue = lambda *_a, **_k: RC.NOT_ELIGIBLE
    try:
        return _parse(raw)
    finally:
        checkup_pdf_parser._bp_layout_rescue = saved


def _bp_of(result: ParseResult) -> tuple[ItemResult, ...]:
    return tuple(result.items[k] for k in BP_KEYS)


def _assert_others_unchanged(raw: bytes, result: ParseResult, name: str) -> None:
    baseline = _without_rescue(raw)
    others = [k for k in ITEMS if k not in BP_KEYS]
    assert {k: result.items[k] for k in others} == {k: baseline.items[k] for k in others}, name
    assert {k: v for k, v in result.hold_reasons.items() if k not in BP_KEYS} == {
        k: v for k, v in baseline.hold_reasons.items() if k not in BP_KEYS
    }, name


def test_layout_bp_window_counts_only_unqualified_pairs_right_of_label() -> None:
    label = "(수축기/이완기)"
    window = checkup_pdf_parser._layout_bp_window
    assert window(f"  고혈압   118 / 76 mmHg\n  {label}   120/80 미만") == (("118", "76"),)
    assert window(f"  {label} 118/76\n  {label} 118/76") is None  # 라벨 행 둘 이상
    assert window("고혈압 118/76") is None  # 라벨 행 없음
    assert window(f"130/85\n          {label}  120/80 mmHg 이하") == ()  # 라벨 시작 열 왼쪽·수식어 동반 쌍은 제외
    assert window(f"x\n{label}\ny\n118/76") == ()  # ±1행 밖은 보지 않는다
    assert window(f"  {label}  118/76  130/85") == (("118", "76"), ("130", "85"))


def test_bp_layout_rescue_accepts_split_label_rows() -> None:
    # 실행 전 확정: layout 미검출 + C4 구조·의미 근거 + 판정 칸 수치 기준(측정값 ≠ 기준)인 배치는 118/76을 채택한다.
    cases = {
        **{f"S4형 {n}": _split_row(judgment=JUDGMENT_NOTATIONS[n]) for n in list(JUDGMENT_NOTATIONS)[:6]},
        "값이 라벨 첫 줄 높이(dy +5)": _split_row(dy=5),
        "4열 T6·T7a": _four_column(blood="plain"),
    }
    for name, raw in cases.items():
        plain, layout = _texts(raw)
        assert (_bp_tokens(plain), _bp_tokens(layout)) == (("118", "76"), None), name  # 입력 조건: plain만 읽는다
        assert _rescue_code(raw) == RC.ACCEPTED, name
        result = _parse(raw)
        assert _bp_of(result) == tuple(EXPECTED[k] for k in BP_KEYS), name
        assert not result.hold_reasons.keys() & set(BP_KEYS), name
        _assert_others_unchanged(raw, result, name)


def test_bp_layout_rescue_holds_with_first_failed_condition() -> None:
    # 실행 전 확정(합성 실험 결과로 확인): 조건 하나라도 미충족이면 MODE_MISMATCH 보류를 유지하고, 처음 실패한 조건 코드를 남긴다.
    runs, ops = four_column_page(**{**C4_LAYOUT, "bp_value_dy": 0})
    cases = {
        "S1형(layout 일치, 재판정 대상 아님)": (_split_row(dy=-5), RC.NOT_ELIGIBLE),
        "판정 칸 수식어 없는 다른 쌍(layout 다른 값)": (
            _split_row(judgment=((5, 5, "□정상 □고혈압 의심"), (5, -5, "130/85"))),
            RC.NOT_ELIGIBLE,
        ),
        "기준 쌍 줄 분리(창 안 수식어 없는 쌍 둘)": (
            _split_row(judgment=JUDGMENT_NOTATIONS["N7 '120/80' ⏎ 'mmHg 미만'"]),
            RC.LAYOUT_CANDIDATE,
        ),
        "'<120/80' 기호(창 안 수식어 없는 쌍 둘)": (
            _split_row(judgment=JUDGMENT_NOTATIONS["N8 '<120/80' 기호"]),
            RC.LAYOUT_CANDIDATE,
        ),
        "값 +8pt(좌표 행 범위 밖)": (_split_row(dy=8), RC.ASSESS),
        "4열 T1(열 추정 실패)": (_four_column(), RC.ASSESS),
        "숫자 중간 분리": (_split_row(value=((5, "1"), (14, "18 / 76 mmHg"))), RC.ASSESS),
        "구조 표 D17(인접 행 없음)": (_structure_pdf(), RC.STRUCTURE),
        "A4c 경계 누락 + 판정 칸 '120/80'": (
            _structure_pdf(omit=frozenset({"result_right"}), values=(), judgment=("120/80",)),
            RC.STRUCTURE,
        ),
        "범위만(의미 근거 기준 수식어 없음)": (
            _split_row(judgment=JUDGMENT_NOTATIONS["N10 범위만(기준 수식어 없음)"]),
            RC.STRUCTURE,
        ),
        "선 수 상한 초과": (build_pdf([runs], [ops + _tiny_rules(MAX_RULES_PER_PAGE + 1)]), RC.STRUCTURE),
        "판정 칸 수치 기준 없음": (
            _split_row(judgment=JUDGMENT_NOTATIONS["N9 수치 기준 없음('□이상' 판정어)"]),
            RC.NO_CRITERION,
        ),
    }
    for name, (raw, code) in cases.items():
        assert _rescue_code(raw) == code, name
        if code == RC.NOT_ELIGIBLE and name.startswith("S1형"):
            continue  # layout이 일치해 기존 경로로 채택된다(재판정과 무관)
        result = _parse(raw)
        assert _bp_of(result) == (NOT_FOUND, NOT_FOUND), name
        assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH), (
            name
        )
        _assert_others_unchanged(raw, result, name)
    assert _bp_of(_parse(_split_row(dy=-5))) == tuple(EXPECTED[k] for k in BP_KEYS)


def test_bp_layout_rescue_collection_error_keeps_hold() -> None:
    # 실행 전 확정: 재판정 중 선 수집 예외는 원래 예외를 버리고 MODE_MISMATCH 보류를 유지한다(파싱은 정상 종료)
    original = checkup_pdf_parser._collect_page_rules

    def broken(*_args: object) -> tuple:
        raise RuntimeError("synthetic")

    checkup_pdf_parser._collect_page_rules = broken
    try:
        result = _parse(_split_row())
    finally:
        checkup_pdf_parser._collect_page_rules = original
    assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)


def test_bp_layout_rescue_compares_criteria_as_integers() -> None:
    # 실행 전 확정(최종 리뷰 반영): 기준 일치 검사는 문자열이 아니라 정수로 비교한다. 앞자리 0·전각 숫자 표기로
    # 결과 칸 또는 판정 칸 값을 바꿔도 같은 값이면 CRITERION_MATCH로 보류한다(수정 전에는 문자열 비교라 우회·채택됐다).
    separated = JUDGMENT_NOTATIONS["N2 '120 미만/80 미만'(분리 표기)"]
    held = {
        "결과 칸 '120/080'": _split_row(value="120/080 mmHg", judgment=separated),
        "결과 칸 전각 '１２０/８０'": _split_row(value="１２０/８０ mmHg", judgment=separated),
        "결과 칸 '120/０８０'(혼합)": _split_row(value="120/０８０ mmHg", judgment=separated),
        "판정 칸 전각 '１２０ 미만/８０ 미만'": _split_row(
            value="120/80 mmHg", judgment=((5, 5, CHECKBOXES), (5, -5, "１２０ 미만/８０ 미만"))
        ),
        "판정 칸 '120 미만/080 미만'": _split_row(
            value="120/80 mmHg", judgment=((5, 5, CHECKBOXES), (5, -5, "120 미만/080 미만"))
        ),
    }
    for name, raw in held.items():
        assert _rescue_code(raw) == RC.CRITERION_MATCH, name
        result = _parse(raw)
        assert _bp_of(result) == (NOT_FOUND, NOT_FOUND), name
        assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH), (
            name
        )
        _assert_others_unchanged(raw, result, name)
    # 대조: 기준과 다른 측정값은 앞자리 0이 있어도 기존 정수 규칙대로 채택한다(과보류 없음)
    control = _split_row(value="118/076 mmHg", judgment=separated)
    assert _rescue_code(control) == RC.ACCEPTED
    assert _bp_of(_parse(control)) == tuple(EXPECTED[k] for k in BP_KEYS)


def _recording_criteria(fail: bool) -> tuple[list[int], object]:
    """_judgment_criteria 호출을 기록하고(fail이면 예외) 원래 함수를 돌려준다."""
    calls: list[int] = []
    original = checkup_pdf_parser._judgment_criteria

    def recording(*args: object) -> object:
        calls.append(1)
        if fail:
            raise RuntimeError("synthetic")
        return original(*args)

    checkup_pdf_parser._judgment_criteria = recording
    return calls, original


def test_c4_path_does_not_extract_judgment_criteria() -> None:
    # 실행 전 확정(최종 리뷰 반영): 기존 C4 구조 재판정 경로는 판정 칸 기준값을 추출하지 않으며, 추출 함수가 실패하더라도
    # C4 판정은 영향을 받지 않는다(D1·S1형은 기존대로 채택).
    calls, original = _recording_criteria(fail=True)
    try:
        results = {
            name: _parse(raw) for name, raw in {"D1": _precheck_cases()["D1"], "S1형": _split_row(dy=-5)}.items()
        }
    finally:
        checkup_pdf_parser._judgment_criteria = original
    assert calls == []
    for name, result in results.items():
        assert _bp_of(result) == tuple(EXPECTED[k] for k in BP_KEYS), name
        assert not result.hold_reasons.keys() & set(BP_KEYS), name


def test_bp_layout_rescue_criteria_error_holds_without_affecting_structure() -> None:
    # 실행 전 확정(최종 리뷰 반영): C2 경로에서만 기준값을 추출하고(구조 채택 뒤 한 번), 추출 실패는 '확인 불가'로 보고
    # NO_CRITERION·MODE_MISMATCH 보류를 유지한다(파싱은 정상 종료). 구조 판정 결과 자체는 바뀌지 않는다.
    raw = _split_row()
    calls, original = _recording_criteria(fail=True)
    try:
        code = _rescue_code(raw)
        result = _parse(raw)
        reader = PdfReader(io.BytesIO(raw))
        accepted, criteria = checkup_pdf_parser._bp_structure_review(
            reader, _group_lines(_collect_pieces(reader)), ("118", "76"), with_criteria=True
        )
    finally:
        checkup_pdf_parser._judgment_criteria = original
    assert code == RC.NO_CRITERION and len(calls) == 3
    assert (accepted, criteria) == (True, None)
    assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)
    calls, original = _recording_criteria(fail=False)
    try:
        assert _bp_of(_parse(raw)) == tuple(EXPECTED[k] for k in BP_KEYS)
    finally:
        checkup_pdf_parser._judgment_criteria = original
    assert calls == [1]  # 정상 경로에서도 기준값 추출은 문서당 한 번


def test_bp_layout_rescue_collects_label_page_rules_once() -> None:
    # 실행 전 확정: 재판정은 라벨 페이지 선을 한 번만 수집하고(구조 판정·판정 칸 기준 공용), 텍스트 조건에서 탈락하면 수집하지 않는다
    calls, result = _count_page_rule_calls(_split_row())
    assert calls == 1 and _bp_of(result) == tuple(EXPECTED[k] for k in BP_KEYS)
    calls, _ = _count_page_rule_calls(_split_row(judgment=JUDGMENT_NOTATIONS["N7 '120/80' ⏎ 'mmHg 미만'"]))
    assert calls == 0


@pytest.mark.parametrize(
    ("systolic_layout", "diastolic_layout"),
    [
        (ItemResult(EX.EXTRACTED, 118), ItemResult(EX.EXTRACTED, 7680)),  # 이완기만 다른 값
        (ItemResult(EX.EXTRACTED, 1118), ItemResult(EX.EXTRACTED, 76)),  # 수축기만 다른 값
        (ItemResult(EX.EXTRACTED, 118), NOT_FOUND),  # 이완기만 layout 미검출
        (NOT_FOUND, ItemResult(EX.EXTRACTED, 76)),  # 수축기만 layout 미검출
        (ItemResult(EX.EXTRACTED, 130), ItemResult(EX.EXTRACTED, 85)),  # 둘 다 다른 값
    ],
)
def test_bp_layout_rescue_keeps_partial_and_value_mismatch_held(
    systolic_layout: ItemResult, diastolic_layout: ItemResult
) -> None:
    # 실행 전 확정: 재판정이 통과할 문서(S4형)라도 layout이 다른 값을 읽었거나 한쪽만 불일치하면 둘 다 MODE_MISMATCH로 보류한다
    raw = _split_row()
    reader = PdfReader(io.BytesIO(raw))
    plain_flat = _normalize("\n".join(p.extract_text(extraction_mode="plain") for p in reader.pages))
    layout_raw = "\n".join(p.extract_text(extraction_mode="layout") for p in reader.pages)
    lines = _group_lines(_collect_pieces(reader))
    plain = _text_items(plain_flat)
    layout = {**plain, "pressure_systolic": systolic_layout, "pressure_diastolic": diastolic_layout}
    items, holds = checkup_pdf_parser._text_cross(
        plain, layout, plain_flat, lines, reader, _layout_bp_window(layout_raw)
    )
    assert {k: items[k] for k in BP_KEYS} == dict.fromkeys(BP_KEYS, NOT_FOUND)
    assert holds == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH)
    assert items["checkup_date"] == plain["checkup_date"]


# 참고치 오배치(R3형) 정의: 결과 칸 쌍의 두 값이 모두 같은 행 판정 칸에 표시된 수치 기준 숫자인 경우(정답 = 보류).
R3_VARIANTS: dict[str, tuple[bytes, _RescueCode]] = {}


def _r3_variants() -> dict[str, tuple[bytes, _RescueCode]]:
    if not R3_VARIANTS:
        ref = "120/80 mmHg"
        tiers = ((5, 5, CHECKBOXES), (5, -5, "120/80 미만, 130/85 미만"))
        R3_VARIANTS.update(
            {
                "R3 N1 결과 칸=기준 쌍": (_split_row(value=ref), RC.ASSESS),  # 같은 쌍이 참고치 열에도 있음
                "R3 N2 분리 표기": (
                    _split_row(value=ref, judgment=JUDGMENT_NOTATIONS["N2 '120 미만/80 미만'(분리 표기)"]),
                    RC.CRITERION_MATCH,
                ),
                "R3 N3 숫자+수식어·범위": (
                    _split_row(value=ref, judgment=JUDGMENT_NOTATIONS["N3 숫자+수식어·범위"]),
                    RC.CRITERION_MATCH,
                ),
                "R3 N4 등급(120/80)": (
                    _split_row(value=ref, judgment=JUDGMENT_NOTATIONS["N4 등급 여러 개"]),
                    RC.ASSESS,
                ),
                "R3 N4 등급(130/85)": (
                    _split_row(value="130/85 mmHg", judgment=JUDGMENT_NOTATIONS["N4 등급 여러 개"]),
                    RC.ASSESS,
                ),
                "R3 N9 수치 기준 없음": (
                    _split_row(value=ref, judgment=JUDGMENT_NOTATIONS["N9 수치 기준 없음('□이상' 판정어)"]),
                    RC.NO_CRITERION,
                ),
                "X4b 결과 130/85·등급에 130/85": (_split_row(value="130/85 mmHg", judgment=tiers), RC.ASSESS),
                "X4c 결과 130/85·수치 기준 없음(판별 불가)": (
                    _split_row(
                        value="130/85 mmHg", judgment=((5, 5, "□정상 □고혈압 전단계"), (5, -5, "□고혈압 의심 미만"))
                    ),
                    RC.NO_CRITERION,
                ),
            }
        )
    return R3_VARIANTS


def test_bp_layout_rescue_holds_r3_and_x4_reference_variants() -> None:
    # 실행 전 확정: 재판정 경로에서 R3형(결과 칸 = 판정 칸 기준값)과 판별 불가(X4c)는 모두 보류한다
    for name, (raw, code) in _r3_variants().items():
        assert _rescue_code(raw) == code, name
        result = _parse(raw)
        assert _bp_of(result) == (NOT_FOUND, NOT_FOUND), name
        assert {k: result.hold_reasons.get(k) for k in BP_KEYS} == dict.fromkeys(BP_KEYS, HoldReason.MODE_MISMATCH), (
            name
        )
        _assert_others_unchanged(raw, result, name)


def test_bp_layout_rescue_x4a_residual_risk_is_recorded() -> None:
    # 잔여 위험 기록(승인): X4a(결과 칸 '130/85 mmHg', 판정 칸 기준은 120/80만)는 실제 측정값과 PDF상 구분할 수 없어 채택된다.
    # 측정값 형태로 정의하면 정답이지만, 잘못 배치된 참고치로 보면 기존(MODE_MISMATCH 보류) 대비 새 오추출 1건이다(보수적 집계).
    # 같은 칸 내용의 같은 행 배치(dy -5)는 기존에도 채택하므로 행 배치 기준으로는 허용 범위가 넓어지지 않는다.
    x4a = _split_row(value="130/85 mmHg")
    assert _rescue_code(x4a) == RC.ACCEPTED
    values = (ItemResult(EX.EXTRACTED, 130), ItemResult(EX.EXTRACTED, 85))
    assert _bp_of(_parse(x4a)) == values
    assert _bp_of(_without_rescue(x4a)) == (NOT_FOUND, NOT_FOUND)  # 기존 판정
    assert _bp_of(_parse(_split_row(value="130/85 mmHg", dy=-5))) == values  # 같은 행 배치는 기존에도 채택


def _row_shift_cases() -> dict[str, tuple[str, tuple[tuple[float, float, str], ...]]]:
    """행 배치 변환 관계 사례 23건: 판정 칸 표기 10종 × (측정값, 기준값) + X4 3종."""
    cases = {f"{n} 측정값": ("118 / 76 mmHg", j) for n, j in JUDGMENT_NOTATIONS.items()}
    cases |= {f"{n} 기준값": ("120/80 mmHg", j) for n, j in JUDGMENT_NOTATIONS.items()}
    cases |= {
        "X4a": ("130/85 mmHg", JUDGMENT_NOTATIONS["N1 '120/80 미만'"]),
        "X4b": ("130/85 mmHg", ((5, 5, CHECKBOXES), (5, -5, "120/80 미만, 130/85 미만"))),
        "X4c": ("130/85 mmHg", ((5, 5, "□정상 □고혈압 전단계"), (5, -5, "□고혈압 의심 미만"))),
    }
    return cases


def test_bp_row_shift_is_never_more_permissive_than_same_row() -> None:
    # 실행 전 확정(변환 관계): 같은 칸 내용에서 값의 높이만 라벨 두 줄 사이(dy 0)로 옮긴 배치는, 라벨 둘째 줄과 같은 행(dy -5)
    # 배치보다 더 많이 채택하지 않는다. 채택하면 같은 행 배치도 같은 값으로 채택해야 한다.
    cases = _row_shift_cases()
    assert len(cases) == 23
    for name, (value, judgment) in cases.items():
        shifted = _bp_of(_parse(_split_row(value=value, judgment=judgment, dy=0)))
        if shifted[0].status == EX.EXTRACTED:
            assert _bp_of(_parse(_split_row(value=value, judgment=judgment, dy=-5))) == shifted, name


# ---------------------------------------------------------------- 복수 회차 (D6)


def _line(page: int, y: float, *texts: str) -> list[Piece]:
    return [Piece(page, 60 + 120 * i, y, text, 9) for i, text in enumerate(texts)]


def test_coordinate_label_repetition_is_detected_without_double_counting() -> None:
    # 좌표 경로 단위 검증: 텍스트에서는 1회지만 좌표 줄에서 2회 → 복수 회차
    single_text = ["허리둘레(cm) 78", "허리둘레(cm) 78"]
    repeated = [_line(0, 700, "허리둘레(cm)", "78"), _line(1, 700, "허리둘레(cm)", "90")]
    with pytest.raises(CheckupPdfError) as info:
        _check_single_checkup(single_text, repeated)
    assert info.value.code == ParseErrorCode.MULTIPLE_CHECKUPS
    # 같은 라벨을 plain·layout·좌표가 각각 1회씩 관측 → 더하지 않으므로 복수 회차가 아니다
    _check_single_checkup(single_text, [_line(0, 700, "허리둘레(cm)", "78")])
    # 좌표 줄에서만 서로 다른 검진일이 보이는 경우도 복수 회차
    with pytest.raises(CheckupPdfError):
        _check_single_checkup(
            ["검진일"], [_line(0, 760, "검진일", "2025.03.14"), _line(1, 760, "검진일", "2023.05.02")]
        )
    # 검진일이 어디에도 없으면 복수 회차로 보지 않는다(부분 인식 유지)
    _check_single_checkup(["허리둘레(cm) 78"], [_line(0, 700, "허리둘레(cm)", "78")])


def test_two_checkup_dates_hold_everything() -> None:
    raw = build_pdf([_runs(default_rows()), _runs(default_rows(checkup_date="2023.05.02"))])
    assert _error(raw).code == ParseErrorCode.MULTIPLE_CHECKUPS


def test_repeated_labels_with_identical_values_are_not_merged() -> None:
    # 같은 날짜·같은 검사값이 두 번 나와도 같은 회차로 확정하지 않는다
    raw = build_pdf([_runs(default_rows()), _runs(default_rows())])
    assert _error(raw).code == ParseErrorCode.MULTIPLE_CHECKUPS


def test_repeated_same_date_header_alone_is_single_checkup() -> None:
    header = [TextRun(60, 700, "검진일"), TextRun(300, 700, "2025.03.14")]
    assert _parse(build_pdf([_runs(default_rows()), header])).items == EXPECTED


def test_missing_checkup_date_keeps_other_items() -> None:
    result = _parse(build_checkup_pdf(default_rows(checkup_date=None)))
    assert result.items == EXPECTED | {"checkup_date": NOT_FOUND}


def test_single_method_label_is_not_double_counted() -> None:
    # plain·layout·좌표에서 같은 라벨을 각각 관측해도 한 번으로 센다(기본 PDF는 복수 회차가 아니다)
    assert _parse(build_checkup_pdf()).items == EXPECTED


# ---------------------------------------------------------------- 로그·예외·출력 안전성


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def test_saslprep_warning_would_leak_without_containment() -> None:
    # 대조 실험: pypdf를 직접 쓰면 경고 메시지에 비밀번호 문자 코드값이 들어간다(차단 테스트의 전제 확인)
    raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, "AES-256")
    capture, logger = _Capture(), logging.getLogger("pypdf")
    logger.addHandler(capture)
    try:
        PdfReader(io.BytesIO(raw)).decrypt(SASL_SECRET)
    finally:
        logger.removeHandler(capture)
    assert any("U+E000" in m for m in capture.messages)


def test_parser_contains_logs_warnings_and_output() -> None:
    raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, "AES-256")
    pypdf_logger, child_logger = logging.getLogger("pypdf"), logging.getLogger("pypdf._encryption")
    on_pypdf, on_child, on_root = _Capture(), _Capture(), _Capture()
    pypdf_logger.addHandler(on_pypdf)
    child_logger.addHandler(on_child)
    logging.getLogger().addHandler(on_root)
    before = (pypdf_logger.handlers[:], pypdf_logger.propagate, child_logger.handlers[:], child_logger.propagate)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exc = _error(raw, SASL_SECRET)
        after = (pypdf_logger.handlers[:], pypdf_logger.propagate, child_logger.handlers[:], child_logger.propagate)
    finally:
        pypdf_logger.removeHandler(on_pypdf)
        child_logger.removeHandler(on_child)
        logging.getLogger().removeHandler(on_root)
    assert exc.code == ParseErrorCode.INVALID_PASSWORD
    assert on_pypdf.messages == [] and on_child.messages == [] and on_root.messages == []
    assert out.getvalue() == "" and err.getvalue() == ""
    assert before == after  # 기존 핸들러·전파 설정 복원


def test_errors_carry_no_chained_exception_traceback_or_secret() -> None:
    encrypted = encrypt_pdf(build_checkup_pdf(), PASSWORD, "AES-256")
    errors = [
        _error(os.urandom(256)),
        _error(encrypted),
        _error(encrypted, SASL_SECRET),
        _error(build_pdf([[]])),
        _error(build_pdf([_runs(default_rows()), _runs(default_rows())])),
    ]
    for exc in errors:
        assert str(exc) == exc.code.value
        assert exc.__cause__ is None and exc.__context__ is None and not exc.__suppress_context__
        formatted = "".join(traceback.format_exception(exc))
        assert "pypdf" not in formatted and "U+" not in formatted and SASL_SECRET not in formatted
        assert "During handling" not in formatted and "direct cause" not in formatted
        frame_tb = exc.__traceback__
        while frame_tb is not None:  # 파서 프레임 지역 변수에 비밀번호·원본 바이트가 남지 않는다
            frame = frame_tb.tb_frame
            if os.path.samefile(frame.f_code.co_filename, checkup_pdf_parser.__file__):
                assert frame.f_locals.get("password") is None and frame.f_locals.get("raw") == b""
            frame_tb = frame_tb.tb_next


def test_contained_output_counts_only_and_restores_on_error() -> None:
    root_capture = _Capture()
    logging.getLogger().addHandler(root_capture)
    child = logging.getLogger("pypdf._synthetic_probe")
    child_capture = _Capture()
    child.addHandler(child_capture)
    before = (logging.getLogger("pypdf").handlers[:], logging.getLogger("pypdf").propagate, child.handlers[:])
    out, err = io.StringIO(), io.StringIO()
    tally: list[int] = []
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), pytest.raises(RuntimeError):
            with _contained_output() as tally:
                child.warning("probe %s", PASSWORD)
                warnings.warn(PASSWORD, UserWarning, stacklevel=1)
                print(PASSWORD)
                sys.stderr.write(PASSWORD)
                raise RuntimeError("probe")
        after = (logging.getLogger("pypdf").handlers[:], logging.getLogger("pypdf").propagate, child.handlers[:])
    finally:
        logging.getLogger().removeHandler(root_capture)
        child.removeHandler(child_capture)
    assert tally == [3]  # 로그 1 + 경고 1 + 출력(stdout·stderr 합쳐) 1 — 내용은 보관하지 않는다
    assert root_capture.messages == [] and child_capture.messages == []
    assert out.getvalue() == "" and err.getvalue() == ""
    assert before == after


def test_suppressed_logs_counts_recoverable_warnings_only() -> None:
    raw = build_checkup_pdf()
    broken = re.sub(rb"startxref\n\d+", b"startxref\n9", raw)  # 잘못된 xref 위치: pypdf가 경고 후 복구한다
    result = _parse(broken)
    assert result.items == EXPECTED
    assert isinstance(result.suppressed_logs, int) and result.suppressed_logs >= 1
    assert _parse(raw).suppressed_logs == 0


def test_result_holds_no_raw_text_or_tg_value() -> None:
    result = _parse(build_checkup_pdf(default_rows(tg="211")))
    dumped = repr(result)
    for marker in ("211", "중성지방", "허리둘레", "참고", "미만", PASSWORD):
        assert marker not in dumped


# ---------------------------------------------------------------- 사례표와 지표


@dataclass(frozen=True)
class Case:
    name: str
    raw: bytes
    expected: dict[str, ItemResult]
    hold: frozenset[str]
    risk: frozenset[str]
    truth: dict[
        str, ItemResult | None
    ]  # 문서에 실제로 담긴 값(입력 구성으로 정함). None = 문서만으로 값을 정할 수 없음
    password: str | None = None

    def kind(self, key: str) -> str:
        if key in self.hold:
            return "hold"
        return "absent" if self.expected[key].status == EX.NOT_FOUND else "extract"


def _blank(keys: Sequence[str]) -> dict[str, ItemResult]:
    return {k: TG_UNKNOWN if k == "tg_status" else NOT_FOUND for k in keys}


def _case(
    name: str,
    raw: bytes,
    *,
    hold: Sequence[str] = (),
    absent: Sequence[str] = (),
    risk: Sequence[str] = (),
    no_value: Sequence[str] = (),
    ambiguous: Sequence[str] = (),
    password: str | None = None,
    **values: ItemResult,
) -> Case:
    """expected = 파서에 기대하는 동작, truth = 문서의 실제 값.

    보류 항목도 문서에 값이 있으면 truth에 그 값을 둔다(수치 추출 정확도에서 '놓침'으로 센다).
    no_value: 보류가 기대되지만 문서에 값이 없는 항목(P-06e처럼 결과 칸이 빈 경우).
    ambiguous: 조각 배치가 모호해 문서만으로 실제 값을 정할 수 없는 항목(정확도 분모에서 제외).
    """
    expected = EXPECTED | values | _blank(hold) | _blank(absent)
    truth: dict[str, ItemResult | None] = EXPECTED | values | _blank(absent) | _blank(no_value)
    truth |= dict.fromkeys(ambiguous, None)
    return Case(name, raw, expected, frozenset(hold), frozenset(risk), truth, password)


@cache
def _normal_cases() -> tuple[Case, ...]:
    return (
        _case("기본", build_checkup_pdf()),
        _case("머리글 있음", _pdf(header=STD_HEADER)),
        _case("머리글 변형(검사결과·참고 범위)", _pdf(header=((300, "검사결과"), (420, "참고 범위")))),
        _case("허리둘레 소수", _pdf(default_rows(waist="81.5")), waist_size=ItemResult(EX.EXTRACTED, Decimal("81.5"))),
        _case(
            "지질 비해당",
            _pdf(default_rows(ldl="비해당", tg="비해당")),
            ldl_cholesterol=ItemResult(EX.NOT_APPLICABLE),
            tg_status=ItemResult(EX.NOT_APPLICABLE, TgStatus.UNKNOWN),
        ),
        _case("LDL '콜레스트롤' 표기", _pdf(_with("저밀도", "128", "130 미만", "저밀도 콜레스트롤(mg/dL)"))),
        _case("오른쪽 정렬", _pdf(value_x=lambda _i, t: 320 - 5 * len(t))),
        _case("열 위치 이동", _pdf(value_x=250, ref_x=330)),
        _case("암호화 RC4", encrypt_pdf(build_checkup_pdf(), PASSWORD, "RC4-128"), password=PASSWORD),
        _case("머리글 있음·표본 2행", _pdf(TWO_ROWS, header=STD_HEADER), absent=("waist_size", *BP_KEYS)),
        _case(
            "소수점 분리 '81'+'.5'",
            _pdf(pieces={"허리": ((0, 0, "81"), (18, 0, ".5"))}),
            waist_size=ItemResult(EX.EXTRACTED, Decimal("81.5")),
        ),
        _case(
            "소수점 분리 '81.'+'5'",
            _pdf(pieces={"허리": ((0, 0, "81."), (27, 0, "5"))}),
            waist_size=ItemResult(EX.EXTRACTED, Decimal("81.5")),
        ),
        _case("혈압 세 객체", _pdf(pieces={"혈압": ((0, 0, "118"), (36, 0, "/"), (54, 0, "76"))})),
        _case("검진일 뒤 숫자 분리(공백)", _date_with_digit(420)),
        _case("혈압 값·참고치가 라벨보다 5pt 아래", _bp_row(-5)),
        _case("혈압 값·참고치가 라벨보다 5pt 위", _bp_row(5)),
        _case("혈압 값·참고치가 라벨보다 8pt 아래", _bp_row(-8)),
    )


@cache
def _adversarial_cases() -> tuple[Case, ...]:
    reversed_header = ((300, "참고치"), (420, "결과"))
    return (
        _case(
            "P-06e 기호 없는 참고치",
            _pdf(_with("저밀도", None, "130")),
            hold=["ldl_cholesterol"],
            risk=["ldl_cholesterol"],
            no_value=["ldl_cholesterol"],
        ),
        _case(
            "P-06e 기호 없는 참고치(머리글 있음)",
            _pdf(_with("저밀도", None, "130"), header=STD_HEADER),
            hold=["ldl_cholesterol"],
            risk=["ldl_cholesterol"],
            no_value=["ldl_cholesterol"],
        ),
        _case("P-02b 스트림 역순", build_checkup_pdf(value_first=True), hold=ITEMS, risk=ITEMS),
        _case(
            # 기대값 이력: 최초 hold=COLUMN_KEYS(혈압 추출 기대) → 6-1 보완 3차에서 승인된 혈압 안전 정책
            # (결과 열을 신뢰할 수 없으면 혈압 보류)에 따라 혈압 보류 추가. truth(문서의 실제 혈압 값)는 그대로 둔다
            "참고치 열 없음",
            build_checkup_pdf([Row(r.label, r.value, None) for r in default_rows()]),
            hold=(*COLUMN_KEYS, *BP_KEYS),
        ),
        _case(
            "열 간격 좁음·값과 참고치 붙음",
            _pdf(ref_x=310),
            hold=(*COLUMN_KEYS, *BP_KEYS),
            risk=(*COLUMN_KEYS, *BP_KEYS),
        ),
        _case(
            # 짝수 행 값이 x=370으로 밀린 이 합성 배치에서는 혈압 값·참고치(x=420)가 '76120/80'으로 결합됨을 관찰했다.
            # 기대값 이력: 최초 hold=TG만(혈압은 추출 기대) → 실행 후 혈압 결합을 확인하고 혈압 보류·위험으로 수정(보고서 참고)
            "일부 행 어긋남",
            _pdf(value_x=lambda i, _t: 300 if i % 2 else 370),
            hold=("tg_status", *BP_KEYS),
            risk=("tg_status", *BP_KEYS),
        ),
        _case(
            # 기대값 이력: 최초 hold=COLUMN_KEYS(혈압 추출 기대) → 6-1 보완 3차에서 승인된 혈압 안전 정책에 따라 혈압 보류 추가.
            # truth(문서의 실제 혈압 값)는 그대로 둔다
            "결과 열 흩어짐",
            _pdf(value_x=lambda i, _t: (230, 250, 260, 300, 330, 360, 270, 390)[i], ref_x=450),
            hold=(*COLUMN_KEYS, *BP_KEYS),
        ),
        # 기대값 이력(아래 머리글 사례 4건 공통): 최초 hold=COLUMN_KEYS(혈압 추출 기대) → 6-1 보완 4차에서 승인된 안전 정책
        # (혈압에도 열 항목과 같은 머리글 검증 적용)에 따라 혈압 보류 추가. truth(문서의 실제 혈압 값)는 그대로 둔다
        _case("머리글 역순", _pdf(header=reversed_header), hold=(*COLUMN_KEYS, *BP_KEYS)),
        _case(
            "표 역배치(참고치 열이 왼쪽)",
            _pdf(value_x=420, ref_x=300, header=reversed_header),
            hold=(*COLUMN_KEYS, *BP_KEYS),
            risk=(*COLUMN_KEYS, *BP_KEYS),
        ),
        _case("머리글 '결과'만", _pdf(header=((300, "결과"),)), hold=(*COLUMN_KEYS, *BP_KEYS)),
        _case(
            "머리글 중복(나란히 놓인 표)",
            _pdf(header=(*STD_HEADER, (480, "결과"), (540, "참고치"))),
            hold=(*COLUMN_KEYS, *BP_KEYS),
        ),
        _case("머리글 위치 불일치", _pdf(header=((150, "결과"), (220, "참고치"))), hold=(*COLUMN_KEYS, *BP_KEYS)),
        _case("다른 표 혼입(머리글로 분리)", _pdf(header=STD_HEADER, extra=OTHER_TABLE)),
        _case(
            "머리글 없음·표본 2행",
            _pdf(TWO_ROWS),
            hold=["ldl_cholesterol", "tg_status"],
            absent=("waist_size", *BP_KEYS),
        ),
        _case(
            "결과값 누락(머리글 있음)",
            _pdf(_with("저밀도", None, "130 미만"), header=STD_HEADER),
            absent=["ldl_cholesterol"],
        ),
        _case(
            "숫자 중간 분리 '1'+'28'",
            _pdf(pieces={"저밀도": ((0, 0, "1"), (9, 0, "28"))}),
            hold=["ldl_cholesterol"],
            risk=["ldl_cholesterol"],
            ambiguous=["ldl_cholesterol"],
        ),
        _case(
            "결과 칸 두 값",
            _pdf(pieces={"저밀도": ((0, 0, "128"), (40, 0, "130"))}),
            hold=["ldl_cholesterol"],
            risk=["ldl_cholesterol"],
            ambiguous=["ldl_cholesterol"],
        ),
        _case(
            "소수 조각이 멂",
            _pdf(pieces={"허리": ((0, 0, "81"), (45, 0, ".5"))}),
            hold=["waist_size"],
            risk=["waist_size"],
            ambiguous=["waist_size"],
        ),
        _case(
            "소수 조각 기준선 다름",
            _pdf(pieces={"허리": ((0, 0, "81"), (18, 1.5, ".5"))}),
            hold=["waist_size"],
            risk=["waist_size"],
            ambiguous=["waist_size"],
        ),
        _case("혈압+기호 없는 참고치 결합", _bp_glued("80"), hold=BP_KEYS, risk=BP_KEYS),
        _case("혈압+'120 미만' 결합", _bp_glued("120 미만"), hold=BP_KEYS, risk=BP_KEYS),
        _case("혈압+범위 참고치 결합", _bp_glued("90~120"), hold=BP_KEYS, risk=BP_KEYS),
        _case("혈압+'120/80 미만' 결합", _bp_glued("120/80 미만"), hold=BP_KEYS, risk=BP_KEYS),
        _case(
            "혈압 앞 숫자 결합",
            _pdf(pieces={"혈압": ((-9, 0, "2"), (0, 0, "118 / 76"))}),
            hold=BP_KEYS,
            risk=BP_KEYS,
        ),
        _case(
            "검진일 뒤 숫자 결합", _pdf(extra=[TextRun(340, 760, "1")]), hold=["checkup_date"], risk=["checkup_date"]
        ),
        # 실행 전 확정: 두 방식 모두 결합된 입력 → 검진일 보류. 변경 전 규칙도 정답 날짜를 냈을 입력이라 위험 항목으로 두지 않는다
        _case("검진일 바로 뒤 숫자 결합(두 방식 모두)", _date_with_digit(340), hold=["checkup_date"]),
        # 6-1 보완 3차 추가(실행 전 확정)
        _case(
            "혈압 결과 빈 칸+참고치 '120/80'",
            _bp_row(0, value=None, reference="120/80"),
            hold=BP_KEYS,
            risk=BP_KEYS,
            no_value=BP_KEYS,
        ),
        _case(
            "혈압 결과 빈 칸+참고치 '120/80'(5pt 아래)",
            _bp_row(-5, value=None, reference="120/80"),
            hold=BP_KEYS,
            risk=BP_KEYS,
            no_value=BP_KEYS,
        ),
        _case("혈압 값이 라벨보다 15pt 아래(행 연관 불명)", _bp_row(-15), hold=BP_KEYS),
        _case(
            # 테스트 설계 오류 기록: 실행 전 기대값이 다른 행 참고치를 모두 뺀 입력의 기존 열 정책 영향(허리둘레·LDL-C·TG
            # COLUMN_UNRESOLVED 보류)을 누락했다 → 실행 후 승인을 받아 해당 3항목 보류 기대를 추가.
            # truth: 혈압은 결과 칸이 비어 있으므로 값 없음(no_value), 나머지 3항목은 문서의 실제 값을 그대로 둔다
            "혈압 참고치 '120/80'만+결과 열 추정 불가",
            _bp_reference_without_columns(),
            hold=(*COLUMN_KEYS, *BP_KEYS),
            risk=BP_KEYS,
            no_value=BP_KEYS,
        ),
        # 6-1 보완 4차 추가(실행 전 확정)
        _case("혈압 결과 칸에 같은 값 두 번", _bp_second_value("118 / 76"), hold=BP_KEYS),
        _case(
            "혈압 결과 칸에 서로 다른 값",
            _bp_second_value("130 / 85"),
            hold=BP_KEYS,
            risk=BP_KEYS,
            ambiguous=BP_KEYS,
        ),
    )


@dataclass
class Tally:
    """지표의 분자·분모. 항목 단위(사례 수 × 6)로 센다."""

    items: int = 0  # 전체 항목
    correct: int = 0  # 기대 동작과 정확히 일치
    wrong: int = 0  # 값·상태를 돌려줬는데 기대와 다름(not_found 아님) = 오추출
    extract: int = 0  # 값이 기대된 항목
    needless_hold: int = 0  # 값이 기대됐는데 not_found
    hold: int = 0  # 보류가 기대된 항목
    proper_hold: int = 0  # 보류가 기대됐고 보류함
    risk: int = 0  # 위험 항목
    risk_accepted: int = 0  # 위험 항목인데 잘못된 값을 받아들임
    # 값 회수율·값 반환 정밀도. 평가 대상 '값' = 검진일·수치(허리둘레·혈압·LDL-C)·TG 상태(UNDER/OVER_400)
    # 기대 동작이 아니라 문서의 실제 값 기준이며, 보류는 '놓침'으로 센다. 비해당·미실시 상태는 값에서 제외한다
    value_truth: int = 0  # 문서에 실제 값이 있는 항목
    value_recovered: int = 0  # 그중 실제 값과 같은 값을 돌려준 항목
    value_returned: int = 0  # 파서가 수치를 돌려준(extracted) 항목
    value_returned_correct: int = 0  # 그중 실제 값과 같은 항목


def _is_value(result: ItemResult | None) -> bool:
    return result is not None and result.status == EX.EXTRACTED


def tally(cases: Sequence[Case]) -> Tally:
    t = Tally()
    for case in cases:
        actual = _parse(case.raw, case.password).items
        for key in ITEMS:
            got, want, kind, truth = actual[key], case.expected[key], case.kind(key), case.truth[key]
            held = got.status == EX.NOT_FOUND
            wrong = not held and got != want
            if _is_value(truth):
                t.value_truth += 1
                t.value_recovered += got == truth
            if _is_value(got):
                t.value_returned += 1
                t.value_returned_correct += got == truth
            t.items += 1
            t.correct += got == want
            t.wrong += wrong
            if kind == "extract":
                t.extract += 1
                t.needless_hold += held
            elif kind == "hold":
                t.hold += 1
                t.proper_hold += got == want
            if key in case.risk:
                t.risk += 1
                t.risk_accepted += wrong
    return t


def _mismatches(cases: Sequence[Case]) -> list[str]:
    out = []
    for case in cases:
        actual = _parse(case.raw, case.password).items
        out += [f"{case.name}:{k}" for k in ITEMS if actual[k] != case.expected[k]]
    return out


def _planned_recovery(cases: Sequence[Case]) -> int:
    """사례표만으로 정해지는 기대 회수 수: 실제 수치가 있고, 추출이 기대되며, 기대값이 실제 값과 같은 항목."""
    return sum(
        _is_value(case.truth[k]) and case.kind(k) == "extract" and case.expected[k] == case.truth[k]
        for case in cases
        for k in ITEMS
    )


def test_normal_cases_meet_expectations() -> None:
    cases = _normal_cases()
    assert _mismatches(cases) == []
    t = tally(cases)
    assert (t.wrong, t.needless_hold, t.correct) == (0, 0, t.items)
    assert t.value_recovered == t.value_truth and t.value_returned_correct == t.value_returned


def test_adversarial_cases_meet_expectations() -> None:
    cases = _adversarial_cases()
    assert _mismatches(cases) == []
    t = tally(cases)
    assert (t.wrong, t.risk_accepted, t.needless_hold) == (0, 0, 0)
    assert t.proper_hold == t.hold and t.correct == t.items
    # 돌려준 수치는 모두 실제 값과 같아야 하고, 회수 수는 사례표의 기대(보류 항목 = 놓침)와 같아야 한다
    assert t.value_returned_correct == t.value_returned
    assert t.value_recovered == _planned_recovery(cases)


def test_case_tables_are_well_formed() -> None:
    for case in (*_normal_cases(), *_adversarial_cases()):
        assert set(case.expected) == set(ITEMS) and set(case.truth) == set(ITEMS), case.name
        assert case.hold <= set(ITEMS) and case.risk <= set(ITEMS), case.name
        # 위험 항목은 보류가 기대되거나 정답 값을 돌려줘야 한다(그 밖의 값은 모두 오수용)
        assert all(case.kind(k) in ("hold", "extract") for k in case.risk), case.name
