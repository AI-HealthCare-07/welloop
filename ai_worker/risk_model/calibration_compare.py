"""확률 보정 방법 비교 — 학습 세트 반복 교차검증 (탐색, 모델 불변).

목적
    예측 확률이 실제 발생률과 얼마나 맞는지(보정)를 사후 보정으로 더 좋게 만들 수 있는지 본다.
    순위(AUROC)가 아니라 확률 값 자체의 정확도를 다룬다.

후보 (보정 모델은 교차검증의 학습 폴드 안에서만 만든다)
    none      보정 없음 (현재 모델)
    sigmoid   Platt 보정 — 예측값을 S자 곡선으로 다시 맞춤
    isotonic  등위 회귀 보정 — 구간별 계단 함수로 다시 맞춤

지표
    ECE        10분위 등빈도 구간의 |예측 평균 − 실제 발생률| 가중 평균 (DR-010 산출 방식)
    Brier      예측 확률과 실제(0/1)의 평균 제곱 오차
    보정 기울기 1에 가까울수록 좋다. 1보다 작으면 예측이 양 극단으로 과하게 퍼졌다는 뜻이다
    평균 차이   예측 평균 − 실제 발생률 (%p)

주의
    - 홀드아웃은 쓰지 않는다 (DR-019). 채택하려면 새 검증 자료가 필요하다 (DR-026).
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.calibration_compare
"""

from __future__ import annotations

import warnings

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold

from ai_worker.risk_model.algo_compare import load
from ai_worker.risk_model.lag_validation import ece10, make_model, paired_bootstrap

REPEATS = 5
K = 5
INNER_K = 5
NAMES = {"none": "보정 없음 (현재)", "sigmoid": "Platt 보정", "isotonic": "등위 회귀 보정"}


def estimator(method: str, seed: int):
    if method == "none":
        return make_model()
    inner = StratifiedKFold(INNER_K, shuffle=True, random_state=1000 + seed)
    return CalibratedClassifierCV(make_model(), method=method, cv=inner)


def oof(method: str, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += estimator(method, seed).fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return total / REPEATS


def slope(y: np.ndarray, p: np.ndarray) -> float:
    """보정 기울기: 실제 발생을 예측 로짓으로 회귀한 계수."""
    q = np.clip(p, 1e-6, 1 - 1e-6)
    logit = np.log(q / (1 - q)).reshape(-1, 1)
    return float(LogisticRegression(C=1e6, max_iter=5000).fit(logit, y).coef_[0, 0])


def run(model: str, title: str) -> None:
    x, y, _ = load(model)
    print(f"\n=== {title} — 학습 세트 n={len(y)}, 발생 {int(y.sum())}건, {K}겹×{REPEATS}회 ===")
    print("| 방법 | AUROC | Brier | ECE(%) | 보정 기울기 | 평균 차이(%p) | ECE 차이 (95% 구간) |")
    print("|---|---|---|---|---|---|---|")
    base = oof("none", x, y)
    for method, name in NAMES.items():
        p = base if method == "none" else oof(method, x, y)
        d_ece = "—" if method == "none" else paired_bootstrap(y, base, p)[1]
        print(
            f"| {name} | {roc_auc_score(y, p):.3f} | {brier_score_loss(y, p):.4f} | {ece10(y, p):.2f} | "
            f"{slope(y, p):.2f} | {(p.mean() - y.mean()) * 100:+.1f} | {d_ece} |"
        )


def main() -> None:
    warnings.filterwarnings("ignore")
    run("m1", "모델 1 (5년)")
    run("m2", "모델 2 (3년)")


if __name__ == "__main__":
    main()
