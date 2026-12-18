"""음식 사진 인식(51-1)을 실제 사진과 OpenAI로 확인하는 개발용 스크립트.

DB·로그인 없이 서버와 같은 함수(메타데이터 제거 → 외부 인식 → 후보 정리 → 체크 제안)를 그대로 부른다.
화면처럼 긴 변 1024px JPEG로 줄이고 사진의 회전 정보를 반영한 뒤 보낸다(--raw면 원본 그대로).
사진·인식 결과는 어디에도 저장하지 않는다. 키는 환경변수로만 넣는다(코드·파일에 적지 않기, 레포 공개).

사용 (PowerShell):
    $env:OPENAI_API_KEY = "<웰루프 전용 키>"
    uv run --no-sync --with pillow python scripts/food_photo_check.py <사진 또는 폴더> [...] [--raw]
"""

from __future__ import annotations

import argparse
import asyncio
import io
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config  # noqa: E402
from app.services import food_recognition as fr  # noqa: E402
from app.services.diet_suggest import suggest_items  # noqa: E402
from app.services.image_metadata import ImageFormatError, image_mime, strip_metadata  # noqa: E402

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
LABELS = {"DIT-01": "살코기·생선·콩", "DIT-03": "잡곡", "DIT-04": "채소 반찬", "DIT-05": "등푸른 생선"}
last_status: list[int] = []


def shrink_like_app(raw: bytes) -> bytes:
    """frontend/src/logic/shrinkPhoto.ts와 같게: 회전 반영, 긴 변 1024px, 흰 바탕 JPEG 0.85."""
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    img.thumbnail((1024, 1024))
    if img.mode != "RGB":
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.convert("RGBA").split()[-1])
        img = bg
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


def client_with_status() -> httpx.AsyncClient:
    # 서버 코드는 실패 이유를 버리므로(본문 노출 방지), 여기서만 응답 코드를 따로 본다. 본문은 보지 않는다
    async def keep(res: httpx.Response) -> None:
        last_status.append(res.status_code)

    return httpx.AsyncClient(timeout=config.FOOD_VISION_TIMEOUT_SECONDS, event_hooks={"response": [keep]})


def photos(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        out += sorted(f for f in p.iterdir() if f.suffix.lower() in PHOTO_EXT) if p.is_dir() else [p]
    return out


async def check(path: Path, raw_mode: bool) -> None:
    raw = path.read_bytes()
    print(f"\n■ {path.name}  ({len(raw) / 1024:.0f}KB)")
    try:
        data = raw if raw_mode else shrink_like_app(raw)
        mime = image_mime(data)
        if not mime:
            print("  [실패] JPEG·PNG·WebP가 아니에요 (서버는 400으로 돌려보내요)")
            return
        data = strip_metadata(data)
    except (ImageFormatError, OSError) as e:
        print(f"  [실패] 사진을 읽지 못했어요: {type(e).__name__}")
        return
    if len(data) > 10 * 1024 * 1024:
        print("  [실패] 10MB를 넘어요 (서버는 413)")
        return
    last_status.clear()
    started = time.perf_counter()
    try:
        foods = fr._candidates(await fr._ask_vision(data, mime))
    except fr._VisionUnavailableError:
        code = last_status[-1] if last_status else "응답 없음(시간 초과·네트워크)"
        hint = {401: "키가 틀렸어요", 429: "한도·잔액 부족이거나 너무 빨라요", 400: "요청 형식 문제"}.get(code, "")
        print(f"  [실패] 인식 실패 → 화면은 503 안내  [OpenAI 응답 {code}] {hint}")
        return
    took = time.perf_counter() - started
    print(f"  보낸 크기 {len(data) / 1024:.0f}KB · {took:.1f}초")
    if not foods:
        print("  (찾은 음식 없음 → 화면은 422 '직접 적어 주세요')")
        return
    for f in foods:
        alt = f"  후보: {', '.join(f.alternatives)}" if f.alternatives else ""
        print(f"  - {f.food_name} [{f.confidence}]{alt}")
    sugg = suggest_items([f.food_name for f in foods])
    print("  체크 제안:", " / ".join(f"{LABELS[c]}({'·'.join(n)})" for c, n in sugg) or "없음")


async def main() -> None:
    ap = argparse.ArgumentParser(description="음식 사진 인식 실제 확인")
    ap.add_argument("paths", nargs="+", help="사진 파일 또는 폴더")
    ap.add_argument("--raw", action="store_true", help="줄이지 않고 원본 그대로 보내기(회전 정보 없음)")
    args = ap.parse_args()
    if not config.OPENAI_API_KEY:
        sys.exit("OPENAI_API_KEY 환경변수가 비어 있어요. 이 터미널에서 먼저 넣어 주세요.")
    fr._http_client = client_with_status  # type: ignore[assignment]
    files = photos(args.paths)
    print(f"모델 {config.FOOD_VISION_MODEL} · 사진 {len(files)}장")
    for f in files:
        await check(f, args.raw)


if __name__ == "__main__":
    asyncio.run(main())
