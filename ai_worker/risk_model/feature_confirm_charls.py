"""후보 입력 CHARLS 확인 — 사전 기록(0d75e5f)의 가설 H1~H5를 한 번 계산한다 (탐색, 모델 불변).

사전 기록: docs/planning/WELLOOP_후보입력_CHARLS확인_사전기록.md
대상: charls_validation.select와 같다 (여성, 2011년 45~56세, LDL 25~160 미만, TG 400 미만, 진단·치료 없음, 폐경 응답)
집계 수치만 출력한다(DR-016, CHARLS 이용 약관).

실행
    uv run python -m ai_worker.risk_model.feature_confirm_charls
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model.charls_diagnostics import extra
from ai_worker.risk_model.charls_validation import load, read, select
from ai_worker.risk_model.feature_discovery import boot_diff, ols

SEED = 20261207
REPEATS = 10
BASE = ["newldl", "age"]


def verdict(b: float, lo: float, hi: float, sign: int) -> str:
    if (sign > 0 and lo > 0) or (sign < 0 and hi < 0):
        return "확인"
    if np.sign(b) == sign:
        return "방향 일치(미확인)"
    return "불일치"


def build() -> pd.DataFrame:
    d = extra(load())
    waist = read("2011/questionnaire/biomarkers.dta", ["ID", "qm002"])
    d = d.merge(waist, on="ID", how="left")
    c = select(d, "newldl", verbose=False)
    c["tc_hdl"] = c.newcho / c.newhdl
    c["tg_hdl"] = np.log(c.newtg / c.newhdl)
    c["log_tg"] = np.log(c.newtg)
    c["hdl"] = c.newhdl
    c["waist"] = c.qm002.where(c.qm002.between(50, 150))
    c["west"] = c.west15_yes.astype(float)
    c.loc[c.died == 1, "west"] = np.nan
    return c


def reg(c: pd.DataFrame, k: str, ycol: str) -> tuple[int, float, float, float]:
    t = c[[*BASE, k, ycol]].dropna()
    x = (t[k] - t[k].mean()) / t[k].std()
    b, se, _ = ols(t[ycol].to_numpy(float), np.column_stack([t.newldl, t.age, x]))
    return len(t), b[3], b[3] - 1.96 * se[3], b[3] + 1.96 * se[3]


def make_lr():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


def oof(d: pd.DataFrame, cols: list[str], y: np.ndarray) -> np.ndarray:
    out = np.zeros(len(d))
    for s in range(REPEATS):
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=s).split(d, y):
            m = make_lr().fit(d.iloc[tr][cols].to_numpy(float), y[tr])
            out[te] += m.predict_proba(d.iloc[te][cols].to_numpy(float))[:, 1]
    return out / REPEATS


def main() -> None:
    warnings.filterwarnings("ignore")
    c = build()
    alive = c.died != 1
    nonmed = c[alive & c.bl_ldl.notna() & ~c.west15_yes].copy()
    withmed = c[alive & (c.bl_ldl.notna() | c.west15_yes)].copy()
    withmed["ldl15"] = np.where(withmed.west15_yes, np.fmax(160, withmed.newldl), withmed.bl_ldl)
    nonmed["ldl15"] = nonmed.bl_ldl
    print(
        f"대상 {len(c):,}명 / 양약 제외 회귀 {len(nonmed):,}명 / 양약 포함 회귀 {len(withmed):,}명 (양약 {int(withmed.west15_yes.sum())}명)"
    )

    print("\n=== H1·H2·H3. 4년 뒤 LDL 회귀 (2011 LDL·나이 보정, 후보 1 SD당 mg/dL) ===")
    print("| 가설 | 후보 | 대상 | n | 1 SD당 (95%) | 기대 방향 | 판정 |")
    print("|---|---|---|---|---|---|---|")
    for h, k, sign in [("H1", "tc_hdl", 1), ("H2", "hdl", -1)]:
        for label, frame in [("양약 제외", nonmed), ("양약 포함 (H3)", withmed)]:
            n, b, lo, hi = reg(frame, k, "ldl15")
            tag = h if label == "양약 제외" else "H3"
            print(
                f"| {tag} | {k} | {label} | {n:,} | {b:+.1f} ({lo:+.1f}~{hi:+.1f}) | {'+' if sign > 0 else '−'} | {verdict(b, lo, hi, sign)} |"
            )

    print("\n=== H4. 4년 뒤 LDL 160 이상 증분 AUROC (양약 제외, LDL + 나이 대비) ===")
    a = nonmed.copy()
    y = (a.bl_ldl >= 160).astype(int).to_numpy()
    ref = oof(a, BASE, y)
    print(f"n={len(a):,}, 발생 {int(y.sum())}건, LDL + 나이 AUROC {roc_auc_score(y, ref):.3f}")
    print("| 후보 | AUROC | 차이 (95%) | 판정 |")
    print("|---|---|---|---|")
    for k in ["tc_hdl", "tg_hdl", "log_tg"]:
        p = oof(a, [*BASE, k], y)
        dd, lo, hi = boot_diff(y, p, ref)
        print(f"| {k} | {roc_auc_score(y, p):.3f} | {dd:+.3f} ({lo:+.3f}~{hi:+.3f}) | {verdict(dd, lo, hi, 1)} |")
    print("보조 (판정 없음): 복합 결과 (2015 LDL 160 이상 또는 양약)")
    comp = c[alive & (c.bl_ldl.notna() | c.west15_yes)].copy()
    yc = ((comp.bl_ldl >= 160) | comp.west15_yes).astype(int).to_numpy()
    refc = oof(comp, BASE, yc)
    for k in ["tc_hdl", "tg_hdl", "log_tg"]:
        p = oof(comp, [*BASE, k], yc)
        dd, lo, hi = boot_diff(yc, p, refc)
        print(
            f"  {k}: {dd:+.3f} ({lo:+.3f}~{hi:+.3f})  [n={len(comp):,}, 발생 {int(yc.sum())}, 기준 {roc_auc_score(yc, refc):.3f}]"
        )

    print("\n=== H5. 2015 양약 응답 (2011 LDL·나이 보정, 후보 1 SD당 확률 %p) ===")
    print("| 후보 | n | 1 SD당 (95%) | 판정 |")
    print("|---|---|---|---|")
    for k in ["bmi", "waist"]:
        n, b, lo, hi = reg(c[alive], k, "west")
        print(f"| {k} | {n:,} | {b * 100:+.1f}%p ({lo * 100:+.1f}~{hi * 100:+.1f}) | {verdict(b, lo, hi, 1)} |")


if __name__ == "__main__":
    main()
