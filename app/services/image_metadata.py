"""사진 메타데이터 제거 (API 51-1 보안 조건 1, SR-039).

서버가 받은 사진을 외부 인식 서비스로 보내기 전에 EXIF·XMP·텍스트 정보(촬영 위치·시각·기기 정보 등)를 지운다.
그림 데이터는 다시 압축하지 않고, 메타데이터를 담는 구역만 빼고 그대로 이어 붙인다(새 라이브러리 없이).

- JPEG: APP1~APP15(EXIF·XMP·ICC 등)와 COM(주석) 구역을 뺀다. APP0(JFIF)과 그림 구역은 남긴다.
- PNG: eXIf·tEXt·zTXt·iTXt·tIME 청크를 뺀다.
- WebP: EXIF·XMP 청크를 빼고 VP8X 머리의 해당 표시 비트를 끈다.
형식이 깨졌으면 ImageFormatError를 낸다(호출한 쪽이 400 VALIDATION_ERROR로 바꾼다).
"""

import struct

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"}
WEBP_DROP = {b"EXIF", b"XMP "}
JPEG_SOS = 0xDA
JPEG_EOI = 0xD9
JPEG_STANDALONE = {0x01, *range(0xD0, 0xD8)}  # TEM, RST0~7: 길이 없음


class ImageFormatError(Exception):
    pass


def image_mime(raw: bytes) -> str | None:
    """매직 바이트로 형식을 정한다. 지원하지 않으면 None."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(PNG_SIGNATURE):
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def strip_metadata(raw: bytes) -> bytes:
    mime = image_mime(raw)
    if mime == "image/jpeg":
        return _strip_jpeg(raw)
    if mime == "image/png":
        return _strip_png(raw)
    if mime == "image/webp":
        return _strip_webp(raw)
    raise ImageFormatError


def _jpeg_marker(raw: bytes, i: int) -> tuple[int, int]:
    """i 위치의 마커를 읽어 (마커, 다음 위치)를 돌려준다. 앞의 0xFF 채움 바이트는 건너뛴다."""
    n = len(raw)
    if i >= n or raw[i] != 0xFF:
        raise ImageFormatError
    while i < n and raw[i] == 0xFF:
        i += 1
    if i >= n:
        raise ImageFormatError
    return raw[i], i + 1


def _strip_jpeg(raw: bytes) -> bytes:
    out = bytearray(b"\xff\xd8")
    i, n = 2, len(raw)
    while i < n:
        marker, i = _jpeg_marker(raw, i)
        if marker == JPEG_EOI:
            return bytes(out + b"\xff\xd9")
        if marker in JPEG_STANDALONE:
            out += bytes((0xFF, marker))
            continue
        length = struct.unpack(">H", raw[i : i + 2])[0] if i + 2 <= n else 0
        if length < 2 or i + length > n:
            raise ImageFormatError
        segment = raw[i : i + length]
        i += length
        if 0xE1 <= marker <= 0xEF or marker == 0xFE:
            continue  # APP1~15·COM: 메타데이터
        out += bytes((0xFF, marker)) + segment
        if marker == JPEG_SOS:
            return bytes(out + raw[i:])  # 그림 데이터부터 끝까지는 그대로
    raise ImageFormatError


def _strip_png(raw: bytes) -> bytes:
    out = bytearray(PNG_SIGNATURE)
    i, n = len(PNG_SIGNATURE), len(raw)
    while i + 12 <= n:
        (length,) = struct.unpack(">I", raw[i : i + 4])
        kind = raw[i + 4 : i + 8]
        end = i + 12 + length
        if end > n:
            raise ImageFormatError
        if kind not in PNG_DROP:
            out += raw[i:end]
        i = end
        if kind == b"IEND":
            return bytes(out)
    raise ImageFormatError


def _strip_webp(raw: bytes) -> bytes:
    if len(raw) < 12:
        raise ImageFormatError
    chunks: list[bytes] = []
    i, n = 12, len(raw)
    while i + 8 <= n:
        kind = raw[i : i + 4]
        (size,) = struct.unpack("<I", raw[i + 4 : i + 8])
        end = i + 8 + size + (size & 1)  # 홀수 크기는 1바이트 채움
        if i + 8 + size > n:
            raise ImageFormatError
        chunk = raw[i : min(end, n)]
        if kind == b"VP8X" and size >= 1:
            flags = chunk[8] & ~0x0C  # EXIF(0x08)·XMP(0x04) 표시 끄기
            chunk = chunk[:8] + bytes((flags,)) + chunk[9:]
        if kind not in WEBP_DROP:
            chunks.append(chunk)
        i = end
    if not chunks:
        raise ImageFormatError
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body
