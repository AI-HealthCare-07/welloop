"""검진 결과지 인식 API 테스트 (API 16-1, Issue #217 6-3) — 합성 PDF만 쓴다. 실제 결과지·비밀번호는 다루지 않는다."""

import logging
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app
from app.models.assessments import CheckupRecord
from app.models.predictions import ModelDetermination
from app.models.users import User, UserStatus
from app.services import checkup_recognition
from app.services.checkup_parse import MAX_FILE_BYTES, CheckupParseError, GuardErrorCode
from app.services.checkup_pdf_parser import ParseErrorCode
from app.services.checkup_recognition import MULTIPART_OVERHEAD_BYTES
from app.tests.assessment_apis.synthetic_pdf import (
    TextRun,
    build_checkup_pdf,
    build_pdf,
    default_rows,
    encrypt_pdf,
    table_runs,
)
from app.tests.assessment_apis.test_assessment_apis import client, login

URL = "/api/v1/checkups/parse"
PDF_PASSWORD = "synthetic-pw-6083"  # 합성 PDF 전용 가상 비밀번호
FILENAME = "synthetic-file-7731.pdf"  # 노출 확인용 가상 파일명
MARKER = "합성고유표식7731"  # 노출 확인용 가상 본문 문자열
BOUNDARY = "synthetic6083boundary"
EXPECTED_EXTRACTED = {
    "checkup_date": "2025-03-14",
    "ldl_cholesterol": 128,
    "tg_status": "UNDER_400",
    "waist_size": 78.0,
    "pressure_systolic": 118,
    "pressure_diastolic": 76,
}
ALL_EXTRACTED = dict.fromkeys(EXPECTED_EXTRACTED, "extracted")
NOTICE = "사진·PDF에서 읽은 값이에요. 결과지와 같은지 꼭 확인해 주세요."


async def consents(c: AsyncClient, headers: dict[str, str], *types: str) -> None:
    body = {"consents": [{"consent_type": t, "document_version": "v3.0", "agreed": True} for t in types]}
    resp = await c.post("/api/v1/consents", json=body, headers=headers)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text


async def ready(c: AsyncClient, email: str) -> dict[str, str]:
    headers = await login(c, email)
    await consents(c, headers, "HEALTH_DATA", "IMAGE_PROCESSING")
    return headers


def pdf_files(raw: bytes, name: str = FILENAME) -> dict[str, tuple[str, bytes, str]]:
    return {"file": (name, raw, "application/pdf")}


def multipart(*parts: tuple[str, bytes, str | None], close: bool = True) -> bytes:
    """(필드명, 내용, 파일명) part들로 multipart 본문을 만든다. close=False면 종료 경계를 뺀다."""
    out = b""
    for name, content, filename in parts:
        disposition = f'form-data; name="{name}"' + (f'; filename="{filename}"' if filename else "")
        out += f"--{BOUNDARY}\r\nContent-Disposition: {disposition}\r\n\r\n".encode() + content + b"\r\n"
    return out + (f"--{BOUNDARY}--\r\n".encode() if close else b"")


MULTIPART_HEADERS = {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}


class _RecordingLogs(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage() + str(record.exc_info or ""))


class TestCheckupParseApi(TestCase):
    async def test_auth_and_consents_are_checked_before_body_is_read(self) -> None:
        pulled: list[bool] = []

        async def body() -> AsyncIterator[bytes]:
            pulled.append(True)
            yield multipart(("file", build_checkup_pdf(), FILENAME))

        async with client() as c:
            no_token = await c.post(URL, content=body(), headers=MULTIPART_HEADERS)
            health_only = await login(c, "pdf_api_health_only@example.com")
            await consents(c, health_only, "HEALTH_DATA")
            image_only = await login(c, "pdf_api_image_only@example.com")
            await consents(c, image_only, "IMAGE_PROCESSING")
            restricted = await ready(c, "pdf_api_restricted@example.com")
            user = await User.get(email="pdf_api_restricted@example.com")
            user.status = UserStatus.RESTRICTED
            await user.save()
            with patch.object(checkup_recognition, "parse_checkup_pdf_isolated") as parser:
                results = [
                    await c.post(URL, content=body(), headers=MULTIPART_HEADERS | h)
                    for h in (health_only, image_only, restricted)
                ]
        assert no_token.status_code == status.HTTP_401_UNAUTHORIZED
        assert [r.status_code for r in results] == [status.HTTP_403_FORBIDDEN] * 3
        assert [r.headers["X-Error-Code"] for r in results] == [
            "CONSENT_REQUIRED",
            "CONSENT_REQUIRED",
            "USER_RESTRICTED",
        ]
        assert pulled == [] and not parser.called  # 업로드 본문을 한 번도 읽지 않았다

    async def test_pdf_returns_six_values_without_temp_files_or_db_writes(self) -> None:
        def no_temp_file(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("temporary file created")

        async with client() as c:
            headers = await ready(c, "pdf_api_ok@example.com")
            with (
                patch("tempfile.SpooledTemporaryFile", side_effect=no_temp_file),
                patch("tempfile.NamedTemporaryFile", side_effect=no_temp_file),
                patch("tempfile.TemporaryFile", side_effect=no_temp_file),
                patch("starlette.formparsers.SpooledTemporaryFile", side_effect=no_temp_file),
            ):
                resp = await c.post(URL, files=pdf_files(build_checkup_pdf()), headers=headers)
        assert resp.status_code == status.HTTP_200_OK, resp.text
        assert resp.json() == {
            "input_source": "OCR_CONFIRMED",
            "extracted": EXPECTED_EXTRACTED,
            "extraction_statuses": ALL_EXTRACTED,
            "tg_confirm_recommended": False,
            "notice": NOTICE,
        }
        assert await CheckupRecord.all().count() == 0
        assert await ModelDetermination.all().count() == 0

    async def test_encrypted_pdf_password_paths(self) -> None:
        raw = encrypt_pdf(build_checkup_pdf(), PDF_PASSWORD)
        async with client() as c:
            headers = await ready(c, "pdf_api_enc@example.com")
            ok = await c.post(URL, files=pdf_files(raw), data={"password": PDF_PASSWORD}, headers=headers)
            missing = await c.post(URL, files=pdf_files(raw), headers=headers)
            wrong = await c.post(URL, files=pdf_files(raw), data={"password": "wrong-password"}, headers=headers)
        assert ok.status_code == status.HTTP_200_OK and ok.json()["extracted"] == EXPECTED_EXTRACTED
        assert missing.status_code == wrong.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert missing.headers["X-Error-Code"] == "PDF_PASSWORD_REQUIRED"
        assert wrong.headers["X-Error-Code"] == "PDF_INVALID_PASSWORD"

    async def test_partial_and_full_failure(self) -> None:
        partial_pdf = build_checkup_pdf(default_rows(blood_pressure=None, tg=None))
        textless_items = build_pdf([[TextRun(60, 700, "합성 안내 페이지")]])
        async with client() as c:
            headers = await ready(c, "pdf_api_partial@example.com")
            partial = await c.post(URL, files=pdf_files(partial_pdf), headers=headers)
            failed = await c.post(URL, files=pdf_files(textless_items), headers=headers)
        body = partial.json()
        assert partial.status_code == status.HTTP_200_OK
        held = {"pressure_systolic": None, "pressure_diastolic": None, "tg_status": "UNKNOWN"}  # TG 미확인은 UNKNOWN
        assert body["extracted"] == EXPECTED_EXTRACTED | held
        assert body["extraction_statuses"] == ALL_EXTRACTED | dict.fromkeys(held, "not_found")
        assert body["tg_confirm_recommended"] is True
        assert failed.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert failed.headers["X-Error-Code"] == "OCR_RECOGNITION_FAILED"

    async def test_size_format_and_multipart_limits(self) -> None:
        pdf = build_checkup_pdf()
        cases = {
            "too_large": (multipart(("file", b"%PDF-1.7\n" + b"\0" * (MAX_FILE_BYTES - 8), FILENAME)), 413),
            "image": (multipart(("file", b"\x89PNG\r\n\x1a\n" + b"\0" * 64, "x.png")), 501),
            "not_pdf": (multipart(("file", b"plain text, not a pdf", "x.txt")), 400),
            "no_closing_boundary": (multipart(("file", pdf, FILENAME), close=False), 400),
            "truncated": (multipart(("file", pdf, FILENAME))[: len(pdf) // 2], 400),
            "no_file": (multipart(("password", b"x", None)), 400),
            "unknown_field": (multipart(("file", pdf, FILENAME), ("other", b"x", None)), 400),
            "password_too_long": (multipart(("file", pdf, FILENAME), ("password", b"p" * 1025, None)), 400),
            "password_as_file": (multipart(("file", pdf, FILENAME), ("password", b"x", "p.txt")), 400),
            "epilogue_overhead": (multipart(("file", pdf, FILENAME)) + b"x" * (64 * 1024 + 1), 400),
        }
        async with client() as c:
            headers = await ready(c, "pdf_api_limits@example.com") | MULTIPART_HEADERS
            got = {
                name: (await c.post(URL, content=body, headers=headers)).status_code
                for name, (body, _) in cases.items()
            }
            not_multipart = await c.post(URL, json={"file": "x"}, headers={"Authorization": headers["Authorization"]})
            declared = await c.post(
                URL, content=b"", headers=headers | {"Content-Length": str(MAX_FILE_BYTES + 64 * 1024 + 1)}
            )
        assert got == {name: code for name, (_, code) in cases.items()}
        assert not_multipart.status_code == status.HTTP_400_BAD_REQUEST
        assert declared.status_code == status.HTTP_413_CONTENT_TOO_LARGE
        assert declared.headers["X-Error-Code"] == "FILE_TOO_LARGE"

    async def test_overhead_exact_limit_and_total_cap_without_content_length(self) -> None:
        pdf = build_checkup_pdf()
        base = multipart(("file", pdf, FILENAME))
        at_limit = base + b"x" * (MULTIPART_OVERHEAD_BYTES - (len(base) - len(pdf)))  # 부가 데이터 정확히 64KiB
        sent: list[int] = []

        async def stream(body: bytes) -> AsyncIterator[bytes]:  # Content-Length 없이(chunked) 보낸다
            yield body

        async def oversized() -> AsyncIterator[bytes]:
            yield f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"\r\n\r\n%PDF-1.7\n'.encode()
            for _ in range(12):
                sent.append(1)
                yield b"\0" * (1024 * 1024)

        async with client() as c:
            headers = await ready(c, "pdf_api_overhead@example.com") | MULTIPART_HEADERS
            ok = await c.post(URL, content=at_limit, headers=headers)
            # 64KiB + 1: 수신 중 lag 안이라 통과하지만 수신 완료 후 정확한 검사에서 거부
            over = await c.post(URL, content=at_limit + b"x", headers=headers)
            big = await c.post(URL, content=oversized(), headers=headers)
            with patch.object(checkup_recognition, "REQUEST_MAX_BYTES", len(base) - 1):
                capped = await c.post(URL, content=stream(base), headers=headers)
        assert ok.status_code == status.HTTP_200_OK
        assert over.status_code == status.HTTP_400_BAD_REQUEST and over.headers["X-Error-Code"] == "VALIDATION_ERROR"
        assert big.status_code == status.HTTP_413_CONTENT_TOO_LARGE and len(sent) < 12  # 끝까지 읽지 않는다
        assert capped.status_code == status.HTTP_413_CONTENT_TOO_LARGE
        assert capped.headers["X-Error-Code"] == "FILE_TOO_LARGE"

    def test_openapi_documents_multipart_body(self) -> None:
        body = app.openapi()["paths"][URL]["post"]["requestBody"]
        schema = body["content"]["multipart/form-data"]["schema"]
        assert body["required"] is True and schema["required"] == ["file"]
        assert schema["properties"]["file"]["format"] == "binary" and set(schema["properties"]) == {"file", "password"}

    async def test_isolated_runner_error_mapping(self) -> None:
        expected = {
            GuardErrorCode.FILE_TOO_LARGE: (413, "FILE_TOO_LARGE"),
            GuardErrorCode.NOT_PDF: (400, "VALIDATION_ERROR"),
            ParseErrorCode.INVALID_PDF: (400, "VALIDATION_ERROR"),
            ParseErrorCode.PASSWORD_REQUIRED: (422, "PDF_PASSWORD_REQUIRED"),
            ParseErrorCode.INVALID_PASSWORD: (422, "PDF_INVALID_PASSWORD"),
            ParseErrorCode.NO_TEXT_LAYER: (422, "OCR_RECOGNITION_FAILED"),
            ParseErrorCode.EXTRACTION_FAILED: (422, "OCR_RECOGNITION_FAILED"),
            ParseErrorCode.MULTIPLE_CHECKUPS: (422, "OCR_RECOGNITION_FAILED"),
            ParseErrorCode.UNSUPPORTED_ENCRYPTION: (422, "OCR_RECOGNITION_FAILED"),
            GuardErrorCode.TOO_MANY_PAGES: (422, "OCR_RECOGNITION_FAILED"),
            GuardErrorCode.PARSE_TIMEOUT: (503, "OCR_UNAVAILABLE"),
            GuardErrorCode.WORKER_FAILED: (503, "OCR_UNAVAILABLE"),
            GuardErrorCode.BUSY: (503, "OCR_UNAVAILABLE"),
        }
        assert set(expected) == set(ParseErrorCode) | set(GuardErrorCode)
        got = {}
        async with client() as c:
            headers = await ready(c, "pdf_api_mapping@example.com")
            for code in expected:
                with patch.object(
                    checkup_recognition, "parse_checkup_pdf_isolated", side_effect=CheckupParseError(code)
                ):
                    resp = await c.post(URL, files=pdf_files(build_checkup_pdf()), headers=headers)
                got[code] = (resp.status_code, resp.headers["X-Error-Code"])
            with patch.object(
                checkup_recognition, "_recognize", AsyncMock(side_effect=RuntimeError(f"boom {PDF_PASSWORD}"))
            ):
                unexpected = await c.post(URL, files=pdf_files(build_checkup_pdf()), headers=headers)
        assert got == expected
        assert unexpected.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert unexpected.headers["X-Error-Code"] == "INTERNAL_ERROR" and PDF_PASSWORD not in unexpected.text

    async def test_no_sensitive_details_in_errors_or_logs(self) -> None:
        raw = encrypt_pdf(build_pdf([[*table_runs(default_rows()), TextRun(60, 120, MARKER)]]), PDF_PASSWORD)
        logs = _RecordingLogs()
        root = logging.getLogger()
        root.addHandler(logs)  # 현재 로깅 설정에서 실제로 남는 기록을 본다(수준은 바꾸지 않는다)
        try:
            async with client() as c:
                headers = await ready(c, "pdf_api_privacy@example.com")
                ok = await c.post(URL, files=pdf_files(raw), data={"password": PDF_PASSWORD}, headers=headers)
                errors = [
                    await c.post(URL, files=pdf_files(raw), data={"password": PDF_PASSWORD + "x"}, headers=headers),
                    await c.post(
                        URL, files=pdf_files(raw[: len(raw) // 2]), data={"password": PDF_PASSWORD}, headers=headers
                    ),
                    await c.post(
                        URL,
                        content=multipart(
                            ("file", raw, FILENAME), ("password", PDF_PASSWORD.encode(), None), close=False
                        ),
                        headers=headers | MULTIPART_HEADERS,
                    ),
                ]
        finally:
            root.removeHandler(logs)
        # 필요한 응답값(추출 값)은 반환하고, 불필요한 정보·로그·오류 메시지 노출만 검사한다
        assert ok.status_code == status.HTTP_200_OK and ok.json()["extracted"] == EXPECTED_EXTRACTED
        assert "hold_reasons" not in ok.text
        for text in [ok.text, *(r.text + str(r.headers) for r in errors)]:
            assert PDF_PASSWORD not in text and FILENAME not in text and MARKER not in text
        assert [r.status_code for r in errors] == [422, 400, 400]
        joined = "\n".join(logs.messages)
        for secret in (PDF_PASSWORD, FILENAME, MARKER, "2025-03-14", "2025.03.14", "118 / 76"):
            assert secret not in joined
