"""모델 순위 vs LDL 순위 — 결정이 얼마나 달라지는가 (탐색, 모델 불변).

질문
    AUROC는 모델과 LDL 단독이 비슷하다. 그렇다면 "위험이 높은 순서대로 위에서 몇 %를 고른다"는
    결정을 모델로 하든 LDL로 하든 같은 사람이 뽑히는가? 다르다면 누가 더 잘 맞히는가?

    현재 서비스는 챌린지 추천·안내에 예측값을 쓰지 않는다(챌린지 설계 v0.2 원칙 8).
    이 분석은 "모델을 우선순위 결정에 쓴다면"을 가정한 것이며, 교육용 시연과 모델 필요성 판단의 근거다.

방법 (학습 세트, 5겹×10회 교차검증 예측)
    1. 모델 예측과 LDL의 순위 상관 (Spearman)
    2. 상위 10·20·30%를 고를 때 두 방식이 같은 사람을 고르는 비율
    3. 상위 집단이 실제 발생자를 얼마나 포함하는가 (포착률 = 민감도), 차이의 95% 구간
    4. 두 방식이 다르게 고른 사람들의 실제 발생률

주의
    - 홀드아웃은 쓰지 않는다 (DR-019). 집계 수치만 출력한다 (DR-015·DR-016).
    - 모델 2는 출발 회차 편중(선택 편향)이 있어 해석에 주의한다 (모델 고도화 탐색 결과 5절).

실행
    uv run python -m ai_worker.risk_model.decision_compare
"""

from __future__ import annotations

import warnings

import numpy as np
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from ai_worker.risk_model.algo_compare import load
from ai_worker.risk_model.lag_validation import make_model

REPEATS = 10
K = 5
N_BOOT = 2000
BOOT_SEED = 20261203
FRACS = (0.1, 0.2, 0.3)


def oof(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += make_model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return total / REPEATS


def top(score: np.ndarray, frac: float) -> np.ndarray:
    """점수 상위 frac 인원. 동점은 순서대로 자른다."""
    n = int(round(len(score) * frac))
    chosen = np.zeros(len(score), dtype=bool)
    chosen[np.argsort(-score, kind="stable")[:n]] = True
    return chosen


def capture_diff_ci(y: np.ndarray, p: np.ndarray, ldl: np.ndarray, frac: float) -> str:
    rng = np.random.default_rng(BOOT_SEED)
    diffs = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        yy = y[idx]
        if yy.sum() == 0:
            continue
        diffs.append((yy[top(p[idx], frac)].sum() - yy[top(ldl[idx], frac)].sum()) / yy.sum() * 100)
    point = (y[top(p, frac)].sum() - y[top(ldl, frac)].sum()) / y.sum() * 100
    return f"{point:+.1f}%p ({np.percentile(diffs, 2.5):+.1f}~{np.percentile(diffs, 97.5):+.1f})"


def run(model: str, title: str) -> None:
    x, y, feats = load(model)
    j = feats.index("LDLRESU0")
    ok = ~np.isnan(x[:, j])
    x, y = x[ok], y[ok]
    ldl = x[:, j]
    p = oof(x, y)
    print(f"\n=== {title} — 학습 세트 n={len(y)}, 발생 {int(y.sum())}건 ({y.mean() * 100:.1f}%) ===")
    print(f"AUROC: 모델 {roc_auc_score(y, p):.3f}, LDL 순위 {roc_auc_score(y, ldl):.3f}")
    print(f"모델 예측과 LDL의 순위 상관(Spearman): {spearmanr(p, ldl)[0]:.3f}")
    print(
        "| 고르는 비율 | 인원 | 같은 사람을 고른 비율 | 포착률 모델 | 포착률 LDL | 포착률 차이 (95% 구간) | 모델만 고른 사람 발생률 | LDL만 고른 사람 발생률 |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for frac in FRACS:
        a, b = top(p, frac), top(ldl, frac)
        only_a, only_b = a & ~b, b & ~a
        rate = lambda m: f"{int(m.sum())}명 중 {int(y[m].sum())}건 ({y[m].mean() * 100:.0f}%)" if m.any() else "0명"  # noqa: E731
        print(
            f"| 상위 {int(frac * 100)}% | {int(a.sum())} | {(a & b).sum() / a.sum() * 100:.0f}% | "
            f"{y[a].sum() / y.sum() * 100:.1f}% | {y[b].sum() / y.sum() * 100:.1f}% | "
            f"{capture_diff_ci(y, p, ldl, frac)} | {rate(only_a)} | {rate(only_b)} |"
        )


def main() -> None:
    warnings.filterwarnings("ignore")
    run("m1", "모델 1 (5년, 8변수)")
    run("m2", "모델 2 (3년, 6변수)")


if __name__ == "__main__":
    main()
