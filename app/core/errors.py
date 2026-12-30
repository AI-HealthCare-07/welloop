"""공통 에러 응답 형식 (API 명세서 공통 규칙).

모든 오류 본문을 {"detail": "사용자에게 보여 줄 문구", "code": "에러 코드", ...추가 필드}로 맞춘다.
- 도메인 예외가 detail 에 dict({"code", "message", ...})를 담아 올리면 message 를 detail 로 펴고 나머지 필드는 그대로 둔다
  (예: health_log 의 fields·warnings·safety_alert).
- code 속성이 있는 HTTPException(assessment)과 EngagementError 도 같은 형식으로 바꾼다.
- 요청 형식 오류(pydantic)는 명세대로 422 대신 400 VALIDATION_ERROR 로 내려 준다.
"""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import ORJSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services.engagement_consent import EngagementError

_DEFAULT_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    501: "NOT_IMPLEMENTED",
}


def _body(status_code: int, detail: Any, code: str | None) -> dict[str, Any]:
    if isinstance(detail, dict):
        extra = {k: v for k, v in detail.items() if k not in ("code", "message", "detail")}
        message = detail.get("message", detail.get("detail", ""))
        return {
            "detail": message,
            "code": detail.get("code", code or _DEFAULT_CODES.get(status_code, "ERROR")),
            **extra,
        }
    return {"detail": detail, "code": code or _DEFAULT_CODES.get(status_code, "ERROR")}


async def _http_exception_handler(request: Request, exc: Exception) -> ORJSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = getattr(exc, "code", None)
    return ORJSONResponse(
        _body(exc.status_code, exc.detail, code if isinstance(code, str) else None),
        status_code=exc.status_code,
        headers=getattr(exc, "headers", None),
    )


async def _engagement_error_handler(request: Request, exc: Exception) -> ORJSONResponse:
    assert isinstance(exc, EngagementError)
    return exc.to_response()


async def _validation_error_handler(request: Request, exc: Exception) -> ORJSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [".".join(str(p) for p in e.get("loc", ()) if p != "body") for e in exc.errors()]
    return ORJSONResponse(
        {"detail": "입력값을 다시 확인해 주세요.", "code": "VALIDATION_ERROR", "fields": [f for f in fields if f]},
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(EngagementError, _engagement_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
