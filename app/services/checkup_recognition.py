"""검진 결과지 자동 인식 API 처리 (API 16-1, REQ-ASMT-008·009, Issue #217 6-3).

- 처리 순서: 로그인(라우터 의존성) → 미성년 제한·건강정보 동의(require_health_access) → IMAGE_PROCESSING 동의 → 업로드 본문 수신.
  동의를 모두 확인하기 전에는 요청 본문을 읽지 않는다(라우터는 File·Form 인자를 두지 않고 Request만 받는다).
- 업로드는 python-multipart 저수준 parser로 request.stream()을 직접 읽어 bytearray에만 모은다. Starlette 폼 파서
  (1MB 초과 시 SpooledTemporaryFile 디스크 기록)를 쓰지 않으므로 디스크 임시 파일을 만들지 않는다.
  Content-Length는 사전 거부에만 쓰고, 실제 받은 바이트 수로 다시 제한한다. 종료 경계가 없는 multipart는 거부한다.
- PDF는 6-2 격리 실행기(parse_checkup_pdf_isolated)를 스레드 풀에서 호출해 이벤트 루프를 막지 않는다. 사진 인식은 미구현(501).
- 응답은 명세 16-1 형식(6개 값·상태, tg_confirm_recommended, input_source, notice)만 담는다. hold_reasons는 내보내지 않는다.
  DB에 저장하지 않고 판정에 쓰지 않는다. 값은 파서가 읽은 그대로이며, 입력 허용 범위 검증(NFR-103)은 사용자 확인 후 저장 단계 몫이다.
- 오류는 고정 코드·고정 문구로만 응답한다. 비밀번호·파일명·원문·추출 값은 로그·오류 메시지에 넣지 않는다.

아래 multipart 제한값은 잠정 구현 기준이다(파일 10MB는 API 16-1 확정값).
"""

import logging
from collections.abc import Callable
from decimal import Decimal

from fastapi import Request, status
from python_multipart.multipart import MultipartParseError, MultipartParser, parse_options_header
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.dtos.assessment import CheckupParseExtracted, CheckupParseResponse, CheckupParseStatuses
from app.models.assessments import CheckupInputSource
from app.models.consents import ConsentType
from app.models.users import User
from app.repositories.assessment_repository import ConsentRepository
from app.services.assessment_consent import require_health_access
from app.services.assessment_errors import AssessmentApiError
from app.services.checkup_parse import MAX_FILE_BYTES, CheckupParseError, GuardErrorCode, parse_checkup_pdf_isolated
from app.services.checkup_pdf_parser import ParseErrorCode, ParseResult

MULTIPART_OVERHEAD_BYTES = 64 * 1024  # 잠정: 파일 외 multipart 데이터(경계·part 헤더·password) 합계 상한
PASSWORD_MAX_BYTES = 1024  # 잠정
PART_HEADER_MAX_BYTES = 8 * 1024  # 잠정: part 하나의 헤더 합계
REQUEST_MAX_BYTES = MAX_FILE_BYTES + MULTIPART_OVERHEAD_BYTES
NOTICE = "사진·PDF에서 읽은 값이에요. 결과지와 같은지 꼭 확인해 주세요."
IMAGE_SIGNATURES: tuple[Callable[[bytes], bool], ...] = (
    lambda b: b.startswith(b"\xff\xd8\xff"),  # JPEG
    lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),  # PNG
    lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",  # WebP
)

_silent_logger = logging.Logger("checkup_recognition.multipart")  # 관리자 밖 logger: 상위 전파·lastResort 없음
_silent_logger.disabled = True


# ---------------------------------------------------------------- 고정 오류 응답


def _error(kind: str) -> AssessmentApiError:
    status_code, code, detail = _ERRORS[kind]
    return AssessmentApiError(status_code, code, detail)


_ERRORS: dict[str, tuple[int, str, str]] = {
    "IMAGE_CONSENT": (
        status.HTTP_403_FORBIDDEN,
        "CONSENT_REQUIRED",
        "검진 결과지 사진·PDF 인식 처리에 동의해야 이용할 수 있어요. 동의하지 않으면 결과지를 보고 직접 입력해 주세요.",
    ),
    "FILE_TOO_LARGE": (status.HTTP_413_CONTENT_TOO_LARGE, "FILE_TOO_LARGE", "파일 크기는 10MB 이하여야 해요."),
    "BAD_REQUEST": (
        status.HTTP_400_BAD_REQUEST,
        "VALIDATION_ERROR",
        "업로드 요청 형식이 올바르지 않아요. 파일을 다시 선택해 주세요.",
    ),
    "BAD_FILE": (
        status.HTTP_400_BAD_REQUEST,
        "VALIDATION_ERROR",
        "지원하지 않는 형식이거나 손상된 파일이에요. 검진 결과지 PDF를 다시 올리거나 직접 입력해 주세요.",
    ),
    "IMAGE_UNAVAILABLE": (
        status.HTTP_501_NOT_IMPLEMENTED,
        "OCR_UNAVAILABLE",
        "검진 결과지 사진 인식은 준비 중이에요. 결과지를 보고 직접 입력해 주세요.",
    ),
    "PASSWORD_REQUIRED": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "PDF_PASSWORD_REQUIRED",
        "비밀번호가 걸린 PDF예요. 비밀번호를 입력해 주세요.",
    ),
    "INVALID_PASSWORD": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "PDF_INVALID_PASSWORD",
        "PDF 비밀번호가 맞지 않아요. 다시 입력하거나 결과지를 보고 직접 입력해 주세요.",
    ),
    "RECOGNITION_FAILED": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "OCR_RECOGNITION_FAILED",
        "결과지에서 검사값을 읽지 못했어요. 결과지를 보고 직접 입력해 주세요.",
    ),
    "UNAVAILABLE": (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "OCR_UNAVAILABLE",
        "지금은 결과지를 인식할 수 없어요. 잠시 후 다시 시도하거나 결과지를 보고 직접 입력해 주세요.",
    ),
    "INTERNAL": (
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_ERROR",
        "일시적인 오류가 발생했어요. 잠시 후 다시 시도해 주세요.",
    ),
}

PARSE_ERROR_KINDS: dict[ParseErrorCode | GuardErrorCode, str] = {
    GuardErrorCode.FILE_TOO_LARGE: "FILE_TOO_LARGE",
    GuardErrorCode.NOT_PDF: "BAD_FILE",
    ParseErrorCode.INVALID_PDF: "BAD_FILE",
    ParseErrorCode.PASSWORD_REQUIRED: "PASSWORD_REQUIRED",
    ParseErrorCode.INVALID_PASSWORD: "INVALID_PASSWORD",
    ParseErrorCode.NO_TEXT_LAYER: "RECOGNITION_FAILED",
    ParseErrorCode.EXTRACTION_FAILED: "RECOGNITION_FAILED",
    ParseErrorCode.MULTIPLE_CHECKUPS: "RECOGNITION_FAILED",
    ParseErrorCode.UNSUPPORTED_ENCRYPTION: "RECOGNITION_FAILED",
    GuardErrorCode.TOO_MANY_PAGES: "RECOGNITION_FAILED",
    GuardErrorCode.PARSE_TIMEOUT: "UNAVAILABLE",
    GuardErrorCode.WORKER_FAILED: "UNAVAILABLE",
    GuardErrorCode.BUSY: "UNAVAILABLE",
}


class _Rejected(Exception):  # noqa: N818 — 수신 중단용(내용 없는 종류 문자열만 담는다)
    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


# ---------------------------------------------------------------- 동의


async def require_image_processing_consent(user: User) -> None:
    latest = await ConsentRepository().latest_of(user.id, ConsentType.IMAGE_PROCESSING)
    if latest is None or not latest.agreed:
        raise _error("IMAGE_CONSENT")


# ---------------------------------------------------------------- 메모리 multipart 수신


class _MemoryUpload:
    """multipart part를 bytearray에만 모은다. 허용 필드는 file·password 각 1회.

    식단 사진 인식(API 51-1)도 같은 수신기를 쓴다: 파일 필드 이름은 image, password는 받지 않는다.
    """

    def __init__(self, file_field: bytes = b"file", allow_password: bool = True) -> None:
        self._file_field = file_field
        self._allow_password = allow_password
        self.file: bytearray | None = None
        self.password: bytearray | None = None
        self.ended = False
        self._target: bytearray | None = None
        self._limit = 0
        self._header_bytes = 0
        self._header_name = bytearray()
        self._header_value = bytearray()
        self._disposition = b""

    def callbacks(self) -> dict[str, Callable[..., None]]:
        return {
            "on_part_begin": self._part_begin,
            "on_header_field": self._header_field,
            "on_header_value": self._header_value_data,
            "on_header_end": self._header_end,
            "on_headers_finished": self._headers_finished,
            "on_part_data": self._part_data,
            "on_end": self._end,
        }

    def _part_begin(self) -> None:
        self._target, self._header_bytes, self._disposition = None, 0, b""

    def _count_header(self, size: int) -> None:
        self._header_bytes += size
        if self._header_bytes > PART_HEADER_MAX_BYTES:
            raise _Rejected("BAD_REQUEST")

    def _header_field(self, data: bytes, start: int, end: int) -> None:
        self._count_header(end - start)
        self._header_name += data[start:end]

    def _header_value_data(self, data: bytes, start: int, end: int) -> None:
        self._count_header(end - start)
        self._header_value += data[start:end]

    def _header_end(self) -> None:
        if bytes(self._header_name).lower() == b"content-disposition":
            self._disposition = bytes(self._header_value)
        self._header_name.clear()
        self._header_value.clear()

    def _headers_finished(self) -> None:
        _, options = parse_options_header(self._disposition)
        name = options.get(b"name")
        if name == self._file_field and self.file is None:
            self.file, self._limit = bytearray(), MAX_FILE_BYTES
            self._target = self.file
        elif name == b"password" and self._allow_password and self.password is None and b"filename" not in options:
            self.password, self._limit = bytearray(), PASSWORD_MAX_BYTES
            self._target = self.password
        else:
            raise _Rejected("BAD_REQUEST")  # 알 수 없는 필드·중복 필드·파일 형태의 password

    def _part_data(self, data: bytes, start: int, end: int) -> None:
        if self._target is None:
            raise _Rejected("BAD_REQUEST")
        if len(self._target) + (end - start) > self._limit:
            raise _Rejected("FILE_TOO_LARGE" if self._target is self.file else "BAD_REQUEST")
        self._target += data[start:end]

    def _end(self) -> None:
        self.ended = True

    def clear(self) -> None:
        for buf in (self.file, self.password, self._header_name, self._header_value):
            if buf is not None:
                buf.clear()


def _boundary(request: Request) -> bytes:
    content_type, params = parse_options_header(request.headers.get("content-type", ""))
    boundary = params.get(b"boundary")
    if content_type != b"multipart/form-data" or not boundary:
        raise _Rejected("BAD_REQUEST")
    return boundary


def _check_content_length(request: Request) -> None:
    declared = request.headers.get("content-length")
    if declared is None:
        return
    if not declared.isdigit():
        raise _Rejected("BAD_REQUEST")
    if int(declared) > REQUEST_MAX_BYTES:
        raise _Rejected("FILE_TOO_LARGE")


async def read_upload(
    request: Request, file_field: bytes = b"file", allow_password: bool = True
) -> tuple[bytes, str | None]:
    """file(필수)·password(선택)를 메모리로만 받는다. 실패는 _Rejected(kind)."""
    boundary = _boundary(request)
    _check_content_length(request)
    upload = _MemoryUpload(file_field, allow_password)
    parser = MultipartParser(boundary, upload.callbacks())  # type: ignore[arg-type]
    parser.logger = _silent_logger  # 파싱 경고에 입력 일부가 들어갈 수 있어 내보내지 않는다
    received = 0
    # 수신 중에만 허용하는 여유: parser가 경계 확인을 위해 잠시 붙잡아 두는 파일 데이터(CRLF·'--'·경계 길이)
    lag = len(boundary) + 8
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > REQUEST_MAX_BYTES:  # 전체 요청 크기 상한: Content-Length 유무와 무관하게 실제 바이트 기준
                raise _Rejected("FILE_TOO_LARGE")
            parser.write(chunk)  # 파일 10MB 초과는 콜백에서 FILE_TOO_LARGE
            file_size = len(upload.file) if upload.file is not None else 0
            if received - file_size > MULTIPART_OVERHEAD_BYTES + lag:
                raise _Rejected("BAD_REQUEST")  # 수신 중 조기 중단: 부가 데이터가 lag를 감안해도 상한 초과
        if not upload.ended or upload.file is None:
            raise _Rejected("BAD_REQUEST")  # 종료 경계 누락·불완전 본문·file 없음
        if received - len(upload.file) > MULTIPART_OVERHEAD_BYTES:
            raise _Rejected("BAD_REQUEST")  # 수신 완료 후 정확한 부가 데이터 크기 검사(lag 없음)
        raw = bytes(upload.file)
        password = bytes(upload.password).decode("utf-8") if upload.password else None
    except UnicodeDecodeError:
        raise _Rejected("BAD_REQUEST") from None
    except (MultipartParseError, ClientDisconnect):
        raise _Rejected("BAD_REQUEST") from None
    finally:
        upload.clear()
    return raw, password or None


# ---------------------------------------------------------------- 응답


def _response(result: ParseResult) -> CheckupParseResponse:
    values = {key: item.value for key, item in result.items.items()}
    waist = values["waist_size"]
    values["waist_size"] = float(waist) if isinstance(waist, Decimal) else None
    return CheckupParseResponse(
        input_source=CheckupInputSource.OCR_CONFIRMED,
        extracted=CheckupParseExtracted(**values),  # type: ignore[arg-type]
        extraction_statuses=CheckupParseStatuses(**{k: r.status.value for k, r in result.items.items()}),
        tg_confirm_recommended=result.tg_confirm_recommended,
        notice=NOTICE,
    )


def _is_image(raw: bytes) -> bool:
    return any(check(raw) for check in IMAGE_SIGNATURES)


async def _recognize(request: Request) -> CheckupParseResponse | str:
    """성공은 응답 DTO, 실패는 오류 종류 문자열."""
    try:
        raw, password = await read_upload(request)
    except _Rejected as exc:
        return exc.kind
    if _is_image(raw):
        return "IMAGE_UNAVAILABLE"
    try:
        result = await run_in_threadpool(parse_checkup_pdf_isolated, raw, password)
    except CheckupParseError as exc:
        return PARSE_ERROR_KINDS.get(exc.code, "INTERNAL")
    finally:
        raw, password = b"", None
    if not result.recognized_any:
        return "RECOGNITION_FAILED"  # 6개 항목 모두 not_found: 전면 실패
    return _response(result)


async def recognize_checkup(user: User, request: Request) -> CheckupParseResponse:
    """동의를 모두 확인한 뒤에만 본문을 읽는다. 예상하지 못한 예외도 고정 응답(500 INTERNAL_ERROR)으로 바꾼다."""
    await require_health_access(user)
    await require_image_processing_consent(user)
    outcome: CheckupParseResponse | str
    try:
        outcome = await _recognize(request)
    except Exception:  # 원래 예외·메시지는 버린다(except 밖에서 고정 오류를 새로 만든다)
        outcome = "INTERNAL"
    if isinstance(outcome, str):
        raise _error(outcome)
    return outcome
