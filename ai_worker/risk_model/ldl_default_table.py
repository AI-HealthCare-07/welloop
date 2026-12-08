"""LDL-C 측정 방법을 모를 때 쓸 기본 백분위 표 비교 (탐색, 모델 불변).

질문 (#113 시윤님 리뷰): 일반 병원 결과지에는 측정 방법이 없을 수 있다. 측정 방법을 묻지 않고
검사 출처도 제한하지 않는다면, 기본 표로 무엇을 쓰는 게 나은가?

후보 표 (모두 국건영 2022~2024 여성, 약 복용 제외, 가중, 나이 ±2세 창, unified_pct_model과 같은 방식)
    직접   : 직접 측정값 표 (현재 기본값, DR-022)
    계산   : Friedewald 계산값 표
    통합 s : 같은 사람의 직접값(가중치 × s)과 계산값(가중치 × (1−s))을 한 분포로 합친 표.
             s는 실제 사용자 중 직접값 비율의 가정값. 0.5를 기본으로 보고 0.3·0.7도 본다.

방법
    국건영 만 42~56세 여성(통합 모델 적용 나이) 중 직접값·계산값이 모두 25 이상 160 미만이고
    TG 400 미만인 사람. 각 사람에게 실제 측정 방법이 "직접"인 경우와 "계산"인 경우를 따로 본다.
    - 정답: 실제 방법과 같은 표로 읽은 예측 (측정 방법을 아는 경우와 같다)
    - 기본 표: 실제 방법과 관계없이 기본 표로 읽은 예측
    오차 = 기본 표 예측 − 정답 예측. 국건영에는 폐경 단계(Q0~Q2)가 없어서, 네 단계를 각각 넣어 보고
    단계별·전체(네 단계 평균) 결과를 낸다. 모델은 unified-pct-v0.1-candidate 계수 그대로다.
    섞인 집단 요약: 직접값 비율 r(0.3·0.5·0.7)인 사용자 집단에서 기본 표별 평균 오차와 |오차| ≥ 5%p 비율.
    결과(발생 여부)가 없으므로 AUROC는 보지 않는다. 같은 나이 안에서는 어느 표든 순서가 같아
    순위는 거의 그대로이고, 문제는 확률 수준(보정)이다(#102 B②).

한계: 국건영 같은 사람의 두 값으로 만든 비교라 실제 병원 결과지의 측정 방법 비율은 모른다(r은 가정).
SWAN 결과와 연결한 외부 검증이 아니다.

실행
    uv run python -m ai_worker.risk_model.ldl_default_table
"""

from __future__ import annotations

import contextlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.unified_robustness import load_model, predict

STAGES = ["pre", "early", "late", "post"]
STAGE_KO = {"pre": "폐경 전", "early": "이행기 초기", "late": "이행기 후기", "post": "폐경 후"}
SHARES = [0.3, 0.5, 0.7]
OUT = Path(__file__).parent / "artifacts" / "ldl_default_table_compare.json"


def pooled_table(kn: pd.DataFrame, s: float) -> dict[int, list[float]]:
    """같은 사람의 직접값(가중치×s)과 계산값(가중치×(1−s))을 한 분포로 합친 나이별 백분위 표."""
    both = kn[kn.direct.notna() & kn.fried.notna()]
    stacked = pd.concat(
        [
            pd.DataFrame({"age": both.age, "v": both.direct, "wt_itvex": both.wt_itvex * s}),
            pd.DataFrame({"age": both.age, "v": both.fried, "wt_itvex": both.wt_itvex * (1 - s)}),
        ],
        ignore_index=True,
    )
    return U.pct_table(stacked, "v")


def summary(e: np.ndarray, ww: np.ndarray) -> tuple[float, float]:
    return float(np.average(e, weights=ww)), float(np.average(np.abs(e) >= 5, weights=ww) * 100)


def weighted_p90(e: np.ndarray, ww: np.ndarray) -> float:
    order = np.argsort(np.abs(e))
    cdf = np.cumsum(ww[order]) / ww.sum()
    return float(np.abs(e)[order][np.searchsorted(cdf, 0.9)])


def compute_errors(k: pd.DataFrame, tables: dict, m: dict) -> tuple[dict, dict]:
    """err[stage][actual][table] = 기본 표 예측 − 정답 예측 (%p, 사람별). 정답은 실제 방법과 같은 표."""
    age = k.age.to_numpy(float)
    w = k.wt_itvex.to_numpy(float)
    truth_table = {"direct": tables["직접"], "fried": tables["계산"]}
    err: dict = {}
    truth_mean: dict = {}
    for st in STAGES:
        stage = np.full(len(k), st)
        err[st], truth_mean[st] = {}, {}
        for actual in ("direct", "fried"):
            v = k[actual].to_numpy(float)
            p_true = predict(U.to_z(U.to_pct(v, age, truth_table[actual])), age, stage, m)
            truth_mean[st][actual] = float(np.average(p_true, weights=w) * 100)
            err[st][actual] = {
                name: (predict(U.to_z(U.to_pct(v, age, t)), age, stage, m) - p_true) * 100 for name, t in tables.items()
            }
    return err, truth_mean


def report_by_actual(err: dict, truth_mean: dict, names: list[str], w: np.ndarray) -> dict:
    out = {}
    print("\n=== 1. 실제 방법별 오차 (네 단계 평균) ===")
    print("| 기본 표 | 실제 직접값: 평균 오차 | |오차|≥5%p | 실제 계산값: 평균 오차 | |오차|≥5%p |")
    print("|---|---|---|---|---|")
    ww = np.tile(w, len(STAGES))
    for name in names:
        row, cells = {}, []
        for actual in ("direct", "fried"):
            mean, big = summary(np.concatenate([err[st][actual][name] for st in STAGES]), ww)
            row[actual] = {"mean_err_pp": round(mean, 2), "abs_ge5_pct": round(big, 1)}
            cells += [f"{mean:+.1f}%p", f"{big:.0f}%"]
        out[name] = row
        print(f"| {name} | " + " | ".join(cells) + " |")
    tm = {a: np.mean([truth_mean[st][a] for st in STAGES]) for a in ("direct", "fried")}
    print(f"  (정답 예측 평균: 직접값 {tm['direct']:.1f}%, 계산값 {tm['fried']:.1f}%, 네 단계 평균)")
    return out


def report_mixed(err: dict, names: list[str], w: np.ndarray) -> dict:
    out = {}
    print("\n=== 2. 섞인 집단: 직접값 비율 r인 사용자 전체에서 (네 단계 평균) ===")
    print("| 기본 표 | " + " | ".join(f"r={r:.1f} 평균 오차 / |오차|≥5%p / |오차| 90번째" for r in SHARES) + " |")
    print("|---|" + "---|" * len(SHARES))
    for name in names:
        out[name], cells = {}, []
        e = np.concatenate([np.concatenate([err[st]["direct"][name], err[st]["fried"][name]]) for st in STAGES])
        for r in SHARES:
            ww = np.tile(np.concatenate([w * r, w * (1 - r)]), len(STAGES))
            mean, big = summary(e, ww)
            p90 = weighted_p90(e, ww)
            out[name][f"{r:.1f}"] = {
                "mean_err_pp": round(mean, 2),
                "abs_ge5_pct": round(big, 1),
                "abs_p90_pp": round(p90, 2),
            }
            cells.append(f"{mean:+.1f}%p / {big:.0f}% / {p90:.1f}%p")
        print(f"| {name} | " + " | ".join(cells) + " |")
    return out


def report_by_stage(err: dict, names: list[str], w: np.ndarray) -> dict:
    out = {}
    print("\n=== 3. 단계별 (r=0.5 섞인 집단, |오차|≥5%p 비율 / 평균 오차) ===")
    print("| 기본 표 | " + " | ".join(STAGE_KO[s] for s in STAGES) + " |")
    print("|---|" + "---|" * len(STAGES))
    ww = np.concatenate([w * 0.5, w * 0.5])
    for name in names:
        out[name], cells = {}, []
        for st in STAGES:
            mean, big = summary(np.concatenate([err[st]["direct"][name], err[st]["fried"][name]]), ww)
            out[name][st] = {"mean_err_pp": round(mean, 2), "abs_ge5_pct": round(big, 1)}
            cells.append(f"{big:.0f}% / {mean:+.1f}%p")
        print(f"| {name} | " + " | ".join(cells) + " |")
    return out


def same_population_check(kn: pd.DataFrame, k: pd.DataFrame, m: dict, w: np.ndarray) -> dict:
    """민감도 (#116 태은님 리뷰): 직접·계산 표도 통합 표와 같은 모집단(두 값이 모두 있는 사람)으로 만들어 다시 비교.

    본 분석의 직접값 표는 서비스 기본값(DR-022)과 같이 직접값만 있으면 포함해 TG 400 이상도 들어 있다.
    여기서는 표 사이 차이가 모집단이 아니라 측정 방법에서만 나오도록 맞춘다. 이 경우 통합 1.0 = 직접, 0.0 = 계산.
    """
    both = kn[kn.direct.notna() & kn.fried.notna()]
    # 키 이름은 compute_errors가 정답 표로 쓰는 "직접"·"계산" 그대로 (여기서는 같은 모집단 표)
    tables = {"직접": U.pct_table(both, "direct"), "계산": U.pct_table(both, "fried")}
    tables["통합 0.5"] = pooled_table(kn, 0.5)
    print(
        f"\n=== 4. 민감도: 같은 모집단으로 만든 표 (직접값 표 {len(kn[kn.direct.notna()]):,}명 → {len(both):,}명) ==="
    )
    with contextlib.redirect_stdout(io.StringIO()):
        err, truth_mean = compute_errors(k, tables, m)
    names = list(tables)
    return {
        "by_actual": report_by_actual(err, truth_mean, names, w),
        "mixed": report_mixed(err, names, w),
    }


def main() -> None:
    warnings.filterwarnings("ignore")
    m = load_model()
    with contextlib.redirect_stdout(io.StringIO()):
        kn = U.load_knhanes()
    tables = {"직접": U.pct_table(kn, "direct"), "계산": U.pct_table(kn, "fried")}
    for s in SHARES:
        tables[f"통합 {s:.1f}"] = pooled_table(kn, s)

    k = kn[kn.age.between(42, 56) & kn.direct.between(25, 159.99) & kn.fried.between(25, 159.99)].copy()
    w = k.wt_itvex.to_numpy(float)
    print(f"국건영 42~56세 여성, 두 값 모두 25~160 미만·TG 400 미만: {len(k):,}명 (결과는 가중)")
    print(f"직접값 − 계산값 평균 {np.average(k.direct - k.fried, weights=w):+.1f} mg/dL")

    err, truth_mean = compute_errors(k, tables, m)
    names = list(tables)
    result = {
        "n": int(len(k)),
        "by_actual": report_by_actual(err, truth_mean, names, w),
        "mixed": report_mixed(err, names, w),
        "by_stage_mixed05": report_by_stage(err, names, w),
        "sensitivity_same_population": same_population_check(kn, k, m, w),
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
