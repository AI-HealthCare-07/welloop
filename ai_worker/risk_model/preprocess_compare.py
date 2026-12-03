"""전처리 방법 비교 — 학습 세트 반복 교차검증 (탐색, 모델 불변).

목적
    같은 입력 변수·같은 로지스틱 회귀에서 전처리만 바꿨을 때 성능이 달라지는지 본다.
    알고리즘 비교(algo_compare.py)가 "모델 종류"를 바꿨다면 이 스크립트는 "데이터 가공"을 바꾼다.

후보 (모두 교차검증의 학습 폴드에서만 적합해 검증 폴드로 정보가 새지 않게 한다)
    base      중위수 대치 → 표준화 (현재 모델)
    winsor    연속 변수 1~99 백분위로 극단값 자르기
    log       연속 변수 로그 변환
    power     연속 변수 Yeo-Johnson 변환 (분포를 정규에 가깝게)
    knn       결측을 비슷한 사람 5명의 값으로 대치
    mice      결측을 다른 변수로 예측해 대치 (IterativeImputer)
    flag      중위수 대치 + 결측 여부 표시 변수 추가
    onehot    증상 빈도(1~5)를 범주로 풀기
    interact  LDL×나이, LDL 제곱 항 추가

주의
    - 홀드아웃은 쓰지 않는다 (DR-019). 채택하려면 새 검증 자료가 필요하다 (DR-026).
    - 후보 8개를 한꺼번에 비교하므로 우연히 좋아 보이는 후보가 나올 수 있다. 차이의 95% 구간을 함께 본다.
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.preprocess_compare
"""

from __future__ import annotations

import warnings

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer, KNNImputer, SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, PowerTransformer, StandardScaler

from ai_worker.risk_model.algo_compare import CONTINUOUS, load
from ai_worker.risk_model.lag_validation import ece10, make_model, paired_bootstrap

REPEATS = 5
K = 5
SYMPTOMS = ["HOTFLAS0", "NITESWE0"]


class Winsor(FunctionTransformer):
    """학습 폴드의 1~99 백분위로 자른다."""

    def __init__(self):
        super().__init__()

    def fit(self, x, y=None):
        self.lo_, self.hi_ = np.nanpercentile(x, 1, axis=0), np.nanpercentile(x, 99, axis=0)
        return self

    def transform(self, x):
        return np.clip(x, self.lo_, self.hi_)


def lr():
    return LogisticRegression(max_iter=5000)


def on_columns(feats: list[str], names: list[str], step, rest="passthrough"):
    idx = [feats.index(c) for c in names if c in feats]
    return ColumnTransformer([("sel", step, idx)], remainder=rest)


def add_interactions(feats: list[str]):
    i_ldl, i_age = feats.index("LDLRESU0"), feats.index("AGE0")

    def f(x):
        ldl, age = x[:, i_ldl], x[:, i_age]
        return np.column_stack([x, ldl * age, ldl**2])

    return FunctionTransformer(f)


def candidates(feats: list[str]) -> dict[str, object]:
    med, sc = SimpleImputer(strategy="median"), StandardScaler()
    cont = [c for c in CONTINUOUS if c in feats]
    return {
        "base": make_model(),
        "winsor": make_pipeline(med, on_columns(feats, cont, Winsor()), StandardScaler(), lr()),
        "log": make_pipeline(med, on_columns(feats, cont, FunctionTransformer(np.log)), StandardScaler(), lr()),
        "power": make_pipeline(med, on_columns(feats, cont, PowerTransformer()), StandardScaler(), lr()),
        "knn": make_pipeline(StandardScaler(), KNNImputer(n_neighbors=5), lr()),
        "mice": make_pipeline(IterativeImputer(random_state=0, max_iter=20), sc, lr()),
        "flag": make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(), lr()),
        "onehot": make_pipeline(
            med,
            on_columns(feats, SYMPTOMS, OneHotEncoder(handle_unknown="ignore", sparse_output=False), StandardScaler()),
            lr(),
        ),
        "interact": make_pipeline(med, StandardScaler(), add_interactions(feats), StandardScaler(), lr()),
    }


NAMES = {
    "base": "현재 (중위수 대치+표준화)",
    "winsor": "극단값 자르기 (1~99%)",
    "log": "로그 변환",
    "power": "Yeo-Johnson 변환",
    "knn": "KNN 대치",
    "mice": "다변량 대치 (MICE)",
    "flag": "결측 표시 변수 추가",
    "onehot": "증상 빈도 범주화",
    "interact": "LDL×나이·LDL² 추가",
}


def oof(est, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += est.fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return total / REPEATS


def run(model: str, title: str) -> None:
    x, y, feats = load(model)
    miss = np.isnan(x)
    print(f"\n=== {title} — 학습 세트 n={len(y)}, 발생 {int(y.sum())}건, {K}겹×{REPEATS}회 ===")
    print(
        f"결측: 한 변수라도 빠진 사람 {int(miss.any(axis=1).sum())}명 ({miss.any(axis=1).mean() * 100:.1f}%), "
        + ", ".join(f"{f} {int(miss[:, i].sum())}" for i, f in enumerate(feats) if miss[:, i].any())
    )
    cands = candidates(feats)
    base = oof(cands["base"], x, y)
    print("| 전처리 | AUROC | Brier | ECE(%) | AUROC 차이 (95% 구간) | ECE 차이 (95% 구간) |")
    print("|---|---|---|---|---|---|")
    for key, est in cands.items():
        p = base if key == "base" else oof(est, x, y)
        d_auc, d_ece = ("—", "—") if key == "base" else paired_bootstrap(y, base, p)
        print(
            f"| {NAMES[key]} | {roc_auc_score(y, p):.3f} | {brier_score_loss(y, p):.4f} | "
            f"{ece10(y, p):.2f} | {d_auc} | {d_ece} |"
        )


def main() -> None:
    warnings.filterwarnings("ignore")
    run("m1", "모델 1 (5년)")
    run("m2", "모델 2 (3년)")


if __name__ == "__main__":
    main()
