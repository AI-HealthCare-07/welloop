"""PHASE 5 — 전처리·불균형 처리·변수 선택 비교 (사전 기록 ce065a4, 4절). 학습 자료만 쓴다.

- 한 번에 한 가지만 바꾼다. 나머지는 기본값(중앙값 대치 → 표준화, 이상치 처리 없음, 불균형 처리 없음).
- 모든 처리(대치·스케일·이상치·리샘플링·변수 선택)는 파이프라인 안에서 학습 폴드에만 적합한다.
  리샘플링은 imblearn 파이프라인으로 학습 폴드에서만 하고, 검증 폴드는 원래 분포 그대로 평가한다.
- 분할: PHASE 4와 같은 바깥 5겹 × 5회(시드 0~4).
- 대상: P2/K2(주), P1a/S5, P0/S3(재확인). 모델: LR + 문제별 PHASE 4 선택 모델(P2 EBM, P1a LR_스플라인).
- Δ는 같은 모델의 기본 설정 대비, 군집 부트스트랩 2,000회.
- SHAP 기반 선택: 로지스틱의 선형 SHAP(특성 독립 가정) = |계수 × (x − 평균)|의 평균. 학습 폴드에서만 계산.

실행:
    DYLD_LIBRARY_PATH=.venv/lib/python3.13/site-packages/sklearn/.dylibs \
    uv run --with lightgbm --with xgboost --with catboost --with interpret --with imbalanced-learn \
        python -m ai_worker.risk_model.audit.phase5_preprocess
"""

from __future__ import annotations

import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn import FunctionSampler
from imblearn.combine import SMOTETomek
from imblearn.over_sampling import SMOTE, RandomOverSampler
from imblearn.pipeline import make_pipeline as imb_pipeline
from imblearn.under_sampling import RandomUnderSampler
from scipy.stats import spearmanr
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import IsolationForest
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.feature_selection import (
    RFE,
    RFECV,
    SelectFpr,
    SelectFromModel,
    SelectKBest,
    f_classif,
    mutual_info_classif,
)
from sklearn.impute import IterativeImputer, KNNImputer, SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import MinMaxScaler, RobustScaler, SplineTransformer, StandardScaler

from ai_worker.risk_model.audit.common import P2_SETS, knhanes_p2, p1_labels, p2_features, swan_all, train_rows
from ai_worker.risk_model.audit.phase4_algorithms import (
    _ap,
    boot_delta,
    cal_slope,
    fast_auc,
    run_cv,
    splits,
    thr_metrics,
)

OUT = Path("docs/planning/model_audit")


# ---------- 변환기 ----------
class Clipper(BaseEstimator, TransformerMixin):
    """연속 변수(고유값 > 10)만 학습 폴드 기준으로 자른다. kind = iqr | winsor."""

    def __init__(self, kind: str = "iqr"):
        self.kind = kind

    def fit(self, x, y=None):
        x = np.asarray(x, float)
        self.cont_ = np.array([len(np.unique(c[~np.isnan(c)])) > 10 for c in x.T])
        if self.kind == "iqr":
            q1, q3 = np.nanpercentile(x, 25, axis=0), np.nanpercentile(x, 75, axis=0)
            self.lo_, self.hi_ = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        else:
            self.lo_, self.hi_ = np.nanpercentile(x, 1, axis=0), np.nanpercentile(x, 99, axis=0)
        return self

    def transform(self, x):
        x = np.asarray(x, float).copy()
        x[:, self.cont_] = np.clip(x[:, self.cont_], self.lo_[self.cont_], self.hi_[self.cont_])
        return x


def _iforest(x, y):
    keep = IsolationForest(contamination=0.05, random_state=0).fit_predict(x) == 1
    return x[keep], y[keep]


def _abs_spearman(x, y):
    s = np.array([abs(spearmanr(c, y).statistic) if np.nanstd(c) > 0 else 0.0 for c in np.asarray(x).T])
    return np.nan_to_num(s), np.ones(len(s))


def _abs_pearson(x, y):
    x = np.asarray(x, float)
    s = np.array([abs(np.corrcoef(c, y)[0, 1]) if c.std() > 0 else 0.0 for c in x.T])
    return np.nan_to_num(s), np.ones(len(s))


class TopK(BaseEstimator, TransformerMixin):
    """학습 폴드에서 LR을 적합해 중요도 상위 k개만 남긴다. how = shap | perm."""

    def __init__(self, k: int = 8, how: str = "shap"):
        self.k, self.how = k, how

    def fit(self, x, y):
        x = np.asarray(x, float)
        m = LogisticRegression(max_iter=5000).fit(x, y)
        if self.how == "shap":
            imp = np.abs(m.coef_[0] * (x - x.mean(0))).mean(0)
        else:
            imp = permutation_importance(m, x, y, scoring="roc_auc", n_repeats=5, random_state=0).importances_mean
        self.keep_ = np.sort(np.argsort(-imp)[: self.k])
        return self

    def transform(self, x):
        return np.asarray(x, float)[:, self.keep_]


class AtLeastOne(BaseEstimator, TransformerMixin):
    """선택기가 변수를 하나도 고르지 않으면 단변수 F 점수 최고 1개를 남긴다(빈 모델 방지)."""

    def __init__(self, selector=None):
        self.selector = selector

    def fit(self, x, y):
        from sklearn.base import clone as _clone

        self.sel_ = _clone(self.selector).fit(x, y)
        mask = self.sel_.get_support()
        if not mask.any():
            mask[np.nanargmax(f_classif(x, y)[0])] = True
        self.mask_ = mask
        return self

    def get_support(self):
        return self.mask_

    def transform(self, x):
        return np.asarray(x, float)[:, self.mask_]


# ---------- 파이프라인 ----------
def head(model: str):
    if model == "LR":
        return [LogisticRegression(max_iter=5000)]
    if model == "LR_스플라인":
        return [SplineTransformer(n_knots=4, degree=3), LogisticRegression(max_iter=5000)]
    if model == "EBM":
        from interpret.glassbox import ExplainableBoostingClassifier

        return [ExplainableBoostingClassifier(outer_bags=4, random_state=0, n_jobs=4)]
    raise ValueError(model)


def build(model: str, imp="median", scale="standard", outlier="none", imb="none", select="none"):
    steps = [{"mean": SimpleImputer(strategy="mean"), "median": SimpleImputer(strategy="median"),
              "knn": KNNImputer(n_neighbors=5), "iterative": IterativeImputer(max_iter=10, random_state=0)}[imp]]  # fmt: skip
    if outlier in ("iqr", "winsor"):
        steps.append(Clipper(outlier))
    elif outlier == "iforest":
        steps.append(FunctionSampler(func=_iforest, validate=False))
    sc = {"standard": StandardScaler(), "minmax": MinMaxScaler(), "robust": RobustScaler(), "none": None}[scale]
    if sc is not None:
        steps.append(sc)
    sel = {
        "none": None,
        "pearson8": SelectKBest(_abs_pearson, k=8),
        "spearman8": SelectKBest(_abs_spearman, k=8),
        "mi8": SelectKBest(lambda x, y: mutual_info_classif(x, y, random_state=0), k=8),
        "pval05": AtLeastOne(SelectFpr(f_classif, alpha=0.05)),
        "rfe8": RFE(LogisticRegression(max_iter=5000), n_features_to_select=8),
        "rfecv": RFECV(LogisticRegression(max_iter=5000), cv=3, scoring="roc_auc", min_features_to_select=3),
        "l1": AtLeastOne(SelectFromModel(LogisticRegression(penalty="l1", C=0.05, solver="liblinear"))),
        "perm8": TopK(8, "perm"),
        "shap8": TopK(8, "shap"),
        "shap5_경량": TopK(5, "shap"),
    }[select]
    if sel is not None:
        steps.append(sel)
    smp = {"none": None, "ros": RandomOverSampler(random_state=0), "smote": SMOTE(random_state=0),
           "smotetomek": SMOTETomek(random_state=0), "rus": RandomUnderSampler(random_state=0)}.get(imb)  # fmt: skip
    if smp is not None:
        steps.append(smp)
    h = head(model)
    if imb == "balanced":
        h[-1].set_params(class_weight="balanced")
    return imb_pipeline(*steps, *h)


def experiments(model: str, with_select: bool) -> list[tuple[str, str, dict]]:
    ex = [("기본", "기본", {})]
    ex += [("결측", v, {"imp": v}) for v in ["mean", "knn", "iterative"]]
    if model != "EBM":
        ex += [("스케일", v, {"scale": v}) for v in ["minmax", "robust", "none"]]
    ex += [("이상치", v, {"outlier": v}) for v in ["iqr", "winsor", "iforest"]]
    imbs = (
        ["ros", "smote", "smotetomek", "rus"] if model == "EBM" else ["balanced", "ros", "smote", "smotetomek", "rus"]
    )
    ex += [("불균형", v, {"imb": v}) for v in imbs]  # EBM은 class_weight 인자가 없다
    if with_select and model != "EBM":
        ex += [("변수선택", v, {"select": v}) for v in
               ["pearson8", "spearman8", "mi8", "pval05", "rfe8", "rfecv", "l1", "perm8", "shap8", "shap5_경량"]]  # fmt: skip
    if model == "EBM" and with_select:
        ex += [("변수선택", v, {"select": v}) for v in ["l1", "shap8", "shap5_경량"]]
    return ex


def run_task(task, x, y, groups, clusters, models_, with_select, cols) -> list[dict]:
    sp = splits(y, groups)
    rows = []
    for model in models_:
        base_p = None
        for kind, name, kw in experiments(model, with_select):
            t0 = time.perf_counter()
            p, aucs, tf, _ = run_cv(build(model, **kw), x, y, sp)
            if base_p is None:
                base_p = p
            slope, inter = cal_slope(y, p)
            dl, lo, hi = boot_delta(y, p, base_p, clusters)
            r = {"task": task, "model": model, "kind": kind, "setting": name, "n": len(y), "events": int(y.sum()),
                 "roc_auc": fast_auc(y, p), "auc_sd_repeats": float(np.std(aucs)), "pr_auc": float(_ap(y, p)),
                 "brier": float(np.mean((p - y) ** 2)), "cal_slope": slope, "cal_intercept": inter,
                 "mean_pred": float(p.mean()), "d_auc": dl, "d_lo": lo, "d_hi": hi, "fit_s": tf}  # fmt: skip
            for k, v in thr_metrics(y, p, y.mean()).items():
                r[f"tprev_{k}"] = v
            rows.append(r)
            print(f"  [{task}] {model} {kind}/{name}: AUROC {r['roc_auc']:.3f} (Δ {dl:+.3f}, {lo:+.3f}~{hi:+.3f}), "
                  f"PR {r['pr_auc']:.3f}, Brier {r['brier']:.4f}, 기울기 {slope:.2f}, 예측평균 {p.mean() * 100:.1f}% "
                  f"({time.perf_counter() - t0:.0f}s)", flush=True)  # fmt: skip
    return rows


def selection_frequency(x, y, cols, groups=None) -> pd.DataFrame:
    """바깥 학습 폴드 25개에서 각 선택기가 고른 변수의 빈도 (안정성)."""
    sp = splits(y, groups)
    cnt = {s: np.zeros(len(cols)) for s in ["l1", "shap8", "rfe8", "mi8", "pval05"]}
    for rep in sp:
        for fi, _ in rep:
            for s in cnt:
                pipe = build("LR", select=s)
                pipe.fit(x[fi], y[fi])
                sel = pipe.steps[-2][1]
                mask = sel.get_support() if hasattr(sel, "get_support") else np.isin(np.arange(len(cols)), sel.keep_)
                cnt[s] += mask
    n = sum(len(r) for r in sp)
    return pd.DataFrame({s: v / n for s, v in cnt.items()}, index=cols)


def main() -> None:
    warnings.filterwarnings("ignore")
    rows = []
    k = p2_features(knhanes_p2())
    k = k[k.year < 2024].reset_index(drop=True)
    cols = P2_SETS["K2"]
    x, y = k[cols].to_numpy(float), k.y.to_numpy(int)
    print(f"P2/K2 결측 있는 행 {np.isnan(x).any(axis=1).mean() * 100:.0f}%")
    rows += run_task("P2/K2", x, y, None, k.psu.to_numpy(), ["LR", "EBM"], True, cols)
    freq = selection_frequency(x, y, cols)
    freq.to_csv(OUT / "phase5_selection_frequency_p2.csv", float_format="%.2f")
    print("\n변수 선택 빈도 (P2/K2, 바깥 학습 폴드 25개):\n" + freq.round(2).to_string())

    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    d = tr[tr.y_p1a.notna()].reset_index(drop=True)
    s5 = ["z", "age", "early", "late", "post", "waist", "sbp"]
    rows += run_task("P1a/S5", d[s5].to_numpy(float), d.y_p1a.to_numpy(int), d.sid.to_numpy(), d.sid.to_numpy(),
                     ["LR", "LR_스플라인"], False, s5)  # fmt: skip
    d0 = tr.reset_index(drop=True)
    s3 = ["z", "age", "early", "late", "post"]
    rows += run_task("P0/S3", d0[s3].to_numpy(float), d0.y.to_numpy(int), d0.sid.to_numpy(), d0.sid.to_numpy(),
                     ["LR"], False, s3)  # fmt: skip
    pd.DataFrame(rows).to_csv(OUT / "phase5_preprocessing.csv", index=False, float_format="%.4f")
    print(f"\n저장: {OUT / 'phase5_preprocessing.csv'} ({len(rows)}행)")


if __name__ == "__main__":
    main()
