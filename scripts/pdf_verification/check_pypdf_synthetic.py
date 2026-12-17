"""pypdf 합성 PDF 기술 검증 (3단계, Issue #217).

- 입력은 app/tests/assessment_apis/synthetic_pdf.py가 만든 가상 PDF뿐이다. 실제 결과지는 다루지 않는다.
- DB·.env 없이 실행된다. 출력은 사례별 판정, 예외 유형명, 처리 시간, 암호화 메타데이터(합성 PDF)만 남긴다.
- 매핑 규칙은 PoC 문서(§3.3) 패턴과 D4·D5 결정을 검증용으로 옮긴 것이며 서비스 파서가 아니다.
  P-06e-svc만 신규 서비스 파서(app/services/checkup_pdf_parser.py)를 직접 호출해 같은 입력의 처리를 따로 확인한다.
- 판정: PASS / FAIL / KNOWN_LIMITATION(알려진 한계가 예상대로 재현) / XPASS(알려진 한계가 재현되지 않음) / INFO.
  종료 코드는 FAIL·XPASS·로그 노출이 있을 때만 1이다.

실행(저장소 최상위에서): uv run --no-sync --no-cache python -m scripts.pdf_verification.check_pypdf_synthetic
"""

import builtins
import logging
import os
import re
import statistics
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from importlib.metadata import metadata, version
from io import BytesIO
from typing import Any

from pypdf import PasswordType, PdfReader

from app.services.checkup_pdf_parser import HoldReason, parse_checkup_pdf
from app.tests.assessment_apis.synthetic_pdf import (
    Row,
    TextRun,
    build_checkup_pdf,
    build_pdf,
    default_rows,
    encrypt_pdf,
    table_runs,
)

PASSWORD = "synthetic-pw-1234"  # 합성 PDF 전용 가상 비밀번호

NUMBER = r"\d+(?:\.\d+)?"
# 6-1 보완: '/'도 막는다. 합성 PDF(P-06f)에서 값·참고치 객체가 가까울 때 pypdf가 '76' + '120/80 미만'을
# '76120/80 미만'으로 이어 붙여 plain·layout이 같은 오값을 내는 경우를 관찰했다. 서비스 파서와 같은 규칙.
SAFE_NUMBER = rf"{NUMBER}(?![\d.])(?!\s*(?:미만|이상|이하|초과|~|–|-|/))"
SAFE_VALUE = rf"({SAFE_NUMBER}|비해당|미실시)"
# 라벨 정의는 이 한 곳에만 둔다. 매핑(PATTERNS)과 좌표 분석·열 추출이 같은 정의를 쓴다.
# LDL-C: 실제 결과지 표기 '콜레스트롤'과 표준 표기 '콜레스테롤'을 모두 받는다. 공백·줄바꿈은 normalize 뒤 \s*가 흡수한다.
# '저밀도' 접두를 필수로 두어 고밀도·총콜레스테롤 행을 잡지 않는다. 글자 사이 공백(예: '저 밀 도')은 받지 않는다.
LABEL_PATTERNS = {
    "checkup_date": r"검진일",
    "waist_size": r"허리둘레\(cm\)",
    "blood_pressure": r"\(수축기/이완기\)",
    "ldl_cholesterol": r"저밀도\s*콜레스(?:테|트)롤\s*\(\s*mg\s*/\s*dL\s*\)",
    "tg": r"중성지방\(mg/dL\)",
}
PATTERNS = {
    # 6-1 보완: 날짜 바로 뒤에 숫자가 붙으면(다른 객체와 결합 의심) 잡지 않는다(P-18b). 서비스 파서와 같은 규칙.
    "checkup_date": rf"{LABEL_PATTERNS['checkup_date']}\s*(\d{{4}}\.\d{{2}}\.\d{{2}})(?!\d)",
    "waist_size": rf"{LABEL_PATTERNS['waist_size']}\s*{SAFE_VALUE}",
    # PoC 대비 보완: 이완기 값에 참고치 방어를 적용해 '120/80 미만' 같은 참고치 쌍을 값으로 잡지 않는다(P-06d).
    "blood_pressure": rf"{LABEL_PATTERNS['blood_pressure']}\s*({NUMBER})\s*/\s*({SAFE_NUMBER})",
    "ldl_cholesterol": rf"{LABEL_PATTERNS['ldl_cholesterol']}\s*{SAFE_VALUE}",
    "tg": rf"{LABEL_PATTERNS['tg']}\s*{SAFE_VALUE}",
}
VALUE_TOKEN = re.compile(rf"{NUMBER}|비해당|미실시")  # 결과 칸 토큰(전체 일치)
REF_TOKEN = re.compile(r"\d[\d.\s/]*(?:미만|이상|이하|초과)|\d\s*[~–-]\s*\d")  # 참고치 칸 토큰(부분 일치)
LINE_TOLERANCE = 2.0  # 같은 줄로 볼 y 좌표 차이(pt). 실제 구조 확인 전의 가정값
# 출력·로그 점검용 민감 표식: 합성 PDF의 라벨 일부와 비밀번호
SENSITIVE_MARKERS = ("저밀도", "콜레스트롤", "중성지방", "허리둘레", "검진일", PASSWORD)


class PasswordRequiredError(Exception):
    pass


class InvalidPasswordError(Exception):
    pass


# ---------------------------------------------------------------- 추출·매핑 (검증용)


def open_reader(raw: bytes, password: str | None) -> PdfReader:
    reader = PdfReader(BytesIO(raw))
    if reader.is_encrypted:
        if password:
            if reader.decrypt(password) == PasswordType.NOT_DECRYPTED:
                raise InvalidPasswordError
        elif reader.decrypt("") == PasswordType.NOT_DECRYPTED:  # 소유자 비밀번호만 걸린 PDF는 빈 값으로 열린다
            raise PasswordRequiredError
    return reader


def extract_text(raw: bytes, password: str | None = None, mode: str = "plain") -> str:
    reader = open_reader(raw, password)
    return "\n".join(page.extract_text(extraction_mode=mode) or "" for page in reader.pages)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _number_status(token: str) -> tuple[str, int | None]:
    """D4·D5: 소수부가 0이면 정수 변환, 그 외 소수는 invalid_value(반올림 없음)."""
    if token == "비해당":
        return "not_applicable", None
    if token == "미실시":
        return "not_performed", None
    whole, _, frac = token.partition(".")
    if frac and set(frac) != {"0"}:
        return "invalid_value", None
    return "extracted", int(whole)


def _waist_status(token: str) -> tuple[str, Decimal | None]:
    """허리둘레: 요구사항 §3.6·ERD decimal(4,1)에 따라 소수 첫째 자리까지 그대로, 그 이상은 invalid_value(반올림 없음).

    D4(.0만 정수 변환)는 LDL-C 규칙이므로 허리둘레에 적용하지 않는다. 범위 검증은 저장 단계(NFR-103) 책임이다.
    """
    if token in ("비해당", "미실시"):
        return _number_status(token)[0], None
    if re.fullmatch(r"\d+(?:\.\d)?", token):
        return "extracted", Decimal(token)
    return "invalid_value", None


def _item_status(key: str, token: str) -> tuple[str, Any]:
    return _waist_status(token) if key == "waist_size" else _number_status(token)


def _tg_status(token: str | None) -> tuple[str, str]:
    """TG는 수치를 남기지 않고 상태만. 확인할 수 없으면 UNKNOWN이며 원인은 추출 상태에 남긴다."""
    if token is None:
        return "not_found", "UNKNOWN"
    if token in ("비해당", "미실시"):
        return _number_status(token)[0], "UNKNOWN"
    return "extracted", "UNDER_400" if float(token) < 400 else "OVER_400"


def map_items(raw_text: str) -> dict[str, tuple[str, Any]]:
    """6개 항목의 (추출 상태, 값). TG는 수치를 남기지 않고 tg_status만 돌려준다."""
    text = normalize(raw_text)
    result: dict[str, tuple[str, Any]] = {}

    m = re.search(PATTERNS["checkup_date"], text)
    if m is None:
        result["checkup_date"] = ("not_found", None)
    else:
        try:
            result["checkup_date"] = ("extracted", datetime.strptime(m.group(1), "%Y.%m.%d").date())
        except ValueError:
            result["checkup_date"] = ("invalid_value", None)

    for key in ("waist_size", "ldl_cholesterol"):
        m = re.search(PATTERNS[key], text)
        result[key] = _item_status(key, m.group(1)) if m else ("not_found", None)

    m = re.search(PATTERNS["blood_pressure"], text)
    result["pressure_systolic"] = _number_status(m.group(1)) if m else ("not_found", None)
    result["pressure_diastolic"] = _number_status(m.group(2)) if m else ("not_found", None)

    m = re.search(PATTERNS["tg"], text)
    result["tg_status"] = _tg_status(m.group(1) if m else None)
    return result


# ---------------------------------------------------------------- 좌표 기반 열 추출 (실험용 column 방식, 채택은 D6)

Piece = tuple[int, float, float, str]  # (페이지, x, y, 텍스트). 텍스트는 분류에만 쓰고 출력하지 않는다
COLUMN_ITEMS = {"waist_size": "waist_size", "ldl_cholesterol": "ldl_cholesterol", "tg": "tg_status"}
COLUMN_UNRESOLVED = "열 구분 불가"


def collect_pieces(reader: PdfReader) -> list[Piece]:
    pieces: list[Piece] = []
    for page_no, page in enumerate(reader.pages):

        def visitor(
            text: str, cm: list[float], tm: list[float], _font: Any, _size: Any, page_no: int = page_no
        ) -> None:
            if text and text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                pieces.append((page_no, x, y, text))

        page.extract_text(visitor_text=visitor)
    return pieces


def group_lines(pieces: list[Piece]) -> list[list[Piece]]:
    """같은 페이지에서 y 차이가 LINE_TOLERANCE 이내인 조각을 한 줄로 묶고 x 순으로 정렬한다."""
    lines: list[tuple[int, float, list[Piece]]] = []
    for piece in pieces:
        for page_no, y, items in lines:
            if page_no == piece[0] and abs(y - piece[2]) <= LINE_TOLERANCE:
                items.append(piece)
                break
        else:
            lines.append((piece[0], piece[2], [piece]))
    return [sorted(items, key=lambda p: p[1]) for _, _, items in lines]


def find_label(line: list[Piece], pattern: str) -> tuple[int, int, str] | None:
    """줄 안에서 라벨이 걸친 조각 범위(start, end)와 끝 조각에서 라벨 뒤에 붙은 나머지 문자열."""
    joined, spans = "", []
    for piece in line:
        spans.append((len(joined), len(joined) + len(piece[3])))
        joined += piece[3]
    m = re.search(pattern, joined)
    if m is None:
        return None
    start = next(i for i, (s, e) in enumerate(spans) if s <= m.start() < e)
    end = next(i for i, (s, e) in enumerate(spans) if s < m.end() <= e)
    return start, end, joined[m.end() : spans[end][1]].strip()


def estimate_columns(lines: list[list[Piece]]) -> tuple[float, float] | None:
    """문서 안에서 결과 열·참고치 열의 x를 추정한다. 절대 좌표를 고정하지 않는다.

    참고치 열 = 참고치 기호·범위 토큰 x의 중앙값, 결과 열 = 그 행에서 참고치 왼쪽 결과 토큰 x의 중앙값.
    참고치 토큰이 2개 미만이거나 결과 열이 참고치 열보다 왼쪽이 아니면 추정하지 않는다(None).
    """
    ref_xs: list[float] = []
    res_xs: list[float] = []
    for line in lines:
        ref_idx = next((i for i, p in enumerate(line) if REF_TOKEN.search(p[3])), None)
        if ref_idx is None:
            continue
        ref_xs.append(line[ref_idx][1])
        res_xs += [p[1] for p in line[:ref_idx] if VALUE_TOKEN.fullmatch(p[3].strip())]
    if len(ref_xs) < 2 or not res_xs:
        return None
    x_res, x_ref = statistics.median(res_xs), statistics.median(ref_xs)
    return (x_res, x_ref) if x_res < x_ref else None


def _column_token(
    lines: list[list[Piece]], pattern: str, columns: tuple[float, float] | None
) -> tuple[str | None, str]:
    """(결과 토큰, fail-closed 원인). 결과를 확실히 식별할 수 없으면 토큰 없이 원인만 돌려준다."""
    for line in lines:
        found = find_label(line, pattern)
        if found is None:
            continue
        _, end, rest = found
        if columns is None or rest:  # 열을 모르거나 라벨과 값이 한 텍스트 객체에 붙어 있음
            return None, COLUMN_UNRESOLVED
        boundary = (columns[0] + columns[1]) / 2
        left = [p[3].strip() for p in line[end + 1 :] if p[1] < boundary]
        if not left:  # 결과 칸이 비어 있음(참고치만 있는 경우 포함) → 참고치를 결과로 쓰지 않는다
            return None, ""
        if len(left) > 1 or not VALUE_TOKEN.fullmatch(left[0]):
            return None, COLUMN_UNRESOLVED
        return left[0], ""
    return None, ""


def map_items_column(
    reader: PdfReader, plain_text: str
) -> tuple[dict[str, tuple[str, Any]], dict[str, str], tuple[float, float] | None]:
    """허리둘레·LDL-C·TG는 좌표 열로, 검진일·혈압은 plain 텍스트 규칙으로 판정한다.

    돌려주는 값: (6개 항목 결과, 항목별 fail-closed 원인, 추정한 (결과 열 x, 참고치 열 x)).
    """
    result = map_items(plain_text)
    lines = group_lines(collect_pieces(reader))
    columns = estimate_columns(lines)
    reasons: dict[str, str] = {}
    for label_key, item in COLUMN_ITEMS.items():
        token, reason = _column_token(lines, LABEL_PATTERNS[label_key], columns)
        if reason:
            reasons[item] = reason
        if item == "tg_status":
            result[item] = _tg_status(token)
        else:
            result[item] = _item_status(item, token) if token is not None else ("not_found", None)
    return result, reasons, columns


EXPECTED_DEFAULT = {
    "checkup_date": ("extracted", datetime(2025, 3, 14).date()),
    "waist_size": ("extracted", 78),
    "pressure_systolic": ("extracted", 118),
    "pressure_diastolic": ("extracted", 76),
    "ldl_cholesterol": ("extracted", 128),
    "tg_status": ("extracted", "UNDER_400"),
}


def diff_keys(actual: dict[str, tuple[str, Any]], expected: dict[str, tuple[str, Any]]) -> list[str]:
    """불일치 항목명만 돌려준다(값은 출력하지 않음)."""
    return [k for k, v in expected.items() if actual.get(k) != v]


# ---------------------------------------------------------------- 실행 틀


@dataclass
class Outcome:
    case_id: str
    title: str
    verdict: str  # PASS / FAIL / KNOWN_LIMITATION(알려진 한계 재현) / XPASS(알려진 한계 미재현) / INFO
    note: str = ""


RESULTS: list[Outcome] = []
CASES: list[tuple[str, str, Callable[[], tuple[str, str]]]] = []


def case(case_id: str, title: str) -> Callable[[Callable[[], tuple[str, str]]], Callable[[], tuple[str, str]]]:
    def register(fn: Callable[[], tuple[str, str]]) -> Callable[[], tuple[str, str]]:
        CASES.append((case_id, title, fn))
        return fn

    return register


def verdict(ok: bool, note: str = "") -> tuple[str, str]:
    return ("PASS" if ok else "FAIL", note)


def check_rows(rows: list[Row], expected: dict[str, tuple[str, Any]], **build: Any) -> tuple[str, str]:
    actual = map_items(extract_text(build_checkup_pdf(rows, **build)))
    bad = diff_keys(actual, expected)
    return verdict(not bad, f"불일치 항목: {', '.join(bad)}" if bad else "")


# ---------------------------------------------------------------- 사례


@case("P-01a", "비암호화 PDF, 6개 항목(TG 상태 포함)")
def p01a() -> tuple[str, str]:
    return check_rows(default_rows(), EXPECTED_DEFAULT)


@case("P-01b", "TG 399 → UNDER_400")
def p01b() -> tuple[str, str]:
    return check_rows(default_rows(tg="399"), EXPECTED_DEFAULT | {"tg_status": ("extracted", "UNDER_400")})


@case("P-01c", "TG 400 → OVER_400")
def p01c() -> tuple[str, str]:
    return check_rows(default_rows(tg="400"), EXPECTED_DEFAULT | {"tg_status": ("extracted", "OVER_400")})


@case("P-02a", "표 형태(라벨·값·참고치 별도 객체, 스트림 순서 = 화면 순서) — plain·layout 모두")
def p02a() -> tuple[str, str]:
    raw = build_checkup_pdf()
    bad = {mode: diff_keys(map_items(extract_text(raw, mode=mode)), EXPECTED_DEFAULT) for mode in ("plain", "layout")}
    return verdict(not any(bad.values()), "; ".join(f"{m} 불일치 {len(b)}/6" for m, b in bad.items()))


@case("P-02b", "스트림 순서 역전(값이 라벨보다 먼저 기록) — plain / layout 모드")
def p02b() -> tuple[str, str]:
    raw = build_checkup_pdf(value_first=True)
    plain_bad = diff_keys(map_items(extract_text(raw, mode="plain")), EXPECTED_DEFAULT)
    layout_bad = diff_keys(map_items(extract_text(raw, mode="layout")), EXPECTED_DEFAULT)
    note = f"plain 불일치 {len(plain_bad)}/6, layout 불일치 {len(layout_bad)}/6"
    return ("INFO", note)


def _password_suite(algorithm: str) -> tuple[str, str]:
    raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, algorithm)
    checks: dict[str, bool] = {}
    checks["암호화 감지"] = PdfReader(BytesIO(raw)).is_encrypted
    try:
        extract_text(raw, None)
        checks["미입력 차단"] = False
    except PasswordRequiredError:
        checks["미입력 차단"] = True
    try:
        extract_text(raw, "wrong-password")
        checks["오입력 차단"] = False
    except InvalidPasswordError:
        checks["오입력 차단"] = True
    checks["정상 복호화·6항목"] = not diff_keys(map_items(extract_text(raw, PASSWORD)), EXPECTED_DEFAULT)
    failed = [k for k, ok in checks.items() if not ok]
    return verdict(not failed, f"실패: {', '.join(failed)}" if failed else "4/4")


@case("P-03a", "RC4-128 암호화: 감지·미입력·오입력·정상")
def p03a() -> tuple[str, str]:
    return _password_suite("RC4-128")


@case("P-03b", "AES-128 암호화: 감지·미입력·오입력·정상")
def p03b() -> tuple[str, str]:
    return _password_suite("AES-128")


@case("P-03c", "AES-256 암호화: 감지·미입력·오입력·정상")
def p03c() -> tuple[str, str]:
    return _password_suite("AES-256")


@case("P-04", "비암호화 PDF에 비밀번호 전달 → 무시하고 정상 처리")
def p04() -> tuple[str, str]:
    actual = map_items(extract_text(build_checkup_pdf(), PASSWORD))
    return verdict(not diff_keys(actual, EXPECTED_DEFAULT))


@case("P-05a", "비해당·미실시 구분(값 null, 0 아님)")
def p05a() -> tuple[str, str]:
    rows = default_rows(ldl="비해당", tg="비해당", waist="미실시")
    expected = EXPECTED_DEFAULT | {
        "ldl_cholesterol": ("not_applicable", None),
        "tg_status": ("not_applicable", "UNKNOWN"),
        "waist_size": ("not_performed", None),
    }
    return check_rows(rows, expected)


def _tg_unknown(rows: list[Row], cause: str) -> tuple[str, str]:
    """TG를 확인할 수 없으면 tg_status=UNKNOWN, 추출 상태는 원인을 유지하고 UNDER_400으로 간주하지 않는다(DR-021, IN-032)."""
    status, tg_status = map_items(extract_text(build_checkup_pdf(rows)))["tg_status"]
    ok = status == cause and tg_status == "UNKNOWN"
    return verdict(ok, f"상태 {status}, tg_status {tg_status}")


@case("P-05b", "TG 비해당 → UNKNOWN(원인 not_applicable 유지)")
def p05b() -> tuple[str, str]:
    return _tg_unknown(default_rows(tg="비해당"), "not_applicable")


@case("P-05c", "TG 미실시 → UNKNOWN(원인 not_performed 유지)")
def p05c() -> tuple[str, str]:
    return _tg_unknown(default_rows(tg="미실시"), "not_performed")


@case("P-05d", "TG 값 칸 비어 있음(참고치도 없음) → UNKNOWN(원인 not_found)")
def p05d() -> tuple[str, str]:
    return _tg_unknown(_rows_with("중성지방", None, None), "not_found")


@case("P-05e", "TG 행 자체 없음 → UNKNOWN(원인 not_found)")
def p05e() -> tuple[str, str]:
    return _tg_unknown([r for r in default_rows() if not r.label.startswith("중성지방")], "not_found")


def _rows_with(label_prefix: str, value: str | None, reference: str | None) -> list[Row]:
    return [Row(r.label, value, reference) if r.label.startswith(label_prefix) else r for r in default_rows()]


@case("P-06a", "값 + 참고치(LDL 128 / 130 미만) → 값만 추출")
def p06a() -> tuple[str, str]:
    return check_rows(_rows_with("저밀도", "128", "130 미만"), EXPECTED_DEFAULT)


@case("P-06b", "값 누락 + 참고치만(LDL 130 미만) → not_found")
def p06b() -> tuple[str, str]:
    expected = EXPECTED_DEFAULT | {"ldl_cholesterol": ("not_found", None)}
    return check_rows(_rows_with("저밀도", None, "130 미만"), expected)


@case("P-06c", "값 누락 + 범위 참고치(TG 50~149) → not_found·UNKNOWN")
def p06c() -> tuple[str, str]:
    expected = EXPECTED_DEFAULT | {"tg_status": ("not_found", "UNKNOWN")}
    return check_rows(_rows_with("중성지방", None, "50~149"), expected)


@case("P-06d", "값 누락 + 혈압 참고치만(120/80 미만) → not_found 기대")
def p06d() -> tuple[str, str]:
    rows = _rows_with("혈압", None, "120/80 미만")
    expected = EXPECTED_DEFAULT | {
        "pressure_systolic": ("not_found", None),
        "pressure_diastolic": ("not_found", None),
    }
    return check_rows(rows, expected)


@case("P-06e", "값 누락 + 기호 없는 숫자 참고치(LDL 130) — plain·layout 텍스트 규칙의 알려진 한계")
def p06e() -> tuple[str, str]:
    """텍스트 정규식만으로는 기호 없는 숫자 참고치와 값을 구분할 수 없다(PoC §2.4).

    알려진 한계(기대): plain·layout 모두 LDL-C에서 참고치 숫자를 값으로 읽고(extracted 130), 나머지 5개 항목은 정상.
    - 한계가 두 방식에서 그대로 재현되면 KNOWN_LIMITATION — 종료 코드에 영향 없음
    - 두 방식 모두 올바르게 not_found면 XPASS — 기대를 다시 검토해야 하므로 예상하지 못한 결과(종료 코드 1)
    - 그 밖의 형태로 어긋나면 FAIL(종료 코드 1)
    서비스 파서의 처리는 P-06e-svc에서 별도로 검증한다.
    """
    raw = build_checkup_pdf(_rows_with("저밀도", None, "130"))
    correct = EXPECTED_DEFAULT | {"ldl_cholesterol": ("not_found", None)}
    limitation = EXPECTED_DEFAULT | {"ldl_cholesterol": ("extracted", 130)}
    outcome: dict[str, str] = {}
    for mode in ("plain", "layout"):
        actual = map_items(extract_text(raw, mode=mode))
        if not diff_keys(actual, limitation):
            outcome[mode] = "한계 재현"
        elif not diff_keys(actual, correct):
            outcome[mode] = "정상 처리"
        else:
            outcome[mode] = f"예상 밖(불일치 {', '.join(diff_keys(actual, limitation))})"
    note = ", ".join(f"{m} {o}" for m, o in outcome.items())
    if all(o == "한계 재현" for o in outcome.values()):
        return (
            "KNOWN_LIMITATION",
            f"{note} — 참고치 숫자를 값으로 읽음(텍스트만으로 구분 불가). 서비스 파서는 P-06e-svc",
        )
    if all(o == "정상 처리" for o in outcome.values()):
        return "XPASS", f"{note} — 알려진 한계가 재현되지 않음, 기대 재검토 필요"
    return "FAIL", note


@case("P-06f", "혈압 값·참고치(120/80 미만) 객체가 붙어 '76120/80'으로 결합 → not_found 기대 (plain·layout)")
def p06f() -> tuple[str, str]:
    # 참고치 객체를 값(x=300) 오른쪽 40pt에 둔다. 이 합성 PDF 조건에서 pypdf가 두 객체를 공백 없이 이어 붙임을 관찰했다.
    runs = [TextRun(340, r.y, r.text) if r.text == "120/80 미만" else r for r in table_runs(default_rows())]
    raw = build_pdf([runs])
    expected = EXPECTED_DEFAULT | {
        "pressure_systolic": ("not_found", None),
        "pressure_diastolic": ("not_found", None),
    }
    bad = {mode: diff_keys(map_items(extract_text(raw, mode=mode)), expected) for mode in ("plain", "layout")}
    return verdict(not any(bad.values()), "; ".join(f"{m} 불일치 {len(b)}/6" for m, b in bad.items()))


def _date_with_digit(x: float) -> bytes:
    """콘텐츠 스트림에서 검진일 값 객체 바로 다음에 숫자 '1' 객체를 같은 줄 x 위치에 둔다."""
    runs = table_runs(default_rows())
    i = next(k for k, r in enumerate(runs) if r.text == "2025.03.14")
    return build_pdf([[*runs[: i + 1], TextRun(x, runs[i].y, "1"), *runs[i + 1 :]]])


def _date_case(raw: bytes, precondition: str, expected: dict[str, tuple[str, Any]]) -> tuple[str, str]:
    """precondition: 두 방식의 추출 텍스트에 있어야 하는 입력 조건(결합·분리 여부). 맞지 않으면 사례 자체를 FAIL로 본다."""
    notes, ok = [], True
    for mode in ("plain", "layout"):
        if precondition not in normalize(extract_text(raw, mode=mode)):
            ok = False
            notes.append(f"{mode} 입력 조건 불충족")
            continue
        bad = diff_keys(map_items(extract_text(raw, mode=mode)), expected)
        ok = ok and not bad
        notes.append(f"{mode} 불일치 {len(bad)}/6")
    return verdict(ok, "; ".join(notes))


@case("P-18a", "검진일 결합 거부 회귀: 정상 검진일 → 추출 (plain·layout)")
def p18a() -> tuple[str, str]:
    return _date_case(build_checkup_pdf(), "검진일 2025.03.14", EXPECTED_DEFAULT)


@case("P-18b", "검진일 결합 거부: 날짜 바로 뒤 숫자 객체가 공백 없이 결합 → not_found (plain·layout)")
def p18b() -> tuple[str, str]:
    expected = EXPECTED_DEFAULT | {"checkup_date": ("not_found", None)}
    return _date_case(_date_with_digit(340), "2025.03.141", expected)


@case("P-18c", "검진일 결합 거부 회귀: 날짜 뒤 숫자 객체가 공백으로 분리 → 추출 (plain·layout)")
def p18c() -> tuple[str, str]:
    return _date_case(_date_with_digit(420), "2025.03.14 1", EXPECTED_DEFAULT)


@case("P-07a", "LDL 120.0 → 120 (D4)")
def p07a() -> tuple[str, str]:
    return check_rows(default_rows(ldl="120.0"), EXPECTED_DEFAULT | {"ldl_cholesterol": ("extracted", 120)})


@case("P-07b", "LDL 120.5 → invalid_value (D4)")
def p07b() -> tuple[str, str]:
    return check_rows(default_rows(ldl="120.5"), EXPECTED_DEFAULT | {"ldl_cholesterol": ("invalid_value", None)})


@case("P-07c", "혈압 120.0/80 → 120·80 (D5 기술안)")
def p07c() -> tuple[str, str]:
    expected = EXPECTED_DEFAULT | {"pressure_systolic": ("extracted", 120), "pressure_diastolic": ("extracted", 80)}
    return check_rows(default_rows(blood_pressure="120.0 / 80"), expected)


@case("P-07d", "혈압 120.5/80 → 수축기 invalid_value, 이완기 유지 (D5)")
def p07d() -> tuple[str, str]:
    expected = EXPECTED_DEFAULT | {
        "pressure_systolic": ("invalid_value", None),
        "pressure_diastolic": ("extracted", 80),
    }
    return check_rows(default_rows(blood_pressure="120.5 / 80"), expected)


@case("P-07e", "존재하지 않는 날짜(2025.02.30) → invalid_value")
def p07e() -> tuple[str, str]:
    return check_rows(
        default_rows(checkup_date="2025.02.30"), EXPECTED_DEFAULT | {"checkup_date": ("invalid_value", None)}
    )


LDL_ALT_LABEL = "저밀도 콜레스트롤(mg/dL)"  # 실제 결과지에서 확인된 표기(라벨 문자열만, 값 없음)


def _ldl_rows(label: str = LDL_ALT_LABEL, value: str | None = "128", reference: str | None = "130 미만") -> list[Row]:
    return [Row(label, value, reference) if r.label.startswith("저밀도") else r for r in default_rows()]


def _ldl(raw: bytes) -> tuple[str, Any]:
    return map_items(extract_text(raw))["ldl_cholesterol"]


@case("P-14a", "LDL 라벨 '콜레스트롤' 표기 → 추출")
def p14a() -> tuple[str, str]:
    return check_rows(_ldl_rows(), EXPECTED_DEFAULT)


@case("P-14b", "LDL 라벨 붙여 쓰기·단위 괄호 안 공백('저밀도콜레스트롤 ( mg / dL )') → 추출")
def p14b() -> tuple[str, str]:
    return check_rows(_ldl_rows(label="저밀도콜레스트롤 ( mg / dL )"), EXPECTED_DEFAULT)


@case("P-14c", "LDL 라벨이 두 텍스트 객체·두 줄로 나뉨 → plain 추출")
def p14c() -> tuple[str, str]:
    runs: list[TextRun] = []
    for run in table_runs(_ldl_rows()):
        if run.text == LDL_ALT_LABEL:
            runs += [TextRun(run.x, run.y + 4, "저밀도"), TextRun(run.x, run.y - 6, "콜레스트롤(mg/dL)")]
        else:
            runs.append(run)
    raw = build_pdf([runs])
    layout = map_items(extract_text(raw, mode="layout"))["ldl_cholesterol"]
    return verdict(_ldl(raw) == ("extracted", 128), f"layout 결과 상태 {layout[0]}")


@case("P-14d", "LDL 행 없음·고밀도 행만 있음 → not_found(고밀도를 잡지 않음)")
def p14d() -> tuple[str, str]:
    rows = [r for r in default_rows() if not r.label.startswith("저밀도")]
    return check_rows(rows, EXPECTED_DEFAULT | {"ldl_cholesterol": ("not_found", None)})


@case("P-15", "허리둘레 78 / 81.0 / 81.5 / 81.55 → 78 / 81.0 / 81.5 / invalid_value (§3.6, 반올림 없음)")
def p15() -> tuple[str, str]:
    cases = {
        "78": ("extracted", Decimal("78")),
        "81.0": ("extracted", Decimal("81.0")),
        "81.5": ("extracted", Decimal("81.5")),
        "81.55": ("invalid_value", None),
    }
    bad = []
    for token, expected in cases.items():
        actual = map_items(extract_text(build_checkup_pdf(default_rows(waist=token))))["waist_size"]
        if actual != expected or (actual[1] is not None and not isinstance(actual[1], Decimal)):
            bad.append(f"사례{list(cases).index(token) + 1}")
    return verdict(not bad, f"불일치: {', '.join(bad)}" if bad else "4/4")


@case("P-16", "LDL('콜레스트롤' 표기) 비해당·미실시·값 칸 비어 있음·참고치만 → 상태 구분")
def p16() -> tuple[str, str]:
    cases = [
        (_ldl_rows(value="비해당"), ("not_applicable", None)),
        (_ldl_rows(value="미실시"), ("not_performed", None)),
        (_ldl_rows(value=None, reference=None), ("not_found", None)),
        (_ldl_rows(value=None, reference="130 미만"), ("not_found", None)),
    ]
    bad = [f"사례{i}" for i, (rows, expected) in enumerate(cases, 1) if _ldl(build_checkup_pdf(rows)) != expected]
    return verdict(not bad, f"불일치: {', '.join(bad)}" if bad else "4/4")


def column_items(raw: bytes) -> tuple[dict[str, tuple[str, Any]], dict[str, str]]:
    reader = open_reader(raw, None)
    items, reasons, _ = map_items_column(reader, extract_text(raw, mode="plain"))
    return items, reasons


@case("P-06e-col", "column 방식: 값 누락 + 기호 없는 숫자 참고치(LDL 130) → not_found")
def p06e_col() -> tuple[str, str]:
    items, reasons = column_items(build_checkup_pdf(_rows_with("저밀도", None, "130")))
    bad = diff_keys(items, EXPECTED_DEFAULT | {"ldl_cholesterol": ("not_found", None)})
    return verdict(
        not bad and not reasons,
        f"불일치 항목: {', '.join(bad)}" if bad else "텍스트 방식 P-06e는 KNOWN_LIMITATION 유지",
    )


@case("P-06e-svc", "신규 서비스 파서: P-06e 입력 → LDL-C 보류(not_found, REFERENCE_SUSPECTED), 나머지 5개 정확")
def p06e_svc() -> tuple[str, str]:
    result = parse_checkup_pdf(build_checkup_pdf(_rows_with("저밀도", None, "130")))
    items = {k: (r.status, r.value) for k, r in result.items.items()}
    bad = diff_keys(items, EXPECTED_DEFAULT | {"ldl_cholesterol": ("not_found", None)})
    reasons_ok = result.hold_reasons == {"ldl_cholesterol": HoldReason.REFERENCE_SUSPECTED}
    return verdict(not bad and reasons_ok, f"불일치 항목: {', '.join(bad)}" if bad else f"보류 사유 일치: {reasons_ok}")


@case("P-02b-col", "column 방식: 스트림 순서 역전 → 좌표 판정 3개 항목(허리둘레·LDL-C·TG) 일치")
def p02b_col() -> tuple[str, str]:
    items, _ = column_items(build_checkup_pdf(value_first=True))
    targets = set(COLUMN_ITEMS.values())
    bad = [k for k in diff_keys(items, EXPECTED_DEFAULT) if k in targets]
    inherited = [k for k in diff_keys(items, EXPECTED_DEFAULT) if k not in targets]
    # 검진일·혈압은 column 방식에서도 plain 텍스트 규칙을 쓰므로 P-02b 한계를 그대로 물려받는다(미해결).
    note = f"좌표 3개 불일치 {len(bad)}/3 | plain 승계 항목 불일치 {len(inherited)}/3(검진일·혈압, P-02b 한계)"
    return verdict(not bad, note)


@case("P-06ab-col", "column 방식: 값+참고치 / 참고치만 / 비해당 → 128 / not_found / not_applicable")
def p06ab_col() -> tuple[str, str]:
    cases = [
        (_rows_with("저밀도", "128", "130 미만"), ("extracted", 128)),
        (_rows_with("저밀도", None, "130 미만"), ("not_found", None)),
        (_ldl_rows(value="비해당"), ("not_applicable", None)),
    ]
    bad = [
        f"사례{i}"
        for i, (rows, expected) in enumerate(cases, 1)
        if column_items(build_checkup_pdf(rows))[0]["ldl_cholesterol"] != expected
    ]
    return verdict(not bad, f"불일치: {', '.join(bad)}" if bad else "3/3")


@case("P-17", "column 방식 fail-closed: 참고치 칸이 없는 표 → 열 구분 불가, not_found")
def p17() -> tuple[str, str]:
    rows = [Row(r.label, r.value, None) for r in default_rows()]
    items, reasons = column_items(build_checkup_pdf(rows))
    targets = ("waist_size", "ldl_cholesterol", "tg_status")
    ok = all(reasons.get(k) == COLUMN_UNRESOLVED for k in targets) and all(items[k][0] == "not_found" for k in targets)
    return verdict(ok, f"fail-closed {sum(k in reasons for k in targets)}/3")


def _exception_kind(raw: bytes) -> str:
    try:
        extract_text(raw)
    except Exception as exc:  # 검증 목적: 예외 유형과 메시지 노출 여부만 기록
        leaked = any(marker in str(exc) for marker in SENSITIVE_MARKERS)
        return f"{type(exc).__name__}{' (메시지에 표식 포함)' if leaked else ''}"
    return "예외 없음"


@case("P-08", "손상·비PDF·잘린 PDF·헤더만 → 예외 유형 수집")
def p08() -> tuple[str, str]:
    valid = build_checkup_pdf()
    samples = {
        "비PDF": b"\x89PNG\r\n\x1a\n" + os.urandom(256),
        "임의 바이트": os.urandom(1024),
        "앞 절반만": valid[: len(valid) // 2],
        "헤더만": b"%PDF-1.7\n",
        "xref 손상": valid.replace(b"xref", b"xxxx"),
    }
    kinds = {name: _exception_kind(raw) for name, raw in samples.items()}
    leaked = any("표식 포함" in k for k in kinds.values())
    note = "; ".join(f"{n}: {k}" for n, k in kinds.items())
    return ("FAIL" if leaked else "INFO", note)


@case("P-09", "텍스트 레이어 없는 PDF → 빈 텍스트, 6개 not_found")
def p09() -> tuple[str, str]:
    text = extract_text(build_pdf([[]]))
    statuses = {s for s, _ in map_items(text).values()}
    return verdict(normalize(text) == "" and statuses == {"not_found"})


@case("P-10", "검진일 두 개(2개 회차) → 일치 횟수로 감지")
def p10() -> tuple[str, str]:
    raw = build_pdf([table_runs(default_rows()), table_runs(default_rows(checkup_date="2023.05.02"))])
    count = len(re.findall(PATTERNS["checkup_date"], normalize(extract_text(raw))))
    return verdict(count == 2, f"검진일 일치 {count}회")


@contextmanager
def count_file_writes() -> Iterator[dict[str, int]]:
    """Python 수준 파일 쓰기·임시 파일 호출 횟수. os.open 직접 호출과 C 확장 내부 쓰기는 잡지 못한다."""
    counter = {"open_write": 0, "tempfile": 0}
    orig_open = builtins.open
    names = ("mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile")
    originals = {n: getattr(tempfile, n) for n in names}

    def guarded_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if any(c in mode for c in "wax+"):
            counter["open_write"] += 1
        return orig_open(file, mode, *args, **kwargs)

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        def inner(*args: Any, **kwargs: Any) -> Any:
            counter["tempfile"] += 1
            return fn(*args, **kwargs)

        return inner

    builtins.open = guarded_open
    for n, fn in originals.items():
        setattr(tempfile, n, wrap(fn))
    try:
        yield counter
    finally:
        builtins.open = orig_open
        for n, fn in originals.items():
            setattr(tempfile, n, fn)


@case("P-11", "pypdf 메모리 처리(BytesIO) 중 파일 쓰기·임시 파일 없음 — multipart 업로드 계층 제외")
def p11() -> tuple[str, str]:
    raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, "AES-256")
    extract_text(raw, PASSWORD)  # 지연 import를 먼저 끝낸다
    tmp_dir = tempfile.gettempdir()
    before = set(os.listdir(tmp_dir))
    with count_file_writes() as counter:
        extract_text(raw, PASSWORD)
        extract_text(build_checkup_pdf())
    created = len(set(os.listdir(tmp_dir)) - before)
    ok = counter["open_write"] == 0 and counter["tempfile"] == 0 and created == 0
    return verdict(
        ok, f"쓰기 open {counter['open_write']}, tempfile {counter['tempfile']}, 임시 디렉터리 신규 {created}"
    )


def _timing(raw: bytes, password: str | None, runs: int = 5) -> str:
    start = time.perf_counter()
    extract_text(raw, password)
    first = (time.perf_counter() - start) * 1000
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        extract_text(raw, password)
        samples.append((time.perf_counter() - start) * 1000)
    return f"첫 실행 {first:.1f}ms, 이후 중앙값 {statistics.median(samples):.1f}ms / 최대 {max(samples):.1f}ms"


@case("P-12", "합성 PDF 처리 시간(실제 PDF 성능·10초 제한·작업 중단 검증과 별개)")
def p12() -> tuple[str, str]:
    one = build_checkup_pdf()
    fifty = build_checkup_pdf(pages=50)
    notes = [
        f"1쪽 비암호화: {_timing(one, None)}",
        f"1쪽 AES-256: {_timing(encrypt_pdf(one, PASSWORD), PASSWORD)}",
        f"50쪽 비암호화: {_timing(fifty, None)}",
        f"50쪽 AES-256: {_timing(encrypt_pdf(fifty, PASSWORD), PASSWORD)}",
    ]
    return ("INFO", " | ".join(notes))


@case("P-13", "비밀번호 없이 암호화 메타데이터(/Filter /V /R /Length /CFM) 읽기")
def p13() -> tuple[str, str]:
    found = []
    for algorithm in ("RC4-128", "AES-128", "AES-256"):
        reader = PdfReader(BytesIO(encrypt_pdf(build_checkup_pdf(), PASSWORD, algorithm)))
        enc = reader.trailer["/Encrypt"].get_object()
        cfm = enc.get("/CF", {}).get("/StdCF", {}).get("/CFM")
        found.append(f"{algorithm}: V={enc.get('/V')} R={enc.get('/R')} Length={enc.get('/Length')} CFM={cfm}")
    return ("PASS", " | ".join(found))


# ---------------------------------------------------------------- 실행


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def main() -> int:
    capture = _Capture()
    pypdf_logger = logging.getLogger("pypdf")
    pypdf_logger.addHandler(capture)
    pypdf_logger.setLevel(logging.DEBUG)

    for case_id, title, fn in CASES:
        try:
            v, note = fn()
        except Exception as exc:  # 사례 자체가 깨진 경우 유형명만 기록
            v, note = "FAIL", f"예기치 않은 예외 {type(exc).__name__}"
        RESULTS.append(Outcome(case_id, title, v, note))

    meta = metadata("pypdf")
    print(f"pypdf {version('pypdf')} (License: {meta.get('License-Expression') or meta.get('License')})")
    print(f"cryptography {version('cryptography')}, Python {sys.version.split()[0]}")
    print()
    for r in RESULTS:
        print(f"[{r.verdict:<16}] {r.case_id:<6} {r.title}")
        if r.note:
            print(f"{'':<26}{r.note}")

    leaked_logs = sum(any(m in msg for m in SENSITIVE_MARKERS) for msg in capture.messages)
    print()
    print(f"pypdf 로그 레코드 {len(capture.messages)}건, 민감 표식 포함 {leaked_logs}건")
    counts: dict[str, int] = {}
    for r in RESULTS:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1
    print("요약: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    # 종료 코드: 예상하지 못한 결과(FAIL·XPASS)나 로그 노출이 있으면 1. 알려진 한계가 예상대로 재현된 경우는 0에 영향 없음.
    unexpected = counts.get("FAIL", 0) + counts.get("XPASS", 0)
    print(
        f"예상하지 못한 결과(FAIL·XPASS) {unexpected}건, 알려진 한계 재현(KNOWN_LIMITATION) {counts.get('KNOWN_LIMITATION', 0)}건"
    )
    print("범위: P-12는 합성 PDF 측정값이다. 실제 PDF 처리 시간은 미측정(4단계), 10초 제한·작업 중단은 미검증(6단계).")
    return 1 if unexpected or leaked_logs else 0


if __name__ == "__main__":
    raise SystemExit(main())
