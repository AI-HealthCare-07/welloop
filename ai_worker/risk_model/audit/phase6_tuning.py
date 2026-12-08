# ruff: noqa: E731
"""PHASE 6 — 하이퍼파라미터 최적화 비교 (사전 기록 4절 + 변경 기록 2026-12-08). 학습 자료만 쓴다.

중첩 교차검증: 바깥 폴드마다 안쪽 3겹(로그 손실)으로 설정을 고르고, 바깥 학습 폴드 전체로 다시 적합해
바깥 검증 폴드를 예측한다. 같은 바깥 분할에서 기본 설정과 비교한다.
방법: Grid(격자 전체) / Randomized(격자 크기와 같은 수, 최대 30) / Optuna TPE(30회, EBM 8회).

실행:
    DYLD_LIBRARY_PATH=.venv/lib/python3.13/site-packages/sklearn/.dylibs \
    uv run --with catboost --with interpret --with optuna \
        python -m ai_worker.risk_model.audit.phase6_tuning
"""

from __future__ import annotations

import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import (
    GridSearchCV,
    ParameterGrid,
    RandomizedSearchCV,
    StratifiedGroupKFold,
    StratifiedKFold,
    cross_val_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

from ai_worker.risk_model.audit.common import P2_SETS, knhanes_p2, p1_labels, p2_features, swan_all, train_rows
from ai_worker.risk_model.audit.phase4_algorithms import _ap, boot_delta, cal_slope, fast_auc, splits

OUT = Path("docs/planning/model_audit")
SCORING = "neg_log_loss"


def spec(name: str):
    """(기본 파이프라인, 격자, Optuna 탐색 함수, Optuna 횟수)"""
    if name == "LR":
        pipe = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()),
                         ("m", LogisticRegression(max_iter=5000))])  # fmt: skip
        grid = {"m__C": [0.001, 0.01, 0.1, 1, 10, 100]}
        sug = lambda t: {"m__C": t.suggest_float("m__C", 1e-3, 100, log=True)}  # noqa: E731
        return pipe, grid, sug, 30
    if name == "LR_스플라인":
        pipe = Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()),
                         ("sp", SplineTransformer(n_knots=4, degree=3)), ("m", LogisticRegression(max_iter=5000))])  # fmt: skip
        grid = {"sp__n_knots": [3, 4, 5, 6], "sp__degree": [2, 3], "m__C": [0.01, 0.1, 1, 10]}
        sug = lambda t: {"sp__n_knots": t.suggest_int("sp__n_knots", 3, 6), "sp__degree": t.suggest_int("sp__degree", 2, 3),
                         "m__C": t.suggest_float("m__C", 0.01, 10, log=True)}  # noqa: E731  # fmt: skip
        return pipe, grid, sug, 30
    if name == "ExtraTrees":
        pipe = Pipeline([("imp", SimpleImputer(strategy="median")),
                         ("m", ExtraTreesClassifier(300, min_samples_leaf=10, n_jobs=1, random_state=0))])  # fmt: skip
        grid = {
            "m__min_samples_leaf": [5, 10, 20, 40],
            "m__max_features": ["sqrt", 0.5, 1.0],
            "m__max_depth": [None, 6, 10],
        }
        sug = lambda t: {"m__min_samples_leaf": t.suggest_int("m__min_samples_leaf", 5, 40, log=True),
                         "m__max_features": t.suggest_categorical("m__max_features", ["sqrt", 0.5, 1.0]),
                         "m__max_depth": t.suggest_categorical("m__max_depth", [None, 6, 10])}  # noqa: E731  # fmt: skip
        return pipe, grid, sug, 30
    if name == "CatBoost":
        from catboost import CatBoostClassifier

        pipe = Pipeline([("imp", SimpleImputer(strategy="median")),
                         ("m", CatBoostClassifier(iterations=300, depth=4, learning_rate=0.05, verbose=0,
                                                  random_seed=0, thread_count=1))])  # fmt: skip
        grid = {"m__depth": [2, 3, 4, 6], "m__learning_rate": [0.01, 0.03, 0.1], "m__l2_leaf_reg": [1, 3, 10]}
        sug = lambda t: {"m__depth": t.suggest_int("m__depth", 2, 6),
                         "m__learning_rate": t.suggest_float("m__learning_rate", 0.01, 0.1, log=True),
                         "m__l2_leaf_reg": t.suggest_float("m__l2_leaf_reg", 1, 10, log=True)}  # noqa: E731  # fmt: skip
        return pipe, grid, sug, 30
    if name == "EBM":
        from interpret.glassbox import ExplainableBoostingClassifier

        pipe = Pipeline([("imp", SimpleImputer(strategy="median")),
                         ("m", ExplainableBoostingClassifier(outer_bags=4, random_state=0, n_jobs=1))])  # fmt: skip
        grid = {"m__interactions": [0, 10], "m__learning_rate": [0.01, 0.04], "m__min_samples_leaf": [4, 20]}
        sug = lambda t: {"m__interactions": t.suggest_categorical("m__interactions", [0, 10]),
                         "m__learning_rate": t.suggest_float("m__learning_rate", 0.01, 0.04, log=True),
                         "m__min_samples_leaf": t.suggest_int("m__min_samples_leaf", 4, 20, log=True)}  # noqa: E731  # fmt: skip
        return pipe, grid, sug, 8
    raise ValueError(name)


def inner_cv(groups):
    return (
        StratifiedGroupKFold(3, shuffle=True, random_state=0)
        if groups is not None
        else StratifiedKFold(3, shuffle=True, random_state=0)
    )


def choose(method, name, x, y, g):
    pipe, grid, sug, n_opt = spec(name)
    cv = inner_cv(g)
    fit_kw = {"groups": g} if g is not None else {}
    if method == "default":
        return clone(pipe), {}
    if method == "grid":
        s = GridSearchCV(pipe, grid, scoring=SCORING, cv=cv, n_jobs=-1, refit=False).fit(x, y, **fit_kw)
        return clone(pipe).set_params(**s.best_params_), s.best_params_
    if method == "random":
        n = min(len(ParameterGrid(grid)), 30)
        s = RandomizedSearchCV(pipe, _dist(name, grid), n_iter=n, scoring=SCORING, cv=cv, n_jobs=-1,
                               random_state=0, refit=False).fit(x, y, **fit_kw)  # fmt: skip
        return clone(pipe).set_params(**s.best_params_), s.best_params_
    if method == "optuna":
        import optuna

        optuna.logging.set_verbosity(optuna.logging.WARNING)

        def obj(t):
            m = clone(pipe).set_params(**sug(t))
            return cross_val_score(m, x, y, groups=fit_kw.get("groups"), scoring=SCORING, cv=cv, n_jobs=-1).mean()

        st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=0))
        st.optimize(obj, n_trials=n_opt)
        return clone(pipe).set_params(**st.best_params), st.best_params
    raise ValueError(method)


def _dist(name, grid):
    """Randomized용 분포: 연속 인자는 연속 분포, 나머지는 격자 값."""
    from scipy.stats import loguniform, randint

    d = dict(grid)
    if name in ("LR", "LR_스플라인"):
        d["m__C"] = loguniform(min(grid["m__C"]), max(grid["m__C"]))
    if name == "CatBoost":
        d["m__learning_rate"] = loguniform(0.01, 0.1)
        d["m__l2_leaf_reg"] = loguniform(1, 10)
    if name == "ExtraTrees":
        d["m__min_samples_leaf"] = randint(5, 41)
    return d


def nested(method, name, x, y, g, sp):
    total = np.zeros(len(y))
    params, t0 = [], time.perf_counter()
    for rep in sp:
        p = np.zeros(len(y))
        for fi, ti in rep:
            est, bp = choose(method, name, x[fi], y[fi], None if g is None else g[fi])
            est.fit(x[fi], y[fi])
            p[ti] = est.predict_proba(x[ti])[:, 1]
            params.append(tuple(sorted((k, round(v, 3) if isinstance(v, float) else v) for k, v in bp.items())))
        total += p
    return total / len(sp), Counter(params).most_common(1)[0] if params else None, time.perf_counter() - t0


def run(task, x, y, g, clusters, names) -> list[dict]:
    rows = []
    lr_p = None
    for name in names:
        reps = 2 if name == "EBM" else 5
        sp = splits(y, g)[:reps]
        lr_p_same, *_ = nested("default", "LR", x, y, g, sp)
        base_p = None
        for method in ["default", "grid", "random", "optuna"]:
            p, top, secs = nested(method, name, x, y, g, sp)
            if method == "default":
                base_p = p
            dl, lo, hi = boot_delta(y, p, base_p, clusters)
            dlr, llo, lhi = boot_delta(y, p, lr_p_same, clusters)
            slope, inter = cal_slope(y, p)
            rows.append({"task": task, "model": name, "method": method, "outer_repeats": reps, "n": len(y),
                         "events": int(y.sum()), "roc_auc": fast_auc(y, p), "pr_auc": float(_ap(y, p)),
                         "brier": float(np.mean((p - y) ** 2)), "cal_slope": slope, "mean_pred": float(p.mean()),
                         "d_vs_default": dl, "d_lo": lo, "d_hi": hi, "d_vs_LR": dlr, "dlr_lo": llo, "dlr_hi": lhi,
                         "LR_same_folds": fast_auc(y, lr_p_same), "secs": secs,
                         "top_params": str(top[0]) if top else "", "top_params_share": top[1] if top else 0})  # fmt: skip
            print(f"  [{task}] {name}/{method}: AUROC {fast_auc(y, p):.3f} (기본 대비 {dl:+.3f}, {lo:+.3f}~{hi:+.3f}; "
                  f"LR 대비 {dlr:+.3f}), 기울기 {slope:.2f}, {secs:.0f}s, 최빈 설정 {top}", flush=True)  # fmt: skip
        lr_p = lr_p_same
    _ = lr_p
    return rows


def main() -> None:
    warnings.filterwarnings("ignore")
    rows = []
    k = p2_features(knhanes_p2())
    k = k[k.year < 2024].reset_index(drop=True)
    x, y = k[P2_SETS["K2"]].to_numpy(float), k.y.to_numpy(int)
    rows += run("P2/K2", x, y, None, k.psu.to_numpy(), ["LR", "LR_스플라인", "ExtraTrees", "CatBoost", "EBM"])
    pd.DataFrame(rows).to_csv(OUT / "phase6_tuning.csv", index=False, float_format="%.4f")
    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    d = tr[tr.y_p1a.notna()].reset_index(drop=True)
    s5 = ["z", "age", "early", "late", "post", "waist", "sbp"]
    rows += run("P1a/S5", d[s5].to_numpy(float), d.y_p1a.to_numpy(int), d.sid.to_numpy(), d.sid.to_numpy(),
                ["LR", "LR_스플라인", "ExtraTrees", "CatBoost", "EBM"])  # fmt: skip
    pd.DataFrame(rows).to_csv(OUT / "phase6_tuning.csv", index=False, float_format="%.4f")
    d0 = tr.reset_index(drop=True)
    s3 = ["z", "age", "early", "late", "post"]
    rows += run("P0/S3", d0[s3].to_numpy(float), d0.y.to_numpy(int), d0.sid.to_numpy(), d0.sid.to_numpy(),
                ["LR", "LR_스플라인"])  # fmt: skip
    pd.DataFrame(rows).to_csv(OUT / "phase6_tuning.csv", index=False, float_format="%.4f")
    print(f"\n저장: {OUT / 'phase6_tuning.csv'} ({len(rows)}행)")


if __name__ == "__main__":
    main()
