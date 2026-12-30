"""통합 모델(unified-pct-v0.2-candidate) B 분기 추론 — ai_worker/demo/predict.py 계산식을 그대로 옮김 (DR-030).

app Docker 이미지는 ./app만 복사하므로 계수·백분위 표를 app/ai/artifacts/에 복사해 둔다.
  - unified_pct_candidate_v0.2.json : ai_worker/risk_model/artifacts/ 같은 이름 파일 사본
  - ldl_pct_by_age_v2.json           : 같은 폴더 사본, 측정 방법 구분 없는 통합 표(pooled)만 사용 (#116, #122)
파일이 바뀌면 새 model_version이어야 한다 (DR-013). 원본과 같은 결과인지는
app/tests/assessment_apis/test_unified_model.py가 ai_worker 결과(unified_model_expected.json)와 비교한다.

계산: LDL-C 나이별 백분위 → 표준정규 z, 검사 당시 나이, 현재 폐경 단계(원-핫) → 표준화 → 로지스틱 회귀.
SHAP(선형 모델 정확값) = 계수 × 표준화 값 (학습 평균 대비 로그 오즈, 인과 효과 아님 — SR-027).
적용 조건(A/B/C) 판정은 여기서 하지 않는다. 호출 쪽(prediction_determinations)이 B로 확정한 입력만 넣는다.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Literal

ARTIFACTS = Path(__file__).resolve().parent / "artifacts"
MODEL_FILE = ARTIFACTS / "unified_pct_candidate_v0.2.json"
PCT_FILE = ARTIFACTS / "ldl_pct_by_age_v2.json"
PCT_TABLE = "pooled"
PCT_FLOOR, PCT_CEIL = 1.0, 99.0  # 표 저장 범위(2~98) 밖을 묶는 값 (predict.py와 같음)

ModelStage = Literal["pre", "early", "late", "post"]


@dataclass(frozen=True)
class UnifiedPrediction:
    probability: float  # 소수 넷째 자리 반올림 (predict.py와 같음)
    ldl_percentile: float
    ldl_percentile_z: float
    contributions: dict[str, float]  # LDL_PERCENTILE · AGE_AT_CHECKUP · MENOPAUSE_STATUS, 반올림 전 값


@lru_cache(maxsize=1)
def load_model() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    return data


@lru_cache(maxsize=1)
def _pct_tables() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(PCT_FILE.read_text(encoding="utf-8"))
    return data


def model_version() -> str:
    return str(load_model()["version"])


def age_range() -> tuple[int, int]:
    lo, hi = load_model()["train"]["age_range"]
    return int(lo), int(hi)


def ldl_percentile(ldl: float, age: int) -> float | None:
    """같은 나이 한국 여성(국건영) 분포에서의 LDL-C 백분위(1~99). 표가 없는 나이(40~59 밖)면 None."""
    if not 40 <= age <= 59:
        return None
    tables = _pct_tables()
    cuts: list[float] = tables[PCT_TABLE][str(age)]
    qs: list[int] = tables["percentiles"]
    if ldl < cuts[0]:
        return PCT_FLOOR
    if ldl > cuts[-1]:
        return PCT_CEIL
    for i in range(1, len(cuts)):
        if ldl <= cuts[i]:
            lo, hi = cuts[i - 1], cuts[i]
            frac = 0.0 if hi == lo else (ldl - lo) / (hi - lo)
            return qs[i - 1] + frac * (qs[i] - qs[i - 1])
    return PCT_CEIL


def predict(ldl: float, age: int, stage: ModelStage) -> UnifiedPrediction:
    """B 분기 입력(LDL-C 25~159, 검사 당시 만 42~56세, 판정 가능한 폐경 단계)으로 3년 예측 확률과 SHAP을 계산."""
    m = load_model()
    pct = ldl_percentile(ldl, age)
    if pct is None:
        raise ValueError("LDL-C 백분위 표가 없는 나이예요.")
    z = NormalDist().inv_cdf(pct / 100)
    values = {"z": z, "age": float(age), "early": 0.0, "late": 0.0, "post": 0.0}
    if stage in ("early", "late", "post"):
        values[stage] = 1.0
    x = [values[f] for f in m["features"]]
    # B 분기 입력에는 결측이 없어 학습 때의 중앙값 대치 단계는 값을 바꾸지 않는다.
    std = [(v - mu) / sc for v, mu, sc in zip(x, m["scaler_mean"], m["scaler_scale"], strict=True)]
    phi = [c * s for c, s in zip(m["coef"], std, strict=True)]
    logit = m["intercept"] + sum(phi)
    by = dict(zip(m["features"], phi, strict=True))
    return UnifiedPrediction(
        probability=round(1 / (1 + math.exp(-logit)), 4),
        ldl_percentile=pct,
        ldl_percentile_z=z,
        contributions={
            "LDL_PERCENTILE": by["z"],
            "AGE_AT_CHECKUP": by["age"],
            "MENOPAUSE_STATUS": by["early"] + by["late"] + by["post"],
        },
    )
