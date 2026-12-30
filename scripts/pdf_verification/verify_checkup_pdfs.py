"""실제 건강검진 결과지 PDF 로컬 검증 (4단계, Issue #217).

이 스크립트는 사용자가 Claude Code·Claude 데스크톱 앱을 모두 종료한 뒤 일반 터미널에서 직접 실행한다.

개인정보 보호 원칙
- PDF 경로·비밀번호·정답은 getpass로 숨김 입력한다. 숨김 입력이 보장되지 않으면(tty 아님, GetPassWarning) 중단한다.
- PDF는 메모리(BytesIO)에서만 처리한다. 파일 쓰기·임시 파일·네트워크 통신이 없다.
- 출력은 비식별 정보뿐이다: 판정 상태, 토큰 종류, 개수, 좌표 구간(10pt·Δy 5pt), 처리 시간, 예외 유형명, O/X·집계.
  검사 수치·검진일·TG 상태 값·추출 원문·경로·비밀번호·예외 메시지·traceback은 출력하지 않는다.
- 분석 중 Python 경고·stdout·stderr·pypdf 로그(기존 핸들러 포함)는 내용을 보관하지 않고 건수만 집계한다.
  비밀번호를 쓰는 사전 인증(--service-only 포함)도 이 차단 안에서 한다. 숨김 입력 자체만 차단 밖에서 받는다.
- 전체 보류·비교 불가·평가 0항목은 '오추출 0건'으로 표시하지 않고 '판정 불가'로 표시한다.

추출 방식: plain·layout(텍스트 규칙), column(실험용 좌표 열 방식 — 허리둘레·LDL-C·TG만 좌표로, 채택은 D6에서 결정).
신규 서비스 파서(app/services/checkup_pdf_parser.py)는 위 실험용 규칙과 별개로 실행해 [service] 구역·정답 비교(service)에만
출력한다. 서비스 파서의 보류(not_found)는 정답 비교에서 '보류'로 따로 표시해 오추출(X)과 구분한다.
--service-only를 주면 실험용 규칙(plain·layout·column)과 좌표 진단을 건너뛰고 서비스 파서만 검증한다.

결과 코드: 0 검증 완료(정답 불일치는 별도 줄에 기록) / 2 PDF 열기·읽기 실패 / 3 인증 실패 /
           4 추출 실행 오류 / 5 입력 중단·사용자 취소 / 6 예기치 않은 예외

실행(저장소 최상위, 일반 터미널):
  uv run --no-sync python -m scripts.pdf_verification.verify_checkup_pdfs --sample S1 --compare
  uv run --no-sync python -m scripts.pdf_verification.verify_checkup_pdfs --sample S1 --compare --service-only
합성 데이터 자체 점검:
  uv run --no-sync python -m scripts.pdf_verification.verify_checkup_pdfs --self-test
"""

import argparse
import contextlib
import getpass
import hashlib
import io
import json
import logging
import os
import re
import statistics
import sys
import time
import tracemalloc
import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.services import checkup_pdf_parser as service_parser
from app.services.checkup_pdf_parser import CheckupPdfError, ParseErrorCode, parse_checkup_pdf
from scripts.pdf_verification import check_pypdf_synthetic as mapping_rules
from scripts.pdf_verification.check_pypdf_synthetic import (
    LABEL_PATTERNS,
    LINE_TOLERANCE,
    PATTERNS,
    InvalidPasswordError,
    PasswordRequiredError,
    Piece,
    collect_pieces,
    find_label,
    group_lines,
    map_items,
    map_items_column,
    normalize,
    open_reader,
)

EXIT_OK, EXIT_OPEN, EXIT_AUTH, EXIT_EXTRACT, EXIT_INPUT, EXIT_UNEXPECTED = 0, 2, 3, 4, 5, 6
EXIT_LABELS = {
    EXIT_OK: "검증 완료",
    EXIT_OPEN: "PDF 열기·읽기 실패",
    EXIT_AUTH: "인증 실패",
    EXIT_EXTRACT: "추출 실행 오류",
    EXIT_INPUT: "입력 중단",
    EXIT_UNEXPECTED: "예기치 않은 예외",
}

MODES = ("plain", "layout", "column")
MODE_PAIRS = (("plain", "layout"), ("plain", "column"))
ITEMS = ("checkup_date", "waist_size", "pressure_systolic", "pressure_diastolic", "ldl_cholesterol", "tg_status")
LABELS = LABEL_PATTERNS  # 좌표 분석도 매핑과 같은 라벨 정의를 쓴다
HEADER_KEYWORDS = ("참고치", "참고", "정상", "결과", "판정", "단위")
X_BUCKET = 10  # x 좌표는 10pt 구간으로만 출력
DY_BUCKET = 5  # 인접 줄 y 차이는 5pt 구간으로만 출력
NEAR_WINDOW = 15.0  # 같은 줄에 토큰이 없을 때 위아래로 살펴볼 범위(pt)
MULTI_EXCLUDED = "평가 제외(복수 회차, D6 미확정)"
NOT_COMPARABLE = "비교 불가"
SERVICE_MULTI = "전체 보류(MULTIPLE_CHECKUPS)"
HELD = "보류"  # 서비스 파서가 값 대신 not_found로 보류함(오추출 X와 구분)


def _short_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


RULES_VERSION = _short_hash(json.dumps(PATTERNS, sort_keys=True, ensure_ascii=False).encode())
MAPPING_SOURCE_HASH = _short_hash(Path(mapping_rules.__file__).read_bytes())
VERIFY_SOURCE_HASH = _short_hash(Path(__file__).read_bytes())
SERVICE_SOURCE_HASH = _short_hash(Path(service_parser.__file__).read_bytes())


# ---------------------------------------------------------------- 입력


class InputAbortedError(Exception):
    """숨김 입력을 보장할 수 없어 중단. reason은 고정 문자열만 쓴다."""

    REASONS = {"not_tty": "터미널 아님", "getpass_warning": "숨김 입력 불가(GetPassWarning)", "empty": "빈 입력"}

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = self.REASONS.get(reason, "알 수 없음")


class PdfReadFailedError(Exception):
    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


@dataclass
class Console:
    """입출력 경로. 자체 점검에서는 모의 함수로 바꿔 끼운다."""

    getpass: Callable[[str], str] = getpass.getpass
    isatty: Callable[[], bool] = sys.stdin.isatty
    read_file: Callable[[Path], bytes] = Path.read_bytes
    out: Callable[[str], None] = print


def secure_input(con: Console, prompt: str) -> str:
    if not con.isatty():
        raise InputAbortedError("not_tty")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)  # 에코되는 입력으로 넘어가지 않게 한다
        try:
            return con.getpass(prompt)
        except getpass.GetPassWarning:
            raise InputAbortedError("getpass_warning") from None


def read_pdf_bytes(con: Console) -> bytes:
    raw_path = secure_input(con, "PDF 경로(입력 내용은 표시되지 않음): ").strip().strip("'\"")
    if not raw_path:
        raise InputAbortedError("empty")
    try:
        return con.read_file(Path(raw_path).expanduser())
    except Exception as exc:  # 경로가 출력되지 않도록 유형명만 남긴다
        raise PdfReadFailedError(type(exc).__name__) from None


# ---------------------------------------------------------------- 결과 구조


@dataclass
class ModeResult:
    text_len_bucket: str = ""
    statuses: dict[str, str] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)  # 비교용. 출력 금지
    label_counts: dict[str, int] = field(default_factory=dict)
    distinct_dates: int = 0
    open_ms: float | None = None
    extract_ms: float | None = None
    fail_closed: dict[str, str] = field(default_factory=dict)  # column 방식: 항목 → 원인
    columns: tuple[float, float] | None = None  # column 방식: (결과 열 x, 참고치 열 x)
    error: str = ""


@dataclass
class Report:
    sample_id: str
    exit_code: int = EXIT_OK
    open_result: str = ""
    encrypted: str = ""
    encryption_meta: str = ""
    auth: str = ""
    blocks_missing_password: str = ""
    blocks_wrong_password: str = ""
    pages: int = 0
    modes: dict[str, ModeResult] = field(default_factory=dict)
    multi_checkup: bool = False
    mode_agreement: dict[str, dict[str, str]] = field(default_factory=dict)  # "plain·layout" → 항목 → 일치 여부
    layout_status: dict[str, str] = field(default_factory=dict)  # 라벨 → 좌표 분석 상태
    layout_rows: dict[str, list[str]] = field(default_factory=dict)
    layout_error: str = ""
    header_keywords: list[str] = field(default_factory=list)
    comparison: dict[str, dict[str, str]] = field(default_factory=dict)  # 모드 → 항목 → O/X/미입력
    service: ModeResult | None = None  # 신규 서비스 파서 결과(실험용 모드와 별개)
    service_holds: dict[str, str] = field(default_factory=dict)  # 항목 → 내부 보류 사유 코드
    service_suppressed: int = 0  # 서비스 파서가 차단한 pypdf 로그·경고·출력 건수(내용 없음)
    service_comparison: dict[str, str] = field(default_factory=dict)  # 항목 → O/X/보류/미입력
    service_bp_gate: str = ""  # 서비스 판정 순서상 혈압이 끝난 관문(값 없음)
    service_bp_diag: str = (
        ""  # 독립 구조 진단: plain 토큰만으로 본 혈압 판정 세부 코드·구조 지표(값 없음, ① 관문 미적용)
    )
    service_bp_structure: str = ""  # 1단계 진단 전용: 혈압 행 벡터 경계선 구조(값 없음, 판정에 쓰지 않음)
    service_bp_precheck: str = ""  # 2-0 진단 전용: 혈압 재판정 조건 사전 확인(코드·개수·예/아니오만, 판정 미적용)
    pypdf_warnings: int = 0
    python_warnings: int = 0
    stderr_lines: int = 0
    stdout_lines: int = 0


# ---------------------------------------------------------------- 분석 보조


class _LogCounter(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:  # 메시지는 보관·출력하지 않는다
        self.count += 1


class _LineCounter(io.TextIOBase):
    """쓰기 내용을 보관하지 않고 줄 수만 센다(마지막 줄바꿈 없는 조각도 1줄로 센다)."""

    def __init__(self) -> None:
        super().__init__()
        self.lines = 0
        self._open_line = False

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        for ch in s:
            if ch == "\n":
                self.lines += 1
                self._open_line = False
            else:
                self._open_line = True
        return len(s)

    def total(self) -> int:
        return self.lines + (1 if self._open_line else 0)


@contextlib.contextmanager
def _quiet(report: Report) -> Iterator[None]:
    """pypdf 로그·Python 경고·stdout·stderr를 내용 없이 건수만 집계한다. 끝나면(예외가 나도) 원래 설정으로 돌린다.

    - 'pypdf'와 이미 만들어진 'pypdf.*' 로거의 기존 핸들러를 잠시 비운다(외부에서 붙인 핸들러로 메시지가 새지 않게).
      하위 로거는 'pypdf'까지만 올라오고, 'pypdf'에는 건수 핸들러만 둔 채 상위 전파를 끈다.
    - Python 경고는 기록 목록 대신 건수만 세는 showwarning으로 받는다(경고 객체·메시지를 보관하지 않는다).
    - stdout·stderr는 줄 수만 세는 스트림으로 돌린다(출력 원문을 버퍼에 쌓지 않는다).
    """
    counter = _LogCounter()
    names = ["pypdf"] + sorted(n for n in logging.root.manager.loggerDict if n.startswith("pypdf."))
    saved = {}
    for name in names:
        lg = logging.getLogger(name)
        saved[name] = (lg.handlers[:], lg.propagate, lg.disabled, lg.level)
        lg.handlers = []
        lg.disabled = False
        lg.propagate = name != "pypdf"
    root = logging.getLogger("pypdf")
    root.addHandler(counter)
    root.setLevel(logging.DEBUG)
    out, err = _LineCounter(), _LineCounter()
    warning_count = [0]

    def count_warning(*_args: Any, **_kwargs: Any) -> None:
        warning_count[0] += 1

    try:
        with warnings.catch_warnings(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            warnings.simplefilter("always")
            warnings.showwarning = count_warning  # catch_warnings가 나갈 때 원래 함수로 돌린다
            yield
    finally:
        for name, (handlers, propagate, disabled, level) in saved.items():
            lg = logging.getLogger(name)
            lg.handlers = handlers
            lg.propagate = propagate
            lg.disabled = disabled
            lg.setLevel(level)
        report.pypdf_warnings += counter.count
        report.python_warnings += warning_count[0]
        report.stdout_lines += out.total()
        report.stderr_lines += err.total()


def _len_bucket(n: int) -> str:
    return "0" if n == 0 else "<1k" if n < 1000 else "1k~5k" if n < 5000 else ">5k"


KNOWN_V, KNOWN_R = {1, 2, 4, 5}, {2, 3, 4, 5, 6}
KNOWN_LENGTH = set(range(40, 257, 8))
KNOWN_CFM = {"/V2", "/AESV2", "/AESV3", "/None"}


def _known_int(value: Any, allowed: set[int]) -> str:
    if value is None:
        return "없음"
    return str(int(value)) if isinstance(value, int) and not isinstance(value, bool) and value in allowed else "UNKNOWN"


def _masked_encryption_meta(reader: PdfReader) -> str:
    """정수·알려진 값만 출력하고 나머지는 UNKNOWN으로 가린다."""
    try:
        enc = reader.trailer["/Encrypt"].get_object()
        filt = str(enc.get("/Filter")) if str(enc.get("/Filter")) == "/Standard" else "UNKNOWN"
        cf = enc.get("/CF")
        cfm_raw = cf.get_object().get("/StdCF", {}).get("/CFM") if cf is not None else None
        cfm = "없음" if cfm_raw is None else str(cfm_raw) if str(cfm_raw) in KNOWN_CFM else "UNKNOWN"
        return (
            f"Filter={filt} V={_known_int(enc.get('/V'), KNOWN_V)} R={_known_int(enc.get('/R'), KNOWN_R)} "
            f"Length={_known_int(enc.get('/Length'), KNOWN_LENGTH)} CFM={cfm}"
        )
    except Exception:
        return "메타데이터 UNKNOWN"


def _extract_text(reader: PdfReader, mode: str) -> str:
    return "\n".join(p.extract_text(extraction_mode=mode) or "" for p in reader.pages)


def _median_ms(fn: Callable[[], Any], runs: int = 3) -> float:
    fn()  # 예열(첫 실행) 제외
    samples = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples)


def _token_kind(text: str) -> str:
    t = text.strip()
    if t in ("비해당", "미실시"):
        return t
    if re.fullmatch(r"\d+", t):
        return "정수"
    if re.fullmatch(r"\d+\.0+", t):
        return "소수(.0)"
    if re.fullmatch(r"\d+\.\d+", t):
        return "소수"
    if re.fullmatch(r"\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?", t):
        return "숫자쌍"
    if re.search(r"\d", t) and re.search(r"미만|이상|이하|초과", t):
        return "숫자+참고치기호"
    if re.search(r"\d\s*[~–-]\s*\d", t):
        return "범위"
    if re.search(r"\d", t):
        return "숫자포함기타"
    return "문자"


def _bucket(x: float) -> int:
    return int(x // X_BUCKET * X_BUCKET)


def _dy_bucket(dy: float) -> int:
    return int(DY_BUCKET * round(dy / DY_BUCKET))


# ---------------------------------------------------------------- 좌표 분석 (비식별 구조 정보)

LAYOUT_SAME_LINE = "같은 줄 토큰 있음"
LAYOUT_NO_TOKEN = "같은 줄 토큰 없음(인접 토큰 진단)"
LAYOUT_NOT_FOUND = "라벨 미발견"
LAYOUT_SPLIT = "라벨 미발견(텍스트에는 있음: 여러 줄·객체 분할 추정)"


def _nearby(pieces: list[Piece], anchor: Piece) -> str:
    """라벨 끝 조각 기준 오른쪽에서 위아래 NEAR_WINDOW 안의 가장 가까운 토큰 3개: 종류@x구간 Δy구간."""
    near = [
        p
        for p in pieces
        if p[0] == anchor[0] and p[1] > anchor[1] and LINE_TOLERANCE < abs(p[2] - anchor[2]) <= NEAR_WINDOW
    ]
    near.sort(key=lambda p: (abs(p[2] - anchor[2]), p[1]))
    return ", ".join(f"{_token_kind(p[3])}@{_bucket(p[1])} Δy{_dy_bucket(p[2] - anchor[2]):+d}" for p in near[:3])


def _layout_row(line: list[Piece], found: tuple[int, int, str], pieces: list[Piece]) -> tuple[str, str]:
    start, end, rest = found
    right = [f"{_token_kind(p[3])}@{_bucket(p[1])}" for p in line[end + 1 :]]
    if rest:  # 라벨과 같은 텍스트 객체에 붙은 나머지
        right.insert(0, f"{_token_kind(rest)}@라벨과같은객체")
    head = f"라벨@{_bucket(line[start][1])}(텍스트 객체 {end - start + 1}개)"
    if right:
        return LAYOUT_SAME_LINE, f"{head} | {', '.join(right)}"
    near = _nearby(pieces, line[end])
    return LAYOUT_NO_TOKEN, f"{head} | 위아래 ±{NEAR_WINDOW:.0f}pt: {near or '없음'}"


def analyze_layout(reader: PdfReader) -> tuple[dict[str, str], dict[str, list[str]], list[str]]:
    """라벨별 (좌표 분석 상태, 발견 줄 요약, 표 머리글 키워드@x). 값·참고치 원문은 내보내지 않는다.

    좌표 결과는 구조 진단용이며, 추출 성공·실패 판단은 텍스트 추출 결과를 기준으로 한다.
    """
    pieces = collect_pieces(reader)
    rows: dict[str, list[str]] = {k: [] for k in LABELS}
    statuses: dict[str, str] = {}
    headers: set[str] = set()
    for line in group_lines(pieces):
        for keyword in HEADER_KEYWORDS:
            headers |= {f"{keyword}@{_bucket(p[1])}" for p in line if keyword in p[3] and len(p[3].strip()) <= 6}
        for key, pattern in LABELS.items():
            found = find_label(line, pattern)
            if found is None:
                continue
            status, row = _layout_row(line, found, pieces)
            statuses.setdefault(key, status)
            rows[key].append(f"{status} | {row}")
    flat = normalize(_extract_text(reader, "plain"))
    for key, pattern in LABELS.items():
        if key not in statuses:
            statuses[key] = LAYOUT_SPLIT if re.search(pattern, flat) else LAYOUT_NOT_FOUND
    return statuses, rows, sorted(headers)


def _expect(raw: bytes, password: str | None, error: type[Exception]) -> str:
    try:
        open_reader(raw, password)
        return "아니오(열림)"
    except error:
        return "예"
    except Exception as exc:
        return f"다른 예외({type(exc).__name__})"


# ---------------------------------------------------------------- 분석


def _analyze_mode(raw: bytes, password: str | None, mode: str, extract: Callable[[PdfReader, str], str]) -> ModeResult:
    """한 추출 방식의 상태·개수·시간. 실행 오류는 유형명만 남긴다."""
    try:
        result = ModeResult(open_ms=_median_ms(lambda: open_reader(raw, password)))
        reader = open_reader(raw, password)
        if mode == "column":  # 텍스트는 plain, 허리둘레·LDL-C·TG는 좌표 열
            text = extract(reader, "plain")
            mapped, result.fail_closed, result.columns = map_items_column(reader, text)
            result.extract_ms = _median_ms(lambda: map_items_column(reader, extract(reader, "plain")))
        else:
            text = extract(reader, mode)
            mapped = map_items(text)
            result.extract_ms = _median_ms(lambda: extract(reader, mode))
        flat = normalize(text)
        result.text_len_bucket = _len_bucket(len(flat))
        result.statuses = {k: mapped[k][0] for k in ITEMS}
        result.values = {k: mapped[k][1] for k in ITEMS}
        result.label_counts = {k: len(re.findall(p, flat)) for k, p in LABELS.items()}
        result.distinct_dates = len(set(re.findall(PATTERNS["checkup_date"], flat)))
        return result
    except Exception as exc:
        return ModeResult(error=type(exc).__name__)


def _analyze_service(raw: bytes, password: str | None) -> tuple[ModeResult, dict[str, str], int]:
    """신규 서비스 파서를 직접 호출한다. 결과는 상태·값(비교용, 출력 금지)·보류 사유 코드·차단 건수만 남긴다.

    실패는 서비스 파서의 오류 코드(예: MULTIPLE_CHECKUPS)로, 그 밖의 예외는 유형명으로만 남긴다.
    처리 시간은 열기·복호화·추출·판정을 모두 포함한다(예열 1회 제외, 3회 중앙값).
    """
    try:
        parsed = parse_checkup_pdf(raw, password)
    except CheckupPdfError as exc:
        return ModeResult(error=exc.code.value), {}, 0
    except Exception as exc:
        return ModeResult(error=type(exc).__name__), {}, 0
    result = ModeResult(extract_ms=_median_ms(lambda: parse_checkup_pdf(raw, password)))
    result.statuses = {k: parsed.items[k].status.value for k in ITEMS}
    result.values = {k: parsed.items[k].value for k in ITEMS}
    tg = result.values["tg_status"]
    result.values["tg_status"] = tg.value if tg is not None else None  # TgStatus → 비교용 문자열
    holds = {k: v.value for k, v in parsed.hold_reasons.items()}
    return result, holds, parsed.suppressed_logs


_COLUMN_PROBLEMS = {"samples": "표본 부족", "gap": "간격 부족", "spread": "흩어짐"}
_BEFORE_COLUMNS = {"SPANS_OBJECTS", "LABEL_NOT_IN_LINE", "OUTSIDE_ROW"}  # 열 추정 전에 끝나는 세부 코드


def _offset_bucket(value: float | None) -> str:
    """결과 열 중심까지 거리 ÷ 열 반 간격의 구간(1 이상이면 결과 열 범위 밖)."""
    if value is None:
        return "-"
    return "<0.5" if value < 0.5 else ("0.5–1" if value < 1 else "≥1")


def _render_bp_assessment(a: Any) -> str:
    """혈압 진단 한 줄. 세부 코드·개수·Δy 5pt 구간·상대 위치 구간만 쓴다(값·원문·좌표 절댓값 없음)."""
    dy = "-" if a.nearest_dy is None else f"{_dy_bucket(a.nearest_dy)}pt"
    if a.label_in_line:
        label = "한 줄 매칭"
    elif a.label_join_dy is not None:
        label = f"한 줄 불일치·이웃 두 줄 결합 시 매칭(Δy {_dy_bucket(a.label_join_dy)}pt)"
    else:
        label = "한 줄 불일치·두 줄 결합으로도 불일치"
    if a.detail.value in _BEFORE_COLUMNS:
        columns = "-(열 추정 전 종료)"
    else:
        columns = _COLUMN_PROBLEMS.get(a.column_problem, "추정 실패") if a.column_problem else "추정됨"
    same = "-" if a.same_piece is None else ("예" if a.same_piece else "아니오")
    return (
        f"세부 {a.detail.value} | 사유 {a.reason.value if a.reason else '없음(채택)'} | 라벨 {label} | "
        f"같은 쌍 후보 {a.candidates}·행 근처 {a.near}·최근접 Δy {dy} | 머리글 {'있음' if a.header else '없음'} | "
        f"열 {columns} | 결과 열 거리(반 간격 대비) 수축기 {_offset_bucket(a.systolic_offset)}·"
        f"이완기 {_offset_bucket(a.diastolic_offset)} | 수축기·이완기 같은 조각 {same} | "
        f"결과 칸 혈압 값 종류 {a.result_values}"
    )


def _bp_service_gate(
    plain: dict[str, Any], layout: dict[str, Any], plain_flat: str, layout_raw: str, lines: list[Any], reader: PdfReader
) -> str:
    """서비스 _text_cross와 같은 순서로 혈압이 어느 관문에서 끝나는지(서비스 함수를 그대로 호출, 판정 로직 복제 없음)."""
    sp = service_parser
    keys = ("pressure_systolic", "pressure_diastolic")
    if not all(sp._agree(plain[k], layout[k]) for k in keys):
        code = sp._bp_layout_rescue(plain, layout, plain_flat, lines, reader, sp._layout_bp_window(layout_raw))
        verdict = "채택" if code == sp._RescueCode.ACCEPTED else "보류(MODE_MISMATCH 유지)"
        return f"① plain·layout 불일치 → layout 미검출 재판정(C2) {code.value} → {verdict}"
    bp = sp._bp_tokens(plain_flat)
    if bp is None:
        return "① plain·layout 일치(혈압 미검출) → 혈압 판정 없음"
    assessment = sp._bp_assess(lines, *bp)
    if assessment.reason is None:
        return "① 일치 → ③ 행·열 판정 채택"
    if assessment.detail == sp._BpDetail.NOT_IN_RESULT_COLUMN:
        return f"① 일치 → ④ C4 구조 재판정 {'채택' if sp._bp_structure_accepts(reader, lines, bp) else '보류'}"
    return f"① 일치 → ③ 행·열 판정 보류({assessment.detail.value})"


def _bp_diagnosis(raw: bytes, password: str | None) -> tuple[str, str]:
    """(서비스 관문, 독립 구조 진단). 서비스 파서 함수를 그대로 호출해 코드·구조 지표만 남긴다(판정 로직을 복제하지 않음).

    - 서비스 관문: 실제 판정 순서(① plain·layout 일치 → ③ 행·열 판정 → ④ C4 구조 재판정, 불일치면 C2 재판정).
    - 독립 구조 진단: plain 토큰만으로 _bp_assess·구조 재판정을 직접 호출한다. ① 관문을 거치지 않으므로 서비스 판정과
      다를 수 있다(예: layout 미검출로 서비스는 MODE_MISMATCH인데 독립 진단은 '구조 재판정 채택').
    텍스트에서 읽은 혈압 값은 판정 함수에 넘긴 뒤 바로 버리고 출력하지 않는다. 실패는 예외 유형명만 남긴다.
    """
    sp = service_parser
    try:
        reader = sp._open(raw, password)
        plain_flat = sp._normalize("\n".join(p.extract_text(extraction_mode="plain") or "" for p in reader.pages))
        layout_raw = "\n".join(p.extract_text(extraction_mode="layout") or "" for p in reader.pages)
        lines = sp._group_lines(sp._collect_pieces(reader))
        plain, layout = sp._text_items(plain_flat), sp._text_items(sp._normalize(layout_raw))
        gate = _bp_service_gate(plain, layout, plain_flat, layout_raw, lines, reader)
        bp = sp._bp_tokens(plain_flat)
        del plain_flat, layout_raw, plain, layout
        if bp is None:
            return gate, "텍스트에서 혈압 미검출(좌표 판정 전)"
        assessment = sp._bp_assess(lines, *bp)
        rejudged = "해당 없음"  # 2-1: C4(NOT_IN_RESULT_COLUMN)일 때만 서비스와 같은 구조 재판정 함수를 호출한다
        if assessment.detail == sp._BpDetail.NOT_IN_RESULT_COLUMN:
            rejudged = "채택" if sp._bp_structure_accepts(reader, lines, bp) else "보류"
        del bp, lines
    except Exception as exc:
        failure = f"진단 실패({type(exc).__name__})"
        return failure, failure
    return gate, f"{_render_bp_assessment(assessment)} | 구조 재판정 {rejudged}"


def _ratio_bucket(value: float | None) -> str:
    if value is None:
        return "-"
    for limit, label in ((2, "<2"), (4, "2–4"), (8, "4–8")):
        if value < limit:
            return label
    return "≥8"


def _render_bp_row_structure(s: Any, elapsed_ms: float, peak_kb: float, *, traced_time: bool = False) -> str:
    """혈압 행 구조 진단 한 줄. 상태·분류·개수·비율 구간·소요 시간만 쓴다(값·원문·좌표 절댓값 없음)."""
    match = "-" if s.matches_text is None else ("예" if s.matches_text else "아니오")
    timing = f"{elapsed_ms:.0f}ms" + ("(메모리 추적 중 측정)" if traced_time else "")
    return (
        f"상태 {s.status.value} | 페이지 선 가로 {s.h_rules}·세로 {s.v_rules}·넓은 채우기 {s.filled_areas} | "
        f"행 띠 높이(글자 크기 대비) {_ratio_bucket(s.band_ratio)} | 결과 칸 형식 {s.form.value if s.form else '-'} | "
        f"결과 칸 객체 {s.pieces}(경계 침범 {s.crossing}·불확실 {s.uncertain}) | 판정 칸 쪽 객체 {s.judgment_pieces} | "
        f"텍스트 값과 일치 {match} | 진단 추가 소요 {timing}·추가 메모리 최대 {peak_kb:.0f}KB(별도 측정)"
    )


def _bp_row_diagnosis(raw: bytes, password: str | None) -> tuple[str, str]:
    """1단계·2-0 진단 전용: 혈압 행의 벡터 경계선 구조와 재판정 사전 진단. 서비스 판정에는 쓰지 않는다.

    소요 시간·메모리는 경계선 수집과 구조 분석에 추가로 드는 몫만 잰다(열기·텍스트 추출 제외).
    시간은 메모리 추적을 끈 상태에서 한 번, 메모리는 추적을 켜고 따로 한 번 더 재서 추적 부하가 시간에 섞이지 않게 한다.
    텍스트에서 읽은 혈압 값은 일치 여부 비교에만 쓰고 바로 버린다. 실패는 예외 유형명만 남긴다.
    """
    started_tracing = not tracemalloc.is_tracing()  # 이미 다른 곳에서 추적 중이면 시간에 추적 부하가 섞인다
    try:
        reader = service_parser._open(raw, password)
        plain = service_parser._normalize(
            "\n".join(p.extract_text(extraction_mode="plain") or "" for p in reader.pages)
        )
        bp = service_parser._bp_tokens(plain)
        del plain
        lines = service_parser._group_lines(service_parser._collect_pieces(reader))
        start = time.perf_counter()
        rules, filled = service_parser._collect_rules(reader)
        structure = service_parser._bp_row_structure(lines, rules, filled, bp)
        elapsed_ms = (time.perf_counter() - start) * 1000
        precheck = service_parser._bp_precheck(lines, rules, filled, bp)  # 2-0 사전 진단(소요 시간 측정 밖)
        del rules
        if started_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        before, _ = tracemalloc.get_traced_memory()
        rules, filled = service_parser._collect_rules(reader)
        service_parser._bp_row_structure(lines, rules, filled, bp)
        _, peak = tracemalloc.get_traced_memory()
        del bp, lines, rules
    except Exception as exc:
        failure = f"진단 실패({type(exc).__name__})"
        return failure, failure
    finally:
        if started_tracing and tracemalloc.is_tracing():
            tracemalloc.stop()
    structure_line = _render_bp_row_structure(
        structure, elapsed_ms, max(peak - before, 0) / 1024, traced_time=not started_tracing
    )
    return structure_line, _render_bp_precheck(precheck)


def _share_bucket(share: float | None) -> str:
    if share is None:
        return "-"
    if share > 1:
        return "초과"
    return "<10%" if share < 0.1 else ("10–50%" if share < 0.5 else "50–100%")


def _render_bp_precheck(c: Any) -> str:
    """2-0 사전 진단 한 줄. 코드·개수·예/아니오·비율 구간만 쓴다(값·원문·판정 문구·좌표 없음)."""

    def yn(value: bool | None) -> str:
        return "-" if value is None else ("예" if value else "아니오")

    return (
        f"구조 코드 {c.code.value} | 판정 칸 닫힘 {yn(c.judgment_closed)}·객체 있음 {yn(c.judgment_objects)} | "
        f"인접 행 띠 {c.neighbors}·결과 칸 내부 경계 {c.interior} | "
        f"결과 칸 후보 {c.cell_candidates}·혈압 형태 값 {c.cell_pairs} | "
        f"판정 칸 의미 근거: 체크박스 {yn(c.checkbox)}·판정 용어 {yn(c.judgment_term)}·"
        f"기준 수식어 {yn(c.qualifier)}·다른 줄 객체 {yn(c.other_line)} | "
        f"페이지 선 수 상한 대비 {_share_bucket(c.rule_share)}"
    )


def _service_section(report: Report, raw: bytes, password: str | None) -> None:
    """서비스 파서 결과와 혈압 진단을 보고서에 채운다(호출하는 쪽의 _quiet 안에서 실행)."""
    report.service, report.service_holds, report.service_suppressed = _analyze_service(raw, password)
    if report.service.error and report.service.error != ParseErrorCode.MULTIPLE_CHECKUPS:
        report.exit_code = EXIT_EXTRACT
    if not report.service.error:
        report.service_bp_gate, report.service_bp_diag = _bp_diagnosis(raw, password)
        report.service_bp_structure, report.service_bp_precheck = _bp_row_diagnosis(raw, password)


def _mode_agreement(modes: dict[str, ModeResult]) -> dict[str, dict[str, str]]:
    """방식 쌍별 항목 일치. 한쪽이라도 실행 오류면 '비교 불가'이며, 값이 없는 것끼리 '일치'로 판정하지 않는다."""
    out: dict[str, dict[str, str]] = {}
    for a, b in MODE_PAIRS:
        ra, rb = modes.get(a), modes.get(b)
        name = f"{a}·{b}"
        if ra is None or rb is None or ra.error or rb.error:
            out[name] = dict.fromkeys(ITEMS, NOT_COMPARABLE)
            continue
        out[name] = {
            k: "일치" if (ra.statuses[k], ra.values[k]) == (rb.statuses[k], rb.values[k]) else "불일치" for k in ITEMS
        }
    return out


def analyze(
    raw: bytes,
    sample_id: str,
    ask_password: Callable[[], str],
    extract: Callable[[PdfReader, str], str] = _extract_text,
    layout: Callable[[PdfReader], tuple[dict[str, str], dict[str, list[str]], list[str]]] = analyze_layout,
    service_only: bool = False,
) -> Report:
    report = Report(sample_id=sample_id)
    password: str | None = None
    try:
        needs_password = False
        with _quiet(report):
            try:
                probe = PdfReader(BytesIO(raw))
                report.open_result = "성공"
            except Exception as exc:
                report.open_result = f"실패({type(exc).__name__})"
                report.exit_code = EXIT_OPEN
                return report
            report.encrypted = "예" if probe.is_encrypted else "아니오"
            if probe.is_encrypted:
                report.encryption_meta = _masked_encryption_meta(probe)
                report.blocks_missing_password = _expect(raw, None, PasswordRequiredError)
                report.blocks_wrong_password = _expect(raw, "__wrong-password__", InvalidPasswordError)
                try:
                    open_reader(raw, None)
                    report.auth = "비밀번호 불필요(빈 사용자 비밀번호)"
                except PasswordRequiredError:
                    needs_password = True
            else:
                report.auth = "해당 없음"

        if needs_password:
            password = ask_password()  # 숨김 입력은 stderr 캡처 밖에서 받는다
            with _quiet(report):
                try:
                    open_reader(raw, password)
                    report.auth = "인증 성공"
                except InvalidPasswordError:
                    report.auth = "인증 실패"
                    report.exit_code = EXIT_AUTH
                    return report

        with _quiet(report):
            report.pages = len(open_reader(raw, password).pages)
            _service_section(report, raw, password)
            if service_only:
                return report
            report.modes = {mode: _analyze_mode(raw, password, mode, extract) for mode in MODES}
            if any(r.error for r in report.modes.values()):
                report.exit_code = EXIT_EXTRACT
            report.multi_checkup = any(
                r.distinct_dates > 1 or any(n > 1 for n in r.label_counts.values())
                for r in report.modes.values()
                if not r.error
            )
            report.mode_agreement = _mode_agreement(report.modes)
            try:
                report.layout_status, report.layout_rows, report.header_keywords = layout(open_reader(raw, password))
            except Exception as exc:
                report.layout_error = type(exc).__name__
    finally:
        password = None
    return report


# ---------------------------------------------------------------- 정답 비교

# 비해당·미실시·없음의 입력 별칭(대소문자 구분 없음). 한글 입력도 그대로 받는다.
STATUS_ALIASES = {
    "비해당": "not_applicable",
    "na": "not_applicable",
    "n/a": "not_applicable",
    "not_applicable": "not_applicable",
    "미실시": "not_performed",
    "np": "not_performed",
    "not_performed": "not_performed",
    "없음": "not_found",
    "none": "not_found",
    "nf": "not_found",
    "not_found": "not_found",
}
TG_LEVELS = {"U": "UNDER_400", "O": "OVER_400", "K": "UNKNOWN"}
_STATUS_HINT = "비해당(na)/미실시(np)/없음(none), 건너뛰기 Enter"
TRUTH_PROMPTS = {
    "checkup_date": f"검진일(YYYY.MM.DD 또는 {_STATUS_HINT}): ",
    "waist_size": f"허리둘레(소수 첫째 자리까지, 예: 81.5 또는 {_STATUS_HINT}): ",
    "pressure_systolic": f"수축기 혈압 정수(또는 {_STATUS_HINT}): ",
    "pressure_diastolic": f"이완기 혈압 정수(또는 {_STATUS_HINT}): ",
    "ldl_cholesterol": f"LDL-C 정수(또는 {_STATUS_HINT}): ",
    "tg_status": f"TG: U=400 미만, O=400 이상, K=원인 모름, 또는 {_STATUS_HINT}: ",
}


def _parse_truth(key: str, raw: str) -> Any:
    """형식이 맞지 않으면 ValueError. 허리둘레는 소수 첫째 자리까지만 받는다(반올림하지 않음)."""
    raw = raw.strip()
    if raw == "":
        return None  # 미입력
    alias = STATUS_ALIASES.get(raw.lower())
    if key == "tg_status":
        if raw.upper() in TG_LEVELS:
            return TG_LEVELS[raw.upper()], None
        if alias is None:
            raise ValueError
        return "UNKNOWN", alias
    if alias is not None:
        return alias
    if key == "checkup_date":
        return datetime.strptime(raw, "%Y.%m.%d").date()
    if key == "waist_size":
        if not re.fullmatch(r"\d+(?:\.\d)?", raw):
            raise ValueError
        return Decimal(raw)
    if not re.fullmatch(r"\d+", raw):
        raise ValueError
    return int(raw)


def ask_truth(con: Console) -> dict[str, Any]:
    truth: dict[str, Any] = {}
    for k, prompt in TRUTH_PROMPTS.items():
        while True:
            try:
                truth[k] = _parse_truth(k, secure_input(con, prompt))
                break
            except ValueError:
                con.out("형식이 맞지 않아요. 다시 입력해 주세요(입력값은 표시되지 않음).")
    return truth


def compare(result: ModeResult, truth: dict[str, Any], multi_checkup: bool) -> dict[str, str]:
    if result.error:
        return {"전체": "비교 불가(추출 오류)"}
    if multi_checkup:
        return {"전체": MULTI_EXCLUDED}
    out: dict[str, str] = {}
    for k in ITEMS[:-1]:
        expected = truth.get(k)
        status, value = result.statuses[k], result.values[k]
        if expected is None:
            out[k] = "미입력"
        elif isinstance(expected, str):  # 비해당·미실시·없음
            out[k] = "O" if status == expected and value is None else "X"
        else:  # 날짜·정수·Decimal(허리둘레)
            out[k] = "O" if status == "extracted" and value == expected else "X"
    tg = truth.get("tg_status")
    if tg is None:
        out["tg_status"] = out["tg_원인"] = "미입력"
    else:
        expected_tg, expected_cause = tg
        out["tg_status"] = "O" if result.values["tg_status"] == expected_tg else "X"
        if expected_cause is None:
            out["tg_원인"] = "해당없음"  # U·O·K 입력: 원인 평가 대상 아님
        else:
            out["tg_원인"] = "O" if result.statuses["tg_status"] == expected_cause else "X"
    return out


def compare_service(result: ModeResult | None, truth: dict[str, Any]) -> dict[str, str]:
    """서비스 파서 정답 비교. 정답이 값인데 not_found로 돌려준 항목은 X(오추출)가 아니라 '보류'로 표시한다."""
    if result is None:
        return {}
    if result.error == ParseErrorCode.MULTIPLE_CHECKUPS:
        return {"전체": SERVICE_MULTI}
    marks = compare(result, truth, multi_checkup=False)
    if "전체" in marks:
        return marks
    for k in ITEMS[:-1]:
        expected = truth.get(k)
        if marks[k] == "X" and expected is not None and not isinstance(expected, str):
            if result.statuses[k] == "not_found":
                marks[k] = HELD
    tg = truth.get("tg_status")
    if marks["tg_status"] == "X" and tg is not None and tg[0] != "UNKNOWN":
        if result.statuses["tg_status"] == "not_found":
            marks["tg_status"] = HELD
    return marks


def _tally_service(marks: list[str]) -> str:
    evaluated = sum(m in ("O", "X", HELD) for m in marks)
    return (
        f"평가 {evaluated}/일치 {marks.count('O')}/오추출 {marks.count('X')}/보류 {marks.count(HELD)}/"
        f"미입력 {marks.count('미입력')}"
    )


def summarize_service(marks: dict[str, str]) -> str:
    if "전체" in marks:
        return marks["전체"]
    core = [marks[k] for k in ITEMS[:-1]]
    return (
        f"5개 항목 {_tally_service(core)} | TG 상태 {_tally_service([marks['tg_status']])} | "
        f"TG 원인 {_tally([marks['tg_원인']])}"
    )


def _tally(marks: list[str]) -> str:
    evaluated = sum(m in ("O", "X") for m in marks)
    return f"평가 {evaluated}/일치 {marks.count('O')}/불일치 {marks.count('X')}/미입력 {marks.count('미입력')}"


def summarize(marks: dict[str, str]) -> str:
    """5개 항목, TG 상태, TG 원인을 따로 집계한다. TG 원인 '해당없음'은 평가 대상에서 뺀다."""
    if "전체" in marks:
        return marks["전체"]
    core = [marks[k] for k in ITEMS[:-1]]
    return f"5개 항목 {_tally(core)} | TG 상태 {_tally([marks['tg_status']])} | TG 원인 {_tally([marks['tg_원인']])}"


# ---------------------------------------------------------------- 출력


def _render_mode(mode: str, r: ModeResult) -> list[str]:
    if r.error:
        return [f"[{mode}] 추출 실패({r.error})"]
    scope = "추출+열 매핑" if mode == "column" else "추출(열기 제외)"
    lines = [
        f"[{mode}] 텍스트 길이 {r.text_len_bucket} | 열기·복호화 중앙값 {r.open_ms:.0f}ms | "
        f"{scope} 중앙값 {r.extract_ms:.0f}ms (예열 1회 제외, 3회)",
        f"[{mode}] 상태: " + ", ".join(f"{k}={r.statuses[k]}" for k in ITEMS),
        f"[{mode}] TG UNKNOWN 여부: {'예' if r.values['tg_status'] == 'UNKNOWN' else '아니오'}",
    ]
    if mode == "column":
        cols = f"결과열@{_bucket(r.columns[0])}, 참고치열@{_bucket(r.columns[1])}" if r.columns else "추정 불가"
        closed = ", ".join(f"{k}={v}" for k, v in r.fail_closed.items()) or "없음"
        lines.append(f"[column] 열 추정: {cols} | fail-closed: {closed}")
    else:
        lines.append(
            f"[{mode}] 라벨 일치 횟수: "
            + ", ".join(f"{k}={n}" for k, n in r.label_counts.items())
            + f" | 서로 다른 검진일 수: {r.distinct_dates}"
        )
    return lines


def _render_layout(report: Report) -> list[str]:
    if report.layout_error:
        return [f"좌표 분석: 분석 예외({report.layout_error})"]
    lines = []
    if report.header_keywords:
        lines.append("표 머리글 키워드@x: " + ", ".join(report.header_keywords))
    for key, status in report.layout_status.items():
        rows = report.layout_rows.get(key, [])
        if not rows:
            lines.append(f"좌표 {key}: {status}")
        lines += [f"좌표 {key}#{i}: {row}" for i, row in enumerate(rows, 1)]
    if lines:
        lines.append("좌표 참고: 구조 진단용이며 추출 성공·실패는 텍스트 추출 결과로 판단")
    return lines


def _render_service(report: Report) -> list[str]:
    """신규 서비스 파서 구역. 실험용 규칙(plain·layout·column) 결과와 섞지 않는다. 값은 출력하지 않는다."""
    r = report.service
    if r is None:
        return []
    lines = [
        f"--- 신규 서비스 파서(app/services/checkup_pdf_parser.py) | 소스 {SERVICE_SOURCE_HASH} | 실험용 규칙과 별개"
    ]
    if r.error:
        lines.append(f"[service] 처리 결과: 오류 코드 {r.error}")
    else:
        holds = ", ".join(f"{k}={v}" for k, v in report.service_holds.items()) or "없음"
        lines += [
            f"[service] 처리 중앙값 {r.extract_ms:.0f}ms (열기·복호화·추출·판정 포함, 예열 1회 제외, 3회)",
            "[service] 상태: " + ", ".join(f"{k}={r.statuses[k]}" for k in ITEMS),
            f"[service] TG UNKNOWN 여부: {'예' if r.values['tg_status'] == 'UNKNOWN' else '아니오'}",
            f"[service] 보류 사유: {holds}",
            f"[service] 혈압 서비스 관문(실제 판정 순서): {report.service_bp_gate or '-'}",
            f"[service] 혈압 독립 구조 진단(plain 토큰, ① 관문 미적용): {report.service_bp_diag or '-'}",
            f"[service] 혈압 행 구조 진단(1단계, 판정 미적용): {report.service_bp_structure or '-'}",
            f"[service] 혈압 재판정 진단(2-0, 판정 미적용): {report.service_bp_precheck or '-'}",
            f"[service] 차단한 pypdf 로그·경고·출력(내용 미출력): {report.service_suppressed}건",
        ]
    if report.service_comparison:
        marks = report.service_comparison
        lines.append("정답 비교(service): " + ", ".join(f"{k}={v}" for k, v in marks.items()))
        lines.append(f"정답 집계(service): {summarize_service(marks)}")
        lines.append(f"정답 불일치(서비스 파서): {_mismatch_summary(marks, (HELD,))}")
    return lines


def _mismatch_summary(marks: dict[str, str], held_marks: tuple[str, ...] = ()) -> str:
    """정답 불일치 한 줄. 전체 보류·비교 불가·평가 0항목은 '0건'으로 쓰지 않고 판정 불가로 표시한다(성공으로 읽히지 않게)."""
    if "전체" in marks:
        return f"판정 불가({marks['전체']}) — 항목 비교를 하지 않았으므로 성공이 아님"
    values = [marks[k] for k in ITEMS if k in marks]
    evaluated = sum(v in ("O", "X", *held_marks) for v in values)
    if evaluated == 0:
        return "판정 불가(평가 0항목: 정답 미입력 또는 해당 없음) — 성공이 아님"
    text = f"오추출 {values.count('X')}건"
    if held_marks:
        text += f", 보류 {sum(v in held_marks for v in values)}건"
    return f"{text} (평가 {evaluated}항목)"


def render(report: Report) -> str:
    lines = [
        f"=== {report.sample_id} | 규칙 {RULES_VERSION} | 매핑 소스 {MAPPING_SOURCE_HASH} | "
        f"검증 소스 {VERIFY_SOURCE_HASH} | pypdf {version('pypdf')}",
        f"결과 코드: {report.exit_code}({EXIT_LABELS[report.exit_code]})",
        f"열기: {report.open_result} | 암호화: {report.encrypted or '-'} {report.encryption_meta}".rstrip(),
    ]
    if report.auth:
        lines.append(
            f"인증: {report.auth} | 미입력 차단: {report.blocks_missing_password or '-'} | "
            f"오입력 차단: {report.blocks_wrong_password or '-'} | 페이지 수: {report.pages}"
        )
    for mode, r in report.modes.items():
        lines += _render_mode(mode, r)
    if report.modes:
        lines.append(f"복수 회차 감지: {'예' if report.multi_checkup else '아니오'}")
    for pair, result in report.mode_agreement.items():
        lines.append(f"{pair} 결과 일치: " + ", ".join(f"{k}={v}" for k, v in result.items()))
    if report.modes:
        lines += _render_layout(report)
    for mode, result in report.comparison.items():
        lines.append(f"정답 비교({mode}): " + ", ".join(f"{k}={v}" for k, v in result.items()))
        lines.append(f"정답 집계({mode}): {summarize(result)}")
    if report.comparison:
        counts = ", ".join(f"{m} {_mismatch_summary(r)}" for m, r in report.comparison.items())
        lines.append(f"정답 불일치: {counts}")
    lines += _render_service(report)
    lines.append(
        f"경고·stderr(내용 미출력): pypdf {report.pypdf_warnings}건, "
        f"Python 경고 {report.python_warnings}건, stderr {report.stderr_lines}줄, stdout {report.stdout_lines}줄"
    )
    return "\n".join(lines)


# ---------------------------------------------------------------- 실행 경로


def run(argv: list[str], con: Console | None = None, analyze_fn: Callable[..., Report] = analyze) -> int:
    con = con or Console()
    parser = argparse.ArgumentParser(description="실제 건강검진 PDF 로컬 검증(비식별 출력)")
    parser.add_argument("--sample", help="샘플 ID(S1~S99). 파일명은 쓰지 않는다")
    parser.add_argument("--compare", action="store_true", help="정답을 숨김 입력해 일치 여부만 출력")
    parser.add_argument("--self-test", action="store_true", help="합성 데이터로 동작·출력 안전성 점검")
    parser.add_argument(
        "--service-only", action="store_true", help="실험용 규칙·좌표 진단을 건너뛰고 신규 서비스 파서만 검증"
    )
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.sample or not re.fullmatch(r"S\d{1,2}", args.sample):
        parser.error("--sample 은 S1~S99 형식이어야 해요")

    sample = args.sample
    raw: bytes | None = None
    truth: dict[str, Any] | None = None
    try:
        raw = read_pdf_bytes(con)

        def ask() -> str:
            return secure_input(con, "PDF 비밀번호(표시되지 않음): ")

        report = analyze_fn(raw, sample, ask, service_only=True) if args.service_only else analyze_fn(raw, sample, ask)
        if args.compare and report.exit_code in (EXIT_OK, EXIT_EXTRACT) and (report.modes or report.service):
            truth = ask_truth(con)
            report.comparison = {m: compare(r, truth, report.multi_checkup) for m, r in report.modes.items()}
            report.service_comparison = compare_service(report.service, truth)
        con.out(render(report))
        return report.exit_code
    except InputAbortedError as exc:
        con.out(f"=== {sample} | 입력 중단({exc.reason}) | 결과 코드: {EXIT_INPUT}")
        return EXIT_INPUT
    except (KeyboardInterrupt, EOFError):
        con.out(f"=== {sample} | 사용자 취소 | 결과 코드: {EXIT_INPUT}")
        return EXIT_INPUT
    except PdfReadFailedError as exc:
        con.out(f"=== {sample} | PDF 읽기 실패({exc.kind}) | 결과 코드: {EXIT_OPEN}")
        return EXIT_OPEN
    except Exception as exc:  # 예외 메시지·traceback을 출력하지 않는다
        con.out(f"=== {sample} | 처리 중단: {type(exc).__name__} | 결과 코드: {EXIT_UNEXPECTED}")
        return EXIT_UNEXPECTED
    finally:
        raw = None
        truth = None


def _safe_excepthook(exc_type: type[BaseException], _exc: BaseException, _tb: Any) -> None:
    print(f"처리 중단: {exc_type.__name__} (상세 내용은 출력하지 않음)")


# ---------------------------------------------------------------- 자체 점검(합성 데이터·모의 입력)


def _marks(text: str, mode: str) -> dict[str, str]:
    """출력에서 '정답 비교(mode)' 줄을 항목 → 표시 사전으로 되읽는다."""
    prefix = f"정답 비교({mode}): "
    line = next((ln[len(prefix) :] for ln in text.splitlines() if ln.startswith(prefix)), None)
    if line is None:
        return {}
    if line.startswith("전체="):
        return {"전체": line[len("전체=") :]}
    return dict(part.split("=", 1) for part in line.split(", "))


def _agreement(text: str, pair: str) -> set[str]:
    prefix = f"{pair} 결과 일치: "
    line = next((ln[len(prefix) :] for ln in text.splitlines() if ln.startswith(prefix)), "")
    return {part.split("=", 1)[1] for part in line.split(", ") if "=" in part}


def self_test() -> int:  # noqa: C901, PLR0915 — 점검 사례 나열
    from app.tests.assessment_apis.synthetic_pdf import (
        Row,
        TextRun,
        bp_structure_page,
        build_checkup_pdf,
        build_pdf,
        default_rows,
        encrypt_pdf,
        four_column_page,
        table_runs,
    )

    password = "selftest-pw-5821"
    mock_path = "/mock/secret/patient_kim.pdf"
    rows = default_rows(checkup_date="2024.09.27", waist="83", blood_pressure="117 / 73", ldl="137", tg="211")
    ldl_alt = [
        Row("저밀도 콜레스트롤(mg/dL)", r.value, r.reference) if r.label.startswith("저밀도") else r for r in rows
    ]
    pdf_enc = encrypt_pdf(build_checkup_pdf(rows), password)
    pdf_nolipid = build_checkup_pdf(default_rows(ldl="비해당", tg="비해당"))
    pdf_multi = build_pdf([table_runs(rows), table_runs(default_rows(checkup_date="2023.05.02"))])
    pdf_reversed = build_checkup_pdf(rows, value_first=True)
    pdf_waist = build_checkup_pdf(default_rows(waist="81.5"))
    pdf_ldl_alt = build_checkup_pdf(ldl_alt)
    pdf_ref_only = build_checkup_pdf([Row(r.label, None, "130") if r.label.startswith("저밀도") else r for r in rows])
    pdf_no_ldl = build_checkup_pdf([r for r in rows if not r.label.startswith("저밀도")])
    # 혈압 행의 값·참고치를 라벨보다 8pt 아래로 옮겨 '같은 줄 토큰 없음'을 재현한다(실제 결과지의 혈압 진단 상황).
    shifted = [TextRun(r.x, r.y - 8, r.text) if r.text in ("117 / 73", "120/80 미만") else r for r in table_runs(rows)]
    pdf_bp_shift = build_pdf([shifted])
    truth_s91 = ["2024.09.27", "83", "117", "73", "137", "U"]
    all_o = dict.fromkeys(ITEMS, "O") | {"tg_원인": "해당없음"}
    blank5 = dict.fromkeys(ITEMS[:-1], "미입력")

    results: list[tuple[str, bool]] = []
    outputs: list[str] = []

    def check(name: str, ok: bool) -> None:
        results.append((name, ok))

    def run_mock(
        inputs: list[Any],
        data: bytes | Exception,
        *,
        tty: bool = True,
        analyze_fn: Callable[..., Report] = analyze,
        extra_args: tuple[str, ...] = (),
    ) -> tuple[int, str]:
        it, collected = iter(inputs), []

        def fake_getpass(_prompt: str) -> str:
            item = next(it)
            if isinstance(item, BaseException):
                raise item
            return item() if callable(item) else item

        def fake_read(_path: Path) -> bytes:
            if isinstance(data, Exception):
                raise data
            return data

        con = Console(getpass=fake_getpass, isatty=lambda: tty, read_file=fake_read, out=collected.append)
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            code = run(["--sample", "S9", "--compare", *extra_args], con, analyze_fn)
        text = "\n".join(collected) + out_buf.getvalue() + err_buf.getvalue()
        outputs.append(text)
        return code, text

    def modes_equal(text: str, expected: dict[str, str], modes: tuple[str, ...] = MODES) -> bool:
        return all(_marks(text, m) == expected for m in modes)

    # 1. 분석 함수 직접 호출 (기존 S91~S94 유지)
    r91 = analyze(pdf_enc, "S91", lambda: password)
    check("S91 미입력 차단=예", r91.blocks_missing_password == "예")
    check("S91 오입력 차단=예", r91.blocks_wrong_password == "예")
    check("S91 인증 성공", r91.auth == "인증 성공" and r91.exit_code == EXIT_OK)
    check("S91 암호화 메타 마스킹 형식", r91.encryption_meta == "Filter=/Standard V=5 R=6 Length=256 CFM=/AESV3")
    check("S91 좌표: 같은 줄 토큰 있음", r91.layout_status.get("ldl_cholesterol") == LAYOUT_SAME_LINE)
    r92 = analyze(pdf_nolipid, "S92", lambda: "")
    check("S92 TG UNKNOWN", r92.modes["plain"].values["tg_status"] == "UNKNOWN")
    r93 = analyze(pdf_multi, "S93", lambda: "")
    check("S93 복수 회차 감지", r93.multi_checkup and r93.modes["plain"].distinct_dates == 2)
    r94 = analyze(pdf_reversed, "S94", lambda: "")
    check("S94 plain·layout 불일치 감지", "불일치" in r94.mode_agreement["plain·layout"].values())
    expected_94 = {"waist_size": Decimal("83"), "ldl_cholesterol": 137, "tg_status": "UNDER_400"}
    check(
        "S94 column 방식은 순서 역전에도 정확",
        all(r94.modes["column"].values[k] == v for k, v in expected_94.items()),
    )
    # 신규 서비스 파서(실험용 규칙과 별개 구역)
    check(
        "SV1 서비스 파서 6개 항목 추출·보류 없음",
        r91.service is not None
        and not r91.service.error
        and set(r91.service.statuses.values()) == {"extracted"}
        and not r91.service_holds,
    )
    check(
        "SV2 서비스 파서 복수 회차 → MULTIPLE_CHECKUPS",
        r93.service is not None and r93.service.error == "MULTIPLE_CHECKUPS",
    )
    truth_94 = {
        "checkup_date": datetime(2024, 9, 27).date(),
        "waist_size": Decimal("83"),
        "pressure_systolic": 117,
        "pressure_diastolic": 73,
        "ldl_cholesterol": 137,
    }
    check(
        "SV3 서비스 파서 순서 역전 → 오값 없음(보류만)",
        r94.service is not None
        and all(r94.service.statuses[k] == "not_found" or r94.service.values[k] == v for k, v in truth_94.items())
        and r94.service.values["tg_status"] in ("UNDER_400", "UNKNOWN")
        and bool(r94.service_holds),
    )
    r95 = analyze(pdf_no_ldl, "S95", lambda: "")
    check("S95 좌표: 라벨 미발견", r95.layout_status.get("ldl_cholesterol") == LAYOUT_NOT_FOUND)
    r96 = analyze(pdf_bp_shift, "S96", lambda: "")
    bp_rows = r96.layout_rows.get("blood_pressure", [])
    check(
        "S96 좌표: 같은 줄 토큰 없음 + 인접 진단",
        r96.layout_status.get("blood_pressure") == LAYOUT_NO_TOKEN and any("Δy" in row for row in bp_rows),
    )

    def broken_layout(_reader: PdfReader) -> Any:
        raise RuntimeError(f"LEAKMARK-layout {mock_path}")

    r97 = analyze(build_checkup_pdf(rows), "S97", lambda: "", layout=broken_layout)
    check("S97 좌표: 분석 예외 표시", "좌표 분석: 분석 예외(RuntimeError)" in render(r97))
    outputs += [render(r) for r in (r91, r92, r93, r94, r95, r96, r97)]

    # 2. 실제 입력 경로(run)를 모의 입력으로 점검 — 항목별 기대값 표와 비교
    code, text = run_mock([mock_path, password, *truth_s91], pdf_enc)
    check("R1 정상 완료 코드 0", code == EXIT_OK)
    check("R1 세 방식 모두 6개 항목 O", modes_equal(text, all_o))
    check("R1 집계 줄", "정답 집계(plain): 5개 항목 평가 5/일치 5/불일치 0/미입력 0 | TG 상태 평가 1/일치 1" in text)
    check("R1 서비스 파서 6개 항목 O(별도 구역)", _marks(text, "service") == all_o and "--- 신규 서비스 파서" in text)
    check("R1 서비스 불일치 줄", "정답 불일치(서비스 파서): 오추출 0건, 보류 0건" in text)
    example = text

    def fail_layout(reader: PdfReader, mode: str) -> str:
        if mode == "layout":
            raise RuntimeError(f"LEAKMARK-extract {mock_path}")
        return _extract_text(reader, mode)

    code, text = run_mock(
        [mock_path, password, *truth_s91],
        pdf_enc,
        analyze_fn=lambda raw, sid, ask: analyze(raw, sid, ask, extract=fail_layout),
    )
    check("R2 추출 실패 코드 4", code == EXIT_EXTRACT)
    check("R2 plain·layout 비교 불가", _agreement(text, "plain·layout") == {NOT_COMPARABLE})
    check("R2 plain·column은 정상 비교", _agreement(text, "plain·column") == {"일치"})
    check("R2 layout 정답 비교 불가·나머지 O", _marks(text, "layout") == {"전체": "비교 불가(추출 오류)"})
    check("R2 plain·column 정답 O", modes_equal(text, all_o, ("plain", "column")))

    def warn_then_echo() -> str:
        warnings.warn("echo", getpass.GetPassWarning, stacklevel=1)
        return "SHOULD-NOT-BE-READ"

    code, text = run_mock([warn_then_echo], pdf_enc)
    check("R3 GetPassWarning 중단 코드 5", code == EXIT_INPUT and "GetPassWarning" in text)
    code, text = run_mock([mock_path], pdf_enc, tty=False)
    check("R3b 터미널 아님 중단 코드 5", code == EXIT_INPUT and "터미널 아님" in text)
    code, text = run_mock([mock_path, KeyboardInterrupt()], pdf_enc)
    check("R4 비밀번호 입력 중 취소 코드 5", code == EXIT_INPUT and "사용자 취소" in text)
    code, text = run_mock([EOFError()], pdf_enc)
    check("R4b 경로 입력 중 EOF 코드 5", code == EXIT_INPUT and "사용자 취소" in text)
    code, text = run_mock([mock_path, *truth_s91[:2], KeyboardInterrupt()], pdf_nolipid)
    check("R4c 정답 입력 중 취소 코드 5", code == EXIT_INPUT)
    code, text = run_mock([mock_path], os.urandom(512))
    check("R5 PDF 열기 실패 코드 2", code == EXIT_OPEN)
    code, text = run_mock([mock_path], FileNotFoundError(2, "No such file", mock_path))
    check("R5b 파일 읽기 실패 코드 2", code == EXIT_OPEN and "FileNotFoundError" in text)
    code, text = run_mock([mock_path, "wrong-pass-0000"], pdf_enc)
    check("R6 인증 실패 코드 3", code == EXIT_AUTH and "인증 실패" in text)

    def boom(*_args: Any, **_kwargs: Any) -> Report:
        raise ValueError(f"LEAKMARK-unexpected {mock_path} {password}")

    code, text = run_mock([mock_path], pdf_enc, analyze_fn=boom)
    check("R7 예기치 않은 예외 코드 6", code == EXIT_UNEXPECTED and "ValueError" in text)
    code, text = run_mock([mock_path, *truth_s91], pdf_multi)
    # 6-1 보완 3차: 전체 보류를 '0건'(성공처럼)으로 표시하지 않도록 기대 문구를 바꿨다(요청 사항 4). 이전 기대: 'plain 0건, ...'
    check(
        "R8 복수 회차 평가 제외",
        modes_equal(text, {"전체": MULTI_EXCLUDED})
        and all(f"{m} 판정 불가({MULTI_EXCLUDED})" in text for m in MODES)
        and "plain 0건" not in text,
    )
    check("R8 서비스 파서 전체 보류", _marks(text, "service") == {"전체": SERVICE_MULTI} and code == EXIT_OK)
    check(
        "R8 서비스 파서 전체 보류는 판정 불가로 표시",
        f"정답 불일치(서비스 파서): 판정 불가({SERVICE_MULTI})" in text and "오추출 0건" not in text,
    )
    code, text = run_mock([mock_path, "", "", "", "", "", ""], pdf_waist)
    # 실험용 3방식(한 줄) + 서비스 1 = 4곳. 최초 작성 시 2로 잘못 셌다(동작이 아니라 기대 개수 산정 오류)
    check(
        "Q4 정답 전부 미입력은 판정 불가(평가 0항목)",
        text.count("판정 불가(평가 0항목") == 4 and "오추출 0건" not in text,
    )

    nolipid_ok = blank5 | {"ldl_cholesterol": "O", "tg_status": "O", "tg_원인": "O"}
    code, text = run_mock([mock_path, "", "", "", "", "비해당", "비해당"], pdf_nolipid)
    check("R9a TG 원인 비해당 일치(한글)", modes_equal(text, nolipid_ok))
    code, text = run_mock([mock_path, "", "", "", "", "비해당", "미실시"], pdf_nolipid)
    check("R9b TG 원인 미실시 불일치", modes_equal(text, nolipid_ok | {"tg_원인": "X"}))
    code, text = run_mock([mock_path, "", "", "", "", "NA", "n/a"], pdf_nolipid)
    check("R10a 영문 별칭 NA·n/a", modes_equal(text, nolipid_ok))
    code, text = run_mock([mock_path, "", "", "", "", "not_applicable", "NP"], pdf_nolipid)
    check("R10b 영문 별칭 not_applicable·NP", modes_equal(text, nolipid_ok | {"tg_원인": "X"}))
    code, text = run_mock([mock_path, "", "", "", "", "none", "nf"], pdf_nolipid)
    check(
        "R10c 영문 별칭 none·nf(없음) → 비해당 결과와 불일치",
        modes_equal(text, blank5 | {"ldl_cholesterol": "X", "tg_status": "O", "tg_원인": "X"}),
    )

    waist_only = blank5 | {"waist_size": "O", "tg_status": "미입력", "tg_원인": "미입력"}
    code, text = run_mock([mock_path, "", "81.55", "81.5", "", "", "", ""], pdf_waist)
    check("R11 허리둘레 소수 정답 81.5 O", modes_equal(text, waist_only))
    check("R11 둘째 자리 정답은 재입력 요청", text.count("형식이 맞지 않아요") == 1)
    code, text = run_mock([mock_path, *truth_s91], pdf_ldl_alt)
    check("R12 LDL '콜레스트롤' 표기 세 방식 O", modes_equal(text, all_o))
    ref_truth = [*truth_s91[:4], "없음", truth_s91[5]]
    code, text = run_mock([mock_path, *ref_truth], pdf_ref_only)
    check("R13 P-06e plain은 X(미해결 유지)", _marks(text, "plain").get("ldl_cholesterol") == "X")
    check("R13 P-06e column은 O", _marks(text, "column") == all_o)
    check("R13 P-06e 서비스 파서는 O", _marks(text, "service") == all_o)

    # 혈압 값 객체 바로 뒤(40pt)에 기호 없는 참고치 '80'을 둔다 → plain·layout 모두 '73' + '80'을 '7380'으로 결합
    glued = [TextRun(340, r.y, "80") if r.text == "120/80 미만" else r for r in table_runs(rows)]
    code, text = run_mock([mock_path, password, *truth_s91], encrypt_pdf(build_pdf([glued]), password))
    check("R14 혈압 결합: 실험용 plain 이완기 X(오추출)", _marks(text, "plain").get("pressure_diastolic") == "X")
    held_bp = all_o | {"pressure_systolic": HELD, "pressure_diastolic": HELD}
    check("R14 혈압 결합: 서비스 파서는 보류(오추출 0)", _marks(text, "service") == held_bp)
    check("R14 서비스 보류 사유 코드 출력", "pressure_diastolic=VALUE_SPANS_OBJECTS" in text)
    code, text = run_mock([mock_path, password, *truth_s91], pdf_enc, extra_args=("--service-only",))
    check(
        "R15 --service-only: 실험용 구역 없음·서비스 6개 O",
        code == EXIT_OK and "[plain]" not in text and "좌표 " not in text and _marks(text, "service") == all_o,
    )
    # D. 혈압 진단 줄(6-1 보완 4차, 실행 전 확정): 정상 OK, 행 밖 OUTSIDE_ROW, 참고치 열 없음 COLUMNS_UNRESOLVED(표본 부족)
    diag = "[service] 혈압 독립 구조 진단(plain 토큰, ① 관문 미적용): "
    check("D1 혈압 진단: 정상은 세부 OK·채택", f"{diag}세부 OK | 사유 없음(채택)" in text)
    below = [TextRun(r.x, r.y - 15, r.text) if r.text in ("117 / 73", "120/80 미만") else r for r in table_runs(rows)]
    code, text = run_mock([mock_path, *[""] * 6], build_pdf([below]))
    check("D2 혈압 진단: 행 밖 OUTSIDE_ROW", f"{diag}세부 OUTSIDE_ROW | 사유 VALUE_NOT_IN_RESULT_CELL" in text)
    no_ref = build_checkup_pdf([Row(r.label, r.value, None) for r in rows])
    code, text = run_mock([mock_path, *[""] * 6], no_ref)
    check(
        "D3 혈압 진단: 참고치 열 없음 COLUMNS_UNRESOLVED(표본 부족)",
        f"{diag}세부 COLUMNS_UNRESOLVED" in text and "| 열 표본 부족 |" in text,
    )
    # 혈압 행 구조 진단(1단계, 실행 전 확정): 벡터 선 없는 합성 PDF는 NO_RULES_ON_PAGE, 구조 PDF는 RESOLVED·PAIR_UNIT·일치
    row_diag = "[service] 혈압 행 구조 진단(1단계, 판정 미적용): "
    check("D5 혈압 행 구조: 벡터 선 없음 NO_RULES_ON_PAGE", f"{row_diag}상태 NO_RULES_ON_PAGE" in text)
    # 혈압 재판정 사전 진단(2-0, 실행 전 확정): 선 없음 NOT_RESOLVED·의미 근거 '-', C4 배치 STRUCTURE_OK·의미 근거 모두 예
    pre_diag = "[service] 혈압 재판정 진단(2-0, 판정 미적용): "
    check(
        "D6 재판정 진단: 선 없음 NOT_RESOLVED·의미 근거 '-'",
        f"{pre_diag}구조 코드 NOT_RESOLVED" in text and "체크박스 -·판정 용어 -·기준 수식어 -·다른 줄 객체 -" in text,
    )
    c4_runs, c4_ops = four_column_page(blood="plain", columns=(50, 90, 150, 330, 560), bp_value_dy=-5)
    code, text = run_mock([mock_path, *[""] * 6], build_pdf([c4_runs], [c4_ops]))
    pre_line = next((ln for ln in text.splitlines() if ln.startswith(pre_diag)), "")
    check(
        "D7 재판정 진단: C4 배치 STRUCTURE_OK·의미 근거 모두 예·인접 2·내부 0",
        "구조 코드 STRUCTURE_OK" in pre_line
        and "체크박스 예·판정 용어 예·기준 수식어 예·다른 줄 객체 예" in pre_line
        and "인접 행 띠 2·결과 칸 내부 경계 0" in pre_line,
    )
    check(
        "D9 구조 재판정(2-1): C4 배치는 채택·서비스 혈압 O",
        "| 구조 재판정 채택" in text
        and "pressure_systolic=extracted" in text.replace(" ", "")
        and "pressure_diastolic=extracted" in text.replace(" ", ""),
    )
    gate = "[service] 혈압 서비스 관문(실제 판정 순서): "
    check(
        "G1 서비스 관문: S1형(C4 배치)은 ① 일치 → ④ C4 구조 재판정 채택",
        f"{gate}① 일치 → ④ C4 구조 재판정 채택" in text,
    )
    s4_runs, s4_ops = four_column_page(blood="plain", columns=(50, 90, 150, 330, 560), bp_value_dy=0)
    code, s4_text = run_mock([mock_path, *[""] * 6], build_pdf([s4_runs], [s4_ops]))
    check(
        "G2 서비스 관문: S4형(layout 미검출)은 ① 불일치 → C2 ACCEPTED·서비스 혈압 extracted",
        f"{gate}① plain·layout 불일치 → layout 미검출 재판정(C2) ACCEPTED → 채택" in s4_text
        and "pressure_systolic=extracted" in s4_text.replace(" ", ""),
    )
    check(
        "G3 독립 구조 진단은 ① 관문과 별개로 표시(S4형: C4 구조 재판정 채택)",
        f"{diag}세부 NOT_IN_RESULT_COLUMN" in s4_text and "| 구조 재판정 채택" in s4_text,
    )
    gate_line = next((ln for ln in s4_text.splitlines() if ln.startswith(gate)), "")
    check(
        "G4 서비스 관문 줄: 합성 값·판정 문구 미출력",
        bool(gate_line) and not any(s in gate_line for s in ("118", "76", "120/80", "□", "정상", "미만", "mmHg")),
    )
    check(
        "D8 재판정 진단 줄: 합성 값·판정 문구 미출력",
        bool(pre_line)
        and not any(s in pre_line for s in ("118", "76", "120/80", "□", "정상", "미만", "mmHg", "고혈압")),
    )
    structure_runs, structure_ops = bp_structure_page()
    code, text = run_mock([mock_path, *[""] * 6], build_pdf([structure_runs], [structure_ops]))
    check(
        "D4 혈압 행 구조: 구조 PDF RESOLVED·PAIR_UNIT·텍스트 값 일치",
        f"{row_diag}상태 RESOLVED" in text and "결과 칸 형식 PAIR_UNIT" in text and "텍스트 값과 일치 예" in text,
    )

    # Q. _quiet 차단·복원: 외부에서 미리 붙인 핸들러(pypdf와 하위 로거)·stdout·stderr·경고로 내용이 새지 않아야 한다
    leak_mark = "QUIETMARK-7c1d"
    outside: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            outside.append(record.getMessage())

    watched = [logging.getLogger("pypdf"), logging.getLogger("pypdf._encryption")]

    def snapshot() -> list[Any]:
        state = [(lg.handlers[:], lg.propagate, lg.level, lg.disabled) for lg in watched]
        return [*state, warnings.showwarning, sys.stdout, sys.stderr]

    # 합성 PDF 암호화 자체도 SASLprep 경고를 내므로, 외부 핸들러를 붙이기 전에 만든다(준비 단계 기록이 섞이지 않게)
    sasl_password = "svc-only--7731"
    with _quiet(Report(sample_id="setup")):  # 준비 단계의 경고도 stderr로 내보내지 않는다
        pdf_sasl = encrypt_pdf(build_checkup_pdf(rows), sasl_password, "AES-256")
    captures = [_Capture() for _ in watched]
    for lg, cap in zip(watched, captures, strict=True):
        lg.addHandler(cap)
    try:
        outer_out, outer_err = io.StringIO(), io.StringIO()
        before = snapshot()
        q = Report(sample_id="Q")
        with contextlib.redirect_stdout(outer_out), contextlib.redirect_stderr(outer_err):
            inside = snapshot()
            with _quiet(q):
                watched[0].warning(leak_mark)
                watched[1].warning(leak_mark)
                print(leak_mark)
                sys.stderr.write(leak_mark + "\n")
                warnings.warn(leak_mark, UserWarning, stacklevel=1)
            restored = snapshot() == inside
            try:
                with _quiet(Report(sample_id="Q")):
                    print(leak_mark)
                    raise ValueError(leak_mark)
            except ValueError:
                pass
            restored_after_error = snapshot() == inside
        counts = (q.pypdf_warnings, q.python_warnings, q.stdout_lines, q.stderr_lines)
        check("Q1 _quiet 건수 집계(pypdf 2·경고 1·stdout 1·stderr 1)", counts == (2, 1, 1, 1))
        check(
            "Q1 기존 핸들러·외부 stdout·stderr로 내용 미노출",
            not outside and leak_mark not in outer_out.getvalue() + outer_err.getvalue(),
        )
        check("Q2 설정 복원(정상 종료·예외 종료)", restored and restored_after_error and snapshot() == before)

        # Q3. --service-only의 사전 인증 전체 구간: SASLprep 경고는 비밀번호 문자 코드값(U+E000)을 로그에 넣는다(조건 확인 완료)
        code, text = run_mock([mock_path, sasl_password, *truth_s91], pdf_sasl, extra_args=("--service-only",))
        counted = re.search(r"pypdf (\d+)건", text)
        check(
            "Q3 --service-only 비밀번호 사전 인증: 인증 성공·서비스 6개 O",
            code == EXIT_OK and "인증: 인증 성공" in text and _marks(text, "service") == all_o,
        )
        check(
            "Q3 SASLprep 경고는 건수만(기존 핸들러 0건·출력에 코드값 없음)",
            not outside and "U+E000" not in text and counted is not None and int(counted.group(1)) >= 1,
        )
    finally:
        for lg, cap in zip(watched, captures, strict=True):
            lg.removeHandler(cap)

    # 3. 출력 안전성: 모든 출력(stdout·stderr 포함)에 민감 표식이 없어야 한다
    combined = "\n".join(outputs)
    markers = [password, "wrong-pass-0000", mock_path, "patient_kim", "LEAKMARK", "SHOULD-NOT-BE-READ", "Traceback"]
    markers += [sasl_password, "U+E000", leak_mark]
    markers += ["2024.09.27", "2023.05.02", "2025.03.14", "저밀도", "콜레스트롤", "중성지방", "허리둘레"]
    markers += ["81.5", "81.55"]
    leaked = [m for m in markers if m in combined]
    numeric_scope = "\n".join(ln for ln in combined.splitlines() if "ms" not in ln and "Length=" not in ln)
    for value in ("83", "117", "73", "137", "211", "78", "118", "76", "128", "142"):
        if re.search(rf"(?<![\w.]){value}(?![\w.])", numeric_scope):
            leaked.append(f"수치 {value}")
    check("출력 노출 없음", not leaked)

    print("--- 출력 예시(R1, 모의 입력)")
    print(example)
    print("\n--- 자체 점검")
    for name, ok in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    failed = sum(not ok for _, ok in results)
    print(f"요약: 통과 {len(results) - failed} / 실패 {failed}" + (f" | 노출 {len(leaked)}건" if leaked else ""))
    return 1 if failed else 0


def main() -> int:
    sys.excepthook = _safe_excepthook
    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
