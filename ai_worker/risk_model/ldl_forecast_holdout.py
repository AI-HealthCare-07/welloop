"""LDL-C 값 예측 후보(ldl-forecast-v0.1.1-candidate)의 홀드아웃 검증 — 한 번만 실행한다.

사전 기록: docs/planning/WELLOOP_LDL값예측_홀드아웃검증_사전기록.md (기준·방법은 그 문서에 고정)

    점검(기본값): PYTHONPATH=. uv run --group analysis python -m ai_worker.risk_model.ldl_forecast_holdout
    실제 검증:    PYTHONPATH=. uv run --group analysis python -m ai_worker.risk_model.ldl_forecast_holdout --run

- 점검 모드는 **학습 참여자**로만 돌린다. 수치는 의미가 없고(학습에 쓴 사람) 코드 동작만 본다. 홀드아웃 값은 읽지 않는다.
- `--run`은 모델 1·2 홀드아웃 합집합 참여자로 평가하고 결과 파일을 남긴다. 결과 파일이 있으면 다시 실행하지 않는다(DR-019).
- 계수·범위는 저장 파일 값을 그대로 쓴다. 재적합 없음. 집계 수치만 출력한다(DR-015·016).
- 같은 코호트 안의 홀드아웃 검증이다. 외부 독립 검증이 아니다(독립 검증 계획 3절).
"""

import argparse
import hashlib
import json
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import r2_score, roc_auc_score

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model.unified_pct_model import holdout_ids

MODEL_SHA256 = "4576be9585362760dcf4e2bbb8183c85d23c8526faa153bc3af87ccac89a9dde"  # 커밋 d32a563
RESULT_OUT = lf.ARTIFACTS / "ldl_forecast_holdout_result.json"
SEED = 20261211
N_BOOT = 2000
MIN_N = 30  # 쌍이 이보다 적은 구간은 수치를 내지 않는다
PRIMARY_H = 3
OTHER_H = [1, 2, 4, 5]
RISE = 10  # "오름" = 10 mg/dL 이상
CUT = 160
# 판정 기준 (사전 기록 3.1)
MAE_MAX = 17.4
BIAS_ABS_MAX = 3.0
COVER = (0.75, 0.85)
COVER_REF = (0.70, 0.90)  # 출발 LDL-C 구간별 참고선 (판정 아님)


def load_model() -> dict:
    raw = lf.MODEL_OUT.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != MODEL_SHA256:
        sys.exit(f"모델 파일이 사전 기록과 다르다: {sha}")
    return json.loads(raw)


def score(model: dict, m: pd.DataFrame, mean_change: dict[int, float]) -> pd.DataFrame:
    """쌍마다 예측·기준 예측·범위 포함 여부. 예측은 실제 경과 연수, 범위는 반올림한 경과 연수(교차검증과 같음)."""
    start, y = m.ldl.to_numpy(float), m.ldl_t.to_numpy(float)
    hr = np.round(m.h.to_numpy(float)).astype(int)
    mid = model["intercept"] + lf.design(m, start) @ np.array(model["coef"], float)
    r = y - mid
    bp, bl = model["band_plane"], model["band_line"]
    lo = bp["lo"]["intercept"] + bp["lo"]["slope_h"] * hr + bp["lo"]["slope_ldl"] * start
    hi = bp["hi"]["intercept"] + bp["hi"]["slope_h"] * hr + bp["hi"]["slope_ldl"] * start
    lo1 = bl["lo"]["intercept"] + bl["lo"]["slope"] * hr
    hi1 = bl["hi"]["intercept"] + bl["hi"]["slope"] * hr
    return pd.DataFrame(
        {
            "sid": m.sid.to_numpy(),
            "visit": m.visit.to_numpy(),
            "stage": m.stage.to_numpy(),
            "hr": hr,
            "start": start,
            "y": y,
            "mid": mid,
            "same": start,  # 기준 1: 지금 값 그대로
            "meanchg": start + np.array([mean_change.get(int(v), 0.0) for v in hr]),  # 기준 2: 학습 자료 평균 변화
            "inside": (r >= lo) & (r <= hi),
            "inside_v01": (r >= lo1) & (r <= hi1),
        }
    )


def _auc(flag: np.ndarray, s: np.ndarray) -> float:
    return float(roc_auc_score(flag, s)) if 0 < flag.sum() < len(flag) else float("nan")


def metrics(d: pd.DataFrame) -> dict[str, float]:
    y, mid, start = d.y.to_numpy(), d.mid.to_numpy(), d.start.to_numpy()
    mae = float(np.mean(np.abs(y - mid)))
    return {
        "mae": mae,
        "bias": float(np.mean(y - mid)),
        "cover": float(d.inside.mean()),
        "cover_v01": float(d.inside_v01.mean()),
        "r2": float(r2_score(y, mid)),
        "change_r2": float(r2_score(y - start, mid - start)),
        "gain_vs_same": float(np.mean(np.abs(y - d.same.to_numpy()))) - mae,
        "gain_vs_meanchg": float(np.mean(np.abs(y - d.meanchg.to_numpy()))) - mae,
        "auc_rise": _auc((y - start) >= RISE, mid - start),
        "auc_160": _auc(y >= CUT, mid),
    }


def with_ci(d: pd.DataFrame) -> dict[str, dict[str, float]]:
    """점추정과 95% 구간 (사람 단위 부트스트랩)."""
    point = metrics(d)
    rng = np.random.default_rng(SEED)
    groups = [g.to_numpy() for _, g in d.reset_index(drop=True).groupby("sid").groups.items()]
    d0 = d.reset_index(drop=True)
    boot: dict[str, list[float]] = {k: [] for k in point}
    for _ in range(N_BOOT):
        pick = rng.integers(0, len(groups), len(groups))
        b = metrics(d0.iloc[np.concatenate([groups[i] for i in pick])])
        for k, v in b.items():
            boot[k].append(v)
    out = {}
    for k, v in point.items():
        lo, hi = np.nanpercentile(boot[k], [2.5, 97.5])
        out[k] = {"value": round(v, 4), "lo": round(float(lo), 4), "hi": round(float(hi), 4)}
    return out


def brief(d: pd.DataFrame) -> dict[str, float] | None:
    """보조 구간용 요약. 쌍이 적으면 내지 않는다."""
    if len(d) < MIN_N:
        return None
    k = metrics(d)
    return {
        "pairs": len(d),
        "people": int(d.sid.nunique()),
        **{x: round(k[x], 4) for x in ("mae", "bias", "r2", "cover", "cover_v01")},
    }


def _show(name: str, b: dict | None, n: int) -> None:
    if b is None:
        print(f"  {name}: 쌍 {n}개 — {MIN_N}개 미만이라 수치를 내지 않음")
    else:
        print(
            f"  {name}: 쌍 {b['pairs']:,}·{b['people']:,}명, MAE {b['mae']:.1f}, 평균 오차 {b['bias']:+.1f}, "
            f"R² {b['r2']:.3f}, 포함률 {b['cover']:.1%} (v0.1 범위 {b['cover_v01']:.1%})"
        )


def evaluate(s: pd.DataFrame) -> dict:
    d3 = s[s.hr == PRIMARY_H]
    res: dict = {
        "counts": {
            "people": int(s.sid.nunique()),
            "pairs": len(s),
            "pairs_3y": len(d3),
            "people_3y": int(d3.sid.nunique()),
        }
    }
    print(
        f"대상: {res['counts']['people']:,}명, 쌍 {len(s):,}개. 경과 {PRIMARY_H}년 쌍 {len(d3):,}개·{res['counts']['people_3y']:,}명"
    )

    p = with_ci(d3)
    res["primary_3y"] = p
    ok = {
        "mae": p["mae"]["value"] <= MAE_MAX,
        "bias": abs(p["bias"]["value"]) <= BIAS_ABS_MAX,
        "cover": COVER[0] <= p["cover"]["value"] <= COVER[1],
    }
    res["judgement"] = {**ok, "pass": all(ok.values())}

    def line(k: str, f: str = ".1f") -> str:
        return f"{p[k]['value']:{f}} (95% {p[k]['lo']:{f}} ~ {p[k]['hi']:{f}})"

    mark = {True: "충족", False: "미달"}
    print(f"\n=== 판정 항목 (경과 {PRIMARY_H}년) ===")
    print(f"1. MAE {line('mae')} — 기준 {MAE_MAX} 이하: {mark[ok['mae']]}")
    print(f"2. 평균 오차 {line('bias', '+.1f')} — 기준 절댓값 {BIAS_ABS_MAX} 이하: {mark[ok['bias']]}")
    print(f"3. 범위 포함률 {line('cover', '.1%')} — 기준 {COVER[0]:.0%}~{COVER[1]:.0%}: {mark[ok['cover']]}")
    print(f"→ {'통과' if res['judgement']['pass'] else '미달'}")

    print("\n=== 비교 항목 (MAE 차이 = 기준 − 모델, 0보다 크면 모델이 정확) ===")
    for k, name in (("gain_vs_same", "지금 값 그대로"), ("gain_vs_meanchg", "평균 변화 더하기")):
        print(
            f"{name} 대비 {line(k, '+.2f')} — 구간이 0을 {'포함하지 않음' if p[k]['lo'] > 0 or p[k]['hi'] < 0 else '포함'}"
        )

    print("\n=== 보고만 하는 항목 ===")
    print(f"R² {line('r2', '.3f')}, 변화량 기준 R² {line('change_r2', '.3f')}")
    print(f"{RISE} 이상 오름 AUROC {line('auc_rise', '.3f')}, {CUT} 이상 AUROC {line('auc_160', '.3f')}")
    print(f"v0.1 범위(경과 연수만) 포함률 {line('cover_v01', '.1%')}")

    print(f"[출발 LDL-C 구간, 경과 {PRIMARY_H}년 — 참고선 {COVER_REF[0]:.0%}~{COVER_REF[1]:.0%}]")
    res["by_ldl_3y"] = {}
    for a, b in lf.LDL_BINS:
        k = d3[(d3.start >= a) & (d3.start < b)]
        res["by_ldl_3y"][f"{a}-{b}"] = brief(k)
        _show(f"{a}~{b}", res["by_ldl_3y"][f"{a}-{b}"], len(k))
    print("[출발 LDL-C 구간, 경과 1~5년 전체]")
    s15 = s[s.hr.between(1, 5)]
    res["by_ldl_1to5y"] = {}
    for a, b in lf.LDL_BINS:
        k = s15[(s15.start >= a) & (s15.start < b)]
        res["by_ldl_1to5y"][f"{a}-{b}"] = brief(k)
        _show(f"{a}~{b}", res["by_ldl_1to5y"][f"{a}-{b}"], len(k))
    print(f"[폐경 단계, 경과 {PRIMARY_H}년]")
    res["by_stage_3y"] = {}
    for st in ["pre", *lf.STAGES]:
        k = d3[d3.stage == st]
        res["by_stage_3y"][st] = brief(k)
        _show(st, res["by_stage_3y"][st], len(k))
    print(f"[출발 회차, 경과 {PRIMARY_H}년]")
    res["by_visit_3y"] = {}
    for v in sorted(d3.visit.unique()):
        k = d3[d3.visit == v]
        res["by_visit_3y"][f"V{int(v)}"] = brief(k)
        _show(f"V{int(v)}", res["by_visit_3y"][f"V{int(v)}"], len(k))
    print("[경과 연수]")
    res["by_year"] = {}
    for yr in OTHER_H:
        k = s[s.hr == yr]
        res["by_year"][str(yr)] = brief(k)
        _show(f"{yr}년", res["by_year"][str(yr)], len(k))
    res["by_year"]["1-5"] = brief(s15)
    _show("1~5년 전체", res["by_year"]["1-5"], len(s15))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="홀드아웃으로 실제 검증 (한 번만)")
    run = ap.parse_args().run
    if run and RESULT_OUT.exists():
        sys.exit(f"결과 파일이 이미 있다({RESULT_OUT.name}). 홀드아웃 검증은 한 번만 한다(DR-019).")

    model = load_model()
    panel = lf.load_panel()
    h1, h2 = holdout_ids()
    hold = panel.sid.isin(h1 | h2)
    train = lf.build_pairs(panel[~hold])
    mean_change = (train.ldl_t - train.ldl).groupby(np.round(train.h).astype(int)).mean().to_dict()

    if run:
        print(f"=== 홀드아웃 검증 ({model['version']}) — 한 번만 실행 ===")
        res = evaluate(score(model, lf.build_pairs(panel[hold]), mean_change))
        res.update(
            {
                "model_version": model["version"],
                "model_sha256": MODEL_SHA256,
                "prereg": "docs/planning/WELLOOP_LDL값예측_홀드아웃검증_사전기록.md",
                "criteria": {"mae_max": MAE_MAX, "bias_abs_max": BIAS_ABS_MAX, "cover": COVER},
                "bootstrap": {"n": N_BOOT, "seed": SEED, "unit": "person"},
                "note": "같은 코호트(SWAN) 홀드아웃 검증. 외부 독립 검증 아님. 집계 수치만 저장",
            }
        )
        RESULT_OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n저장: {RESULT_OUT}")
    else:
        print("=== 점검 모드: 학습 참여자로만 계산. 수치는 검증 결과가 아니다 (홀드아웃은 읽지 않음) ===")
        evaluate(score(model, train, mean_change))


if __name__ == "__main__":
    main()
