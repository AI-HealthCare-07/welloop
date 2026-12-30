"""PHASE 4 — 알고리즘 비교 (사전 기록 ce065a4, 4~6절). 학습 자료만 쓴다. 잠긴 시험 자료는 읽지 않는다.

- 같은 분할: 문제마다 바깥 5겹 × 5회(시드 0~4) 분할을 미리 만들어 모든 알고리즘이 공유한다.
  P0·P1은 사람 단위(StratifiedGroupKFold), P2는 층화 K겹.
- 조정 없음(PHASE 6에서 상위 모델만). 불균형 처리 없음(PHASE 5).
- 전처리: 모든 모델 앞에 중앙값 대치(트리 외는 + 표준화). 파이프라인 안에서 학습 폴드에만 적합.
- 지표: 반복별 바깥 OOF 예측의 평균으로 AUROC·PR-AUC·Brier·보정 기울기/절편, 반복별 AUROC 표준편차,
  임계값 0.5와 '발생률 임계값'(p ≥ 학습 발생률)에서 정확도·정밀도·재현율·특이도·F1·혼동행렬, 학습·추론 시간.
- 기준 대비 ΔAUROC: 짝지은 군집 부트스트랩 2,000회 (P0·P1 사람, P2 조사구 psu).

실행 (라이브러리는 실행할 때만 붙인다, pyproject 불변):
    uv run --with lightgbm --with xgboost --with catboost --with interpret --with imbalanced-learn \
        python -m ai_worker.risk_model.audit.phase4_algorithms
"""

from __future__ import annotations

import time
import warnings
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.base import clone
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    StackingClassifier,
    VotingClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from ai_worker.risk_model.audit.common import P2_SETS, knhanes_p2, p1_labels, p2_features, swan_all, train_rows

OUT = Path("docs/planning/model_audit")
SEEDS = range(5)
N_BOOT = 2000
BOOT_SEED = 20261207


def models() -> dict:
    from catboost import CatBoostClassifier
    from interpret.glassbox import ExplainableBoostingClassifier
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier

    imp = lambda: SimpleImputer(strategy="median")  # noqa: E731
    lin = lambda est: make_pipeline(imp(), StandardScaler(), est)  # noqa: E731
    tree = lambda est: make_pipeline(imp(), est)  # noqa: E731
    return {
        "LR": lin(LogisticRegression(max_iter=5000)),
        "LR_L1": lin(LogisticRegression(penalty="l1", C=1.0, solver="liblinear", max_iter=5000)),
        "LR_L2강": lin(LogisticRegression(C=0.1, max_iter=5000)),
        "LR_스플라인": make_pipeline(
            imp(), StandardScaler(), SplineTransformer(n_knots=4, degree=3), LogisticRegression(C=1.0, max_iter=5000)
        ),  # fmt: skip
        "결정나무": tree(DecisionTreeClassifier(max_depth=4, min_samples_leaf=20, random_state=0)),
        "RandomForest": tree(RandomForestClassifier(500, min_samples_leaf=10, n_jobs=-1, random_state=0)),
        "ExtraTrees": tree(ExtraTreesClassifier(500, min_samples_leaf=10, n_jobs=-1, random_state=0)),
        "HistGB": tree(HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200, random_state=0)),
        "LightGBM": tree(
            LGBMClassifier(
                n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20, verbose=-1, random_state=0
            )
        ),  # fmt: skip
        "XGBoost": tree(
            XGBClassifier(
                n_estimators=300,
                learning_rate=0.03,
                max_depth=3,
                subsample=0.8,
                colsample_bytree=0.8,
                random_state=0,
                n_jobs=4,
                verbosity=0,
            )
        ),  # fmt: skip
        "CatBoost": tree(
            CatBoostClassifier(iterations=300, depth=4, learning_rate=0.05, verbose=0, random_seed=0, thread_count=4)
        ),  # fmt: skip
        "SVM": lin(SVC(probability=True, random_state=0)),
        "KNN": lin(KNeighborsClassifier(n_neighbors=50)),
        "NaiveBayes": lin(GaussianNB()),
        "LDA": lin(LinearDiscriminantAnalysis()),
        "EBM": tree(ExplainableBoostingClassifier(outer_bags=4, random_state=0, n_jobs=4)),
    }


def fast_auc(y: np.ndarray, p: np.ndarray) -> float:
    r = rankdata(p)
    n1 = y.sum()
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)))


def cal_slope(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    m = LogisticRegression(C=1e6, max_iter=5000).fit(lp.reshape(-1, 1), y)
    # 보정 절편(calibration-in-the-large): 기울기 1 고정 대신 평균 로그오즈 차이로 근사
    inter = float(np.log(y.mean() / (1 - y.mean())) - np.log(p.mean() / (1 - p.mean())))
    return float(m.coef_[0, 0]), inter


def thr_metrics(y: np.ndarray, p: np.ndarray, t: float) -> dict:
    pred = p >= t
    tp, fp = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum())
    fn, tn = int((~pred & (y == 1)).sum()), int((~pred & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else np.nan
    rec = tp / (tp + fn)
    f1 = 2 * prec * rec / (prec + rec) if tp else 0.0
    return {"acc": (tp + tn) / len(y), "prec": prec, "rec": rec, "spec": tn / (tn + fp), "f1": f1,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}  # fmt: skip


def splits(y: np.ndarray, groups: np.ndarray | None) -> list[list[tuple[np.ndarray, np.ndarray]]]:
    out = []
    for s in SEEDS:
        if groups is not None:
            cv = StratifiedGroupKFold(5, shuffle=True, random_state=s)
            out.append(list(cv.split(np.zeros(len(y)), y, groups)))
        else:
            cv = StratifiedKFold(5, shuffle=True, random_state=s)
            out.append(list(cv.split(np.zeros(len(y)), y)))
    return out


def run_cv(est, x: np.ndarray, y: np.ndarray, sp) -> tuple[np.ndarray, list[float], float, float]:
    total = np.zeros(len(y))
    aucs, t_fit, t_pred = [], 0.0, 0.0
    for rep in sp:
        p = np.zeros(len(y))
        for fi, ti in rep:
            m = clone(est)
            t0 = time.perf_counter()
            m.fit(x[fi], y[fi])
            t1 = time.perf_counter()
            p[ti] = m.predict_proba(x[ti])[:, 1]
            t_pred += time.perf_counter() - t1
            t_fit += t1 - t0
        aucs.append(fast_auc(y, p))
        total += p
    n_fits = len(sp) * len(sp[0])
    return total / len(sp), aucs, t_fit / n_fits, t_pred / n_fits / (len(y) / 5) * 1000


def boot_delta(y, p, q, clusters) -> tuple[float, float, float]:
    rng = np.random.default_rng(BOOT_SEED)
    uniq, inv = np.unique(clusters, return_inverse=True)
    idx_by = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    d = []
    for _ in range(N_BOOT):
        pick = rng.integers(0, len(uniq), len(uniq))
        ii = np.concatenate([idx_by[k] for k in pick])
        yy = y[ii]
        if 0 < yy.sum() < len(yy):
            d.append(fast_auc(yy, p[ii]) - fast_auc(yy, q[ii]))
    return fast_auc(y, p) - fast_auc(y, q), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def evaluate(task: str, inputs: str, x: np.ndarray, y: np.ndarray, groups, clusters, ref_name: str):
    sp = splits(y, groups)
    rows, preds = [], {}
    cand = models()
    for name, est in cand.items():
        t0 = time.perf_counter()
        p, aucs, tf, tp_ms = run_cv(est, x, y, sp)
        preds[name] = p
        slope, inter = cal_slope(y, p)
        r = {"task": task, "inputs": inputs, "model": name, "n": len(y), "events": int(y.sum()),
             "roc_auc": fast_auc(y, p), "auc_sd_repeats": float(np.std(aucs)),
             "pr_auc": float(_ap(y, p)), "brier": float(np.mean((p - y) ** 2)),
             "cal_slope": slope, "cal_intercept": inter, "fit_s": tf, "pred_ms_per_1k": tp_ms}  # fmt: skip
        for tag, t in [("t50", 0.5), ("tprev", y.mean())]:
            for k, v in thr_metrics(y, p, t).items():
                r[f"{tag}_{k}"] = v
        rows.append(r)
        print(f"  [{task}/{inputs}] {name}: AUROC {r['roc_auc']:.3f} (반복 SD {r['auc_sd_repeats']:.3f}), "
              f"PR-AUC {r['pr_auc']:.3f}, 기울기 {slope:.2f}, {time.perf_counter() - t0:.0f}s", flush=True)  # fmt: skip
    for r in rows:
        dl, lo, hi = boot_delta(y, preds[r["model"]], preds[ref_name], clusters)
        r.update({"ref": ref_name, "d_auc": dl, "d_lo": lo, "d_hi": hi})
    return rows, preds


def _ap(y, p):
    from sklearn.metrics import average_precision_score

    return average_precision_score(y, p)


def ensembles(rows: list[dict]) -> dict:
    """사전 기록 4절: 단일 모델 중 LR보다 교차검증 AUROC가 높은 것이 있을 때만 Voting·Stacking."""
    lr = next(r["roc_auc"] for r in rows if r["model"] == "LR")
    better = sorted([r for r in rows if r["roc_auc"] > lr and r["model"] != "LR"], key=lambda r: -r["roc_auc"])
    if not better:
        return {}
    base = models()
    top = [(r["model"], base[r["model"]]) for r in better[:3]]
    if len(top) < 2:
        top.append(("LR", base["LR"]))
    return {
        "Voting(상위)": VotingClassifier(top, voting="soft"),
        "Stacking(상위→LR)": StackingClassifier(top, final_estimator=LogisticRegression(max_iter=5000), cv=3),
    }


def main() -> None:
    warnings.filterwarnings("ignore")
    print("라이브러리:", {k: version(k) for k in ["scikit-learn", "lightgbm", "xgboost", "catboost", "interpret"]})
    all_rows = []
    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    for task, ycol in [("P0", "y"), ("P1a", "y_p1a"), ("P1b", "y_p1b")]:
        d = tr[tr[ycol].notna()].reset_index(drop=True)
        y = d[ycol].to_numpy(int)
        for inputs, cols in [("S3", ["z", "age", "early", "late", "post"]),
                             ("S5", ["z", "age", "early", "late", "post", "waist", "sbp"])]:  # fmt: skip
            x = d[cols].to_numpy(float)
            rows, _ = evaluate(task, inputs, x, y, d.sid.to_numpy(), d.sid.to_numpy(), "LR")
            ex = ensembles(rows)
            if ex:
                sp_rows, _ = _extra_only(task, inputs, x, y, d.sid.to_numpy(), ex, rows)
                rows += sp_rows
            all_rows += rows
        # 참고 기준선: LDL 원값 단독
        x = d[["ldl"]].to_numpy(float)
        sp = splits(y, d.sid.to_numpy())
        p, aucs, *_ = run_cv(models()["LR"], x, y, sp)
        all_rows.append({"task": task, "inputs": "LDL원값", "model": "LR", "n": len(y), "events": int(y.sum()),
                         "roc_auc": fast_auc(y, p), "auc_sd_repeats": float(np.std(aucs)), "pr_auc": float(_ap(y, p)),
                         "brier": float(np.mean((p - y) ** 2))})  # fmt: skip
        print(f"  [{task}] 참고 LDL 원값 단독 LR: AUROC {fast_auc(y, p):.3f}")
    k = p2_features(knhanes_p2())
    k = k[k.year < 2024].reset_index(drop=True)  # 2024 = 잠긴 시험 자료
    y = k.y.to_numpy(int)
    for inputs in ["K0", "K1"]:
        x = k[P2_SETS[inputs]].to_numpy(float)
        sp = splits(y, None)
        p, aucs, *_ = run_cv(models()["LR"], x, y, sp)
        all_rows.append({"task": "P2", "inputs": inputs, "model": "LR", "n": len(y), "events": int(y.sum()),
                         "roc_auc": fast_auc(y, p), "auc_sd_repeats": float(np.std(aucs)), "pr_auc": float(_ap(y, p)),
                         "brier": float(np.mean((p - y) ** 2))})  # fmt: skip
        print(f"  [P2/{inputs}] LR: AUROC {fast_auc(y, p):.3f}")
    for inputs in ["K2", "K3"]:
        x = k[P2_SETS[inputs]].to_numpy(float)
        rows, _ = evaluate("P2", inputs, x, y, None, k.psu.to_numpy(), "LR")
        ex = ensembles(rows)
        if ex:
            sp_rows, _ = _extra_only("P2", inputs, x, y, None, ex, rows, clusters=k.psu.to_numpy())
            rows += sp_rows
        all_rows += rows
    df = pd.DataFrame(all_rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "phase4_algorithms.csv", index=False, float_format="%.4f")
    print(f"\n저장: {OUT / 'phase4_algorithms.csv'} ({len(df)}행)")


def _extra_only(task, inputs, x, y, groups, ex, base_rows, clusters=None):
    """앙상블만 같은 분할로 평가하고 같은 기준(LR) 대비 Δ를 낸다."""
    clusters = groups if clusters is None else clusters
    sp = splits(y, groups)
    lr_p, *_ = run_cv(models()["LR"], x, y, sp)
    rows = []
    for name, est in ex.items():
        p, aucs, tf, tp_ms = run_cv(est, x, y, sp)
        slope, inter = cal_slope(y, p)
        r = {"task": task, "inputs": inputs, "model": name, "n": len(y), "events": int(y.sum()),
             "roc_auc": fast_auc(y, p), "auc_sd_repeats": float(np.std(aucs)), "pr_auc": float(_ap(y, p)),
             "brier": float(np.mean((p - y) ** 2)), "cal_slope": slope, "cal_intercept": inter,
             "fit_s": tf, "pred_ms_per_1k": tp_ms}  # fmt: skip
        for tag, t in [("t50", 0.5), ("tprev", y.mean())]:
            for k2, v in thr_metrics(y, p, t).items():
                r[f"{tag}_{k2}"] = v
        dl, lo, hi = boot_delta(y, p, lr_p, clusters)
        r.update({"ref": "LR", "d_auc": dl, "d_lo": lo, "d_hi": hi})
        rows.append(r)
        print(f"  [{task}/{inputs}] {name}: AUROC {r['roc_auc']:.3f}", flush=True)
    return rows, None


if __name__ == "__main__":
    main()
