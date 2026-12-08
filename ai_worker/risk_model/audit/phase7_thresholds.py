"""PHASE 7 — 임계값·확률 보정 (사전 기록 5절 + 변경 기록 2026-12-08 PHASE 7). 학습 자료만 쓴다.

바깥 분할(PHASE 4와 같음)마다 바깥 학습 폴드 안의 안쪽 3겹 OOF 예측으로만 보정기와 임계값을 정하고,
바깥 학습 폴드 전체로 다시 적합한 모델에 그대로 적용해 바깥 검증 폴드를 평가한다.

실행:
    uv run --with interpret python -m ai_worker.risk_model.audit.phase7_thresholds
"""

from __future__ import annotations

import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

from ai_worker.risk_model.audit.common import P2_SETS, knhanes_p2, p1_labels, p2_features, swan_all, train_rows
from ai_worker.risk_model.audit.phase4_algorithms import _ap, cal_slope, fast_auc, splits
from ai_worker.risk_model.audit.phase6_tuning import inner_cv

OUT = Path("docs/planning/model_audit")
FIXED = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
FIXED_EXTRA = [0.05, 0.10, 0.15]  # 사전 5절 밖 추가
NB_PT = [0.05, 0.10, 0.15, 0.20, 0.30]
CALS = ["none", "platt", "isotonic"]


def model(name):
    """PHASE 4 models()와 같은 설정. 부스팅 라이브러리(libomp)를 불러오지 않으려고 세 개만 따로 만든다."""
    imp = SimpleImputer(strategy="median")
    if name == "LR":
        return make_pipeline(imp, StandardScaler(), LogisticRegression(max_iter=5000))
    if name == "LR_스플라인":
        return make_pipeline(
            imp, StandardScaler(), SplineTransformer(n_knots=4, degree=3), LogisticRegression(C=1.0, max_iter=5000)
        )
    from interpret.glassbox import ExplainableBoostingClassifier

    return make_pipeline(imp, ExplainableBoostingClassifier(outer_bags=4, random_state=0, n_jobs=4))


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def fit_cal(method, p, y):
    if method == "none":
        return lambda q: q
    if method == "platt":
        m = LogisticRegression(C=1e6, max_iter=5000).fit(_logit(p), y)
        return lambda q: m.predict_proba(_logit(q))[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=1e-4, y_max=1 - 1e-4).fit(p, y)
    return iso.predict


def pick_thresholds(p, y):
    """안쪽 OOF 예측에서 임계값을 고른다. 재현율 80%: 재현율 ≥ 0.8을 지키는 가장 큰 임계값."""
    cand = np.unique(p)
    pos = np.sort(p[y == 1])
    rec80 = float(pos[int(np.floor(0.2 * len(pos)))])  # 이 값 이상이면 양성 80% 이상 포함
    best_j, best_f1, t_j, t_f1 = -1, -1, cand[0], cand[0]
    qs = np.quantile(p, np.linspace(0.01, 0.99, 199))
    for t in qs:
        pred = p >= t
        tp = (pred & (y == 1)).sum()
        fp = (pred & (y == 0)).sum()
        rec = tp / y.sum()
        spec = 1 - fp / (len(y) - y.sum())
        prec = tp / max(tp + fp, 1)
        f1 = 2 * prec * rec / (prec + rec) if tp else 0
        if rec + spec - 1 > best_j:
            best_j, t_j = rec + spec - 1, t
        if f1 > best_f1:
            best_f1, t_f1 = f1, t
    return {"rec80": rec80, "youden": float(t_j), "f1max": float(t_f1), "prev": float(y.mean())}


def ece(y, p, bins=10):
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    return float(
        sum(abs(y[idx == b].mean() - p[idx == b].mean()) * (idx == b).mean() for b in range(bins) if (idx == b).any())
    )


def net_benefit(y, p, pt):
    pred = p >= pt
    n = len(y)
    tp, fp = (pred & (y == 1)).sum() / n, (pred & (y == 0)).sum() / n
    return tp - fp * pt / (1 - pt)


def one_rep(est, x, y, g, rep):
    """한 번의 바깥 반복: 보정별 확률과 폴드별 임계값으로 분류한 결과."""
    probs = {c: np.zeros(len(y)) for c in CALS}
    thr_pred = {k: np.zeros(len(y), bool) for k in ["rec80", "youden", "f1max", "prev"]}
    thr_used = {k: [] for k in thr_pred}
    for fi, ti in rep:
        xf, yf = x[fi], y[fi]
        gf = None if g is None else g[fi]
        inner = np.zeros(len(fi))
        for a, b in inner_cv(gf).split(xf, yf, gf):
            inner[b] = clone(est).fit(xf[a], yf[a]).predict_proba(xf[b])[:, 1]
        raw = clone(est).fit(xf, yf).predict_proba(x[ti])[:, 1]
        for c in CALS:
            probs[c][ti] = fit_cal(c, inner, yf)(raw)
        th = pick_thresholds(inner, yf)
        for k, t in th.items():
            thr_pred[k][ti] = raw >= t
            thr_used[k].append(t)
    return probs, thr_pred, thr_used


def _cm(y, pred):
    tp, fp = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum())
    fn, tn = int((~pred & (y == 1)).sum()), int((~pred & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else np.nan
    rec = tp / (tp + fn)
    return {"acc": (tp + tn) / len(y), "prec": prec, "rec": rec, "spec": tn / (tn + fp),
            "f1": 2 * prec * rec / (prec + rec) if tp else 0.0, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "flag_rate": (tp + fp) / len(y)}  # fmt: skip


def run(task, inputs, name, x, y, g):  # noqa: C901
    est = model(name)
    sp = splits(y, g)[: 2 if name == "EBM" else 5]
    t0 = time.perf_counter()
    cal_rows, thr_rows, curve_rows, nb_rows = [], [], [], []
    reps = [one_rep(est, x, y, g, rep) for rep in sp]
    base = {"task": task, "inputs": inputs, "model": name, "n": len(y), "events": int(y.sum()), "repeats": len(sp)}

    # 보정 비교
    cal_stats = {}
    for c in CALS:
        m = []
        for probs, *_ in reps:
            p = probs[c]
            s, i = cal_slope(y, p)
            m.append({"roc_auc": fast_auc(y, p), "pr_auc": _ap(y, p), "brier": np.mean((p - y) ** 2),
                      "cal_slope": s, "cal_intercept": i, "ece": ece(y, p), "mean_pred": p.mean()})  # fmt: skip
        df = pd.DataFrame(m)
        r = {**base, "calibration": c, **{k: df[k].mean() for k in df}, **{f"{k}_sd": df[k].std() for k in df}}
        cal_rows.append(r)
        cal_stats[c] = r
        pm = np.mean([pr[c] for pr, *_ in reps], axis=0)
        edges = np.quantile(pm, np.linspace(0, 1, 11))
        idx = np.clip(np.searchsorted(edges, pm, side="right") - 1, 0, 9)
        for b in range(10):
            sel = idx == b
            curve_rows.append({**base, "calibration": c, "bin": b + 1, "mean_pred": pm[sel].mean(),
                               "obs_rate": y[sel].mean(), "n_bin": int(sel.sum())})  # fmt: skip
    # 사전 규칙으로 보정 선택
    best = min(CALS, key=lambda c: cal_stats[c]["brier"])
    none = cal_stats["none"]
    if best != "none" and none["brier"] - cal_stats[best]["brier"] < 0.001 and 0.8 <= none["cal_slope"] <= 1.2:
        best = "none"
    for r in cal_rows:
        r["chosen"] = r["calibration"] == best

    # 임계값
    def agg(label, kind, preds_per_rep, used=None, fixed=None):
        df = pd.DataFrame([_cm(y, pr) for pr in preds_per_rep])
        r = {**base, "threshold_rule": label, "prob_scale": kind, **{k: df[k].mean() for k in df},
             "rec_sd": df["rec"].std(), "prec_sd": df["prec"].std()}  # fmt: skip
        if fixed is not None:
            r["thr_mean"] = fixed
        if used is not None:
            allu = np.concatenate(used)
            r.update({"thr_mean": allu.mean(), "thr_min": allu.min(), "thr_max": allu.max()})
        thr_rows.append(r)

    for t in FIXED_EXTRA + FIXED:
        tag = f"고정 {t:.2f}" + (" (추가)" if t in FIXED_EXTRA else "")
        agg(tag, "보정 전", [pr["none"] >= t for pr, *_ in reps], fixed=t)
        if best != "none":
            agg(tag, f"보정 후({best})", [pr[best] >= t for pr, *_ in reps], fixed=t)
    for k, label in [("rec80", "재현율 80%(학습)"), ("youden", "Youden(학습)"),
                     ("f1max", "F1 최대(학습, 추가)"), ("prev", "발생률(학습, 추가)")]:  # fmt: skip
        agg(label, "보정 전", [tp[k] for _, tp, _ in reps], [tu[k] for *_, tu in reps])

    # 순이익
    for pt in NB_PT:
        nb = np.mean([net_benefit(y, pr[best], pt) for pr, *_ in reps])
        nb_all = y.mean() - (1 - y.mean()) * pt / (1 - pt)
        nb_rows.append({**base, "calibration": best, "pt": pt, "nb_model": nb, "nb_treat_all": nb_all,
                        "nb_gain_per_100": (nb - max(nb_all, 0)) * 100})  # fmt: skip

    c = cal_stats
    r80 = next(r for r in thr_rows if r["threshold_rule"].startswith("재현율 80") and r["model"] == name
               and r["task"] == task and r["inputs"] == inputs)  # fmt: skip
    print(f"  [{task}/{inputs}] {name}: Brier 없음 {c['none']['brier']:.4f} / Platt {c['platt']['brier']:.4f} / "
          f"iso {c['isotonic']['brier']:.4f}, 기울기 {c['none']['cal_slope']:.2f}→{c[best]['cal_slope']:.2f} "
          f"선택 {best}; 재현율80% 임계 {r80['thr_mean']:.3f}: 재현 {r80['rec']:.2f} 정밀 {r80['prec']:.2f} "
          f"특이 {r80['spec']:.2f} 표시율 {r80['flag_rate']:.2f} ({time.perf_counter() - t0:.0f}s)", flush=True)  # fmt: skip
    return cal_rows, thr_rows, curve_rows, nb_rows


def main() -> None:
    warnings.filterwarnings("ignore")
    jobs = []
    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    s3 = ["z", "age", "early", "late", "post"]
    s5 = s3 + ["waist", "sbp"]
    for task, ycol, combos in [
        ("P0", "y", [("S3", s3, "LR"), ("LDL원값", ["ldl"], "LR")]),
        ("P1a", "y_p1a", [("S3", s3, "LR"), ("LDL원값", ["ldl"], "LR"), ("S5", s5, "LR_스플라인")]),
        ("P1b", "y_p1b", [("S3", s3, "LR"), ("LDL원값", ["ldl"], "LR")]),
    ]:
        d = tr[tr[ycol].notna()].reset_index(drop=True)
        for inputs, cols, name in combos:
            jobs.append((task, inputs, name, d[cols].to_numpy(float), d[ycol].to_numpy(int), d.sid.to_numpy()))
    k = p2_features(knhanes_p2())
    k = k[k.year < 2024].reset_index(drop=True)  # 2024 = 잠긴 시험 자료
    for inputs, name in [("K1", "LR"), ("K2", "LR"), ("K2", "EBM")]:
        jobs.append(("P2", inputs, name, k[P2_SETS[inputs]].to_numpy(float), k.y.to_numpy(int), None))

    out = [[], [], [], []]
    for j in jobs:
        for acc, rows in zip(out, run(*j), strict=True):
            acc += rows
    for nm, rows in zip(["calibration", "thresholds", "calibration_curve", "net_benefit"], out, strict=True):
        pd.DataFrame(rows).to_csv(OUT / f"phase7_{nm}.csv", index=False, float_format="%.4f")
    print(
        "저장:",
        ", ".join(f"phase7_{nm}.csv" for nm in ["calibration", "thresholds", "calibration_curve", "net_benefit"]),
    )


if __name__ == "__main__":
    main()
