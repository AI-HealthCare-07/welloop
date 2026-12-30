"""assessment 영역 API 오류 — 명세서 공통 에러 코드(VALIDATION_ERROR, CONFIRM_REQUIRED, CONSENT_REQUIRED 등)를 함께 싣는다.

현재 앱에는 공통 예외 처리기가 없어 응답 본문은 FastAPI 기본 형식 {"detail": "..."}이다.
코드는 `X-Error-Code` 헤더와 `code` 속성으로 전달한다. 공통 처리기가 생기면 exc.code로 {"detail", "code"}를 만들면 된다.
"""

from fastapi import HTTPException, status


class AssessmentApiError(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(status_code=status_code, detail=detail, headers={"X-Error-Code": code})
        self.code = code


def validation_error(detail: str) -> AssessmentApiError:
    return AssessmentApiError(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", detail)


def confirm_required(detail: str) -> AssessmentApiError:
    return AssessmentApiError(status.HTTP_400_BAD_REQUEST, "CONFIRM_REQUIRED", detail)


def not_found(detail: str = "요청한 기록을 찾을 수 없어요.") -> AssessmentApiError:
    return AssessmentApiError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", detail)


def consent_required() -> AssessmentApiError:
    return AssessmentApiError(
        status.HTTP_403_FORBIDDEN,
        "CONSENT_REQUIRED",
        "건강정보 수집·이용에 동의해야 이용할 수 있어요. 동의 설정에서 건강정보 동의를 할 수 있어요.",
    )


def user_restricted() -> AssessmentApiError:
    return AssessmentApiError(
        status.HTTP_403_FORBIDDEN,
        "USER_RESTRICTED",
        "만 19세 이상 성인만 건강 기능을 이용할 수 있어요. 내 정보 열람·정정·삭제와 동의 철회는 계속 이용할 수 있어요.",
    )
