"""나이대별 LDL-C 백분위 참조표 — 교육용 시연 모드용 (12/3 멘토링, REQ-PRED-014 제안, 모델 불변).

목적
    시연 모드에서 가상 인물의 LDL-C가 같은 나이대 여성 분포에서 어디쯤인지 보여 준다.
    예측 모델을 쓰지 않는 집단 통계이며, 위험도·발생 확률이 아니다.
    (법률·의학적 검토서 3.2: 금지 대상은 "확률 기반" 백분위다. 이 표는 실측 LDL-C의 분포다.)

자료
    1. 국건영 2022~2024 (기준표): 여성 만 40~59세, 이상지질혈증 약 매일 복용자 제외(ldl_method.py와 같은 기준).
       - 직접 측정 LDL-C: 표본 가중치 wt_itvex 적용.
       - Friedewald 계산값(TC − HDL − TG/5, TG 400 미만): 같은 사람으로 계산. SWAN 학습값과 같은 방식이라
         측정 방법 차이(DR-022, 직접값이 평균 +9.3 mg/dL)를 시연에서 보여 줄 때 쓴다.
    2. SWAN V0·V1·V3~V7 (참고표): 방문 당시 만 42~59세, 지질강하제 비복용, Friedewald 계산값.
       미국 종단 코호트라 한국 여성 기준이 아니다. 한 사람이 같은 나이대에 여러 번 방문했으면 첫 방문만 쓴다.
       기저(V0) 복약은 CHOLEST0 == 2(복용)로 제외한다.

방법
    - 나이대: 40~44, 45~49, 50~54, 55~59세 (SWAN은 42~44부터).
    - 가중 백분위: 값을 정렬하고 누적 가중치 중간점으로 경험분포를 만든 뒤 선형 보간한다.
    - 공개 범위: 5~95 백분위(5 단위)만 저장한다. 양 끝은 개인 값에 가까워 저장하지 않고
      시연 화면에서는 "5 미만 / 95 초과"로 묶는다 (DR-016). 화면 표시는 5 단위면 충분하다.
      통합 모델 입력용 표(unified_pct_model.py)는 고LDL 쪽 구분이 필요해 나이별 2~98 백분위를 저장하고,
      1·99 백분위는 같은 이유로 저장하지 않는다.
    - 나이대 인원이 MIN_N 미만이면 표에서 뺀다.

출력
    ai_worker/risk_model/artifacts/ldl_percentile_v1.json (집계값만, 원자료 없음)

실행
    uv run python -m ai_worker.risk_model.ldl_percentile
"""

from __future__ import annotations

import glob
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from ai_worker.risk_model.eda.swan_eda import VISITS, clean, sav_path
from ai_worker.risk_model.korea_check import KNHANES_DIR

VERSION = "ldl-pct-v1"
OUT = Path(__file__).parent / "artifacts" / "ldl_percentile_v1.json"
KN_YEARS = [22, 23, 24]  # 직접 측정 LDL이 전원에게 있는 연도
KN_COLS = ["sex", "age", "wt_itvex", "DI2_2", "HE_LDL_drct", "HE_chol", "HE_HDL_st2", "HE_TG"]
BANDS = [(40, 44), (45, 49), (50, 54), (55, 59)]
PCTS = list(range(5, 100, 5))
MIN_N = 100
HIGH_LDL = 160


def weighted_quantiles(x: np.ndarray, w: np.ndarray, qs: list[int]) -> list[float]:
    """누적 가중치 중간점 방식의 가중 백분위. 가중치가 모두 같으면 일반 백분위(Hazen)와 같다."""
    order = np.argsort(x)
    x, w = x[order], w[order]
    cdf = (np.cumsum(w) - w / 2) / w.sum()
    return [round(float(np.interp(q / 100, cdf, x)), 1) for q in qs]


def load_knhanes() -> pd.DataFrame:
    frames = []
    for y in KN_YEARS:
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in KN_COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df.assign(year=y))
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(40, 59) & (d.di2_2 != 1) & d.wt_itvex.notna()].copy()
    tg_ok = d.he_chol.notna() & d.he_hdl_st2.notna() & d.he_tg.notna() & (d.he_tg < 400)
    d["direct"] = d.he_ldl_drct
    d["fried"] = (d.he_chol - d.he_hdl_st2 - d.he_tg / 5).where(tg_ok)
    return d


def load_swan() -> pd.DataFrame:
    frames = []
    for v in VISITS:
        raw, _ = pyreadstat.read_sav(sav_path(v))
        med_col = "CHOLEST0" if v == 0 else f"CHOLST1{v}"
        frames.append(
            pd.DataFrame(
                {
                    "id": raw.SWANID.to_numpy(),
                    "visit": v,
                    "age": clean(raw[f"AGE{v}"]).to_numpy(),
                    "fried": clean(raw[f"LDLRESU{v}"]).to_numpy(),
                    "med": (pd.to_numeric(raw[med_col], errors="coerce") == 2).to_numpy(),
                }
            )
        )
    s = pd.concat(frames, ignore_index=True)
    s = s[s.age.notna() & s.fried.notna() & ~s.med].copy()
    s["age"] = s.age.astype(int)
    return s


def band_of(age: pd.Series) -> pd.Series:
    out = pd.Series(pd.NA, index=age.index, dtype="object")
    for lo, hi in BANDS:
        out[age.between(lo, hi)] = f"{lo}-{hi}"
    return out


def summarize(values: pd.Series, weights: pd.Series, band: pd.Series) -> dict:
    table = {}
    for lo, hi in BANDS:
        key = f"{lo}-{hi}"
        m = (band == key) & values.notna()
        n = int(m.sum())
        if n < MIN_N:
            continue
        x, w = values[m].to_numpy(dtype=float), weights[m].to_numpy(dtype=float)
        table[key] = {
            "n": n,
            "mean": round(float(np.average(x, weights=w)), 1),
            "high_ldl_pct": round(float(np.average(x >= HIGH_LDL, weights=w)) * 100, 1),
            "pcts": dict(zip([str(q) for q in PCTS], weighted_quantiles(x, w, PCTS), strict=True)),
        }
    return table


def percentile_rank(ldl: float | None, age: int, table: dict) -> dict:
    """시연 화면용: 같은 나이대 여성 100명 중 몇 번째쯤인지 5 단위로 돌려준다.

    table은 JSON의 references[*].bands 하나. LDL-C가 없거나(None·NaN) 나이대 밖이면 rank None을 돌려준다.
    """
    if ldl is None or (isinstance(ldl, float) and np.isnan(ldl)):
        return {"band": None, "rank": None, "label": "LDL-C 값 없음"}
    key = next((f"{lo}-{hi}" for lo, hi in BANDS if lo <= age <= hi), None)
    if key is None or key not in table:
        return {"band": key, "rank": None, "label": "비교 자료 없음"}
    cuts = table[key]["pcts"]
    qs, vals = np.array([int(q) for q in cuts]), np.array(list(cuts.values()))
    if ldl < vals[0]:
        return {"band": key, "rank": "<5", "label": "같은 나이대 여성 100명을 LDL-C 낮은 순으로 세우면 앞쪽 5명 안"}
    if ldl > vals[-1]:
        return {"band": key, "rank": ">95", "label": "같은 나이대 여성 100명을 LDL-C 낮은 순으로 세우면 뒤쪽 5명 안"}
    rank = int(np.floor(float(np.interp(ldl, vals, qs)) / 5 + 0.5) * 5)  # 0.5는 올림 (TS Math.round와 같게)
    return {"band": key, "rank": rank, "label": f"같은 나이대 여성 100명을 LDL-C 낮은 순으로 세우면 {rank}번째쯤"}


def main() -> None:
    warnings.filterwarnings("ignore")
    kn = load_knhanes()
    kn_band = band_of(kn.age)
    sw = load_swan()
    sw["band"] = band_of(sw.age)
    sw = sw[sw.band.notna()].sort_values("visit").drop_duplicates(["id", "band"])  # 사람·나이대당 첫 방문
    ones = pd.Series(1.0, index=sw.index)

    result = {
        "version": VERSION,
        "citation": "국민건강영양조사, 2022-2024. 질병관리청",
        "citation_en": "The Korea National Health and Nutrition Examination Survey (KNHANES), 2022-2024. Korea Disease Control and Prevention Agency",
        "purpose": "교육용 시연 모드 전용 집단 통계 (예측·위험도 아님)",
        "unit": "mg/dL",
        "percentiles_stored": PCTS,
        "display_rule": "5 미만·95 초과는 묶어서 표시, 나이대 인원 100명 미만은 제외",
        "references": {
            "knhanes_direct": {
                "label": "국건영 2022~2024 여성, 직접 측정 LDL-C (가중)",
                "role": "기준표",
                "filters": "만 40~59세, 이상지질혈증 약 매일 복용 제외, 가중치 wt_itvex",
                "bands": summarize(kn.direct, kn.wt_itvex, kn_band),
            },
            "knhanes_friedewald": {
                "label": "국건영 2022~2024 여성, Friedewald 계산 LDL-C (가중)",
                "role": "측정 방법 비교용 (SWAN 학습값과 같은 방식)",
                "filters": "위와 같음 + TG 400 미만",
                "bands": summarize(kn.fried, kn.wt_itvex, kn_band),
            },
            "swan_friedewald": {
                "label": "SWAN V0·V1·V3~V7 미국 여성, Friedewald 계산 LDL-C",
                "role": "참고표 (한국 기준 아님)",
                "filters": "방문 당시 만 42~59세, 지질강하제 비복용, 사람·나이대당 첫 방문",
                "bands": summarize(sw.fried, ones, sw.band),
            },
        },
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for name, ref in result["references"].items():
        print(f"\n=== {ref['label']} ===")
        print("| 나이대 | 인원 | 평균 | 160 이상 | 5 | 25 | 50 | 75 | 95 |")
        print("|---|---|---|---|---|---|---|---|---|")
        for band, b in ref["bands"].items():
            p = b["pcts"]
            print(
                f"| {band} | {b['n']:,} | {b['mean']} | {b['high_ldl_pct']}% | "
                f"{p['5']} | {p['25']} | {p['50']} | {p['75']} | {p['95']} |"
            )
        del name
    print(f"\n저장: {OUT}")


if __name__ == "__main__":
    main()
