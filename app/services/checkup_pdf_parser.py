"""건강검진 결과지 PDF 파서 (REQ-ASMT-008·009, API 16-1, Issue #217).

- 입력은 메모리의 PDF 바이트와 (선택) 비밀번호뿐이다. 파일·DB·네트워크·설정에 접근하지 않는다.
- 시간 제한·메모리 상한은 호출 측(6-2, spawn 자식 프로세스) 책임이다. 이 모듈은 순수 함수만 둔다.
- 비밀번호는 자르거나 정규화하지 않고 그대로 pypdf에 넘긴다. 규격상 처리는 pypdf가 한다
  (pypdf 7.4.0 `_encryption.py`: R2~R4는 latin-1/UTF-8 → 32바이트 패딩·절단, R5·R6은 SASLprep → UTF-8 → 127바이트).
- pypdf 로그·Python 경고·stdout·stderr는 내용 없이 건수만 센다. pypdf의 SASLprep 실패 경고에는
  비밀번호 문자의 코드값(U+XXXX)이 들어가므로, 기존 핸들러·상위 로거 전파·lastResort 어디로도 내보내지 않는다.
  이 차단은 프로세스 전역 로깅 설정을 잠시 바꾸므로, 요청마다 독립 자식 프로세스(6-2)에서 호출하는 것을 전제로 한다.
- 실패는 고정 오류 코드(CheckupPdfError.code)로만 알린다. 원래 예외를 연결하지 않아 메시지·traceback이 따라가지 않는다.
- 반환값에는 6개 항목의 상태·값, 내부 보류 사유 코드, 차단한 출력 건수만 담는다. 원문 텍스트·TG 수치·좌표는 반환하지 않는다.

혼합 추출 (5단계 결정. 아래 수치 기준은 합성 데이터로 정한 임시 구현값이며 팀 확정 사항이 아니다)
- 검진일·혈압: plain 텍스트와 layout 텍스트의 결과가 같을 때만 채택한다.
  혈압은 추가로 수축기·이완기 숫자가 각각 PDF의 한 텍스트 객체 안에 있어야 한다. 합성 PDF 검증에서 값과 참고치 객체가
  가까이 있을 때 pypdf가 두 방식 모두에서 공백 없이 이어 붙여(예: '76' + '80' → '7680') 같은 오값을 내는 경우를 관찰했고,
  이 경우 교차 검증만으로는 막을 수 없다. 어느 거리에서 결합되는지는 글꼴·배치에 따라 다르므로 거리 기준을 두지 않는다.
  또 읽은 혈압은 혈압 라벨 행(라벨 줄 위아래 BP_ROW_WINDOW 안)의 결과 열에 있어야 한다. 결과값과 참고치는 세로 거리가 아니라
  열(x) 위치로 구분하며, 참고치 열에 있으면 채택하지 않는다(결과 칸이 비고 참고치 '120/80'만 있는 경우 등).
  표의 열을 추정할 수 없으면(결과 열을 신뢰할 수 없으면) 혈압을 추출하지 않고 보류한다.
  머리글이 있으면 아래 열 항목과 같은 머리글 검증을 거치고, 라벨 행의 결과 열에 서로 다른 혈압 값이 둘 이상이면 보류한다.
  혈압이 plain·layout 불일치여도 layout이 '미검출'(다른 값이 아님)이면 _bp_layout_rescue로 한 번 더 판정한다.
  layout 라벨 행 ±1행에 같은 쌍이 유일하게 보이고, C4 구조·의미 근거 검증과 판정 칸 수치 기준 검사를 모두 통과해야 한다.
  값 불일치·한쪽만 불일치는 지금처럼 두 항목 모두 보류한다.
- 허리둘레·LDL-C·TG: 좌표 열(column) 결과와 plain 텍스트 결과가 같을 때만 채택한다. column 실패 시 plain을 쓰지 않는다.
  · 열은 대상 라벨이 있는 페이지·표 영역에서만 추정한다. 표 영역은 라벨 위 가장 가까운 머리글 줄부터 다음 머리글 줄 전까지,
    그리고 라벨 위아래 REGION_HALF_HEIGHT 안으로 제한한다.
  · 머리글('결과'·'참고치' 계열)이 있으면 각 1개, 결과가 참고치보다 왼쪽, 추정한 열 위치와 일치해야 한다. 어기면 보류.
  · 머리글이 없으면 구조 근거가 약하므로 열 표본을 더 요구한다(MIN_COLUMN_SAMPLES_NO_HEADER).
  · 결과 칸 조각은 하나여야 한다. 둘이면 소수점 경계에서 나뉜 같은 기준선·인접 좌표의 조각만 합친다('81' + '.5').
    숫자 중간에서 나뉜 조각('1' + '28')은 서로 다른 값과 구분할 수 없으므로 합치지 않고 보류한다.
- 채택하지 못한 항목은 not_found(값 null)로 두고 내부 사유(hold_reasons)만 남긴다. API 상태값의 의미는 바꾸지 않는다.
  invalid_value는 두 방식이 모두 형식 오류로 읽은 경우에만 쓴다(추출 실패·보류와 구분). 값을 보정·반올림·추측하지 않는다.
- 복수 회차 정황(서로 다른 검진일 2개 이상, 대상 라벨 2회 이상)이면 전체 보류한다(MULTIPLE_CHECKUPS).
  같은 검사값이라는 이유로 같은 회차로 보지 않으며, 텍스트 추출 순서로 검진일과 항목을 잇지 않는다.
  라벨 출현 횟수는 plain·layout 텍스트와 좌표 줄에서 각각 센 뒤 가장 큰 값을 쓴다(여러 방식의 관측을 더하지 않는다).
  서로 다른 검진일은 세 방식에서 읽은 날짜 값의 합집합으로 판단한다(같은 날짜는 한 번만).
  검진일을 찾지 못한 것만으로는 복수 회차로 보지 않는다(나머지 항목 유지, 검진일은 사용자가 직접 입력).
"""

import contextlib
import io
import logging
import math
import re
import statistics
import warnings
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, NamedTuple

from pypdf import PasswordType, PdfReader

from app.models.assessments import TgStatus


class ParseErrorCode(StrEnum):
    INVALID_PDF = "INVALID_PDF"  # 열 수 없음(손상·비PDF)
    PASSWORD_REQUIRED = "PASSWORD_REQUIRED"  # 암호화 PDF인데 비밀번호 없음
    INVALID_PASSWORD = "INVALID_PASSWORD"  # 비밀번호 인증 실패
    UNSUPPORTED_ENCRYPTION = "UNSUPPORTED_ENCRYPTION"  # 복호화 처리 불가
    NO_TEXT_LAYER = "NO_TEXT_LAYER"  # 텍스트 레이어 없음(이미지형·스캔 PDF)
    MULTIPLE_CHECKUPS = "MULTIPLE_CHECKUPS"  # 복수 회차 정황 → 전체 보류
    EXTRACTION_FAILED = "EXTRACTION_FAILED"  # 추출 중 예기치 않은 오류


class CheckupPdfError(Exception):
    """고정 코드만 담는 오류. 원문·비밀번호·원래 예외 메시지를 담지 않는다."""

    def __init__(self, code: ParseErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


class ExtractionStatus(StrEnum):
    """API 16-1 Extraction_status와 같은 값."""

    EXTRACTED = "extracted"
    NOT_APPLICABLE = "not_applicable"
    NOT_PERFORMED = "not_performed"
    NOT_FOUND = "not_found"
    INVALID_VALUE = "invalid_value"


class HoldReason(StrEnum):
    """채택하지 않은 항목의 내부 사유. 응답 상태값에는 드러나지 않는다(not_found)."""

    MODE_MISMATCH = "MODE_MISMATCH"  # 교차 검증 방식 간 결과가 다름
    COLUMN_UNRESOLVED = "COLUMN_UNRESOLVED"  # 결과 열을 신뢰할 수 있게 구분하지 못함
    HEADER_AMBIGUOUS = "HEADER_AMBIGUOUS"  # 머리글 줄에 결과·참고치 머리글이 각 1개가 아님
    HEADER_REVERSED = "HEADER_REVERSED"  # 머리글 순서가 결과 → 참고치가 아님
    HEADER_MISALIGNED = "HEADER_MISALIGNED"  # 머리글 위치가 추정한 열과 맞지 않음
    CELL_AMBIGUOUS = "CELL_AMBIGUOUS"  # 결과 칸에 조각이 여럿이고 안전하게 합칠 수 없음
    REFERENCE_SUSPECTED = "REFERENCE_SUSPECTED"  # 결과 칸은 비었는데 텍스트에서 숫자를 읽음(참고치 의심)
    VALUE_SPANS_OBJECTS = "VALUE_SPANS_OBJECTS"  # 읽은 숫자가 텍스트 객체 경계를 넘음(값·참고치 결합 의심)
    VALUE_NOT_IN_RESULT_CELL = "VALUE_NOT_IN_RESULT_CELL"  # 읽은 값이 라벨 행의 결과 칸에서 확인되지 않음


ITEMS = ("checkup_date", "waist_size", "pressure_systolic", "pressure_diastolic", "ldl_cholesterol", "tg_status")


@dataclass(frozen=True)
class ItemResult:
    status: ExtractionStatus
    value: date | Decimal | int | TgStatus | None = None


@dataclass(frozen=True)
class ParseResult:
    items: dict[str, ItemResult]
    hold_reasons: dict[str, HoldReason] = field(default_factory=dict)
    suppressed_logs: int = 0  # 건수만. pypdf 로그 레코드 + Python 경고 + stdout·stderr 출력(있으면 1)

    @property
    def tg_confirm_recommended(self) -> bool:
        return self.items["tg_status"].value == TgStatus.UNKNOWN

    @property
    def recognized_any(self) -> bool:
        """하나라도 값 또는 비해당·미실시 상태를 확인했는지. 모두 not_found면 인식 실패로 본다."""
        return any(r.status != ExtractionStatus.NOT_FOUND for r in self.items.values())


# ---------------------------------------------------------------- 라벨·값 규칙

NUMBER = r"\d+(?:\.\d+)?"
# 참고치 기호가 붙은 숫자는 값으로 잡지 않는다. '/'도 막는다: 합성 PDF 검증에서 값과 참고치 객체가 가까울 때 pypdf가
# 공백 없이 이어 붙여('76' + '120/80 미만' → '76120/80 미만') plain·layout이 같은 오값을 내는 경우를 관찰했다.
SAFE_NUMBER = rf"{NUMBER}(?![\d.])(?!\s*(?:미만|이상|이하|초과|~|–|-|/))"
SAFE_VALUE = rf"({SAFE_NUMBER}|비해당|미실시)"
# 혈압 전용: 이완기 뒤에 단위(mmHg·mm Hg·㎜Hg, 대소문자 무관)가 끼어 있어도 그 뒤의 참고치 기호를 확인한다
# ('120/80 mmHg 미만' 같은 기준 문구를 측정값으로 읽지 않기 위함). 공통 SAFE_NUMBER·다른 항목 패턴은 그대로 둔다.
BP_UNIT = r"(?i:(?:mm|㎜)\s*hg)"
BP_SAFE_DIASTOLIC = rf"{NUMBER}(?![\d.])(?!\s*(?:{BP_UNIT})?\s*(?:미만|이상|이하|초과|~|–|-|/))"
# 라벨은 단위까지 포함해 맞춘다(단위가 다른 행은 잡지 않는다). LDL-C는 '콜레스테롤'·'콜레스트롤' 두 표기를 받고,
# '저밀도' 접두를 필수로 두어 고밀도·총콜레스테롤 행을 배제한다. 글자 사이 공백은 받지 않는다.
LABEL_PATTERNS = {
    "checkup_date": r"검진일",
    "waist_size": r"허리둘레\(cm\)",
    "blood_pressure": r"\(수축기/이완기\)",
    "ldl_cholesterol": r"저밀도\s*콜레스(?:테|트)롤\s*\(\s*mg\s*/\s*dL\s*\)",
    "tg": r"중성지방\(mg/dL\)",
}
TEXT_PATTERNS = {
    # 날짜 뒤에 숫자가 바로 붙으면(다른 객체와 결합 의심) 잡지 않는다
    "checkup_date": rf"{LABEL_PATTERNS['checkup_date']}\s*(\d{{4}}\.\d{{2}}\.\d{{2}})(?!\d)",
    "waist_size": rf"{LABEL_PATTERNS['waist_size']}\s*{SAFE_VALUE}",
    "blood_pressure": rf"{LABEL_PATTERNS['blood_pressure']}\s*({NUMBER})\s*/\s*({BP_SAFE_DIASTOLIC})",
    "ldl_cholesterol": rf"{LABEL_PATTERNS['ldl_cholesterol']}\s*{SAFE_VALUE}",
    "tg": rf"{LABEL_PATTERNS['tg']}\s*{SAFE_VALUE}",
}
VALUE_TOKEN = re.compile(rf"{NUMBER}|비해당|미실시")  # 결과 칸 토큰(전체 일치)
REF_TOKEN = re.compile(r"\d[\d.\s/]*(?:미만|이상|이하|초과)|\d\s*[~–-]\s*\d")  # 참고치 칸 토큰(부분 일치)
# 머리글 토큰(공백 제거 후 전체 일치). 제목 등 긴 문장 속 '결과'는 잡지 않는다.
HEADER_RESULT = re.compile(r"(?:검사|측정)?결과(?:값|치)?")
HEADER_REFERENCE = re.compile(r"참고(?:치|값|범위|기준)|정상(?:치|범위)|기준(?:치|범위)")
COLUMN_ITEMS = {"waist_size": "waist_size", "ldl_cholesterol": "ldl_cholesterol", "tg": "tg_status"}

# 좌표 기준(임시 구현값, 합성 사례로 정함. 실제 PDF 3건에 맞추지 않았다)
LINE_TOLERANCE = 2.0  # 같은 줄로 볼 y 차이(pt)
REGION_HALF_HEIGHT = 200.0  # 대상 라벨 줄 기준 위아래로 같은 표 영역으로 볼 최대 범위(pt)
MIN_COLUMN_SAMPLES = 2  # 머리글이 확인된 표: 결과 열·참고치 열 각각 필요한 표본 수
MIN_COLUMN_SAMPLES_NO_HEADER = 3  # 머리글이 없는 표: 구조 근거가 약하므로 더 요구한다
MIN_COLUMN_GAP = 20.0  # 결과 열과 참고치 열 사이 최소 간격(pt)
MAX_MAD_RATIO = 0.25  # 각 열 x의 중앙절대편차 ≤ 열 간격 × 이 비율
SPLIT_MAX_DY = 0.5  # 조각 결합: 같은 기준선으로 볼 y 차이(pt)
SPLIT_ADVANCE = (0.3, 1.1)  # 조각 결합: 둘째 조각 시작까지 거리 ÷ (첫 조각 글자 수 × 글자 크기)의 허용 범위
# 혈압 라벨 줄과 같은 행으로 볼 세로 거리(pt). 합성 사례(±5·±8pt 추출, 15pt 보류)로 정한 임시값이다.
# 실제 PDF 3건 진단의 인접 토큰 Δy(±5pt 구간)는 참고만 했고, 결과값·참고치 구분에는 세로 거리를 쓰지 않는다.
BP_ROW_WINDOW = 10.0

_NA = {"비해당": ExtractionStatus.NOT_APPLICABLE, "미실시": ExtractionStatus.NOT_PERFORMED}
_HELD = ItemResult(ExtractionStatus.NOT_FOUND)
_TG_HELD = ItemResult(ExtractionStatus.NOT_FOUND, TgStatus.UNKNOWN)


def _integer_item(token: str) -> ItemResult:
    """LDL-C·혈압 (D4·D5): 소수부가 0이면 정수, 그 밖의 소수는 invalid_value. 반올림·절삭하지 않는다."""
    if token in _NA:
        return ItemResult(_NA[token])
    whole, _, frac = token.partition(".")
    if frac and set(frac) != {"0"}:
        return ItemResult(ExtractionStatus.INVALID_VALUE)
    return ItemResult(ExtractionStatus.EXTRACTED, int(whole))


def _waist_item(token: str) -> ItemResult:
    """허리둘레: 요구사항 §3.6·ERD decimal(4,1) — 소수 첫째 자리까지 그대로, 그 이상은 invalid_value. 범위 검증은 저장 단계."""
    if token in _NA:
        return ItemResult(_NA[token])
    if re.fullmatch(r"\d+(?:\.\d)?", token):
        return ItemResult(ExtractionStatus.EXTRACTED, Decimal(token))
    return ItemResult(ExtractionStatus.INVALID_VALUE)


def _tg_item(token: str | None) -> ItemResult:
    """TG는 상태로만 바꾸고 수치는 남기지 않는다. 확인할 수 없으면 UNKNOWN이며 원인은 추출 상태로 남긴다(DR-021)."""
    if token is None:
        return _TG_HELD
    if token in _NA:
        return ItemResult(_NA[token], TgStatus.UNKNOWN)
    level = TgStatus.UNDER_400 if Decimal(token) < 400 else TgStatus.OVER_400
    return ItemResult(ExtractionStatus.EXTRACTED, level)


def _value_item(key: str, token: str | None) -> ItemResult:
    if key == "tg_status":
        return _tg_item(token)
    if token is None:
        return _HELD
    return _waist_item(token) if key == "waist_size" else _integer_item(token)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _column_item_tokens(flat: str) -> dict[str, str | None]:
    """허리둘레·LDL-C·TG의 plain 원문 토큰(변환 전). column 토큰과 문자열로 비교하는 데만 쓰고 반환하지 않는다."""
    out: dict[str, str | None] = {}
    for label_key, key in COLUMN_ITEMS.items():
        m = re.search(TEXT_PATTERNS[label_key], flat)
        out[key] = m.group(1) if m else None
    return out


def _bp_tokens(flat: str) -> tuple[str, str] | None:
    m = re.search(TEXT_PATTERNS["blood_pressure"], flat)
    return (m.group(1), m.group(2)) if m else None


def _text_items(flat: str) -> dict[str, ItemResult]:
    """한 텍스트 방식(정규화된 전체 텍스트)으로 검진일·혈압을 읽는다. 첫 일치만 쓰며, 반복 여부는 _check_single_checkup이 본다."""
    out: dict[str, ItemResult] = {}
    m = re.search(TEXT_PATTERNS["checkup_date"], flat)
    if m is None:
        out["checkup_date"] = _HELD
    else:
        try:
            out["checkup_date"] = ItemResult(
                ExtractionStatus.EXTRACTED, datetime.strptime(m.group(1), "%Y.%m.%d").date()
            )
        except ValueError:
            out["checkup_date"] = ItemResult(ExtractionStatus.INVALID_VALUE)
    bp = _bp_tokens(flat)
    out["pressure_systolic"] = _integer_item(bp[0]) if bp else _HELD
    out["pressure_diastolic"] = _integer_item(bp[1]) if bp else _HELD
    return out


# ---------------------------------------------------------------- 좌표


class Piece(NamedTuple):
    """한 텍스트 표시 연산(Tj 등)의 결과. 좌표는 페이지 기준 pt, size는 실제 글자 크기."""

    page: int
    x: float
    y: float
    text: str
    size: float


def _collect_pieces(reader: PdfReader) -> list[Piece]:
    pieces: list[Piece] = []
    for page_no, page in enumerate(reader.pages):

        def visitor(text: str, cm: list[float], tm: list[float], _font: Any, size: Any, page_no: int = page_no) -> None:
            if text and text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                scale = math.hypot(tm[0] * cm[0] + tm[1] * cm[2], tm[0] * cm[1] + tm[1] * cm[3])
                pieces.append(Piece(page_no, x, y, text, float(size or 0) * scale))

        page.extract_text(visitor_text=visitor)
    return pieces


def _group_lines(pieces: list[Piece]) -> list[list[Piece]]:
    """같은 페이지에서 y 차이가 LINE_TOLERANCE 이내인 조각을 한 줄로 묶고 x 순으로 정렬한다."""
    lines: list[tuple[int, float, list[Piece]]] = []
    for piece in pieces:
        for page_no, y, items in lines:
            if page_no == piece.page and abs(y - piece.y) <= LINE_TOLERANCE:
                items.append(piece)
                break
        else:
            lines.append((piece.page, piece.y, [piece]))
    return [sorted(items, key=lambda p: p.x) for _, _, items in lines]


def _joined(line: list[Piece]) -> tuple[str, list[tuple[int, int]]]:
    joined, spans = "", []
    for piece in line:
        spans.append((len(joined), len(joined) + len(piece.text)))
        joined += piece.text
    return joined, spans


def _find_label(line: list[Piece], pattern: str) -> tuple[int, str] | None:
    """줄 안에서 라벨이 끝나는 조각 번호와, 그 조각에서 라벨 뒤에 붙은 나머지 문자열."""
    joined, spans = _joined(line)
    m = re.search(pattern, joined)
    if m is None:
        return None
    end = next(i for i, (s, e) in enumerate(spans) if s < m.end() <= e)
    return end, joined[m.end() : spans[end][1]].strip()


def _piece_index(spans: list[tuple[int, int]], start: int, end: int) -> int | None:
    """[start, end) 구간을 온전히 담은 조각 번호. 조각 경계를 넘으면 None."""
    return next((i for i, (s, e) in enumerate(spans) if s <= start and end <= e), None)


class _BpCandidate(NamedTuple):
    line: list[Piece]
    systolic: Piece
    diastolic: Piece


def _bp_candidates(lines: list[list[Piece]], systolic: str, diastolic: str) -> list[_BpCandidate]:
    """텍스트에서 읽은 혈압과 같은 숫자 쌍 중, 수축기·이완기가 각각 한 텍스트 객체 안에 온전히 있는 위치들."""
    pattern = re.compile(rf"(?<![\d.])({re.escape(systolic)})\s*/\s*({re.escape(diastolic)})(?![\d.])")
    found = []
    for line in lines:
        joined, spans = _joined(line)
        for m in pattern.finditer(joined):
            i, j = _piece_index(spans, *m.span(1)), _piece_index(spans, *m.span(2))
            if i is not None and j is not None:
                found.append(_BpCandidate(line, line[i], line[j]))
    return found


BP_PAIR = re.compile(r"(?<![\d.])(\d{2,3})\s*/\s*(\d{2,3})(?![\d.])")  # 혈압 형태 토큰(다중 후보 검사용)


class _BpDetail(StrEnum):
    """혈압 판정의 내부 세부 코드(진단 전용). 응답·hold_reasons에는 쓰지 않는다."""

    OK = "OK"
    SPANS_OBJECTS = "SPANS_OBJECTS"  # 같은 숫자 쌍이 텍스트 객체 경계를 넘는 위치에만 있음
    LABEL_NOT_IN_LINE = "LABEL_NOT_IN_LINE"  # C1: 라벨이 한 좌표 줄 안에서 매칭되지 않음
    OUTSIDE_ROW = "OUTSIDE_ROW"  # C2: 숫자 쌍이 라벨 행 범위 밖에만 있음
    HEADER_PROBLEM = "HEADER_PROBLEM"  # 머리글 모호·역순·위치 불일치(사유 코드는 hold_reason)
    COLUMNS_UNRESOLVED = "COLUMNS_UNRESOLVED"  # C3: 표의 결과·참고치 열을 추정할 수 없음
    RESULT_CELL_MULTIPLE_VALUES = "RESULT_CELL_MULTIPLE_VALUES"  # 결과 칸에 서로 다른 혈압 값이 여럿
    REFERENCE_COLUMN = "REFERENCE_COLUMN"  # 숫자 쌍이 참고치 열에만 있음
    MULTIPLE_IN_RESULT = "MULTIPLE_IN_RESULT"  # C5: 같은 숫자 쌍이 결과 열에 여러 번
    NOT_IN_RESULT_COLUMN = "NOT_IN_RESULT_COLUMN"  # C4: 숫자 쌍이 결과 열 범위 밖


class _BpAssessment(NamedTuple):
    """혈압 판정 결과와 진단용 구조 지표. 숫자 값·원문은 담지 않는다(좌표는 상대값만)."""

    reason: HoldReason | None
    detail: _BpDetail
    label_in_line: bool = False  # 라벨이 한 좌표 줄 안에서 매칭됨
    label_join_dy: float | None = None  # 진단 전용: 한 줄 매칭 실패 시 이웃한 두 줄을 이으면 매칭되는 경우의 Δy
    candidates: int = 0  # 같은 숫자 쌍이 객체 경계 안에 온전히 있는 위치 수(문서 전체)
    near: int = 0  # 그중 라벨 행 범위 안
    nearest_dy: float | None = None  # 라벨 줄 기준 가장 가까운 후보의 Δy(같은 페이지)
    header: bool = False
    column_problem: str | None = None  # 열 추정 실패 원인: samples·gap·spread
    systolic_offset: float | None = None  # |수축기 조각 x − 결과 열 x| ÷ 열 반 간격
    diastolic_offset: float | None = None
    same_piece: bool | None = None  # 수축기·이완기가 한 조각 안에 있음
    result_values: int = 0  # 라벨 행의 결과 열에 있는 서로 다른 혈압 형태 값의 수


def _label_join_dy(lines: list[list[Piece]], pattern: str) -> float | None:
    """진단 전용: 위·아래 두 줄(같은 페이지, 간격 ≤ 글자 크기 2배)을 이으면 라벨이 매칭되는지와 그 간격(가장 작은 값).

    두 줄 사이에 다른 줄(예: 값 줄)이 끼어 있어도 확인한다. 판정에는 쓰지 않는다.
    """
    found: list[float] = []
    for upper in lines:
        for lower in lines:
            if lower[0].page != upper[0].page:
                continue
            dy = upper[0].y - lower[0].y
            size = max(p.size for p in (*upper, *lower))
            if 0 < dy <= 2 * size and re.search(pattern, _joined(upper)[0] + _joined(lower)[0]):
                found.append(dy)
    return min(found, default=None)


def _result_column_bp_values(
    lines: list[list[Piece]], page: int, y: float, x_res: float, half_gap: float
) -> set[tuple[str, str]]:
    """라벨 행 범위 안에서 결과 열에 놓인 모든 혈압 형태 값(텍스트에서 읽은 값과 무관하게 수집)."""
    values: set[tuple[str, str]] = set()
    for line in lines:
        if line[0].page != page or abs(line[0].y - y) > BP_ROW_WINDOW:
            continue
        joined, spans = _joined(line)
        for m in BP_PAIR.finditer(joined):
            start = next(i for i, (s, e) in enumerate(spans) if s <= m.start(1) < e)
            if abs(line[start].x - x_res) < half_gap:
                values.add((m.group(1), m.group(2)))
    return values


def _bp_assess(lines: list[list[Piece]], systolic: str, diastolic: str) -> _BpAssessment:
    """텍스트에서 읽은 혈압이 혈압 라벨 행의 결과 칸에 있는지 판정한다. reason이 None이면 채택.

    1) 숫자가 텍스트 객체 경계를 넘지 않아야 한다(값·참고치 결합 방지).
    2) 라벨 줄 위아래 BP_ROW_WINDOW 안(같은 페이지)에 있어야 한다 — 행 연관. 문서의 다른 곳에 있는 같은 숫자는 근거가 아니다.
    3) 머리글이 있으면 허리둘레·LDL-C·TG와 같은 머리글 검증(_header_problem)을 통과해야 한다.
    4) 표의 열을 추정할 수 없으면(결과 열을 신뢰할 수 없으면) 보류한다.
    5) 라벨 행의 결과 열에 서로 다른 혈압 형태 값이 둘 이상이면 보류한다(텍스트에서 읽은 값과 무관하게 수집).
    6) 읽은 숫자 쌍이 결과 열에 정확히 하나 있어야 하고, 참고치 열에만 있으면 참고치로 본다.
    """
    candidates = _bp_candidates(lines, systolic, diastolic)
    result = _BpAssessment(None, _BpDetail.OK, candidates=len(candidates))
    if not candidates:
        return result._replace(reason=HoldReason.VALUE_SPANS_OBJECTS, detail=_BpDetail.SPANS_OBJECTS)
    pattern = LABEL_PATTERNS["blood_pressure"]
    anchors = [line for line in lines if _find_label(line, pattern) is not None]
    if not anchors:
        return result._replace(
            reason=HoldReason.VALUE_NOT_IN_RESULT_CELL,
            detail=_BpDetail.LABEL_NOT_IN_LINE,
            label_join_dy=_label_join_dy(lines, pattern),
        )
    anchor = anchors[0]
    page, y = anchor[0].page, anchor[0].y
    same_page = [c for c in candidates if c.line[0].page == page]
    nearest = min(same_page, key=lambda c: abs(c.line[0].y - y), default=None)
    near = [c for c in same_page if abs(c.line[0].y - y) <= BP_ROW_WINDOW]
    result = result._replace(
        label_in_line=True,
        near=len(near),
        nearest_dy=None if nearest is None else nearest.line[0].y - y,
        same_piece=None if nearest is None else nearest.systolic is nearest.diastolic,
    )
    if not near:
        return result._replace(reason=HoldReason.VALUE_NOT_IN_RESULT_CELL, detail=_BpDetail.OUTSIDE_ROW)
    header, region = _table(lines, anchor)
    columns, column_problem = _column_estimate(region, MIN_COLUMN_SAMPLES if header else MIN_COLUMN_SAMPLES_NO_HEADER)
    result = result._replace(header=header is not None, column_problem=column_problem)
    if header is not None and (problem := _header_problem(header, columns)) is not None:
        return result._replace(reason=problem, detail=_BpDetail.HEADER_PROBLEM)
    if columns is None:  # 결과 열을 신뢰할 수 없으면 값·참고치를 구분할 수 없으므로 보류
        return result._replace(reason=HoldReason.VALUE_NOT_IN_RESULT_CELL, detail=_BpDetail.COLUMNS_UNRESOLVED)
    x_res, x_ref = columns
    half_gap = (x_ref - x_res) / 2
    assert nearest is not None  # near가 비어 있지 않으므로 같은 페이지 후보가 있다
    values = _result_column_bp_values(lines, page, y, x_res, half_gap)
    result = result._replace(
        systolic_offset=abs(nearest.systolic.x - x_res) / half_gap,
        diastolic_offset=abs(nearest.diastolic.x - x_res) / half_gap,
        result_values=len(values),
    )
    if len(values) > 1:
        return result._replace(reason=HoldReason.CELL_AMBIGUOUS, detail=_BpDetail.RESULT_CELL_MULTIPLE_VALUES)
    in_result = [c for c in near if abs(c.systolic.x - x_res) < half_gap and abs(c.diastolic.x - x_res) < half_gap]
    if len(in_result) == 1:
        return result
    if not in_result and any(abs(c.systolic.x - x_ref) < half_gap for c in near):
        return result._replace(reason=HoldReason.REFERENCE_SUSPECTED, detail=_BpDetail.REFERENCE_COLUMN)
    detail = _BpDetail.MULTIPLE_IN_RESULT if in_result else _BpDetail.NOT_IN_RESULT_COLUMN
    return result._replace(reason=HoldReason.VALUE_NOT_IN_RESULT_CELL, detail=detail)


# ---------------------------------------------------------------- 혈압 행 구조 진단 (1단계: 진단 전용)
# 아래 함수는 서비스 판정 경로(map_document·parse_checkup_pdf)에서 호출하지 않는다. 실제 PDF의 벡터 경계선 인식 여부를
# 비식별로 확인하기 위한 진단 전용이며, 판정 적용(2단계)은 별도 승인 대상이다. 기준값은 합성 사례로 정한 임시값이다.

RULE_AXIS_TOLERANCE = 0.5  # 가로·세로선으로 볼 기울기 허용(pt)
THIN_RULE = 2.0  # 채운 사각형을 선으로 볼 최대 두께(pt)
RULE_MERGE = 2.0  # 같은 경계로 합칠 선 위치 차이(pt)
BAND_COVERAGE = 0.8  # 세로선이 행 띠 높이의 이 비율 이상을 덮어야 칸 경계로 본다
BAND_MAX_RATIO = 8.0  # 행 띠 높이 ÷ 라벨 글자 크기의 최대값(넘으면 표 바깥 테두리 등으로 본다)
CHAR_EM_RANGE = (0.3, 1.0)  # 글꼴 너비 정보 없이 추정하는 글자 폭 범위(글자 크기 대비): 최소·최대
_STROKE_OPS = frozenset({b"S", b"s", b"B", b"B*", b"b", b"b*"})
_FILL_OPS = frozenset({b"f", b"F", b"f*"})
CELL_PAIR = re.compile(rf"\s*({NUMBER})\s*/\s*({NUMBER})(\s*mmHg)?\s*")  # 기존 NUMBER 형식 그대로(정수 처리 정책 불변)


class Rule(NamedTuple):
    page: int
    vertical: bool
    pos: float  # 세로선이면 x, 가로선이면 y
    start: float  # 선이 걸친 구간(세로선이면 y 범위, 가로선이면 x 범위)
    end: float


class _RuleLimitExceeded(Exception):  # noqa: N818 — 제어 흐름용(수집 조기 중단), 밖으로 나가지 않는다
    """선 수 상한을 넘은 순간 콘텐츠 스트림 훑기를 멈추기 위한 내부 신호. _collect_page_rules에서만 잡는다."""


class _RuleCollector:
    """한 페이지의 콘텐츠 스트림 연산자를 받아 가로·세로 경계선을 모은다(pypdf visitor_operand_before).

    선 경로(m·l·h)와 사각형(re)을 현재 변환 행렬(cm)로 페이지 좌표로 바꾼다. 선 그리기(S 등)한 경로의 가로·세로 선분과,
    채우기(f 등)한 사각형 중 두께 THIN_RULE 이하인 것만 경계선으로 본다. 넓은 채우기(칸 배경 등)는 개수만 센다.
    """

    def __init__(self, page: int, limit: int | None = None) -> None:
        self.page = page
        self.rules: list[Rule] = []
        self.filled_areas = 0
        self.limit = limit  # 선 수 상한(None이면 제한 없음: 진단용). 넘으면 exceeded로 표시하고 이후 연산자는 무시한다
        self.exceeded = False
        self._segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
        self._rects: list[list[tuple[float, float]]] = []
        self._current: tuple[float, float] | None = None
        self._start: tuple[float, float] | None = None

    @staticmethod
    def _point(cm: list[float], x: float, y: float) -> tuple[float, float]:
        return cm[0] * x + cm[2] * y + cm[4], cm[1] * x + cm[3] * y + cm[5]

    def __call__(self, op: bytes, args: list[Any], cm: list[float], _tm: list[float]) -> None:
        if self.exceeded:
            return
        try:
            self._handle(op, [float(a) for a in args] if op in (b"m", b"l", b"re", b"c", b"v", b"y") else [], cm)
        except (TypeError, ValueError, IndexError):
            self._clear()  # 해석할 수 없는 경로는 버린다

    def _handle(self, op: bytes, nums: list[float], cm: list[float]) -> None:
        if op == b"m":
            self._current = self._start = self._point(cm, nums[0], nums[1])
        elif op == b"l" and self._current is not None:
            point = self._point(cm, nums[0], nums[1])
            self._segments.append((self._current, point))
            self._current = point
        elif op in (b"c", b"v", b"y"):  # 곡선은 경계선으로 쓰지 않고 현재 점만 옮긴다
            self._current = self._point(cm, nums[-2], nums[-1])
        elif op == b"h" and self._current is not None and self._start is not None:
            self._segments.append((self._current, self._start))
            self._current = self._start
        elif op == b"re":
            x, y, w, h = nums[:4]
            self._rects.append([self._point(cm, px, py) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))])
        elif op in _STROKE_OPS:
            self._commit(stroke=True)
        elif op in _FILL_OPS:
            self._commit(stroke=False)
        elif op == b"n":
            self._clear()

    def _commit(self, *, stroke: bool) -> None:
        if stroke:
            for a, b in self._segments:
                self._add(a, b)
            for corners in self._rects:
                for i in range(4):
                    self._add(corners[i], corners[(i + 1) % 4])
        else:
            for corners in self._rects:
                xs, ys = [p[0] for p in corners], [p[1] for p in corners]
                width, height = max(xs) - min(xs), max(ys) - min(ys)
                if width <= THIN_RULE < height:
                    self._push(Rule(self.page, True, (min(xs) + max(xs)) / 2, min(ys), max(ys)))
                elif height <= THIN_RULE < width:
                    self._push(Rule(self.page, False, (min(ys) + max(ys)) / 2, min(xs), max(xs)))
                elif width > THIN_RULE and height > THIN_RULE:
                    self.filled_areas += 1
            if self._segments:
                self.filled_areas += 1
        self._clear()

    def _add(self, a: tuple[float, float], b: tuple[float, float]) -> None:
        dx, dy = b[0] - a[0], b[1] - a[1]
        if abs(dy) <= RULE_AXIS_TOLERANCE < abs(dx):
            self._push(Rule(self.page, False, (a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])))
        elif abs(dx) <= RULE_AXIS_TOLERANCE < abs(dy):
            self._push(Rule(self.page, True, (a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))

    def _push(self, rule: Rule) -> None:
        if self.exceeded:
            return
        self.rules.append(rule)
        if self.limit is not None and len(self.rules) > self.limit:
            self.exceeded = True
            raise _RuleLimitExceeded  # 텍스트 추출 순회를 바로 끝낸다(이후 연산자는 읽지 않음)

    def _clear(self) -> None:
        self._segments, self._rects = [], []
        self._current = self._start = None


def _collect_page_rules(reader: PdfReader, page_no: int) -> tuple[list[Rule], int, bool]:
    """서비스용: 한 페이지만 MAX_RULES_PER_PAGE 상한으로 수집한다. (선, 넓은 채우기 수, 상한 초과 여부).

    상한을 넘으면 그 자리에서 수집을 멈춘다. 그 밖의 예외는 호출하는 쪽에서 보류로 처리한다.
    """
    collector = _RuleCollector(page_no, limit=MAX_RULES_PER_PAGE)
    try:
        reader.pages[page_no].extract_text(visitor_operand_before=collector)
    except _RuleLimitExceeded:
        pass
    return collector.rules, collector.filled_areas, collector.exceeded


def _collect_rules(reader: PdfReader) -> tuple[list[Rule], dict[int, int]]:
    """진단 전용: 페이지별 가로·세로 경계선과 넓은 채우기 개수. 텍스트 추출과 별도로 한 번 더 훑는다."""
    rules: list[Rule] = []
    filled: dict[int, int] = {}
    for page_no, page in enumerate(reader.pages):
        collector = _RuleCollector(page_no)
        page.extract_text(visitor_operand_before=collector)
        rules += collector.rules
        filled[page_no] = collector.filled_areas
    return rules, filled


class _BpRowStatus(StrEnum):
    LABEL_NOT_IN_LINE = "LABEL_NOT_IN_LINE"  # 혈압 라벨을 한 좌표 줄에서 찾지 못함
    NO_RULES_ON_PAGE = "NO_RULES_ON_PAGE"  # 라벨이 있는 페이지에 인식한 벡터 선이 전혀 없음
    NO_RULES_NEAR_ROW = (
        "NO_RULES_NEAR_ROW"  # 페이지에 선은 있으나 혈압 행 주변(라벨을 가로지르는 가로선·행 높이의 세로선)에 없음
    )
    ROW_BAND_UNRESOLVED = "ROW_BAND_UNRESOLVED"  # 라벨 위 또는 아래 가로선이 없어 행 띠를 정할 수 없음
    ROW_BAND_TOO_TALL = "ROW_BAND_TOO_TALL"  # 행 띠가 글자 크기에 비해 너무 높음(표 바깥 테두리 등)
    LABEL_CELL_UNRESOLVED = "LABEL_CELL_UNRESOLVED"  # 라벨을 감싸는 세로선 쌍이 없음
    RESULT_CELL_OPEN = "RESULT_CELL_OPEN"  # 라벨 오른쪽 결과 칸의 오른쪽 경계선이 없음(판정 기준 칸과 분리 불가)
    RESOLVED = "RESOLVED"  # 라벨 칸·결과 칸·오른쪽 경계까지 확정


class _CellForm(StrEnum):
    EMPTY = "EMPTY"
    PAIR = "PAIR"  # 숫자 / 숫자
    PAIR_UNIT = "PAIR_UNIT"  # 숫자 / 숫자 mmHg
    UNIT_ONLY = "UNIT_ONLY"  # mmHg만
    SPLIT_NUMBER = "SPLIT_NUMBER"  # 숫자가 텍스트 객체 경계에서 나뉨
    MULTI_LINE = "MULTI_LINE"  # 결과 칸에 텍스트 줄이 둘 이상
    OTHER = "OTHER"


class _BpRowStructure(NamedTuple):
    """혈압 행 구조 진단 결과. 숫자 값·원문·좌표 절댓값은 담지 않는다(개수·상대 비율·분류만)."""

    status: _BpRowStatus
    h_rules: int = 0  # 라벨 페이지의 가로선 수
    v_rules: int = 0  # 라벨 페이지의 세로선 수
    filled_areas: int = 0  # 라벨 페이지의 넓은 채우기 수(경계선으로 쓰지 않음)
    band_ratio: float | None = None  # 행 띠 높이 ÷ 라벨 글자 크기
    form: _CellForm | None = None
    pieces: int = 0  # 결과 칸에서 시작하는 텍스트 객체 수
    crossing: int = 0  # 최소 폭으로도 결과 칸 경계를 넘는 객체 수(결과 칸 → 판정 칸, 왼쪽 칸 → 결과 칸)
    uncertain: int = 0  # 최소 폭으로는 안이지만 최대 폭으로는 오른쪽 경계를 넘을 수 있는 객체 수
    judgment_pieces: int = 0  # 결과 칸 오른쪽(판정 기준 칸 쪽)에서 시작하는 객체 수
    matches_text: bool | None = None  # 결과 칸의 숫자 쌍이 텍스트에서 읽은 쌍과 같은지(PAIR·PAIR_UNIT일 때만)


def _merged_positions(values: list[float]) -> list[float]:
    merged: list[float] = []
    for v in sorted(values):
        if merged and v - merged[-1] <= RULE_MERGE:
            continue
        merged.append(v)
    return merged


def _cell_form(cell: list[Piece]) -> tuple[_CellForm, tuple[str, str] | None]:
    if not cell:
        return _CellForm.EMPTY, None
    cell_lines = _group_lines(cell)
    if len(cell_lines) > 1:
        return _CellForm.MULTI_LINE, None
    joined, spans = _joined(cell_lines[0])
    m = CELL_PAIR.fullmatch(joined)
    if m is None:
        return (_CellForm.UNIT_ONLY if re.fullmatch(r"\s*mmHg\s*", joined) else _CellForm.OTHER), None
    if _piece_index(spans, *m.span(1)) is None or _piece_index(spans, *m.span(2)) is None:
        return _CellForm.SPLIT_NUMBER, None
    return (_CellForm.PAIR_UNIT if m.group(3) else _CellForm.PAIR), (m.group(1), m.group(2))


class _RowGeometry(NamedTuple):
    """혈압 행의 띠·세로 경계 계산 결과(진단 전용). base.status가 RESOLVED가 아니면 그 단계에서 멈춘 것이다."""

    base: _BpRowStructure
    label: Piece | None = None
    page_rules: tuple[Rule, ...] = ()
    top: float = 0.0
    bottom: float = 0.0
    xs: tuple[float, ...] = ()
    cell_index: int = 0


def _vertical_positions(v_rules: list[Rule], top: float, bottom: float) -> list[float]:
    """띠 높이의 BAND_COVERAGE 이상을 덮는 세로선 위치(가까운 것은 합친다)."""
    height = top - bottom
    return _merged_positions(
        [r.pos for r in v_rules if min(r.end, top) - max(r.start, bottom) >= BAND_COVERAGE * height]
    )


def _row_geometry(lines: list[list[Piece]], rules: list[Rule], filled: dict[int, int]) -> _RowGeometry:
    """혈압 라벨 → 행 띠(가로선) → 칸 경계(세로선) → 라벨 칸 위치까지. 결과 칸 오른쪽 경계가 있으면 RESOLVED."""
    pattern = LABEL_PATTERNS["blood_pressure"]
    anchor = next(((line, m) for line in lines if (m := re.search(pattern, _joined(line)[0]))), None)
    if anchor is None:
        return _RowGeometry(_BpRowStructure(_BpRowStatus.LABEL_NOT_IN_LINE))
    line, m = anchor
    _, spans = _joined(line)
    label = line[next(i for i, (s, e) in enumerate(spans) if s <= m.start() < e)]
    page, y, size = label.page, label.y, label.size or 1.0
    page_rules = tuple(r for r in rules if r.page == page)
    h_rules = [r for r in page_rules if not r.vertical]
    v_rules = [r for r in page_rules if r.vertical]
    base = _BpRowStructure(_BpRowStatus.NO_RULES_ON_PAGE, len(h_rules), len(v_rules), filled.get(page, 0))
    geometry = _RowGeometry(base, label, page_rules)
    if not page_rules:
        return geometry
    spanning = [r for r in h_rules if r.start - RULE_MERGE <= label.x <= r.end + RULE_MERGE]
    above = [r.pos for r in spanning if r.pos > y + RULE_AXIS_TOLERANCE]
    below = [r.pos for r in spanning if r.pos < y - RULE_AXIS_TOLERANCE]
    if not above or not below:
        near_vertical = any(r.start <= y <= r.end for r in v_rules)
        status = (
            _BpRowStatus.NO_RULES_NEAR_ROW if not spanning and not near_vertical else _BpRowStatus.ROW_BAND_UNRESOLVED
        )
        return geometry._replace(base=base._replace(status=status))
    top, bottom = min(above), max(below)
    height = top - bottom
    base = base._replace(band_ratio=height / size)
    geometry = geometry._replace(base=base, top=top, bottom=bottom)
    if height / size > BAND_MAX_RATIO:
        return geometry._replace(base=base._replace(status=_BpRowStatus.ROW_BAND_TOO_TALL))
    xs = _vertical_positions(v_rules, top, bottom)
    cell_index = next((i for i in range(len(xs) - 1) if xs[i] <= label.x < xs[i + 1]), None)
    if cell_index is None:
        return geometry._replace(base=base._replace(status=_BpRowStatus.LABEL_CELL_UNRESOLVED))
    if cell_index + 2 >= len(xs):
        return geometry._replace(base=base._replace(status=_BpRowStatus.RESULT_CELL_OPEN))
    return geometry._replace(base=base._replace(status=_BpRowStatus.RESOLVED), xs=tuple(xs), cell_index=cell_index)


def _bp_row_structure(
    lines: list[list[Piece]], rules: list[Rule], filled: dict[int, int], text_pair: tuple[str, str] | None
) -> _BpRowStructure:
    """진단 전용: 혈압 라벨 → 행 띠(가로선) → 칸 경계(세로선) → 라벨 오른쪽 결과 칸을 구조로 확인한다.

    결과 칸 소속은 시작 좌표만 보지 않는다. 글꼴 너비 정보가 없으므로 글자 수 × 크기 × CHAR_EM_RANGE로 폭 범위를 잡아
    최소 폭으로도 경계를 넘으면 '경계 침범', 최대 폭으로만 넘을 수 있으면 '불확실'로 센다. 판정에는 쓰지 않는다.
    """
    geometry = _row_geometry(lines, rules, filled)
    base = geometry.base
    if base.status != _BpRowStatus.RESOLVED or geometry.label is None:
        return base
    page, top, bottom, xs = geometry.label.page, geometry.top, geometry.bottom, geometry.xs
    left, right = xs[geometry.cell_index + 1], xs[geometry.cell_index + 2]
    band = [p for ln in lines for p in ln if p.page == page and bottom < p.y < top]

    def reach(piece: Piece, em: float) -> float:
        return piece.x + len(piece.text.strip()) * piece.size * em

    low, high = CHAR_EM_RANGE
    cell = [p for p in band if left <= p.x < right]
    crossing = sum(reach(p, low) > right + RULE_AXIS_TOLERANCE for p in cell)
    crossing += sum(p.x < left and reach(p, low) > left + RULE_AXIS_TOLERANCE for p in band)
    uncertain = sum(reach(p, low) <= right + RULE_AXIS_TOLERANCE < reach(p, high) for p in cell)
    form, pair = _cell_form(cell)
    return base._replace(
        status=_BpRowStatus.RESOLVED,
        form=form,
        pieces=len(cell),
        crossing=crossing,
        uncertain=uncertain,
        judgment_pieces=sum(p.x >= right for p in band),
        matches_text=None if pair is None or text_pair is None else pair == text_pair,
    )


# ---------------------------------------------------------------- 혈압 재판정 사전 진단 (2-0: 진단 전용, 판정 미적용)
# 2-1에서 검토 중인 구조 재판정 조건(S1~S10)을 가정해 계산만 한다. 서비스 판정 경로에서 호출하지 않는다.
# 의미 근거(체크박스·판정 용어·기준 수식어·다른 줄 객체)는 채택 조건이 아니며 진단 표시만 한다. 용어 목록은 잠정값이다.

MAX_RULES_PER_PAGE = 5000  # 잠정 상한: 라벨 페이지에서 수집한 선 수가 이보다 많으면 구조 판정을 하지 않는다
CHECKBOX_CHARS = re.compile(r"[□■☐☑☒]")
JUDGMENT_TERMS = re.compile(r"정상|전단계|의심|유질환|고혈압")
QUALIFIER_TERMS = re.compile(r"미만|이상|이하|초과")
CHECKBOX_MAX_EDGE = 2.0  # 벡터 체크박스로 볼 짧은 가로선의 최대 길이(글자 크기 대비)


class _PrecheckCode(StrEnum):
    STRUCTURE_OK = "STRUCTURE_OK"  # 구조 조건을 모두 충족(2-1 채택 후보. 의미 근거는 별도)
    RULE_LIMIT = "RULE_LIMIT"  # S10: 라벨 페이지 선 수가 상한 초과
    NOT_RESOLVED = "NOT_RESOLVED"  # S1: 행 구조 미확정(선 없음 포함)
    JUDGMENT_CELL_OPEN = "JUDGMENT_CELL_OPEN"  # S2: 결과 칸 오른쪽에 양쪽 경계가 닫힌 칸이 없음
    JUDGMENT_CELL_EMPTY = "JUDGMENT_CELL_EMPTY"  # S2: 오른쪽 칸은 닫혀 있으나 객체가 없음
    FORM = "FORM"  # S3: 결과 칸 형식이 숫자 쌍(한 줄)이 아님
    BOUNDARY = "BOUNDARY"  # S4: 경계 침범 또는 불확실 객체
    TEXT_MISMATCH = "TEXT_MISMATCH"  # S5: 결과 칸 쌍이 텍스트 쌍과 다르거나 텍스트 쌍 없음
    CANDIDATE = "CANDIDATE"  # S6: 수축기·이완기 조각이 결과 칸 객체인 후보가 정확히 하나가 아님
    MULTIPLE_IN_CELL = "MULTIPLE_IN_CELL"  # S7: 결과 칸 안 혈압 형태 값이 하나가 아님
    NO_NEIGHBOR = "NO_NEIGHBOR"  # S9b: 위·아래 인접 행 띠를 하나도 확정하지 못함
    NEIGHBOR_INTERIOR = "NEIGHBOR_INTERIOR"  # S9a: 인접 행 세로선이 결과 칸 내부에 있음(경계 누락·병합 의심)


class _BpPrecheck(NamedTuple):
    """혈압 재판정 사전 진단. 숫자 값·원문·좌표는 담지 않는다(코드·개수·예/아니오·비율만)."""

    code: _PrecheckCode
    rule_share: float | None = None  # 라벨 페이지 선 수 ÷ MAX_RULES_PER_PAGE
    judgment_closed: bool | None = None  # S2: 오른쪽 칸 양쪽 경계 확인
    judgment_objects: bool | None = None  # S2: 오른쪽 칸에 객체가 있음(의미와 무관한 단순 존재)
    neighbors: int = 0  # S9: 확정한 인접 행 띠 수(0–2)
    interior: int = 0  # S9: 인접 행 세로선 중 결과 칸 내부에 있는 수
    cell_candidates: int = 0  # S6
    cell_pairs: int = 0  # S7
    checkbox: bool | None = None  # 의미 근거(판정 칸 확정 시에만): 체크박스 문자 또는 짧은 벡터 사각형 변
    judgment_term: bool | None = None  # 의미 근거: 판정 용어
    qualifier: bool | None = None  # 의미 근거: 기준 수식어
    other_line: bool | None = None  # 의미 근거: 결과 값 줄과 다른 줄에도 판정 칸 객체가 있음


def _neighbor_bands(
    page_rules: tuple[Rule, ...], left: float, right: float, top: float, bottom: float, size: float
) -> list[tuple[float, float]]:
    """결과 칸 x 범위를 가로지르는 가로선으로 바로 위·아래 인접 행 띠를 찾는다(높이 ≤ BAND_MAX_RATIO × 글자 크기)."""
    crossing = [
        r.pos for r in page_rules if not r.vertical and r.start - RULE_MERGE <= left and r.end + RULE_MERGE >= right
    ]
    bands = []
    upper = [p for p in crossing if p > top + RULE_AXIS_TOLERANCE]
    if upper and (min(upper) - top) / size <= BAND_MAX_RATIO:
        bands.append((min(upper), top))
    lower = [p for p in crossing if p < bottom - RULE_AXIS_TOLERANCE]
    if lower and (bottom - max(lower)) / size <= BAND_MAX_RATIO:
        bands.append((bottom, max(lower)))
    return bands


def _judgment_evidence(
    judgment: list[Piece], page_rules: tuple[Rule, ...], area: tuple[float, float, float, float], value_ys: list[float]
) -> dict[str, bool]:
    """오른쪽 판정 칸의 의미 근거(예/아니오만). area = (왼쪽, 오른쪽, 위, 아래)."""
    left, right, top, bottom = area
    text = "".join(p.text for p in judgment)
    size = max((p.size for p in judgment), default=1.0) or 1.0
    vector_box = any(
        not r.vertical
        and bottom < r.pos < top
        and left <= r.start
        and r.end <= right
        and r.end - r.start <= CHECKBOX_MAX_EDGE * size
        for r in page_rules
    )
    return {
        "checkbox": bool(CHECKBOX_CHARS.search(text)) or vector_box,
        "judgment_term": bool(JUDGMENT_TERMS.search(text)),
        "qualifier": bool(QUALIFIER_TERMS.search(text)),
        "other_line": any(all(abs(p.y - vy) > LINE_TOLERANCE for vy in value_ys) for p in judgment),
    }


def _bp_precheck(  # noqa: C901 — 조건 순서대로 나열(진단 전용)
    lines: list[list[Piece]], rules: list[Rule], filled: dict[int, int], text_pair: tuple[str, str] | None
) -> _BpPrecheck:
    """진단 전용: 2-1 구조 재판정 조건을 순서대로 확인해 처음 실패한 조건 코드와 비식별 지표를 돌려준다."""
    geometry = _row_geometry(lines, rules, filled)
    label = geometry.label
    if label is None:
        return _BpPrecheck(_PrecheckCode.NOT_RESOLVED)
    result = _BpPrecheck(_PrecheckCode.NOT_RESOLVED, rule_share=len(geometry.page_rules) / MAX_RULES_PER_PAGE)
    if len(geometry.page_rules) > MAX_RULES_PER_PAGE:
        return result._replace(code=_PrecheckCode.RULE_LIMIT)
    structure = _bp_row_structure(lines, rules, filled, text_pair)
    if structure.status != _BpRowStatus.RESOLVED:
        return result
    xs, index, top, bottom = geometry.xs, geometry.cell_index, geometry.top, geometry.bottom
    left, right = xs[index + 1], xs[index + 2]
    band = [p for ln in lines for p in ln if p.page == label.page and bottom < p.y < top]
    cell = [p for p in band if left <= p.x < right]
    size = label.size or 1.0
    v_rules = [r for r in geometry.page_rules if r.vertical]
    neighbor_bands = _neighbor_bands(geometry.page_rules, left, right, top, bottom, size)
    interior = sum(
        left + RULE_MERGE < x < right - RULE_MERGE
        for hi, lo in neighbor_bands
        for x in _vertical_positions(v_rules, hi, lo)
    )
    cell_ids = {id(p) for p in cell}
    candidates = (
        [c for c in _bp_candidates(lines, *text_pair) if id(c.systolic) in cell_ids and id(c.diastolic) in cell_ids]
        if text_pair is not None
        else []
    )
    cell_pairs = sum(len(BP_PAIR.findall(_joined(ln)[0])) for ln in _group_lines(cell))
    closed = index + 3 < len(xs)
    result = result._replace(
        judgment_closed=closed,
        neighbors=len(neighbor_bands),
        interior=interior,
        cell_candidates=len(candidates),
        cell_pairs=cell_pairs,
    )
    if closed:
        judgment = [p for p in band if xs[index + 2] <= p.x < xs[index + 3]]
        evidence = _judgment_evidence(
            judgment, geometry.page_rules, (xs[index + 2], xs[index + 3], top, bottom), [p.y for p in cell]
        )
        result = result._replace(judgment_objects=bool(judgment), **evidence)
    checks = (
        (not closed, _PrecheckCode.JUDGMENT_CELL_OPEN),
        (not result.judgment_objects, _PrecheckCode.JUDGMENT_CELL_EMPTY),
        (structure.form not in (_CellForm.PAIR, _CellForm.PAIR_UNIT), _PrecheckCode.FORM),
        (structure.crossing > 0 or structure.uncertain > 0, _PrecheckCode.BOUNDARY),
        (structure.matches_text is not True, _PrecheckCode.TEXT_MISMATCH),
        (len(candidates) != 1, _PrecheckCode.CANDIDATE),
        (cell_pairs != 1, _PrecheckCode.MULTIPLE_IN_CELL),
        (not neighbor_bands, _PrecheckCode.NO_NEIGHBOR),
        (interior > 0, _PrecheckCode.NEIGHBOR_INTERIOR),
    )
    return result._replace(code=next((code for failed, code in checks if failed), _PrecheckCode.STRUCTURE_OK))


# ---------------------------------------------------------------- 혈압 구조 재판정 (2-1: C4 보류에만 적용)


def _bp_structure_review(
    reader: PdfReader, lines: list[list[Piece]], bp: tuple[str, str], *, with_criteria: bool = False
) -> tuple[bool, frozenset[int] | None]:
    """벡터 경계선 구조 재판정 결과와 (with_criteria일 때만) 판정 칸 수치 기준 숫자. 라벨 페이지 선은 한 번만 수집한다.

    구조 판정 기준은 _bp_structure_accepts와 같다. 상한 초과·수집 예외는 (False, None)으로 보류한다(원래 예외는 버린다).
    수치 기준은 layout 미검출 재판정(_bp_layout_rescue)에서만 요청하며(기존 C4 경로는 추출하지 않는다), 구조가 채택일 때만
    추출한다. 추출 실패는 구조 판정과 분리해 None(확인 불가 → 재판정에서 보류)으로만 돌려준다.
    """
    pattern = LABEL_PATTERNS["blood_pressure"]
    anchor = next((line for line in lines if re.search(pattern, _joined(line)[0])), None)
    if anchor is None:
        return False, None
    page = anchor[0].page
    try:
        rules, filled, exceeded = _collect_page_rules(reader, page)
        if exceeded:
            return False, None
        check = _bp_precheck(lines, rules, {page: filled}, bp)
    except Exception:  # 수집·구조 분석 실패는 원래 예외를 버리고 보류(기존 판정 유지)
        return False, None
    evidence = (check.checkbox, check.judgment_term, check.qualifier, check.other_line)
    accepted = check.code == _PrecheckCode.STRUCTURE_OK and all(v is True for v in evidence)
    criteria: frozenset[int] | None = None
    if with_criteria and accepted:
        try:
            criteria = _judgment_criteria(lines, rules, {page: filled})
        except Exception:  # 기준값 추출 실패는 원래 예외를 버리고 '확인 불가'로 둔다(구조 판정 결과는 그대로)
            criteria = None
    return accepted, criteria


def _bp_structure_accepts(reader: PdfReader, lines: list[list[Piece]], bp: tuple[str, str]) -> bool:
    """C4 보류(숫자 쌍이 공통 결과 열 밖)인 혈압을 벡터 경계선 구조로 다시 확인한다. True일 때만 채택한다.

    라벨 페이지 한 장만 상한(MAX_RULES_PER_PAGE)을 두고 수집한다. 구조 조건 S1~S9(_bp_precheck가 STRUCTURE_OK)와
    판정 칸 의미 근거 4개(체크박스·판정 용어·기준 수식어·다른 줄 객체)를 모두 충족해야 한다. 상한 초과(S10)·수집 예외·
    조건 하나라도 미충족이면 False(기존 C4 보류 유지). 단위(mmHg)는 조건이 아니다.
    """
    return _bp_structure_review(reader, lines, bp)[0]


# ---------------------------------------------------------------- 혈압 layout 미검출 재판정 (C2)
# plain과 layout이 불일치(MODE_MISMATCH)하되 layout이 '다른 값'이 아니라 '미검출'인 경우에만 적용한다. 다중 줄 라벨 칸에서
# 값이 라벨 첫 줄 높이에 있으면 layout이 행 단위로 다시 그리면서 값과 '(수축기/이완기)'가 다른 행으로 갈려 미검출된다.
# layout은 값 추출원이 아니라 확인용으로만 쓴다(라벨 행 ±1행에서 같은 쌍이 유일하게 보여야 함). 값은 plain에서 가져오며,
# 기존 C4 구조·의미 근거 검증과 판정 칸 수치 기준 검사를 모두 통과해야 채택한다. 하나라도 미충족이면 MODE_MISMATCH 유지.

LAYOUT_BP_WINDOW_ROWS = 1  # layout 원문에서 라벨 행 위아래로 확인할 행 수
_CRITERION_QUALIFIER = r"(?:미만|이상|이하|초과)"
BP_LAYOUT_QUALIFIED = re.compile(rf"\s*(?:{BP_UNIT})?\s*(?:{_CRITERION_QUALIFIER}|~|–|-)")
# 판정 칸 수치 기준: 숫자에 붙은 기준 표기만 센다. 숫자 없는 '이상'·'미만'(판정어·설명문)은 기준으로 보지 않는다.
BP_CRITERION_PATTERNS = (
    re.compile(
        rf"(?<![\d.])(\d{{2,3}})\s*/\s*(\d{{2,3}})(?![\d.])\s*(?:{BP_UNIT})?\s*(?:{_CRITERION_QUALIFIER}|~|–|-)"
    ),
    re.compile(rf"(?<![\d.])(\d{{2,3}})(?![\d.])\s*(?:{BP_UNIT})?\s*{_CRITERION_QUALIFIER}"),
    re.compile(r"[<>≤≥＜＞]\s*(\d{2,3})(?:\s*/\s*(\d{2,3}))?"),
    re.compile(r"(?<![\d.])(\d{2,3})\s*[~–-]\s*(\d{2,3})(?![\d.])"),
)


class _RescueCode(StrEnum):
    """layout 미검출 재판정 결과(진단·테스트용 내부 코드). 응답·hold_reasons에는 쓰지 않는다."""

    ACCEPTED = "ACCEPTED"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"  # plain 두 값 추출·layout 두 값 미검출이 아님(값 불일치·부분 불일치 포함)
    LAYOUT_LABEL = "LAYOUT_LABEL"  # layout 원문에서 혈압 라벨 행이 정확히 하나가 아님
    LAYOUT_CANDIDATE = "LAYOUT_CANDIDATE"  # 라벨 행 ±1행의 수식어 없는 쌍이 하나가 아니거나 plain 쌍과 다름
    ASSESS = "ASSESS"  # _bp_assess가 채택·C4가 아닌 사유로 보류
    STRUCTURE = "STRUCTURE"  # 구조 조건 S1~S10·의미 근거 4개 미충족(수집 예외·상한 초과 포함)
    NO_CRITERION = "NO_CRITERION"  # 판정 칸 수치 기준을 확인할 수 없음(비교 불가)
    CRITERION_MATCH = "CRITERION_MATCH"  # 수축기·이완기 모두 판정 칸 기준 숫자(참고치 오배치 의심)


def _layout_bp_window(layout_raw: str) -> tuple[tuple[str, str], ...] | None:
    """layout 원문(정규화 전)에서 혈압 라벨 행 ±LAYOUT_BP_WINDOW_ROWS행, 라벨 오른쪽에 있는 수식어 없는 혈압 형태 쌍들.

    라벨 행이 정확히 하나가 아니면 None. 라벨 행에서는 라벨 뒤, 다른 행에서는 라벨 시작 열 오른쪽만 본다.
    """
    rows = layout_raw.splitlines()
    hits = [(i, m) for i, row in enumerate(rows) if (m := re.search(LABEL_PATTERNS["blood_pressure"], row))]
    if len(hits) != 1:
        return None
    index, label = hits[0]
    pairs = []
    for j in range(index - LAYOUT_BP_WINDOW_ROWS, index + LAYOUT_BP_WINDOW_ROWS + 1):
        if not 0 <= j < len(rows):
            continue
        start = label.end() if j == index else label.start()
        for m in BP_PAIR.finditer(rows[j]):
            if m.start() >= start and BP_LAYOUT_QUALIFIED.match(rows[j], m.end()) is None:
                pairs.append((m.group(1), m.group(2)))
    return tuple(pairs)


def _judgment_criteria(lines: list[list[Piece]], rules: list[Rule], filled: dict[int, int]) -> frozenset[int] | None:
    """구조로 확정한 결과 칸 오른쪽의 닫힌 판정 칸에서 읽은 수치 기준 숫자(정수). 판정 칸을 확정하지 못하면 None.

    정수로 바꿔 두어 앞자리 0('080')·전각 숫자('８０') 표기와 관계없이 측정값과 같은 값으로 비교한다
    (re의 \\d는 유니코드 십진 숫자를 받고 int()도 같은 범위를 받는다).
    """
    geometry = _row_geometry(lines, rules, filled)
    label, xs, index = geometry.label, geometry.xs, geometry.cell_index
    if geometry.base.status != _BpRowStatus.RESOLVED or label is None or index + 3 >= len(xs):
        return None
    band = [p for ln in lines for p in ln if p.page == label.page and geometry.bottom < p.y < geometry.top]
    cell = [p for p in band if xs[index + 2] <= p.x < xs[index + 3]]
    text = "\n".join(_joined(ln)[0] for ln in _group_lines(cell))
    return frozenset(int(g) for rx in BP_CRITERION_PATTERNS for m in rx.finditer(text) for g in m.groups() if g)


def _bp_layout_rescue(
    plain: dict[str, ItemResult],
    layout: dict[str, ItemResult],
    plain_flat: str,
    lines: list[list[Piece]],
    reader: PdfReader,
    layout_window: tuple[tuple[str, str], ...] | None,
) -> _RescueCode:
    """MODE_MISMATCH인 혈압을 layout 미검출 경우에 한해 다시 판정한다. ACCEPTED일 때만 plain 값을 채택한다.

    조건(순서대로, 비용이 낮은 것부터):
    1) plain은 수축기·이완기 모두 extracted, layout은 모두 not_found(다른 값을 읽었거나 한쪽만 다르면 제외)
    2) layout 원문에서 라벨 행이 하나이고, 라벨 행 ±1행의 수식어 없는 혈압 형태 쌍이 정확히 하나이며 plain 쌍과 같다
    3) _bp_assess가 채택 또는 C4(NOT_IN_RESULT_COLUMN)
    4) 기존 구조 재판정(S1~S10·의미 근거 4개) 통과 — _bp_assess가 채택이어도 반드시 확인한다
    5) 판정 칸에 수치 기준이 있고(없거나 확인 불가면 보류), 수축기·이완기가 모두 기준 숫자는 아니다
       — 문자열이 아니라 정수(plain 판정값)로 비교한다('080'·'１２０' 같은 표기로 기준 일치 검사를 우회하지 못하게)
    """
    keys = ("pressure_systolic", "pressure_diastolic")
    eligible = all(plain[k].status == ExtractionStatus.EXTRACTED for k in keys) and all(
        layout[k].status == ExtractionStatus.NOT_FOUND for k in keys
    )
    bp = _bp_tokens(plain_flat)
    if not eligible or bp is None:
        return _RescueCode.NOT_ELIGIBLE
    if layout_window is None:
        return _RescueCode.LAYOUT_LABEL
    if layout_window != (bp,):
        return _RescueCode.LAYOUT_CANDIDATE
    assessment = _bp_assess(lines, *bp)
    if assessment.reason is not None and assessment.detail != _BpDetail.NOT_IN_RESULT_COLUMN:
        return _RescueCode.ASSESS
    accepted, criteria = _bp_structure_review(reader, lines, bp, with_criteria=True)
    if not accepted:
        return _RescueCode.STRUCTURE
    if not criteria:
        return _RescueCode.NO_CRITERION
    if plain[keys[0]].value in criteria and plain[keys[1]].value in criteria:
        return _RescueCode.CRITERION_MATCH
    return _RescueCode.ACCEPTED


def _mad(values: list[float]) -> float:
    center = statistics.median(values)
    return statistics.median(abs(v - center) for v in values)


def _estimate_columns(lines: list[list[Piece]], min_samples: int) -> tuple[float, float] | None:
    """같은 표 영역의 줄들에서 (결과 열 x, 참고치 열 x)를 추정한다. 신뢰 조건을 못 채우면 None(fail-closed)."""
    return _column_estimate(lines, min_samples)[0]


def _column_estimate(lines: list[list[Piece]], min_samples: int) -> tuple[tuple[float, float] | None, str | None]:
    """_estimate_columns와 같은 판정에 실패 원인(samples·gap·spread)을 함께 돌려준다(진단용).

    참고치 열 = 줄마다 첫 참고치 토큰의 x, 결과 열 = 그 줄에서 참고치 왼쪽에 있는 결과 형태 토큰의 x.
    조건: 표본 수 ≥ min_samples, 간격 ≥ MIN_COLUMN_GAP, 각 열 MAD ≤ 간격 × MAX_MAD_RATIO.
    """
    ref_xs: list[float] = []
    res_xs: list[float] = []
    for line in lines:
        ref_idx = next((i for i, p in enumerate(line) if REF_TOKEN.search(p.text)), None)
        if ref_idx is None:
            continue
        ref_xs.append(line[ref_idx].x)
        res_xs += [p.x for p in line[:ref_idx] if VALUE_TOKEN.fullmatch(p.text.strip())]
    if len(ref_xs) < min_samples or len(res_xs) < min_samples:
        return None, "samples"
    x_res, x_ref = statistics.median(res_xs), statistics.median(ref_xs)
    gap = x_ref - x_res
    if gap < MIN_COLUMN_GAP:
        return None, "gap"
    if _mad(res_xs) > gap * MAX_MAD_RATIO or _mad(ref_xs) > gap * MAX_MAD_RATIO:
        return None, "spread"
    return (x_res, x_ref), None


class _Header(NamedTuple):
    y: float
    result_xs: list[float]
    reference_xs: list[float]


def _header_lines(lines: list[list[Piece]], page: int) -> list[_Header]:
    headers = []
    for line in lines:
        if line[0].page != page:
            continue
        compact = [(p.x, re.sub(r"\s+", "", p.text)) for p in line]
        results = [x for x, t in compact if HEADER_RESULT.fullmatch(t)]
        references = [x for x, t in compact if HEADER_REFERENCE.fullmatch(t)]
        if results or references:
            headers.append(_Header(line[0].y, results, references))
    return headers


def _table(lines: list[list[Piece]], anchor: list[Piece]) -> tuple[_Header | None, list[list[Piece]]]:
    """대상 라벨 줄이 속한 표의 머리글(없으면 None)과 표 영역의 줄들.

    위쪽 경계: 라벨 위 REGION_HALF_HEIGHT 안의 가장 가까운 머리글 줄(없으면 라벨 위 REGION_HALF_HEIGHT).
    아래쪽 경계: 라벨 아래의 가장 가까운 머리글 줄(다른 표의 시작)과 라벨 아래 REGION_HALF_HEIGHT 중 가까운 쪽.
    """
    page, y = anchor[0].page, anchor[0].y
    headers = _header_lines(lines, page)
    above = [h for h in headers if LINE_TOLERANCE < h.y - y <= REGION_HALF_HEIGHT]
    below = [h.y for h in headers if y - h.y > LINE_TOLERANCE]
    header = min(above, key=lambda h: h.y - y) if above else None
    upper = header.y if header else y + REGION_HALF_HEIGHT
    lower = max([y - REGION_HALF_HEIGHT, *below])
    region = [ln for ln in lines if ln[0].page == page and lower < ln[0].y < upper]
    return header, region


def _header_problem(header: _Header, columns: tuple[float, float] | None) -> HoldReason | None:
    if len(header.result_xs) != 1 or len(header.reference_xs) != 1:
        return HoldReason.HEADER_AMBIGUOUS
    result_x, reference_x = header.result_xs[0], header.reference_xs[0]
    if result_x >= reference_x:
        return HoldReason.HEADER_REVERSED
    if columns is not None:
        half_gap = (columns[1] - columns[0]) / 2
        if abs(result_x - columns[0]) >= half_gap or abs(reference_x - columns[1]) >= half_gap:
            return HoldReason.HEADER_MISALIGNED
    return None


def _merge_cell(cell: list[Piece]) -> tuple[str | None, HoldReason | None]:
    """결과 칸 조각을 하나의 토큰으로. 안전하게 합칠 수 없으면 (None, CELL_AMBIGUOUS)."""
    if len(cell) == 1:
        token = cell[0].text.strip()
        return (token, None) if VALUE_TOKEN.fullmatch(token) else (None, HoldReason.CELL_AMBIGUOUS)
    if len(cell) != 2:
        return None, HoldReason.CELL_AMBIGUOUS
    a, b = sorted(cell, key=lambda p: p.x)
    ta, tb = a.text.strip(), b.text.strip()
    at_decimal_point = (re.fullmatch(r"\d+", ta) and re.fullmatch(r"\.\d+", tb)) or (
        re.fullmatch(r"\d+\.", ta) and re.fullmatch(r"\d+", tb)
    )
    advance = (b.x - a.x) / (len(ta) * a.size) if a.size > 0 else -1.0
    adjacent = SPLIT_ADVANCE[0] <= advance <= SPLIT_ADVANCE[1]
    if at_decimal_point and adjacent and abs(a.y - b.y) <= SPLIT_MAX_DY:
        return ta + tb, None
    return None, HoldReason.CELL_AMBIGUOUS


@dataclass(frozen=True)
class _ColumnRead:
    token: str | None = None
    reason: HoldReason | None = None  # 열·머리글·칸을 신뢰할 수 없음
    empty_cell: bool = False  # 라벨은 찾았고 결과 칸이 비어 있음(참고치만 있는 경우 포함)


def _column_read(lines: list[list[Piece]], pattern: str, label_in_text: bool) -> _ColumnRead:
    anchors = [(line, found) for line in lines if (found := _find_label(line, pattern)) is not None]
    if not anchors:
        # 텍스트에는 라벨이 있는데 좌표 줄에서 못 찾음(라벨이 여러 줄·객체로 나뉨 등) → 보류
        return _ColumnRead(reason=HoldReason.COLUMN_UNRESOLVED if label_in_text else None)
    line, (end, rest) = anchors[0]
    if rest:  # 라벨과 값이 한 텍스트 객체에 붙어 있어 칸을 나눌 수 없음
        return _ColumnRead(reason=HoldReason.COLUMN_UNRESOLVED)
    header, region = _table(lines, line)
    columns = _estimate_columns(region, MIN_COLUMN_SAMPLES if header else MIN_COLUMN_SAMPLES_NO_HEADER)
    if header is not None and (problem := _header_problem(header, columns)) is not None:
        return _ColumnRead(reason=problem)
    if columns is None:
        return _ColumnRead(reason=HoldReason.COLUMN_UNRESOLVED)
    x_res, x_ref = columns
    half_gap = (x_ref - x_res) / 2
    cell = [p for p in line[end + 1 :] if abs(p.x - x_res) < half_gap]
    if not cell:
        return _ColumnRead(empty_cell=True)
    token, reason = _merge_cell(cell)
    return _ColumnRead(token=token, reason=reason)


# ---------------------------------------------------------------- 혼합 판정


def _agree(a: ItemResult, b: ItemResult) -> bool:
    return a.status == b.status and a.value == b.value


def _cross_column(key: str, column: _ColumnRead, plain_token: str | None) -> tuple[ItemResult, HoldReason | None]:
    """허리둘레·LDL-C·TG: column 토큰과 plain 토큰이 문자열로 같을 때만 채택. column 실패 시 plain을 쓰지 않는다.

    변환 뒤 값(특히 TG 상태)으로 비교하면 plain이 다른 행 값을 읽어도 상태가 우연히 같아 통과할 수 있으므로(P-02b) 원문 토큰으로 비교한다.
    """
    held = _TG_HELD if key == "tg_status" else _HELD
    if column.reason is not None:
        return held, column.reason
    if column.empty_cell or column.token is None:
        # 결과 칸이 비어 있음. plain이 무언가를 읽었다면 참고치를 값으로 읽었을 가능성(P-06e) → 값으로 쓰지 않는다
        return held, HoldReason.REFERENCE_SUSPECTED if plain_token is not None else None
    if column.token != plain_token:
        return held, HoldReason.MODE_MISMATCH
    return _value_item(key, column.token), None


def _check_single_checkup(flats: list[str], lines: list[list[Piece]]) -> None:
    """복수 회차 정황이면 MULTIPLE_CHECKUPS.

    관측 방식 = plain 텍스트, layout 텍스트, 좌표 줄(줄별로 조각을 이은 문자열). 라벨 출현 횟수는 방식별로 센 뒤 최댓값을 쓴다
    (같은 라벨을 여러 방식이 관측해도 더하지 않는다). 서로 다른 검진일은 세 방식에서 읽은 날짜 값의 합집합으로 본다.
    """
    sources = [*flats, *(_joined(line)[0] for line in lines)]
    dates: set[str] = set()
    for text in sources:
        dates |= set(re.findall(TEXT_PATTERNS["checkup_date"], text))
    if len(dates) > 1:
        raise CheckupPdfError(ParseErrorCode.MULTIPLE_CHECKUPS)
    for key, pattern in LABEL_PATTERNS.items():
        if key == "checkup_date":
            continue  # 같은 검진일이 머리말 등에 반복되는 것은 회차 증가가 아니다(서로 다른 날짜는 위에서 처리)
        text_counts = [len(re.findall(pattern, flat)) for flat in flats]
        coordinate_count = sum(len(re.findall(pattern, _joined(line)[0])) for line in lines)
        if max(*text_counts, coordinate_count) > 1:
            raise CheckupPdfError(ParseErrorCode.MULTIPLE_CHECKUPS)


def _text_cross(
    plain: dict[str, ItemResult],
    layout: dict[str, ItemResult],
    plain_flat: str,
    lines: list[list[Piece]],
    reader: PdfReader | None = None,
    layout_window: tuple[tuple[str, str], ...] | None = None,
) -> tuple[dict[str, ItemResult], dict[str, HoldReason]]:
    """검진일·혈압: plain과 layout이 같으면 채택. 혈압은 추가로 라벨 행의 결과 칸에 온전히 있어야 한다(_bp_assess).

    _bp_assess가 C4(NOT_IN_RESULT_COLUMN)일 때만 벡터 경계선 구조 재판정(_bp_structure_accepts)을 하고, 통과하면 채택한다.
    다른 보류 사유는 재판정하지 않는다.
    혈압이 MODE_MISMATCH이면 layout 미검출 재판정(_bp_layout_rescue)이 ACCEPTED일 때만 plain 값을 채택한다.
    두 경로는 서로 배타적이므로(일치·불일치) 라벨 페이지 선 수집은 문서당 최대 한 번이다.
    """
    items: dict[str, ItemResult] = {}
    holds: dict[str, HoldReason] = {}
    for key in ("checkup_date", "pressure_systolic", "pressure_diastolic"):
        if _agree(plain[key], layout[key]):
            items[key] = plain[key]
        else:
            items[key], holds[key] = _HELD, HoldReason.MODE_MISMATCH
    bp_keys = ("pressure_systolic", "pressure_diastolic")
    if holds.keys() & set(bp_keys):
        # 혈압은 한 쌍이다: 한쪽만 불일치해도 다른 쪽이 좌표 판정 없이 채택되지 않도록 둘 다 보류한다.
        # 예외는 layout 미검출 재판정(C2)을 통과한 경우뿐이며, 그때는 두 항목 모두 plain 값을 쓴다.
        rescued = (
            reader is not None
            and _bp_layout_rescue(plain, layout, plain_flat, lines, reader, layout_window) == _RescueCode.ACCEPTED
        )
        for key in bp_keys:
            holds.pop(key, None)
            if rescued:
                items[key] = plain[key]
            else:
                items[key], holds[key] = _HELD, HoldReason.MODE_MISMATCH
        return items, holds
    bp = _bp_tokens(plain_flat)
    if bp is not None:
        assessment = _bp_assess(lines, *bp)
        problem = assessment.reason
        if (
            assessment.detail == _BpDetail.NOT_IN_RESULT_COLUMN
            and reader is not None
            and _bp_structure_accepts(reader, lines, bp)
        ):
            problem = None
        if problem is not None:
            for key in bp_keys:
                items[key], holds[key] = _HELD, problem
    return items, holds


def map_document(reader: PdfReader) -> ParseResult:
    """열린(복호화된) 문서에서 6개 항목을 혼합 방식으로 판정한다."""
    plain_flat = _normalize("\n".join(p.extract_text(extraction_mode="plain") or "" for p in reader.pages))
    layout_raw = "\n".join(p.extract_text(extraction_mode="layout") or "" for p in reader.pages)
    layout_flat = _normalize(layout_raw)
    layout_window = _layout_bp_window(layout_raw)  # 행 구조는 정규화 전 원문에서만 볼 수 있다
    del layout_raw
    if not plain_flat and not layout_flat:
        raise CheckupPdfError(ParseErrorCode.NO_TEXT_LAYER)
    lines = _group_lines(_collect_pieces(reader))
    _check_single_checkup([plain_flat, layout_flat], lines)

    plain, layout = _text_items(plain_flat), _text_items(layout_flat)
    items, holds = _text_cross(plain, layout, plain_flat, lines, reader, layout_window)
    plain_tokens = _column_item_tokens(plain_flat)
    for label_key, key in COLUMN_ITEMS.items():
        pattern = LABEL_PATTERNS[label_key]
        column = _column_read(lines, pattern, label_in_text=re.search(pattern, plain_flat) is not None)
        items[key], reason = _cross_column(key, column, plain_tokens[key])
        if reason:
            holds[key] = reason
    del plain_flat, layout_flat, layout_window, lines, plain_tokens  # 원문·TG 수치는 이 함수 밖으로 나가지 않는다
    return ParseResult(items={k: items[k] for k in ITEMS}, hold_reasons=holds)


# ---------------------------------------------------------------- 열기·인증·출력 차단


class _CountingHandler(logging.Handler):
    """레코드를 만들거나 보관하지 않고 건수만 센다(getMessage를 호출하지 않으므로 메시지 문자열도 만들지 않는다)."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.count += 1


@contextlib.contextmanager
def _contained_output() -> Iterator[list[int]]:
    """pypdf 로그·Python 경고·stdout·stderr를 내용 없이 건수만 센다. 끝나면(예외가 나도) 원래 설정으로 돌린다.

    'pypdf'와 이미 만들어진 'pypdf.*' 로거의 핸들러를 잠시 비우고, 'pypdf'에 건수 핸들러만 둔 채 상위 전파를 끈다.
    (핸들러가 있으므로 logging.lastResort의 stderr 출력도 일어나지 않는다.)
    프로세스 전역 설정을 바꾸므로 6-2에서는 요청마다 별도 자식 프로세스에서 쓰는 것을 전제로 한다.
    """
    counter = _CountingHandler()
    root_logger = logging.getLogger("pypdf")
    names = ["pypdf"] + [n for n in logging.root.manager.loggerDict if n.startswith("pypdf.")]
    saved = {}
    for name in names:
        lg = logging.getLogger(name)
        saved[name] = (lg.handlers[:], lg.propagate, lg.disabled, lg.level)
        lg.handlers = []
        lg.disabled = False
        lg.propagate = name != "pypdf"  # 하위 로거는 'pypdf'까지만 올라오고 거기서 멈춘다
    root_logger.addHandler(counter)
    root_logger.setLevel(logging.DEBUG)
    sink = io.StringIO()
    tally = [0]
    try:
        with (
            warnings.catch_warnings(record=True) as caught,
            contextlib.redirect_stdout(sink),
            contextlib.redirect_stderr(sink),
        ):
            warnings.simplefilter("always")
            try:
                yield tally
            finally:
                tally[0] = counter.count + len(caught) + (1 if sink.getvalue() else 0)
                caught.clear()
    finally:
        for name, (handlers, propagate, disabled, level) in saved.items():
            lg = logging.getLogger(name)
            lg.handlers = handlers
            lg.propagate = propagate
            lg.disabled = disabled
            lg.setLevel(level)
        sink.close()


def _open(raw: bytes, password: str | None) -> PdfReader:
    """열고 필요하면 인증한다. 비밀번호는 그대로 넘긴다(자르기·공백 제거·정규화 없음)."""
    failure: ParseErrorCode | None = None
    reader: PdfReader | None = None
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            if password is None or password == "":
                # 사용자 비밀번호가 빈 값인 PDF(소유자 비밀번호만 설정)는 그대로 열린다
                if reader.decrypt("") == PasswordType.NOT_DECRYPTED:
                    failure = ParseErrorCode.PASSWORD_REQUIRED
            elif reader.decrypt(password) == PasswordType.NOT_DECRYPTED:
                failure = ParseErrorCode.INVALID_PASSWORD
    except Exception:  # 원래 예외는 연결하지 않는다(아래에서 except 블록 밖에서 새로 발생)
        failure = ParseErrorCode.UNSUPPORTED_ENCRYPTION if reader is not None else ParseErrorCode.INVALID_PDF
    if failure is not None or reader is None:
        raise CheckupPdfError(failure or ParseErrorCode.INVALID_PDF)
    return reader


def parse_checkup_pdf(raw: bytes, password: str | None = None) -> ParseResult:
    """PDF 바이트에서 6개 항목을 판정한다. 실패는 CheckupPdfError(code)로만 알린다.

    발생시키는 예외는 CheckupPdfError뿐이며 except 블록 밖에서 새로 만들어 __cause__·__context__가 없다.
    traceback에는 이 함수의 프레임만 남고, 그 시점에 비밀번호 지역 변수는 None이다.
    """
    failure: ParseErrorCode | None = None
    result: ParseResult | None = None
    with _contained_output() as tally:
        try:
            result = map_document(_open(raw, password))
        except CheckupPdfError as exc:
            failure = exc.code
        except Exception:  # pypdf 내부 오류 등. 원래 예외는 버린다
            failure = ParseErrorCode.EXTRACTION_FAILED
        finally:
            password = None
            raw = b""  # traceback 프레임 지역 변수에 원본 바이트가 남지 않게 한다(호출 측 참조는 그대로)
    if failure is not None or result is None:
        raise CheckupPdfError(failure or ParseErrorCode.EXTRACTION_FAILED)
    return ParseResult(items=result.items, hold_reasons=result.hold_reasons, suppressed_logs=tally[0])
