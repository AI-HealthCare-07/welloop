"""교육용 시연 추론 — 통합 모델(unified-pct-v0.2-candidate)로 가상 인물의 3년 예측을 계산한다.

쓰는 곳
    교육용 예측 시연 모드(REQ-PRED-014, PR #92 제안)에서 **가상 인물 데이터만** 넣는다.
    실제 사용자의 입력·건강기록을 넣거나, 결과를 실제 계정에 저장하지 않는다(REQ-PRED-006·011).

모델
    ai_worker/risk_model/artifacts/unified_pct_candidate_v0.2.json (계수는 v0.1·커밋 7f34ad8과 같고 백분위 표만 통합 표로 바꿈)
    입력: LDL-C 나이별 백분위(z) + 검사 당시 나이 + 폐경 단계 / 결과: 3년 내 LDL-C 160 이상 또는 지질강하제 시작
    학습 파이프라인(중앙값 대치 → 표준화 → 로지스틱 회귀)을 계수 그대로 다시 계산한다. sklearn이 필요 없다.

판정 (시연용, 통합 후보 기준)
    C: 고LDL 진단·지질강하제 복용, LDL-C 160 이상, TG 400 이상, 월경 기반 분류 제한 조건(Q0) 해당,
       폐경 단계 판정 불가, 나이·LDL-C가 학습 범위 밖
    A: 다른 조건은 충족하고 LDL-C만 없음 → 예측하지 않음
    B: 모두 충족 → 확률 계산
    시연과 프로젝트 B 분기 예측은 같은 모델·같은 적용 조건을 쓴다(DR-030).

기여도
    로지스틱 회귀의 SHAP 값은 계수 × (표준화된 값 − 학습 평균)으로 정확히 계산된다(holdout.py linear_shap과 같은 식).
    폐경 단계 3개 열은 하나로 합친다. 값은 로그 오즈 단위이며 인과 효과가 아니다.

백분위 표시
    ldl_pct_by_age_v2.json(국건영 2022~2024 여성, 나이 ±2세 창)으로 구한 백분위를 5 단위로 반올림해 보여 준다.
    5 미만·95 초과는 묶는다. LDL-C 측정 방법은 받지 않고, 모든 입력에 직접값·계산값을 반반 합친 통합 표를 쓴다
    (2026-12-08 팀 결정, #116). DemoInput.ldl_method는 예전 호출과의 호환을 위해 남겨 두었고 계산에는 쓰지 않는다.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Literal

ARTIFACTS = Path(__file__).resolve().parent.parent / "risk_model" / "artifacts"
MODEL_FILE = ARTIFACTS / "unified_pct_candidate_v0.2.json"
PCT_FILE = ARTIFACTS / "ldl_pct_by_age_v2.json"
PCT_TABLE = "pooled"  # 측정 방법 구분 없는 통합 표 (DR-022·030)

Stage = Literal["pre", "early", "late", "post", "unknown"]
Method = Literal["direct", "friedewald", "unknown"]
TgStatus = Literal["lt400", "ge400", "unknown"]

FIXED_LABELS = (
    "가상 데이터 · 교육용 · 예방 효과 아님",
    "검증되지 않은 연구용 모델",
    "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
)  # REQ-PRED-014 (#92 머지본, e76a25d)
STAGE_KO = {"pre": "폐경 전", "early": "이행기 초기", "late": "이행기 후기", "post": "폐경 후", "unknown": "판정 불가"}
PCT_FLOOR, PCT_CEIL = 1.0, 99.0  # 저장 범위(2~98) 밖을 묶는 값
LDL_MIN, LDL_MAX_EXCL = 25.0, 160.0  # 학습 범위 25~159 (계산값), 160은 결과 기준이라 적용 제외

REASONS = {
    "diagnosed_or_medicated": "고LDL콜레스테롤혈증 진단 또는 지질강하제 복용 중이라 신규 발생 예측을 하지 않아요",
    "ldl_ge_160": "LDL-C가 160 mg/dL 이상이라 신규 발생 예측 대상이 아니에요",
    "tg_ge_400": "중성지방이 400 mg/dL 이상이라 LDL-C 값을 그대로 쓰기 어려워요",
    "tg_unknown": "같은 검사의 중성지방 상태를 확인하면 예측할 수 있어요",
    "menstrual_confounder": "월경 기반 분류에 영향을 주는 조건이 있어 폐경 단계를 판정할 수 없어요",
    "stage_unknown": "폐경 단계를 판정할 수 없어요",
    "age_out_of_range": "검사 당시 나이가 모델 학습 범위(만 {age_lo}~{age_hi}세) 밖이에요",
    "ldl_out_of_range": "LDL-C가 모델 학습 범위(25 mg/dL 이상) 밖이에요",
    "ldl_missing": "LDL-C 검사 결과가 없어 예측하지 않아요",
}


@dataclass(frozen=True)
class DemoInput:
    """가상 인물 한 명의 시연 입력. 실제 사용자 값을 넣지 않는다."""

    age: int  # LDL-C 검사 당시 만 나이
    stage: Stage
    ldl: float | None  # mg/dL
    ldl_method: Method = "unknown"  # v0.2부터 계산에 쓰지 않음 (측정 방법 미수집, 호환용)
    tg_status: TgStatus = "unknown"
    diagnosed: bool = False  # 고LDL콜레스테롤혈증 진단
    on_lipid_drug: bool = False  # 지질강하제 현재 복용
    menstrual_confounder: bool = False  # Q0 월경 기반 분류 제한 조건 해당


@lru_cache(maxsize=1)
def _model() -> dict[str, Any]:
    return json.loads(MODEL_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _pct_tables() -> dict[str, Any]:
    return json.loads(PCT_FILE.read_text(encoding="utf-8"))


def ldl_percentile(ldl: float, age: int, method: Method | None = None) -> tuple[float, str] | None:
    """같은 나이 한국 여성 분포에서의 백분위(1~99)와 사용한 표 이름. 나이가 40~59 밖이면 None.

    method는 호환용 인자로 무시한다. 모든 입력에 통합 표를 쓴다.

    표는 2~98 백분위만 저장돼 있어 그 밖은 1·99로 묶는다(unified_pct_model.to_pct와 같은 규칙).
    """
    if not 40 <= age <= 59:
        return None
    tables = _pct_tables()
    table = PCT_TABLE
    cuts: list[float] = tables[table][str(age)]
    qs: list[int] = tables["percentiles"]
    if ldl < cuts[0]:
        return PCT_FLOOR, table
    if ldl > cuts[-1]:
        return PCT_CEIL, table
    for i in range(1, len(cuts)):
        if ldl <= cuts[i]:
            lo, hi = cuts[i - 1], cuts[i]
            frac = 0.0 if hi == lo else (ldl - lo) / (hi - lo)
            return qs[i - 1] + frac * (qs[i] - qs[i - 1]), table
    return PCT_CEIL, table


def percentile_display(pct: float) -> dict[str, Any]:
    if pct < 5:
        return {"rank": "<5", "label": "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 앞쪽 5명 안"}
    if pct > 95:
        return {"rank": ">95", "label": "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 뒤쪽 5명 안"}
    rank = int(math.floor(pct / 5 + 0.5) * 5)  # 0.5는 올림 (TS Math.round와 같게, 파이썬 round는 짝수 쪽)
    return {"rank": rank, "label": f"같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 {rank}번째쯤"}


def _tg_reasons(inp: DemoInput) -> list[str]:
    """TG 상태 사유. 미확인은 LDL-C가 있을 때만 C (없으면 A로 검사 등록 안내, #128 합의 2026-12-09)."""
    if inp.tg_status == "ge400":
        return ["tg_ge_400"]
    if inp.tg_status == "unknown" and inp.ldl is not None:
        return ["tg_unknown"]
    return []


def judge(inp: DemoInput) -> tuple[str, list[str]]:
    """시연용 A/B/C 판정과 사유 코드."""
    m = _model()
    age_lo, age_hi = m["train"]["age_range"]
    reasons = []
    if inp.diagnosed or inp.on_lipid_drug:
        reasons.append("diagnosed_or_medicated")
    if inp.ldl is not None and inp.ldl >= LDL_MAX_EXCL:
        reasons.append("ldl_ge_160")
    reasons += _tg_reasons(inp)
    if inp.menstrual_confounder:
        reasons.append("menstrual_confounder")
    elif inp.stage == "unknown":
        reasons.append("stage_unknown")
    if not age_lo <= inp.age <= age_hi:
        reasons.append("age_out_of_range")
    if inp.ldl is not None and inp.ldl < LDL_MIN:
        reasons.append("ldl_out_of_range")
    if reasons:
        return "C", reasons
    if inp.ldl is None:
        return "A", ["ldl_missing"]
    return "B", []


def _features(inp: DemoInput) -> tuple[list[float], float, str]:
    assert inp.ldl is not None
    found = ldl_percentile(inp.ldl, inp.age)
    assert found is not None  # B 분기 나이는 학습 범위(42~56) 안이라 표(40~59)가 있다
    pct, table = found
    z = NormalDist().inv_cdf(pct / 100)
    values = {"z": z, "age": float(inp.age), "early": 0.0, "late": 0.0, "post": 0.0}
    if inp.stage in ("early", "late", "post"):
        values[inp.stage] = 1.0
    return [values[f] for f in _model()["features"]], pct, table


def predict_demo(inp: DemoInput) -> dict[str, Any]:
    """가상 인물 한 명의 시연 결과. 화면은 이 결과의 labels를 항상 함께 보여 줘야 한다."""
    m = _model()
    branch, codes = judge(inp)
    age_lo, age_hi = m["train"]["age_range"]
    notes: list[str] = []
    result: dict[str, Any] = {
        "model_version": m["version"],
        "labels": list(FIXED_LABELS),
        "branch": branch,
        "reasons": [{"code": c, "message": REASONS[c].format(age_lo=age_lo, age_hi=age_hi)} for c in codes],
        "horizon_years": 3,
        "outcome": m["outcome"],
        "probability": None,
        "contributions": None,
        "ldl_percentile": None,
        "notes": notes,
    }
    if inp.ldl is not None and (found := ldl_percentile(inp.ldl, inp.age)) is not None:
        pct, table = found
        result["ldl_percentile"] = {**percentile_display(pct), "table": table}
    if branch != "B":
        return result

    x, _, _ = _features(inp)
    # B 분기 입력에는 결측이 없어 학습 때의 중앙값 대치 단계는 값을 바꾸지 않는다.
    std = [(v - mu) / sc for v, mu, sc in zip(x, m["scaler_mean"], m["scaler_scale"], strict=True)]
    phi = [c * s for c, s in zip(m["coef"], std, strict=True)]
    logit = m["intercept"] + sum(phi)
    result["probability"] = round(1 / (1 + math.exp(-logit)), 4)
    by = dict(zip(m["features"], phi, strict=True))
    result["contributions"] = {
        "unit": "로그 오즈 (학습 평균 대비, 인과 효과 아님)",
        "baseline_probability": round(1 / (1 + math.exp(-m["intercept"])), 4),
        "items": [
            {"feature": "LDL-C 백분위", "value": round(by["z"], 4)},
            {"feature": "나이", "value": round(by["age"], 4)},
            {"feature": f"폐경 단계 ({STAGE_KO[inp.stage]})", "value": round(by["early"] + by["late"] + by["post"], 4)},
        ],
    }
    return result


def compare_ldl(base: DemoInput, ldl_values: list[float]) -> list[dict[str, Any]]:
    """출발 LDL-C만 다른 가상 인물끼리 비교한다. 같은 사람의 변화나 생활습관 효과로 표현하지 않는다(SR-029)."""
    out = []
    for v in ldl_values:
        r = predict_demo(DemoInput(**{**base.__dict__, "ldl": v}))
        out.append(
            {"ldl": v, "branch": r["branch"], "probability": r["probability"], "ldl_percentile": r["ldl_percentile"]}
        )
    return out
