"""건강검진 결과지 PDF 안전 처리·격리 실행 (Issue #217 6-2, API 16-1).

6-1 파서(checkup_pdf_parser)를 요청마다 별도 spawn 자식 프로세스에서 실행한다. 파서의 판정 로직·반환 구조는 바꾸지 않는다.

- 부모(호출 프로세스)는 입력 크기·PDF 시그니처만 확인하고 PDF를 열지 않는다. 열기·인증·페이지 수 확인·파싱은 모두 자식에서 한다.
- 시간 제한은 자식 시작부터 결과 수신까지 전체에 적용한다. 시간 초과·비정상 종료·예외(취소 포함) 시 finally에서
  자식을 kill·join으로 종료·회수하고 Pipe를 닫는다. 결과 대기는 poll(timeout)로만 하며, 입력 전송은 보조 스레드에서 해
  자식이 입력을 읽지 않아도 부모가 무한 대기하지 않는다.
- 원문·비밀번호는 명령행 인자·Process 인자로 넘기지 않고 Pipe로만 보낸다. 파일·DB·캐시에 쓰지 않는다.
- 자식 → 부모 결과는 pickle이 아니라 크기 상한이 있는 JSON으로 받고, 항목·상태·사유 값을 검증한 뒤 ParseResult로 다시 만든다
  (악성 PDF로 자식이 오염돼도 부모에서 임의 객체를 만들지 않게 한다).
- 자식의 stdout·stderr(fd 1·2)는 /dev/null로 돌린다. 실패는 고정 코드(CheckupParseError.code)로만 알리며,
  예외는 except 블록 밖에서 새로 만들어 __cause__·__context__가 없다.
- 동기 함수다. HTTP 계층(6-3)은 스레드 풀에서 호출하는 것을 전제로 한다. 요청 task가 취소돼도 이 호출은 시간 제한 안에서
  자식을 정리하고 끝난다. 업로드 임시 파일 방지·동의 확인·HTTP 오류 매핑은 6-3 범위다.

아래 제한값 중 MAX_FILE_BYTES(API 16-1, 10MB) 외에는 잠정 구현 기준이며 확정된 서비스 정책이 아니다(팀 상의 필요).
"""

import contextlib
import json
import multiprocessing
import os
import sys
import threading
import time
from datetime import date
from decimal import Decimal
from enum import StrEnum
from multiprocessing.connection import Connection
from typing import Any

from app.models.assessments import TgStatus
from app.services.checkup_pdf_parser import (
    ITEMS,
    CheckupPdfError,
    ExtractionStatus,
    HoldReason,
    ItemResult,
    ParseErrorCode,
    ParseResult,
    _contained_output,
    _open,
    map_document,
)

MAX_FILE_BYTES = 10 * 1024 * 1024  # API 16-1 확정값(최대 10MB)
MAX_PAGES = 20  # 잠정
PARSE_TIMEOUT_SECONDS = 10.0  # 잠정. 자식 시작(약 0.2~0.3초 측정)부터 결과 수신까지
MAX_CONCURRENT_PARSES = 2  # 잠정. 프로세스(uvicorn worker)당. 초과하면 기다리지 않고 BUSY
CHILD_MEMORY_BYTES = 1024 * 1024 * 1024  # 잠정. 자식 RLIMIT_AS. Linux에서만 적용(macOS는 강제되지 않음)
RESULT_MAX_BYTES = 64 * 1024  # 자식 결과(JSON) 크기 상한
SIGNATURE = b"%PDF-"
SIGNATURE_WINDOW = 1024  # 머리글을 찾는 앞부분 범위(ISO 32000 구현 관례)
JOIN_GRACE_SECONDS = 1.0  # 결과 수신 뒤·kill 뒤 회수 대기

_slots = threading.BoundedSemaphore(MAX_CONCURRENT_PARSES)
_spawn = multiprocessing.get_context("spawn")


class GuardErrorCode(StrEnum):
    FILE_TOO_LARGE = "FILE_TOO_LARGE"  # MAX_FILE_BYTES 초과
    NOT_PDF = "NOT_PDF"  # PDF 시그니처 없음
    TOO_MANY_PAGES = "TOO_MANY_PAGES"  # MAX_PAGES 초과
    PARSE_TIMEOUT = "PARSE_TIMEOUT"  # 시간 제한 초과(자식 강제 종료)
    WORKER_FAILED = "WORKER_FAILED"  # 자식 비정상 종료·결과 없음·결과 형식 오류
    BUSY = "BUSY"  # 동시 실행 상한 초과


class CheckupParseError(Exception):
    """고정 코드만 담는 오류. 원문·비밀번호·원래 예외 메시지를 담지 않는다."""

    def __init__(self, code: ParseErrorCode | GuardErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


# ---------------------------------------------------------------- 결과 직렬화(자식) · 검증(부모)


def _encode_value(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, TgStatus):
        return value.value
    return value  # int 또는 None


def _encode(outcome: ParseResult | str) -> bytes:
    if isinstance(outcome, str):
        return json.dumps({"ok": False, "code": outcome}).encode()
    return json.dumps(
        {
            "ok": True,
            "items": {k: [r.status.value, _encode_value(r.value)] for k, r in outcome.items.items()},
            "holds": {k: v.value for k, v in outcome.hold_reasons.items()},
            "suppressed": outcome.suppressed_logs,
        }
    ).encode()


_EX = ExtractionStatus
_TG_NOT_EXTRACTED = frozenset({_EX.NOT_FOUND, _EX.NOT_APPLICABLE, _EX.NOT_PERFORMED})  # 파서: 이때 TG는 UNKNOWN
_DATE_NOT_EXTRACTED = frozenset({_EX.NOT_FOUND, _EX.INVALID_VALUE})  # 파서: 검진일은 비해당·미실시가 없다
_INT_KEYS = ("pressure_systolic", "pressure_diastolic", "ldl_cholesterol")


def _extracted_value(key: str, raw: Any) -> date | Decimal | int:
    """extracted 항목의 값 형식(파서가 만드는 형식)만 받는다. 어긋나면 ValueError."""
    if key == "checkup_date" and isinstance(raw, str):
        return date.fromisoformat(raw)
    if key == "waist_size" and isinstance(raw, str):
        value = Decimal(raw)
        if value.is_finite():
            return value
    if key in _INT_KEYS and type(raw) is int:
        return raw
    raise ValueError


def _decode_item(key: str, entry: Any) -> ItemResult:
    """파서가 반환하는 상태·값 조합만 받는다(수치 범위는 보지 않는다). 어긋나면 ValueError.

    - TG: extracted ↔ UNDER_400·OVER_400, not_found·비해당·미실시 ↔ UNKNOWN. invalid_value는 없다.
    - 그 밖: extracted일 때만 값이 있고, 나머지 상태는 값이 None이다.
    """
    if not isinstance(entry, list) or len(entry) != 2 or not isinstance(entry[0], str):
        raise ValueError
    status, raw = ExtractionStatus(entry[0]), entry[1]
    if key == "tg_status":
        if not isinstance(raw, str):
            raise ValueError
        level = TgStatus(raw)
        extracted = status == _EX.EXTRACTED and level != TgStatus.UNKNOWN
        held = status in _TG_NOT_EXTRACTED and level == TgStatus.UNKNOWN
        if not (extracted or held):
            raise ValueError
        return ItemResult(status, level)
    if status == _EX.EXTRACTED:
        return ItemResult(status, _extracted_value(key, raw))
    if raw is not None or (key == "checkup_date" and status not in _DATE_NOT_EXTRACTED):
        raise ValueError
    return ItemResult(status)


_CHILD_ERROR_CODES: dict[str, ParseErrorCode | GuardErrorCode] = {
    **{c.value: c for c in ParseErrorCode},
    GuardErrorCode.TOO_MANY_PAGES.value: GuardErrorCode.TOO_MANY_PAGES,
}


def _decode(payload: bytes) -> ParseResult | ParseErrorCode | GuardErrorCode:
    """자식 결과의 JSON 구조와 상태·값 조합을 검증한다. 하나라도 어긋나면 WORKER_FAILED(원래 예외는 버린다)."""
    failed = GuardErrorCode.WORKER_FAILED
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            return failed
        if data.get("ok") is False:
            code = data.get("code")
            if set(data) != {"ok", "code"} or not isinstance(code, str):
                return failed
            return _CHILD_ERROR_CODES.get(code, failed)
        if data.get("ok") is not True or set(data) != {"ok", "items", "holds", "suppressed"}:
            return failed
        raw_items, raw_holds, suppressed = data["items"], data["holds"], data["suppressed"]
        if (
            not isinstance(raw_items, dict)
            or set(raw_items) != set(ITEMS)
            or not isinstance(raw_holds, dict)
            or not set(raw_holds) <= set(ITEMS)
            or type(suppressed) is not int
            or suppressed < 0
        ):
            return failed
        items = {key: _decode_item(key, raw_items[key]) for key in ITEMS}
        holds = {}
        for key, reason in raw_holds.items():
            if not isinstance(reason, str) or items[key].status != _EX.NOT_FOUND:  # 파서: 보류 항목은 not_found
                return failed
            holds[key] = HoldReason(reason)
        return ParseResult(items=items, hold_reasons=holds, suppressed_logs=suppressed)
    except Exception:  # 형식 오류 전부(JSON·Unicode·Decimal 변환 등). 원래 예외는 버린다
        return failed


# ---------------------------------------------------------------- 자식 프로세스


def _silence_std_streams() -> None:
    """fd 1·2를 /dev/null로 돌린다. 인터프리터 수준 traceback·경고도 부모 터미널·로그로 나가지 않는다."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    os.close(devnull)


def _limit_memory() -> None:
    if not sys.platform.startswith("linux"):
        return
    import resource

    with contextlib.suppress(ValueError, OSError):
        resource.setrlimit(resource.RLIMIT_AS, (CHILD_MEMORY_BYTES, CHILD_MEMORY_BYTES))


def _run_parser(raw: bytes, password: str | None, max_pages: int) -> ParseResult | str:
    """parse_checkup_pdf와 같은 흐름(출력 차단 → 열기·인증 → 판정)에 페이지 수 확인만 더한다. 실패는 코드 문자열."""
    failure: str | None = None
    result: ParseResult | None = None
    with _contained_output() as tally:
        try:
            reader = _open(raw, password)
            if len(reader.pages) > max_pages:
                failure = GuardErrorCode.TOO_MANY_PAGES.value
            else:
                result = map_document(reader)
        except CheckupPdfError as exc:
            failure = exc.code.value
        except Exception:  # pypdf 내부 오류·MemoryError 등. 원래 예외는 버린다
            failure = ParseErrorCode.EXTRACTION_FAILED.value
        finally:
            password = None
            raw = b""
    if failure is not None or result is None:
        return failure or ParseErrorCode.EXTRACTION_FAILED.value
    return ParseResult(items=result.items, hold_reasons=result.hold_reasons, suppressed_logs=tally[0])


def _child_main(input_conn: Connection, result_conn: Connection) -> None:
    """자식 진입점. 어떤 경우에도 예외를 밖으로 내보내지 않는다(multiprocessing의 traceback 출력 방지)."""
    payload = _encode(ParseErrorCode.EXTRACTION_FAILED.value)
    try:
        _silence_std_streams()
        _limit_memory()
        raw, password, max_pages = input_conn.recv()
        input_conn.close()
        payload = _encode(_run_parser(raw, password, max_pages))
        raw = password = None
    except BaseException:  # noqa: BLE001, S110 — 내용 없이 기본 실패 코드만 보낸다
        pass
    with contextlib.suppress(BaseException):
        result_conn.send_bytes(payload)
        result_conn.close()


# ---------------------------------------------------------------- 부모(호출 측)


def _send_input(conn: Connection, message: tuple[bytes, str | None, int]) -> None:
    with contextlib.suppress(OSError, ValueError):  # 자식이 먼저 끝나거나 강제 종료되면 BrokenPipe 등
        conn.send(message)
    del message


def _precheck(raw: bytes) -> ParseErrorCode | GuardErrorCode | None:
    if not raw:
        return ParseErrorCode.INVALID_PDF
    if len(raw) > MAX_FILE_BYTES:
        return GuardErrorCode.FILE_TOO_LARGE
    if SIGNATURE not in raw[:SIGNATURE_WINDOW]:
        return GuardErrorCode.NOT_PDF
    return None


def _receive_result(conn: Connection, box: list[bytes]) -> None:
    """결과 전체를 받는다. 결과 없이 종료(EOF)·크기 초과·강제 종료로 끊기면 box를 비워 둔다."""
    with contextlib.suppress(EOFError, OSError, ValueError):
        box.append(conn.recv_bytes(maxlength=RESULT_MAX_BYTES))


def _run_child(  # noqa: C901 — 준비·대기·정리 순서를 한곳에 둔다
    raw: bytes, password: str | None, timeout: float, max_pages: int, worker: Any
) -> ParseResult | ParseErrorCode | GuardErrorCode:
    """자식 실행·대기·정리. 결과 수신(부분 전송 후 멈춤 포함)까지 같은 deadline을 적용한다.

    입력 전송과 결과 수신은 보조 스레드가 하고, 이 함수는 deadline까지만 기다린다. 끝나면(시간 초과·예외 포함)
    자식을 kill·join하고 Pipe를 닫는다. 자식이 죽으면 두 스레드의 송수신도 EOF·BrokenPipe로 끝난다.
    """
    deadline = time.monotonic() + timeout
    conns: list[Connection] = []
    threads: list[threading.Thread] = []
    process: Any = None
    box: list[bytes] = []
    outcome: ParseResult | ParseErrorCode | GuardErrorCode = GuardErrorCode.WORKER_FAILED
    try:
        try:  # 실행 준비: Pipe·프로세스·스레드 생성 실패(자원 부족 등)는 원래 예외를 버리고 WORKER_FAILED
            input_recv, input_send = _spawn.Pipe(duplex=False)
            conns += [input_recv, input_send]
            result_recv, result_send = _spawn.Pipe(duplex=False)
            conns += [result_recv, result_send]
            process = _spawn.Process(target=worker, args=(input_recv, result_send), daemon=True)
            process.start()
            input_recv.close()
            result_send.close()
            for target, args in (
                (_send_input, (input_send, (raw, password, max_pages))),
                (_receive_result, (result_recv, box)),
            ):
                threads.append(threading.Thread(target=target, args=args, daemon=True))
                threads[-1].start()
            prepared = True
        except Exception:
            prepared = False
        raw, password = b"", None
        if prepared:
            receiver = threads[-1]
            receiver.join(max(0.0, deadline - time.monotonic()))
            if receiver.is_alive():
                outcome = GuardErrorCode.PARSE_TIMEOUT
            else:
                outcome = _decode(box[0]) if box else GuardErrorCode.WORKER_FAILED
                process.join(max(JOIN_GRACE_SECONDS, deadline - time.monotonic()))
    finally:
        raw, password = b"", None
        box.clear()
        if process is not None and process.pid is not None:  # 시작된 경우에만 종료·회수
            if process.is_alive():
                process.kill()
            process.join(JOIN_GRACE_SECONDS)
        for thread in threads:
            if thread.ident is not None:  # 시작된 스레드만 회수(start 실패한 스레드에 join하면 RuntimeError)
                thread.join(JOIN_GRACE_SECONDS)
        for conn in conns:
            conn.close()
        if process is not None and (process.pid is None or process.exitcode is not None):
            process.close()
    return outcome


def parse_checkup_pdf_isolated(
    raw: bytes,
    password: str | None = None,
    *,
    _timeout: float = PARSE_TIMEOUT_SECONDS,
    _max_pages: int = MAX_PAGES,
    _worker: Any = _child_main,
) -> ParseResult:
    """입력을 확인한 뒤 자식 프로세스에서 parse_checkup_pdf와 같은 판정을 한다. 실패는 CheckupParseError(code)로만 알린다.

    파서 오류 코드(ParseErrorCode)는 그대로 전달하고, 입력·실행 제한 오류는 GuardErrorCode로 알린다.
    밑줄로 시작하는 키워드 인자는 테스트 주입용이다(_worker는 spawn이 import할 수 있는 모듈 수준 함수여야 한다).
    """
    outcome: ParseResult | ParseErrorCode | GuardErrorCode | None = _precheck(raw)
    if outcome is None:
        if not _slots.acquire(blocking=False):
            outcome = GuardErrorCode.BUSY
        else:
            try:
                outcome = _run_child(raw, password, _timeout, _max_pages, _worker)
            finally:
                _slots.release()
    raw, password = b"", None
    if not isinstance(outcome, ParseResult):
        raise CheckupParseError(outcome)
    return outcome
