"""검진 결과지 PDF 격리 실행 테스트 (6-2, Issue #217) — 합성 PDF와 테스트용 모의 worker만 쓴다.

모의 worker는 spawn 자식이 이름으로 import하므로 이 모듈의 최상위 함수로 둔다.
"""

import contextlib
import json
import logging
import multiprocessing
import os
import struct
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest

from app.services import checkup_parse
from app.services.checkup_parse import (
    MAX_CONCURRENT_PARSES,
    MAX_FILE_BYTES,
    MAX_PAGES,
    RESULT_MAX_BYTES,
    CheckupParseError,
    GuardErrorCode,
    parse_checkup_pdf_isolated,
)
from app.services.checkup_pdf_parser import CheckupPdfError, ParseErrorCode, ParseResult, parse_checkup_pdf
from app.tests.assessment_apis.synthetic_pdf import (
    TextRun,
    build_checkup_pdf,
    build_pdf,
    default_rows,
    encrypt_pdf,
    table_runs,
)

PASSWORD = "synthetic-pw-6082"  # 합성 PDF 전용 가상 비밀번호
MARKER = "합성고유표식7731"  # 원문 노출 확인용 가상 문자열(PDF 본문에 넣는다)


def _marked_pdf() -> bytes:
    return build_pdf([[*table_runs(default_rows()), TextRun(60, 120, MARKER)]])


def _isolated_error(raw: bytes, password: str | None = None, **kwargs: Any) -> CheckupParseError:
    with pytest.raises(CheckupParseError) as info:
        parse_checkup_pdf_isolated(raw, password, **kwargs)
    return info.value


def _direct_code(raw: bytes, password: str | None = None) -> ParseErrorCode:
    with pytest.raises(CheckupPdfError) as info:
        parse_checkup_pdf(raw, password)
    return info.value.code


def _assert_reaped() -> None:
    assert multiprocessing.active_children() == []


# ---------------------------------------------------------------- 모의 worker (자식 프로세스에서 실행)


def _sleep_worker(input_conn: Any, result_conn: Any) -> None:
    time.sleep(60)


def _no_read_worker(input_conn: Any, result_conn: Any) -> None:
    time.sleep(60)  # 입력을 읽지 않는다: 부모의 큰 입력 전송이 막혀도 시간 제한 안에 끝나야 한다


def _crash_worker(input_conn: Any, result_conn: Any) -> None:
    os._exit(3)


def _silent_worker(input_conn: Any, result_conn: Any) -> None:
    input_conn.recv()  # 결과 없이 정상 종료


def _garbage_worker(input_conn: Any, result_conn: Any) -> None:
    result_conn.send_bytes(b"not json")


def _oversize_worker(input_conn: Any, result_conn: Any) -> None:
    with contextlib.suppress(OSError):  # 부모가 크기 초과로 읽기를 멈추고 자식을 종료하면 BrokenPipe
        result_conn.send_bytes(b"x" * (RESULT_MAX_BYTES + 1))


def _forged_status_worker(input_conn: Any, result_conn: Any) -> None:
    items = {k: ["extracted", None] for k in ("checkup_date", "waist_size", "pressure_systolic")}
    items |= {k: ["hacked", None] for k in ("pressure_diastolic", "ldl_cholesterol", "tg_status")}
    result_conn.send_bytes(json.dumps({"ok": True, "items": items, "holds": {}, "suppressed": 0}).encode())


def _unknown_code_worker(input_conn: Any, result_conn: Any) -> None:
    result_conn.send_bytes(b'{"ok": false, "code": "SOMETHING_ELSE"}')


def _partial_result_worker(input_conn: Any, result_conn: Any) -> None:
    # Connection 프레임(4바이트 길이 + 본문) 중 본문 일부만 쓰고 멈춘다: 부모의 결과 수신도 deadline 안에 끝나야 한다
    os.write(result_conn.fileno(), struct.pack("!i", 100) + b'{"ok"')
    time.sleep(60)


# ---------------------------------------------------------------- 정상·암호화 (파서 결과 불변)


def test_isolated_result_equals_direct_parser() -> None:
    raw = build_checkup_pdf()
    isolated = parse_checkup_pdf_isolated(raw)
    direct = parse_checkup_pdf(raw)
    assert isolated == direct
    assert isolated.hold_reasons == direct.hold_reasons
    _assert_reaped()


def test_isolated_hold_reasons_equal_direct_parser() -> None:
    raw = build_checkup_pdf(default_rows(blood_pressure=None, tg="비해당"))
    assert parse_checkup_pdf_isolated(raw) == parse_checkup_pdf(raw)


def test_encrypted_pdf_password_paths() -> None:
    raw = encrypt_pdf(build_checkup_pdf(), PASSWORD, "AES-256")
    assert parse_checkup_pdf_isolated(raw, PASSWORD) == parse_checkup_pdf(raw, PASSWORD)
    assert _isolated_error(raw).code == ParseErrorCode.PASSWORD_REQUIRED
    assert _isolated_error(raw, "").code == ParseErrorCode.PASSWORD_REQUIRED
    assert _isolated_error(raw, "wrong-password").code == ParseErrorCode.INVALID_PASSWORD
    _assert_reaped()


# ---------------------------------------------------------------- 크기·시그니처·페이지·손상


def test_file_size_boundary() -> None:
    head = b"%PDF-1.7\n"
    at_limit = head + b"\0" * (MAX_FILE_BYTES - len(head))
    assert _isolated_error(at_limit).code == ParseErrorCode.INVALID_PDF  # 크기 검사 통과 → 자식에서 열기 실패
    with patch.object(checkup_parse._spawn, "Process", side_effect=AssertionError("spawned")):
        assert _isolated_error(at_limit + b"\0").code == GuardErrorCode.FILE_TOO_LARGE
    _assert_reaped()


def test_signature_check() -> None:
    with patch.object(checkup_parse._spawn, "Process", side_effect=AssertionError("spawned")):
        assert _isolated_error(os.urandom(2048).replace(b"%PDF-", b"")).code == GuardErrorCode.NOT_PDF
        assert _isolated_error(b" " * 1020 + build_checkup_pdf()).code == GuardErrorCode.NOT_PDF
        assert _isolated_error(b"").code == ParseErrorCode.INVALID_PDF
    shifted = b" " * 1019 + build_checkup_pdf()  # 머리글이 앞 1024바이트 안에 있으면 자식으로 넘긴다
    try:
        parse_checkup_pdf_isolated(shifted)
    except CheckupParseError as exc:
        assert isinstance(exc.code, ParseErrorCode)


def test_page_limit_boundary() -> None:
    two, three = build_checkup_pdf(pages=2), build_checkup_pdf(pages=3)
    assert _isolated_error(two, _max_pages=2).code == ParseErrorCode.MULTIPLE_CHECKUPS  # 상한 이내 → 파서 판정
    assert _isolated_error(three, _max_pages=2).code == GuardErrorCode.TOO_MANY_PAGES
    encrypted = encrypt_pdf(three, PASSWORD)
    assert _isolated_error(encrypted, PASSWORD, _max_pages=2).code == GuardErrorCode.TOO_MANY_PAGES
    assert _isolated_error(encrypted, "wrong-password", _max_pages=2).code == ParseErrorCode.INVALID_PASSWORD


def test_default_page_limit_boundary() -> None:
    assert _isolated_error(build_checkup_pdf(pages=MAX_PAGES)).code == ParseErrorCode.MULTIPLE_CHECKUPS
    assert _isolated_error(build_checkup_pdf(pages=MAX_PAGES + 1)).code == GuardErrorCode.TOO_MANY_PAGES


@pytest.mark.parametrize(
    "raw",
    [
        build_checkup_pdf()[: len(build_checkup_pdf()) // 2],
        b"%PDF-1.7\n" + bytes(range(256)) * 8,
    ],
    ids=["truncated", "garbage-body"],
)
def test_corrupt_pdf_passes_parser_code(raw: bytes) -> None:
    assert _isolated_error(raw).code == _direct_code(raw)


# ---------------------------------------------------------------- 시간 초과·비정상 종료·동시 실행


def test_timeout_kills_and_reaps_child() -> None:
    started = time.monotonic()
    exc = _isolated_error(build_checkup_pdf(), _timeout=1.0, _worker=_sleep_worker)
    assert exc.code == GuardErrorCode.PARSE_TIMEOUT
    assert time.monotonic() - started < 4.0
    _assert_reaped()


def test_large_input_not_read_does_not_block() -> None:
    raw = b"%PDF-1.7\n" + b"\0" * (MAX_FILE_BYTES - 9)
    started = time.monotonic()
    assert _isolated_error(raw, PASSWORD, _timeout=1.0, _worker=_no_read_worker).code == GuardErrorCode.PARSE_TIMEOUT
    assert time.monotonic() - started < 4.0
    _assert_reaped()


def test_partial_result_then_stall_is_timeout() -> None:
    started = time.monotonic()
    exc = _isolated_error(build_checkup_pdf(), _timeout=1.0, _worker=_partial_result_worker)
    assert exc.code == GuardErrorCode.PARSE_TIMEOUT
    assert time.monotonic() - started < 3.0
    _assert_reaped()


def test_decode_rejects_malformed_results() -> None:
    # 보류 사유(CELL_AMBIGUOUS)·TG UNKNOWN을 포함한 정상 결과
    raw = build_checkup_pdf(default_rows(ldl="1 28", tg="비해당"))
    valid = json.loads(checkup_parse._encode(parse_checkup_pdf(raw)))
    assert valid["holds"] and valid["items"]["tg_status"] == ["not_applicable", "UNKNOWN"]
    assert checkup_parse._decode(json.dumps(valid).encode()) == parse_checkup_pdf(raw)
    bad = [
        valid | {"holds": ["pressure_systolic"]},  # 리뷰 재현: 리스트 → AttributeError
        # 리뷰 재현: extracted인데 값 없음
        valid | {"items": valid["items"] | {"ldl_cholesterol": ["extracted", None]}},
        valid | {"items": valid["items"] | {"tg_status": ["extracted", "UNKNOWN"]}},
        valid | {"items": valid["items"] | {"tg_status": ["not_found", None]}},
        valid | {"items": valid["items"] | {"waist_size": ["not_found", "78"]}},
        valid | {"holds": {"waist_size": "MODE_MISMATCH"}},  # 보류 사유가 있는데 항목은 extracted
        [valid],
    ]
    for case in bad:
        assert checkup_parse._decode(json.dumps(case).encode()) == GuardErrorCode.WORKER_FAILED, case


def test_pipe_creation_failure_is_fixed_code_and_cleaned_up() -> None:
    created: list[Any] = []
    real_pipe = checkup_parse._spawn.Pipe

    def failing_pipe(*args: Any, **kwargs: Any) -> Any:
        if created:
            raise OSError(f"Too many open files {PASSWORD}")
        created.extend(real_pipe(*args, **kwargs))
        return tuple(created)

    with patch.object(checkup_parse._spawn, "Pipe", side_effect=failing_pipe):
        exc = _isolated_error(build_checkup_pdf(), PASSWORD)
    assert exc.code == GuardErrorCode.WORKER_FAILED
    assert exc.__cause__ is None and exc.__context__ is None
    assert PASSWORD not in "".join(traceback.format_exception(exc))
    assert len(created) == 2 and all(conn.closed for conn in created)
    _assert_reaped()


def test_thread_start_failure_is_worker_failed() -> None:
    started: list[int] = []

    class FailingSecondThread(threading.Thread):
        def start(self) -> None:  # 송신 스레드는 시작, 수신 스레드 시작에서 실패
            if started:
                raise RuntimeError(f"can't start new thread {PASSWORD}")
            started.append(1)
            super().start()

    with patch.object(checkup_parse.threading, "Thread", FailingSecondThread):
        exc = _isolated_error(build_checkup_pdf(), PASSWORD)
    assert exc.code == GuardErrorCode.WORKER_FAILED
    assert exc.__cause__ is None and exc.__context__ is None
    _assert_reaped()


@pytest.mark.parametrize(
    "worker",
    [_crash_worker, _silent_worker, _garbage_worker, _oversize_worker, _forged_status_worker, _unknown_code_worker],
)
def test_abnormal_child_is_worker_failed(worker: Callable[..., None]) -> None:
    assert _isolated_error(build_checkup_pdf(), _timeout=5.0, _worker=worker).code == GuardErrorCode.WORKER_FAILED
    _assert_reaped()


def test_concurrency_limit() -> None:
    acquired = [checkup_parse._slots.acquire(blocking=False) for _ in range(MAX_CONCURRENT_PARSES)]
    try:
        assert all(acquired)
        assert _isolated_error(build_checkup_pdf()).code == GuardErrorCode.BUSY
    finally:
        for _ in acquired:
            checkup_parse._slots.release()
    assert isinstance(parse_checkup_pdf_isolated(build_checkup_pdf()), ParseResult)


# ---------------------------------------------------------------- 민감정보 미노출


def test_no_password_or_text_exposure(capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    plain = _marked_pdf()
    encrypted = encrypt_pdf(plain, PASSWORD)
    cases: list[tuple[bytes, str | None, dict[str, Any]]] = [
        (encrypted, None, {}),
        (encrypted, PASSWORD + "x", {}),
        (encrypted, PASSWORD, {"_max_pages": 0}),
        (plain[: len(plain) // 2], PASSWORD, {}),
        (encrypted, PASSWORD, {"_timeout": 1.0, "_worker": _sleep_worker}),
        (encrypted, PASSWORD, {"_worker": _crash_worker}),
    ]
    for raw, password, kwargs in cases:
        exc = _isolated_error(raw, password, **kwargs)
        assert exc.__cause__ is None and exc.__context__ is None
        text = str(exc) + repr(exc) + "".join(traceback.format_exception(exc))
        assert PASSWORD not in text and MARKER not in text
    result = parse_checkup_pdf_isolated(encrypted, PASSWORD)
    assert PASSWORD not in repr(result) and MARKER not in repr(result)
    out, err = capfd.readouterr()
    assert out == "" and err == ""
    assert caplog.records == []
    _assert_reaped()


def test_process_args_carry_no_input() -> None:
    seen: list[tuple[Any, ...]] = []
    real = checkup_parse._spawn.Process

    def recording(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs.get("args", ()))
        return real(*args, **kwargs)

    with patch.object(checkup_parse._spawn, "Process", side_effect=recording):
        parse_checkup_pdf_isolated(encrypt_pdf(build_checkup_pdf(), PASSWORD), PASSWORD)
    assert len(seen) == 1
    assert not any(isinstance(arg, bytes | str) for arg in seen[0])
