"""식단 사진 음식명 후보 인식 (API 51-1, REQ-FOOD-001·003, SR-039·041, 챌린지 설계서 v0.3 5.1).

처리 순서
1. 미성년 제한·건강정보 동의 → FOOD_PHOTO 동의(IN-008. 결과지 동의 IMAGE_PROCESSING과 별개) → 외부 인식 키 설정 확인. 이 셋을 통과하기 전에는 본문을 읽지 않는다.
   키(OPENAI_API_KEY)가 없으면 501 NOT_IMPLEMENTED로 직접 입력을 안내한다(지금까지와 같다).
2. 본문은 검진 결과지 인식과 같은 메모리 수신기(checkup_recognition.read_upload)로 받는다. 디스크 임시 파일을 만들지 않는다.
   필드 이름은 image, 최대 10MB, JPEG·PNG·WebP만(매직 바이트).
3. 메타데이터(EXIF·XMP·텍스트)를 지운 사진만 외부 인식에 보낸다(image_metadata). 사진 외 개인정보는 보내지 않는다.
4. 외부 인식은 음식 이름 후보만 JSON으로 받는다. 칼로리·양·영양소는 묻지도 받지도 않는다.
5. 체크 제안은 규칙(diet_suggest)이 정한다. 결과는 DB에 저장하지 않고, 사진·응답 원문은 함수가 끝나면 버린다.
   로그·오류 메시지에 사진·음식명·외부 응답을 넣지 않는다.

남은 것: 외부 호출량 집계(NFR-108, llm_usage_logs)는 ERD 테이블이 아직 없어 넣지 않았다.
"""

import asyncio
import base64
import json
import re
from typing import Any

import httpx
from fastapi import Request, status

from app.core import config
from app.dtos.challenge_diet import FoodCandidate, PhotoRecognizeResponse, SuggestionBasis
from app.models.consents import ConsentType
from app.models.users import User
from app.services.challenge_consent import api_error, has_active_consent, require_health_consent
from app.services.checkup_recognition import _Rejected, read_upload
from app.services.diet_suggest import suggest_items
from app.services.image_metadata import ImageFormatError, image_mime, strip_metadata

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
MAX_FOODS = 10
MAX_ALTERNATIVES = 3
MAX_NAME_LENGTH = 30
CONCURRENCY = asyncio.Semaphore(4)  # 잠정: 서버 한 대에서 동시에 외부로 보내는 사진 수
NOTICE = "찾은 음식과 체크 제안이 맞는지 확인·수정한 뒤 저장해 주세요. 올린 사진은 음식 이름을 찾은 뒤 바로 지웠어요."

SYSTEM_PROMPT = (
    "너는 식사 사진에서 보이는 음식 이름만 찾는 도우미야. 규칙:\n"
    "1. 접시·그릇마다 음식 이름을 한국어 일반 이름으로 적어(예: 고등어구이, 된장찌개, 시금치나물, 잡곡밥, 배추김치).\n"
    "2. 칼로리·양·영양소·건강 평가·조언은 쓰지 마.\n"
    "3. 흰쌀밥과 잡곡밥, 김치 종류처럼 헷갈리면 confidence를 low로 하고 alternatives에 다른 후보를 2~3개 적어.\n"
    "4. 음식이 아니거나 알아볼 수 없으면 foods를 빈 목록으로 해.\n"
    "5. 사람·글자·장소는 무시하고 음식만 봐. 최대 10개.\n"
    "6. 반찬이 여러 개면 묶지 말고 하나씩 따로 적어. '반찬(무말랭이, 어묵볶음)'이 아니라 무말랭이무침, 어묵볶음 두 개로."
)
RESPONSE_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "food_names",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "foods": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                            "alternatives": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["name", "confidence", "alternatives"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["foods"],
            "additionalProperties": False,
        },
    },
}

_ERRORS: dict[str, tuple[int, str, str]] = {
    "PHOTO_CONSENT": (
        status.HTTP_403_FORBIDDEN,
        "CONSENT_REQUIRED",
        "음식 사진을 외부 AI로 보내는 데 동의해야 쓸 수 있어요. 동의하지 않아도 음식 이름은 직접 적을 수 있어요.",
    ),
    "NOT_READY": (
        status.HTTP_501_NOT_IMPLEMENTED,
        "NOT_IMPLEMENTED",
        "식단 사진 인식은 준비 중이에요. 음식명을 직접 입력해 주세요.",
    ),
    "FILE_TOO_LARGE": (status.HTTP_413_CONTENT_TOO_LARGE, "FILE_TOO_LARGE", "사진 크기는 10MB 이하여야 해요."),
    "BAD_REQUEST": (
        status.HTTP_400_BAD_REQUEST,
        "VALIDATION_ERROR",
        "업로드 요청 형식이 올바르지 않아요. 사진을 다시 골라 주세요.",
    ),
    "BAD_FILE": (
        status.HTTP_400_BAD_REQUEST,
        "VALIDATION_ERROR",
        "JPG·PNG·WebP 사진만 올릴 수 있어요. 다른 사진을 고르거나 음식 이름을 직접 적어 주세요.",
    ),
    "NOT_FOUND": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "OCR_RECOGNITION_FAILED",
        "사진에서 음식을 찾지 못했어요. 음식 이름을 직접 적어 주세요.",
    ),
    "UNAVAILABLE": (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "OCR_UNAVAILABLE",
        "지금은 사진에서 음식을 찾을 수 없어요. 잠시 후 다시 하거나 음식 이름을 직접 적어 주세요.",
    ),
}


def _error(kind: str) -> Exception:
    code, err, message = _ERRORS[kind]
    return api_error(code, err, message)


class _VisionUnavailableError(Exception):
    pass


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=config.FOOD_VISION_TIMEOUT_SECONDS)


async def _ask_vision(image: bytes, mime: str) -> list[dict[str, Any]]:
    """외부 인식(OpenAI)에 사진을 보내 음식 후보 목록을 받는다. 어떤 실패든 _VisionUnavailableError(내용 없음)."""
    data_url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    body = {
        "model": config.FOOD_VISION_MODEL,
        "temperature": 0,
        "max_tokens": 400,
        "store": False,
        "response_format": RESPONSE_SCHEMA,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "이 사진 속 음식 이름을 찾아 줘."},
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                ],
            },
        ],
    }
    try:
        async with CONCURRENCY, _http_client() as client:
            res = await client.post(OPENAI_URL, json=body, headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"})
        if res.status_code != status.HTTP_200_OK:
            raise _VisionUnavailableError
        message = res.json()["choices"][0]["message"]
        if message.get("refusal"):
            return []
        foods = json.loads(message["content"])["foods"]
        if not isinstance(foods, list):
            raise _VisionUnavailableError
        return [f for f in foods if isinstance(f, dict)]
    except _VisionUnavailableError:
        raise
    except Exception:  # 네트워크·시간 초과·형식 오류: 원래 예외(요청 본문이 담길 수 있음)는 버린다
        raise _VisionUnavailableError from None
    finally:
        data_url, body = "", {}


def _clean(name: object) -> str:
    if not isinstance(name, str):
        return ""
    return " ".join(name.split())[:MAX_NAME_LENGTH]


# "반찬(무말랭이, 어묵볶음)"처럼 여러 반찬을 묶은 이름. "비빔밥(고추장, 계란)" 같은 재료 설명은 나누지 않는다
_SIDE_DISH_GROUP = re.compile(r"(?:(?:밑|기본|모둠|각종|여러)\s*)?반찬(?:류|들)?\s*[(（:]\s*([^()（）]+?)\s*[)）]?")


def _split_grouped(food: dict[str, Any]) -> list[dict[str, Any]]:
    """묶인 반찬을 음식 하나씩으로 나눈다. 묶음째로는 영양 정보와 체크 제안을 찾지 못한다."""
    name = food.get("name")
    group = _SIDE_DISH_GROUP.fullmatch(name.strip()) if isinstance(name, str) else None
    if group is None:
        return [food]
    parts = [part for part in re.split(r"[,、·/]", group.group(1)) if part.strip()]
    return [{**food, "name": part, "alternatives": []} for part in parts]


def _candidates(foods: list[dict[str, Any]]) -> list[FoodCandidate]:
    out: list[FoodCandidate] = []
    seen: set[str] = set()
    for food in (part for raw in foods for part in _split_grouped(raw)):
        name = _clean(food.get("name"))
        if not name or name in seen:
            continue
        seen.add(name)
        confidence = food.get("confidence")
        alternatives = []
        for alt in food.get("alternatives") or []:
            alt = _clean(alt)
            if alt and alt != name and alt not in alternatives:
                alternatives.append(alt)
        out.append(
            FoodCandidate(
                food_name=name,
                confidence=confidence if confidence in ("high", "medium", "low") else "low",
                alternatives=alternatives[:MAX_ALTERNATIVES],
            )
        )
        if len(out) == MAX_FOODS:
            break
    return out


async def recognize_food_photo(user: User, request: Request) -> PhotoRecognizeResponse:
    await require_health_consent(user)
    if not await has_active_consent(user.id, ConsentType.FOOD_PHOTO):
        raise _error("PHOTO_CONSENT")
    if not config.OPENAI_API_KEY:
        raise _error("NOT_READY")

    try:
        raw, _ = await read_upload(request, file_field=b"image", allow_password=False)
    except _Rejected as exc:
        raise _error(exc.kind if exc.kind in _ERRORS else "BAD_REQUEST") from None
    try:
        mime = image_mime(raw)
        if mime is None:
            raise _error("BAD_FILE")
        try:
            clean = strip_metadata(raw)
        except ImageFormatError:
            raise _error("BAD_FILE") from None
        raw = b""
        try:
            foods = await _ask_vision(clean, mime)
        except _VisionUnavailableError:
            raise _error("UNAVAILABLE") from None
    finally:
        raw, clean = b"", b""  # 원본·메타데이터 제거본 모두 여기서 버린다(SR-039)

    candidates = _candidates(foods)
    if not candidates:
        raise _error("NOT_FOUND")
    suggestions = suggest_items([c.food_name for c in candidates])
    return PhotoRecognizeResponse(
        detected_candidates=candidates,
        suggested_item_codes=[code for code, _ in suggestions],
        suggestion_basis=[SuggestionBasis(item_code=code, food_names=names) for code, names in suggestions],
        notice=NOTICE,
    )
