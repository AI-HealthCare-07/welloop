"""SWAN의 LDL 변화율을 국건영 여성에게 입힌 가상 코호트 (가정 기반 시뮬레이션, 모델 불변).

아이디어
    한국에는 같은 사람을 추적한 공개 자료가 없다. 대신 국건영 여성의 현재 값(출발점)에
    SWAN 여성에게서 관찰된 5년간 LDL 변화율을 입혀 "5년 뒤"를 가상으로 만든다.

가정 (이 가정이 틀리면 결과도 틀린다)
    한국 여성의 5년간 LDL 변화와 지질강하제 시작 양상이, 출발 LDL·나이가 비슷한 SWAN 여성과 같다.

방법
    1. SWAN 모델 1 학습 세트에서 사람마다 변화율 r = (5년 안 최고 LDL) ÷ (기저 LDL)과 약 복용 시작 여부를 구한다.
    2. 국건영 여성(42~52세, 월경 중, 지질강하제 비복용, LDL 160 미만)마다 출발 LDL 구간·나이 구간이 같은
       SWAN 여성을 무작위로 골라 그 사람의 r과 약 복용 여부를 입힌다. 가상 발생 = (출발 LDL × r ≥ 160) 또는 약 복용 시작.
    3. 가상 발생률을 SWAN 모델의 예측 평균과 비교한다. 출발 LDL을 계산값·직접 측정값으로 각각 본다.
    4. 가상 자료로 모델을 학습해 SWAN 학습 세트에 적용한다 — SWAN으로 학습한 모델과 무엇이 다른지 본다.

이 분석으로 알 수 있는 것 / 없는 것
    - 알 수 있는 것: 위 가정 아래 한국 여성의 예상 발생률, 교육용 시연에 쓸 가상 자료를 만드는 방법
    - 알 수 없는 것: 모델이 한국 여성에게 맞는지. 가상 결과는 SWAN 규칙으로 만들었으므로
      이것으로 학습·평가하면 SWAN을 다시 배우는 것이다(순환). 검증으로 쓰지 않는다.

주의
    - 홀드아웃은 쓰지 않는다 (DR-019). 집계 수치만 출력하고 가상 자료를 파일로 저장하지 않는다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.synthetic_korea
"""

from __future__ import annotations

import contextlib
import glob
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from ai_worker.risk_model.eda.swan_eda import load_followup
from ai_worker.risk_model.korea_check import COLS, KNHANES_DIR
from ai_worker.risk_model.lag_validation import FEATURES, load_train, make_model

YEARS = [22, 23, 24]  # 직접 측정 LDL이 전원에게 있는 연도
SEED = 20261203
DRAWS = 200
LDL_BINS = [0, 90, 110, 130, 160]
AGE_BINS = [41, 46, 52]
SHARED = ["AGE0", "WAIST0", "smoke_now", "sbp", "LDLRESU0"]  # 국건영에도 있는 입력


def swan_donors() -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        train = load_train()
        fu = load_followup()
    f = fu[fu.visit.between(1, 5) & fu.SWANID.isin(train.index)]
    g = f.groupby("SWANID")
    d = train.copy()
    d["r"] = g.ldl.max().reindex(d.index) / d.LDLRESU0
    d["med"] = g.med.any().reindex(d.index).fillna(False).astype(bool)
    d["lb"] = pd.cut(d.LDLRESU0, LDL_BINS, right=False, labels=False)
    d["ab"] = pd.cut(d.AGE0, AGE_BINS, labels=False)
    return d


def load_knhanes() -> pd.DataFrame:
    frames = []
    for y in YEARS:
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(42, 52) & (d.lw_ms == 2) & (d.di2_2 != 1)]
    need = ["he_ldl_drct", "he_chol", "he_hdl_st2", "he_tg", "he_wc", "he_sbp", "sm_presnt", "wt_itvex"]
    d = d[d[need].notna().all(axis=1) & (d.he_tg < 400)].copy()
    d["fried"] = d.he_chol - d.he_hdl_st2 - d.he_tg / 5
    d["direct"] = d.he_ldl_drct
    return d


def simulate(kn: pd.DataFrame, donors: pd.DataFrame, col: str, rng, match_ldl: bool = True) -> np.ndarray:
    """국건영 한 사람마다 SWAN 여성 한 명을 골라 변화율을 입힌다. 가상 발생 여부(0/1)를 돌려준다."""
    lb = pd.cut(kn[col], LDL_BINS, right=False, labels=False).to_numpy()
    ab = pd.cut(kn.age, AGE_BINS, labels=False).to_numpy()
    out = np.zeros(len(kn), dtype=bool)
    base = kn[col].to_numpy()
    for a in np.unique(ab):
        for b in np.unique(lb) if match_ldl else [None]:
            m = (ab == a) & ((lb == b) if match_ldl else True)
            pool = donors[(donors.ab == a) & ((donors.lb == b) if match_ldl else True)]
            pick = pool.iloc[rng.integers(0, len(pool), int(m.sum()))]
            r = pick.r.to_numpy()
            out[m] = (np.nan_to_num(base[m] * r, nan=0.0) >= 160) | pick.med.to_numpy()
    return out


def swan_model_mean(train: pd.DataFrame, kn: pd.DataFrame, col: str) -> float:
    model = make_model().fit(train[FEATURES].to_numpy(dtype=float), train.y.to_numpy().astype(int))
    x = pd.DataFrame(
        {
            "AGE0": kn.age,
            "WAIST0": kn.he_wc,
            "peri": float(np.nanmedian(train.peri)),
            "HOTFLAS0": float(np.nanmedian(train.HOTFLAS0)),
            "NITESWE0": float(np.nanmedian(train.NITESWE0)),
            "smoke_now": kn.sm_presnt,
            "sbp": kn.he_sbp,
            "LDLRESU0": kn[col],
        }
    )[FEATURES]
    return float(np.average(model.predict_proba(x.to_numpy(dtype=float))[:, 1], weights=kn.wt_itvex))


def main() -> None:
    warnings.filterwarnings("ignore")
    rng = np.random.default_rng(SEED)
    donors = swan_donors()
    kn_all = load_knhanes()
    print(f"=== SWAN 모델 1 학습 세트 n={len(donors)}, 실제 5년 발생률 {donors.y.mean() * 100:.1f}% ===")

    print("\n1. SWAN에서 관찰된 5년 변화율 r = 5년 안 최고 LDL ÷ 기저 LDL")
    print("| 기저 LDL | 인원 | r 중앙값 (사분위) | 약 복용 시작 | 실제 발생률 |")
    print("|---|---|---|---|---|")
    for b, name in enumerate(["90 미만", "90~109", "110~129", "130~159"]):
        s = donors[donors.lb == b]
        q = s.r.quantile([0.25, 0.5, 0.75])
        print(
            f"| {name} | {len(s)} | {q[0.5]:.2f} ({q[0.25]:.2f}~{q[0.75]:.2f}) | {s.med.mean() * 100:.0f}% | {s.y.mean() * 100:.0f}% |"
        )
    # 점검: 같은 규칙을 SWAN 자신에게 적용하면 실제 라벨이 재현되는가
    rebuilt = (np.nan_to_num(donors.LDLRESU0 * donors.r, nan=0.0) >= 160) | donors.med
    print(f"  점검: 변화율 규칙으로 SWAN 라벨 재현 {int((rebuilt == donors.y).sum())}/{len(donors)}명 일치")

    print("\n2. 국건영 여성에게 변화율을 입힌 가상 5년 발생률 (가중, 200회 반복 평균과 2.5~97.5 백분위)")
    print("| 출발 LDL 기준 | 인원 | 출발 LDL 평균 | 가상 발생률 | SWAN 모델 예측 평균 | 가상 ÷ 예측 |")
    print("|---|---|---|---|---|---|")
    sims = {}
    for col, name in (("fried", "계산값 (SWAN과 같은 방식)"), ("direct", "직접 측정값 (한국 검진)")):
        kn = kn_all[kn_all[col].between(25, 159.99)]
        w = kn.wt_itvex.to_numpy()
        rates = [np.average(simulate(kn, donors, col, rng), weights=w) * 100 for _ in range(DRAWS)]
        pred = swan_model_mean(donors, kn, col) * 100
        lo, hi = np.percentile(rates, [2.5, 97.5])
        print(
            f"| {name} | {len(kn)} | {np.average(kn[col], weights=w):.0f} | {np.mean(rates):.1f}% ({lo:.1f}~{hi:.1f}) | "
            f"{pred:.1f}% | {np.mean(rates) / pred:.2f} |"
        )
        sims[col] = kn
    kn = sims["fried"]
    flat = [
        np.average(simulate(kn, donors, "fried", rng, match_ldl=False), weights=kn.wt_itvex) * 100 for _ in range(DRAWS)
    ]
    print(
        f"  참고: 출발 LDL 구간을 맞추지 않고 변화율을 입히면 {np.mean(flat):.1f}% (변화율이 출발 LDL에 따라 다른지의 영향)"
    )

    print("\n3. 가상 자료로 학습한 모델 vs SWAN으로 학습한 모델 (공통 입력 5개, SWAN 학습 세트에 적용)")
    xs, ys = donors[SHARED].to_numpy(dtype=float), donors.y.to_numpy().astype(int)
    cv = np.zeros(len(ys))
    for seed in range(10):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(xs, ys):
            cv[test_idx] += make_model().fit(xs[fit_idx], ys[fit_idx]).predict_proba(xs[test_idx])[:, 1]
    cv /= 10
    xk = pd.DataFrame(
        {"AGE0": kn.age, "WAIST0": kn.he_wc, "smoke_now": kn.sm_presnt, "sbp": kn.he_sbp, "LDLRESU0": kn.fried}
    )[SHARED].to_numpy(dtype=float)
    aucs, means = [], []
    for _ in range(20):
        yk = simulate(kn, donors, "fried", rng).astype(int)
        p = make_model().fit(xk, yk).predict_proba(xs)[:, 1]
        aucs.append(roc_auc_score(ys, p))
        means.append(p.mean() * 100)
    print("| 학습 자료 | SWAN 학습 세트에서 AUROC | 예측 평균 (실제 17.7%) |")
    print("|---|---|---|")
    print(f"| SWAN 학습 세트 (교차검증) | {roc_auc_score(ys, cv):.3f} | {cv.mean() * 100:.1f}% |")
    print(f"| 국건영 가상 자료 (20회 평균) | {np.mean(aucs):.3f} | {np.mean(means):.1f}% |")


if __name__ == "__main__":
    main()
