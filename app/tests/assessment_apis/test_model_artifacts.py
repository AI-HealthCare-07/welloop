"""서비스 세 곳(ai_worker·백엔드·앱)에 있는 모델 파일 사본이 같은지, 검증한 그 파일인지 확인한다.

모델 파일을 한 곳만 고치면 백엔드와 앱이 다른 숫자를 낸다. 계수·표를 바꿀 때는 세 곳을 같이 바꾸고
버전을 올린다(DR-030, 최종 설계서 9.2절). 파일만 비교하고 원자료는 쓰지 않는다.
"""

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]

COPIES = {
    "unified_pct_candidate_v0.2.json": ("ai_worker/risk_model/artifacts", "app/ai/artifacts", "frontend/src/data"),
    "ldl_pct_by_age_v2.json": ("ai_worker/risk_model/artifacts", "app/ai/artifacts", "frontend/src/data"),
    "ldl_forecast_candidate_v0.1.json": ("ai_worker/risk_model/artifacts", "frontend/src/data"),
    # 이전 검사가 있는 사용자의 그래프에 쓰는 화면 후보 (교차검증만, 홀드아웃 평가 없음)
    "ldl_forecast_prior_candidate_v0.3.1.json": ("ai_worker/risk_model/artifacts", "frontend/src/data"),
}

# LDL-C 값 예측 홀드아웃(#188)에서 1회 평가한 파일. 바뀌면 검증한 모델이 아니다(DR-019·026).
LDL_FORECAST_SHA256 = "4576be9585362760dcf4e2bbb8183c85d23c8526faa153bc3af87ccac89a9dde"


def _sha256(path: Path) -> str:
    # 윈도우(core.autocrlf=true)에서 받으면 JSON 줄바꿈이 CRLF가 된다. git에 저장된 LF 기준으로 맞춰 비교한다(#206 리뷰).
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@pytest.mark.parametrize("name", sorted(COPIES))
def test_copies_are_identical(name: str) -> None:
    hashes = {folder: _sha256(ROOT / folder / name) for folder in COPIES[name]}
    assert len(set(hashes.values())) == 1, hashes


def test_versions() -> None:
    unified = json.loads((ROOT / "app/ai/artifacts/unified_pct_candidate_v0.2.json").read_text(encoding="utf-8"))
    forecast = json.loads((ROOT / "frontend/src/data/ldl_forecast_candidate_v0.1.json").read_text(encoding="utf-8"))
    assert unified["version"] == "unified-pct-v0.2-candidate"
    # 파일 이름은 v0.1이지만 안의 버전은 v0.1.1이다(범위 띠를 출발 LDL-C에 맞춘 판).
    assert forecast["version"] == "ldl-forecast-v0.1.1-candidate"
    prior = json.loads(
        (ROOT / "frontend/src/data/ldl_forecast_prior_candidate_v0.3.1.json").read_text(encoding="utf-8")
    )
    assert prior["version"] == "ldl-forecast-v0.3.1-candidate"
    assert prior["inputs"] == ["prior"]  # 검사 값만 입력. 체중·생활 기록은 넣지 않는다(DR-031)


def test_ldl_forecast_is_the_evaluated_file() -> None:
    assert _sha256(ROOT / "frontend/src/data/ldl_forecast_candidate_v0.1.json") == LDL_FORECAST_SHA256
