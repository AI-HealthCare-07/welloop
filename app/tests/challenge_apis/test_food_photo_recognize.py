"""식단 사진 음식명 후보 인식 (API 51-1) — 합성 이미지만 쓰고 외부 인식은 가짜로 바꾼다. 실제 사진·키는 다루지 않는다."""

import base64
import json
import struct
import zlib
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.consents import Consent, ConsentType
from app.models.users import UserStatus
from app.services import food_recognition
from app.services.diet_suggest import suggest_items
from app.services.image_metadata import ImageFormatError, strip_metadata
from app.tests.challenge_apis.helpers import give_consent, signup

URL = "/api/v1/diet-analyses/photo-recognize"
FAKE_KEY = "test-not-a-real-key"
GPS_MARK = b"GPS-37.5665-126.9780"  # 메타데이터 제거 확인용 가상 위치 문자열


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


# ---------------------------------------------------------------- 합성 이미지


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def synthetic_png(with_meta: bool = True) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x80\x00")
    meta = _png_chunk(b"tEXt", b"Comment\x00" + GPS_MARK) + _png_chunk(b"eXIf", b"MM\x00*" + GPS_MARK)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + (meta if with_meta else b"")
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _jpeg_segment(marker: int, data: bytes) -> bytes:
    return bytes((0xFF, marker)) + struct.pack(">H", len(data) + 2) + data


def synthetic_jpeg() -> bytes:
    """구조만 맞춘 JPEG: APP0(JFIF) · APP1(EXIF) · COM · DQT · SOS + 그림 데이터 · EOI."""
    return (
        b"\xff\xd8"
        + _jpeg_segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
        + _jpeg_segment(0xE1, b"Exif\x00\x00" + GPS_MARK)
        + _jpeg_segment(0xFE, GPS_MARK)
        + _jpeg_segment(0xDB, b"\x00" + bytes(64))
        + _jpeg_segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
        + b"\x12\x34\xff\x00\x56"
        + b"\xff\xd9"
    )


def _riff_chunk(kind: bytes, data: bytes) -> bytes:
    return kind + struct.pack("<I", len(data)) + data + (b"\x00" if len(data) % 2 else b"")


def synthetic_webp() -> bytes:
    vp8x = bytes((0x0C, 0, 0, 0)) + bytes(6)  # EXIF·XMP 표시 켜짐
    body = b"WEBP" + _riff_chunk(b"VP8X", vp8x) + _riff_chunk(b"VP8L", b"\x2f\x00\x00\x00\x00")
    body += _riff_chunk(b"EXIF", GPS_MARK) + _riff_chunk(b"XMP ", GPS_MARK)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def files(raw: bytes, name: str = "synthetic-meal.png", field: str = "image") -> dict[str, tuple[str, bytes, str]]:
    return {field: (name, raw, "application/octet-stream")}


async def photo_consent(user_id: int, consent_type: ConsentType = ConsentType.FOOD_PHOTO) -> None:
    await Consent.create(
        user_id=user_id,
        consent_type=consent_type,
        document_version="v3.0",
        agreed=True,
        agreed_at=datetime.now(config.TIMEZONE),
    )


def vision_reply(foods: list[dict[str, Any]]) -> httpx.Response:
    content = json.dumps({"foods": foods}, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content, "refusal": None}}]})


def fake_vision(handler: Callable[[httpx.Request], httpx.Response]) -> Any:
    """외부 인식 호출만 가짜 응답으로 바꾼다(테스트 클라이언트는 그대로)."""
    return patch.object(
        food_recognition, "_http_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )


MEAL = [
    {"name": "잡곡밥", "confidence": "high", "alternatives": []},
    {"name": "고등어구이", "confidence": "high", "alternatives": []},
    {"name": "된장찌개", "confidence": "medium", "alternatives": []},
    {"name": "시금치나물", "confidence": "high", "alternatives": []},
    {"name": "배추김치", "confidence": "low", "alternatives": ["깍두기", "배추김치", "총각김치", "열무김치", "갓김치"]},
]


# ---------------------------------------------------------------- 단위: 메타데이터 제거·체크 제안


class TestImageMetadata:
    def test_png_drops_text_and_exif_chunks(self) -> None:
        out = strip_metadata(synthetic_png())
        assert GPS_MARK not in out
        assert out == synthetic_png(with_meta=False)

    def test_jpeg_drops_app1_and_comment_keeps_picture(self) -> None:
        raw = synthetic_jpeg()
        out = strip_metadata(raw)
        assert GPS_MARK not in out
        assert out.startswith(b"\xff\xd8\xff\xe0")  # APP0(JFIF)은 남긴다
        assert out.endswith(b"\x12\x34\xff\x00\x56\xff\xd9")  # 그림 데이터는 그대로

    def test_webp_drops_exif_xmp_and_clears_flags(self) -> None:
        out = strip_metadata(synthetic_webp())
        assert GPS_MARK not in out
        assert out[20] & 0x0C == 0  # VP8X 표시 비트
        assert struct.unpack("<I", out[4:8])[0] == len(out) - 8  # RIFF 크기 다시 계산

    def test_broken_or_unknown_format_is_rejected(self) -> None:
        for raw in (b"GIF89a....", synthetic_png()[:30], synthetic_jpeg()[:12], b"RIFF\x00\x00\x00\x00WEBP"):
            try:
                strip_metadata(raw)
            except ImageFormatError:
                continue
            raise AssertionError("형식 오류를 걸러야 한다")


class TestSuggestItems:
    def test_korean_meal(self) -> None:
        result = dict(suggest_items(["잡곡밥", "고등어구이", "된장찌개", "시금치나물", "배추김치"]))
        assert result == {
            "DIT-01": ["고등어구이"],
            "DIT-03": ["잡곡밥"],
            "DIT-04": ["시금치나물", "배추김치"],
            "DIT-05": ["고등어구이"],
        }

    def test_never_suggests_user_only_items(self) -> None:
        codes = {c for c, _ in suggest_items(["감자튀김", "라면", "김치찌개", "미역국", "흰쌀밥"])}
        assert codes.isdisjoint({"DIT-02", "DIT-06"})
        assert "DIT-04" not in codes  # 김치찌개·미역국은 채소 반찬으로 세지 않는다

    def test_fatty_meat_blocks_dit01(self) -> None:
        codes = {c for c, _ in suggest_items(["삼겹살구이", "두부조림", "상추쌈"])}
        assert "DIT-01" not in codes
        assert "DIT-04" in codes

    def test_bean_sprouts_are_vegetable_not_legume(self) -> None:
        assert suggest_items(["콩나물무침"]) == [("DIT-04", ["콩나물무침"])]

    def test_look_alike_names_are_not_suggested(self) -> None:
        # #238 도엽님 리뷰: 글자만 겹치는 음식
        for name in (
            "김치볶음밥",
            "김치전",
            "참치김밥",
            "참치마요 삼각김밥",
            "참치김치찌개",
            "보리차",
            "쌈장",
            "비빔밥",
        ):
            assert suggest_items([name]) == [], name
        assert suggest_items(["보리굴비"]) == [("DIT-01", ["보리굴비"])]  # 생선, 잡곡 아님

    def test_meat_dishes_and_fried_fish(self) -> None:
        # #238 은지님 리뷰 표
        table = {
            "보쌈": {},
            "돼지김치찜": {},
            "버섯불고기": {},
            "김치찜": {"DIT-04"},
            "가지찜": {"DIT-04"},
            "호박찜": {"DIT-04"},
            "묵은지찜": {"DIT-04"},
            "꽈리고추찜": {"DIT-04"},
            "닭가슴살 샐러드": {"DIT-01", "DIT-04"},
            "생선가스": {},
            "고등어튀김": {"DIT-05"},
            "콩밥": {"DIT-03"},
            "계란말이": {},
        }
        for name, codes in table.items():
            assert {c for c, _ in suggest_items([name])} == set(codes), name

    def test_real_dishes_still_suggested(self) -> None:
        result = dict(suggest_items(["보리밥", "참치회", "상추쌈", "고등어 구이", "현미밥"]))
        assert result == {
            "DIT-01": ["참치회", "고등어 구이"],
            "DIT-03": ["보리밥", "현미밥"],
            "DIT-04": ["상추쌈"],
            "DIT-05": ["참치회", "고등어 구이"],
        }


class TestGroupedSideDishes:
    def names(self, *foods: str) -> list[str]:
        raw = [{"name": f, "confidence": "high", "alternatives": ["다른 후보"]} for f in foods]
        return [c.food_name for c in food_recognition._candidates(raw)]

    def test_grouped_side_dishes_become_separate_foods(self) -> None:
        assert self.names("김밥", "반찬(무말랭이, 어묵볶음)") == ["김밥", "무말랭이", "어묵볶음"]
        assert self.names("밑반찬 (멸치볶음·콩자반)") == ["멸치볶음", "콩자반"]
        assert self.names("어묵볶음", "반찬(어묵볶음, 배추김치)") == ["어묵볶음", "배추김치"]

    def test_other_names_are_kept(self) -> None:
        for name in ("비빔밥(고추장, 계란)", "삶은 달걀(반숙)", "반찬", "반찬()", "김치"):
            assert self.names(name) == [name], name


# ---------------------------------------------------------------- API


class TestPhotoRecognizeApi(TestCase):
    async def test_consents_and_key_are_checked_before_body_is_read(self) -> None:
        pulled: list[bool] = []

        async def body() -> AsyncIterator[bytes]:
            pulled.append(True)
            yield b'--b\r\nContent-Disposition: form-data; name="image"\r\n\r\nxx\r\n--b--\r\n'

        mp = {"Content-Type": "multipart/form-data; boundary=b"}
        async with _client() as c:
            no_health, _ = await signup(c, "photo_no_health@example.com")
            checkup_only, u2 = await signup(c, "photo_checkup_only@example.com")
            await give_consent(u2)
            await photo_consent(u2.id, ConsentType.IMAGE_PROCESSING)  # 결과지 동의만으로는 음식 사진을 보낼 수 없다
            restricted, u3 = await signup(c, "photo_restricted@example.com")
            await give_consent(u3)
            await photo_consent(u3.id)
            u3.status = UserStatus.RESTRICTED
            await u3.save()
            ready, u4 = await signup(c, "photo_no_key@example.com")
            await give_consent(u4)
            await photo_consent(u4.id)

            with patch.object(config, "OPENAI_API_KEY", FAKE_KEY):
                denied = [
                    await c.post(URL, content=body(), headers=mp | h) for h in (no_health, checkup_only, restricted)
                ]
            with patch.object(config, "OPENAI_API_KEY", ""):
                not_ready = await c.post(URL, content=body(), headers=mp | ready)

        assert [r.status_code for r in denied] == [status.HTTP_403_FORBIDDEN] * 3
        assert [r.json()["code"] for r in denied] == ["CONSENT_REQUIRED", "CONSENT_REQUIRED", "USER_RESTRICTED"]
        assert not_ready.status_code == status.HTTP_501_NOT_IMPLEMENTED
        assert not_ready.json()["code"] == "NOT_IMPLEMENTED"
        assert pulled == []

    async def test_recognizes_and_suggests_without_metadata(self) -> None:
        sent: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent.append({"url": str(request.url), "json": json.loads(request.content), "headers": request.headers})
            return vision_reply(MEAL + [{"name": "잡곡밥", "confidence": "high", "alternatives": []}])

        async with _client() as c:
            headers, user = await signup(c, "photo_ok@example.com")
            await give_consent(user)
            await photo_consent(user.id)
            with patch.object(config, "OPENAI_API_KEY", FAKE_KEY), fake_vision(handler):
                res = await c.post(URL, files=files(synthetic_png()), headers=headers)

        assert res.status_code == status.HTTP_200_OK, res.text
        data = res.json()
        assert data["input_source"] == "PHOTO_CONFIRMED"
        assert data["requires_user_confirmation"] is True
        assert [f["food_name"] for f in data["detected_candidates"]] == [
            "잡곡밥", "고등어구이", "된장찌개", "시금치나물", "배추김치",
        ]  # fmt: skip
        kimchi = data["detected_candidates"][-1]
        assert kimchi["confidence"] == "low"
        assert kimchi["alternatives"] == ["깍두기", "총각김치", "열무김치"]  # 자기 이름 빼고 최대 3개
        assert data["suggested_item_codes"] == ["DIT-01", "DIT-03", "DIT-04", "DIT-05"]
        assert {"item_code": "DIT-05", "food_names": ["고등어구이"]} in data["suggestion_basis"]

        assert len(sent) == 1
        req = sent[0]
        assert req["url"] == food_recognition.OPENAI_URL
        assert req["headers"]["authorization"] == f"Bearer {FAKE_KEY}"
        assert req["json"]["store"] is False
        image_url = req["json"]["messages"][1]["content"][1]["image_url"]["url"]
        sent_bytes = base64.b64decode(image_url.split(",", 1)[1])
        assert image_url.startswith("data:image/png;base64,")
        assert GPS_MARK not in sent_bytes
        assert "photo_ok@example.com" not in str(req["json"])  # 사진 외 개인정보를 보내지 않는다

    async def test_failures_map_to_fixed_errors(self) -> None:
        async with _client() as c:
            headers, user = await signup(c, "photo_fail@example.com")
            await give_consent(user)
            await photo_consent(user.id)
            with patch.object(config, "OPENAI_API_KEY", FAKE_KEY):
                not_image = await c.post(URL, files=files(b"%PDF-1.7 synthetic"), headers=headers)
                wrong_field = await c.post(URL, files=files(synthetic_png(), field="file"), headers=headers)
                too_big = await c.post(URL, files=files(synthetic_png() + bytes(10 * 1024 * 1024)), headers=headers)
                with patch.object(food_recognition, "_ask_vision", AsyncMock(return_value=[])):
                    nothing = await c.post(URL, files=files(synthetic_jpeg(), "a.jpg"), headers=headers)
                with fake_vision(lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("secret-detail"))):
                    timeout = await c.post(URL, files=files(synthetic_webp(), "a.webp"), headers=headers)
                with fake_vision(lambda r: httpx.Response(429)):
                    limited = await c.post(URL, files=files(synthetic_png()), headers=headers)

        assert (not_image.status_code, not_image.json()["code"]) == (400, "VALIDATION_ERROR")
        assert (wrong_field.status_code, wrong_field.json()["code"]) == (400, "VALIDATION_ERROR")
        assert (too_big.status_code, too_big.json()["code"]) == (413, "FILE_TOO_LARGE")
        assert (nothing.status_code, nothing.json()["code"]) == (422, "OCR_RECOGNITION_FAILED")
        assert (timeout.status_code, timeout.json()["code"]) == (503, "OCR_UNAVAILABLE")
        assert "secret-detail" not in timeout.text
        assert (limited.status_code, limited.json()["code"]) == (503, "OCR_UNAVAILABLE")
