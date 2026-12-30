"""PHASE 8-2 — 잠긴 시험 자료 1회 평가 (사전 기록 변경 기록 2026-12-08 PHASE 8, 커밋 83af4cc).

- 대상 모델은 EXPERIMENT_LOG PHASE 6 절의 확정 목록 그대로. P0 ①은 커밋 7f34ad8 고정 계수.
- 나머지는 학습 자료 전체로 다시 적합. 보정(PHASE 7 선택)과 임계값(재현율 80%·Youden)은
  학습 자료 OOF(5겹, 시드 0)로만 정한다. 시험 결과를 본 뒤 아무것도 바꾸지 않는다.
- 이 스크립트는 한 번만 실행한다. 결과는 phase8_test.csv.

실행:
    uv run --no-sync --with interpret python -m ai_worker.risk_model.audit.phase8_test
"""

from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import roc_auc_score

from ai_worker.risk_model.audit.common import P2_SETS, knhanes_p2, p1_labels, p2_features, swan_all
from ai_worker.risk_model.audit.phase4_algorithms import _ap, boot_delta, cal_slope, fast_auc, splits
from ai_worker.risk_model.audit.phase7_thresholds import _cm, fit_cal, model, pick_thresholds

OUT = Path("docs/planning/model_audit")
ART = Path("ai_worker/risk_model/artifacts/unified_pct_candidate_v0.1.json")
S3 = ["z", "age", "early", "late", "post"]
S5 = S3 + ["waist", "sbp"]
N_BOOT = 2000
DRY = bool(os.environ.get("PHASE8_DRY"))


class Fixed:
    """커밋 7f34ad8 고정 계수(중앙값 대치 → 표준화 → 로지스틱)."""

    def __init__(self):
        self.m = json.loads(ART.read_text(encoding="utf-8"))

    def predict_proba(self, x):
        m = self.m
        x = np.where(np.isnan(x), np.array(m["imputer_median"]), x)
        lp = m["intercept"] + ((x - np.array(m["scaler_mean"])) / np.array(m["scaler_scale"])) @ np.array(m["coef"])
        p = 1 / (1 + np.exp(-lp))
        return np.column_stack([1 - p, p])


def train_oof(est, x, y, g):
    rep = splits(y, g)[0]
    p = np.zeros(len(y))
    for fi, ti in rep:
        p[ti] = clone(est).fit(x[fi], y[fi]).predict_proba(x[ti])[:, 1]
    return p


def boot_ci(y, p, clusters):
    rng = np.random.default_rng(20261208)
    uniq, inv = np.unique(clusters, return_inverse=True)
    idx = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    a = []
    for _ in range(N_BOOT):
        ii = np.concatenate([idx[k] for k in rng.integers(0, len(uniq), len(uniq))])
        if 0 < y[ii].sum() < len(ii):
            a.append(fast_auc(y[ii], p[ii]))
    return np.percentile(a, [2.5, 97.5])


def evaluate(task, label, est, cal, xtr, ytr, gtr, xte, yte, cte, w=None, fixed=False):
    oof = train_oof(model("LR") if fixed else est, xtr, ytr, gtr)  # 고정 계수는 같은 구성 LR의 OOF로 임계값
    th = pick_thresholds(oof, ytr)
    calf = fit_cal(cal, oof, ytr)
    m = est if fixed else clone(est).fit(xtr, ytr)
    raw = m.predict_proba(xte)[:, 1]
    p = calf(raw)
    lo, hi = boot_ci(yte, p, cte)
    s, i = cal_slope(yte, p)
    r = {"task": task, "model": label, "calibration": cal, "n": len(yte), "clusters": len(np.unique(cte)),
         "events": int(yte.sum()), "obs_rate": yte.mean(), "mean_pred": p.mean(), "roc_auc": fast_auc(yte, p),
         "lo": lo, "hi": hi, "pr_auc": _ap(yte, p), "brier": np.mean((p - yte) ** 2), "cal_slope": s,
         "cal_intercept": i}  # fmt: skip
    if w is not None:
        r["roc_auc_weighted"] = roc_auc_score(yte, p, sample_weight=w)
    for tag, t in [("rec80", th["rec80"]), ("youden", th["youden"]), ("t50", 0.5)]:
        r[f"{tag}_thr"] = t
        for kk, v in _cm(yte, raw >= t if tag != "t50" else p >= t).items():
            r[f"{tag}_{kk}"] = v
    print(f"  [{task}] {label} ({cal}): AUROC {r['roc_auc']:.3f} ({lo:.3f}~{hi:.3f}), PR-AUC {r['pr_auc']:.3f}, "
          f"Brier {r['brier']:.4f}, 기울기 {s:.2f}, 예측 {p.mean():.3f} / 실제 {yte.mean():.3f}; "
          f"재현율80% 임계 {th['rec80']:.3f} → 재현 {r['rec80_rec']:.2f} 정밀 {r['rec80_prec']:.2f} 특이 {r['rec80_spec']:.2f}",
          flush=True)  # fmt: skip
    return r, p


def main() -> None:  # noqa: C901
    warnings.filterwarnings("ignore")
    rows = []
    u, _ = swan_all()
    lab = p1_labels(u)
    tr, te = lab[~lab.hold].reset_index(drop=True), lab[lab.hold].reset_index(drop=True)
    if DRY:  # 코드 점검용: 시험 자료 대신 학습 자료의 일부를 쓴다(시험 자료를 읽지 않음)
        te = tr[tr.sid.isin(tr.sid.drop_duplicates().sample(frac=0.3, random_state=1))].reset_index(drop=True)
    for task, ycol, items, ref in [
        ("P0", "y", [("① 시연 고정 계수(7f34ad8)", "fixed", S3), ("② LDL 원값 단독 LR", "LR", ["ldl"])], 0),
        (
            "P1a",
            "y_p1a",
            [("① S3 LR", "LR", S3), ("② LDL 원값 단독 LR", "LR", ["ldl"]), ("③ S5 LR_스플라인", "LR_스플라인", S5)],
            0,
        ),  # fmt: skip
        ("P1b", "y_p1b", [("① S3 LR", "LR", S3), ("② LDL 원값 단독 LR", "LR", ["ldl"])], 0),
    ]:
        a, b = tr[tr[ycol].notna()], te[te[ycol].notna()]
        ytr, yte = a[ycol].to_numpy(int), b[ycol].to_numpy(int)
        preds = []
        for label, name, cols in items:
            fixed = name == "fixed"
            est = Fixed() if fixed else model(name)
            r, p = evaluate(task, label, est, "none", a[cols].to_numpy(float), ytr, a.sid.to_numpy(),
                            b[cols].to_numpy(float), yte, b.sid.to_numpy(), fixed=fixed)  # fmt: skip
            preds.append(p)
            rows.append(r)
        for j, r in enumerate(rows[-len(items) :]):
            d, lo, hi = boot_delta(yte, preds[j], preds[ref], b.sid.to_numpy())
            r.update({"ref": items[ref][0], "d_auc": d, "d_lo": lo, "d_hi": hi})

    k = p2_features(knhanes_p2())
    a, b = k[k.year < 2024].reset_index(drop=True), k[k.year == 2024].reset_index(drop=True)
    if DRY:
        b = a[a.year == 2023].reset_index(drop=True)
    ytr, yte = a.y.to_numpy(int), b.y.to_numpy(int)
    preds = []
    for label, name, inp, cal in [("① K1 LR", "LR", "K1", "none"), ("② K2 LR", "LR", "K2", "isotonic"),
                                  ("③ K2 EBM", "EBM", "K2", "none")]:  # fmt: skip
        cols = P2_SETS[inp]
        r, p = evaluate("P2", label, model(name), cal, a[cols].to_numpy(float), ytr, None, b[cols].to_numpy(float),
                        yte, b.psu.to_numpy(), w=b.wt_itvex.to_numpy())  # fmt: skip
        preds.append(p)
        rows.append(r)
    for j, r in enumerate(rows[-3:]):
        d, lo, hi = boot_delta(yte, preds[j], preds[0], b.psu.to_numpy())
        r.update({"ref": "① K1 LR", "d_auc": d, "d_lo": lo, "d_hi": hi})
        print(f"  [P2] {r['model']} vs K1: Δ {d:+.3f} ({lo:+.3f}~{hi:+.3f})")
    for r in rows:
        if r["task"] != "P2" and r["ref"] != r["model"]:
            print(
                f"  [{r['task']}] {r['model']} vs {r['ref']}: Δ {r['d_auc']:+.3f} ({r['d_lo']:+.3f}~{r['d_hi']:+.3f})"
            )
    if DRY:
        print("점검 실행: 저장하지 않음")
        return
    pd.DataFrame(rows).to_csv(OUT / "phase8_test.csv", index=False, float_format="%.4f")
    print("저장: phase8_test.csv")


if __name__ == "__main__":
    main()
