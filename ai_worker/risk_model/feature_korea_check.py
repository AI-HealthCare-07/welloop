"""후보 입력 한국 여성 방향 점검 — 국건영 2022~2024 단면 (탐색, 모델 불변).

국건영은 단면 조사라 "앞으로 오를지"는 볼 수 없다. 대신 SWAN 발견·CHARLS 확인에서 나온 두 가지가
한국 여성에서도 같은 방향인지 본다.
    K1. 지질 비율(HDL, TG)과 LDL 160 이상의 관계 — 이상지질혈증 약 매일 복용자 제외, 나이 보정
    K2. 체질량지수·허리둘레와 이상지질혈증 약 매일 복용의 관계 — 나이 보정 (약을 먹으면 LDL이 내려가 LDL 보정은 하지 않음)
모두 가중치(wt_itvex) 적용 로지스틱 회귀, 후보 1 SD당 오즈비. 신뢰구간은 단순 가중 부트스트랩(층·집락 미반영)이라 좁게 나올 수 있다.
대상: 여성 만 40~59세. 집계 수치만 출력한다(DR-016).

실행
    uv run python -m ai_worker.risk_model.feature_korea_check
"""

from __future__ import annotations

import glob
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.linear_model import LogisticRegression

from ai_worker.risk_model.korea_check import KNHANES_DIR

SEED = 20261207
N_BOOT = 500
COLS = ["sex", "age", "wt_itvex", "DI2_2", "HE_LDL_drct", "HE_HDL_st2", "HE_TG", "HE_BMI", "HE_wc"]


def load() -> pd.DataFrame:
    frames = []
    for y in (22, 23, 24):
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(40, 59) & d.wt_itvex.notna()].copy()
    d["med"] = (d.di2_2 == 1).astype(float)
    d["log_tg"] = np.log(d.he_tg)
    return d


def wlogit_or(d: pd.DataFrame, y: str, k: str) -> tuple[int, float, float, float]:
    t = d[["age", k, y, "wt_itvex"]].dropna()
    x = np.column_stack([(t.age - t.age.mean()) / t.age.std(), (t[k] - t[k].mean()) / t[k].std()])
    yy, w = t[y].to_numpy().astype(int), t.wt_itvex.to_numpy()
    fit = lambda idx: LogisticRegression(C=1e6, max_iter=2000).fit(x[idx], yy[idx], sample_weight=w[idx]).coef_[0, 1]  # noqa: E731
    point = fit(np.arange(len(t)))
    rng = np.random.default_rng(SEED)
    boots = [fit(rng.integers(0, len(t), len(t))) for _ in range(N_BOOT)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return len(t), float(np.exp(point)), float(np.exp(lo)), float(np.exp(hi))


def main() -> None:
    warnings.filterwarnings("ignore")
    d = load()
    print(
        f"국건영 2022~2024 여성 40~59세 {len(d):,}명, 이상지질혈증 약 매일 복용 (가중) {np.average(d.med, weights=d.wt_itvex) * 100:.1f}%"
    )

    nm = d[d.med == 0].copy()
    nm["high"] = (nm.he_ldl_drct >= 160).astype(float).where(nm.he_ldl_drct.notna())
    print("\n=== K1. LDL 160 이상 (약 미복용, 나이 보정, 1 SD당 오즈비) ===")
    print("| 후보 | n | 오즈비 (95%) |")
    print("|---|---|---|")
    for k, ko in [
        ("he_hdl_st2", "HDL"),
        ("log_tg", "중성지방 (로그)"),
        ("he_bmi", "체질량지수"),
        ("he_wc", "허리둘레"),
    ]:
        n, o, lo, hi = wlogit_or(nm, "high", k)
        print(f"| {ko} | {n:,} | {o:.2f} ({lo:.2f}~{hi:.2f}) |")

    print("\n=== K2. 이상지질혈증 약 매일 복용 (나이 보정, 1 SD당 오즈비) ===")
    print("| 후보 | n | 오즈비 (95%) |")
    print("|---|---|---|")
    for k, ko in [("he_bmi", "체질량지수"), ("he_wc", "허리둘레")]:
        n, o, lo, hi = wlogit_or(d, "med", k)
        print(f"| {ko} | {n:,} | {o:.2f} ({lo:.2f}~{hi:.2f}) |")


if __name__ == "__main__":
    main()
