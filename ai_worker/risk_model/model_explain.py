"""모델 1·2 변수별 영향 크기와 가정혈압 대체 민감도 — 학습 세트에 적합한 현재 모델 기준 (탐색 분석).

목적
    1. 변수별 영향 크기: 단위당 오즈비(95% CI, 부트스트랩)와 "입력이 바뀌면 예측이 얼마나 바뀌는가"(what-if).
       인과 효과가 아니다. 모델 안에서 다른 입력을 고정하고 한 입력만 바꿨을 때의 예측 차이다.
    2. 가정혈압 대체 민감도: 수축기 혈압이 진료실 측정보다 낮게 들어오면(가정혈압 가정) 예측이 얼마나 바뀌는가.
       실제 가정혈압 자료로 검증한 것이 아니라, 가정한 차이(−5·−10mmHg)를 넣어 본 민감도 분석이다.

고정 내용
    - 모델: 현재 서비스 모델과 같은 파이프라인(중위수 대치 → 표준화 → 로지스틱).
      모델 1은 학습 세트 1,441명(C3 8변수), 모델 2는 학습 세트 318명(FINAL 6변수)에 적합. 홀드아웃 미사용.
    - 오즈비 단위: 나이 5세, 허리둘레 5cm, 수축기 혈압 10mmHg, LDL 10mg/dL, 증상 빈도 1단계, 이행기 초기·흡연 예/아니오.
    - 오즈비 CI: 학습 세트 부트스트랩 1,000회 재적합의 2.5·97.5 백분위(시드 20261202).
    - what-if: 입력이 모두 있는 학습 세트 사람에게 한 입력만 바꿔 예측 차이(%p)의 중앙값·사분위·|차이| ≥5%p 비율을 낸다.
      ±5%p 기준은 v0.6 입력 정책 분석과 같다. 바꾼 값이 학습 범위(학습 세트 최소~최대, DR-014·029)를 벗어나면
      서비스에서는 C 분기라 예측하지 않으므로, 그 인원은 따로 세고 예측 변화 통계에서 뺀다(PR #79 리뷰).

주의
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - 학습 세트 안에서 계산한 예측이라 성능 평가가 아니다.

실행
    uv run python -m ai_worker.risk_model.model_explain
"""

from __future__ import annotations

import contextlib
import io

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import load_train, make_model
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

BOOT_SEED = 20261202
N_BOOT = 1000
UNITS = {
    "AGE0": (5, "나이 +5세"),
    "WAIST0": (5, "허리둘레 +5cm"),
    "peri": (1, "이행기 초기 (예 vs 아니오)"),
    "HOTFLAS0": (1, "안면홍조 빈도 +1단계"),
    "NITESWE0": (1, "야간발한 빈도 +1단계"),
    "smoke_now": (1, "현재 흡연 (예 vs 아니오)"),
    "sbp": (10, "수축기 혈압 +10mmHg"),
    "LDLRESU0": (10, "LDL +10mg/dL"),
}


def load(model: str) -> tuple[pd.DataFrame, list[str]]:
    with contextlib.redirect_stdout(io.StringIO()):
        if model == "m1":
            return load_train(), M1_FEATURES
        d, _ = build()
        train, _ = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
        return train, M2_FEATURES


def per_unit_log_or(fitted, feats: list[str]) -> np.ndarray:
    scale = fitted.named_steps["standardscaler"].scale_
    coef = fitted.named_steps["logisticregression"].coef_[0]
    return np.array([coef[i] / scale[i] * UNITS[f][0] for i, f in enumerate(feats)])


def odds_ratios(train: pd.DataFrame, feats: list[str]) -> None:
    x, y = train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int)
    point = per_unit_log_or(make_model().fit(x, y), feats)
    rng = np.random.default_rng(BOOT_SEED)
    boots = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        boots.append(per_unit_log_or(make_model().fit(x[idx], y[idx]), feats))
    lo, hi = np.percentile(np.array(boots), [2.5, 97.5], axis=0)
    print("  변수 (단위) | 오즈비 | 95% CI")
    for i, f in enumerate(feats):
        print(f"    {UNITS[f][1]} | {np.exp(point[i]):.2f} | {np.exp(lo[i]):.2f}–{np.exp(hi[i]):.2f}")


def what_if(train: pd.DataFrame, feats: list[str], label: str, col: str, delta: float, mask=None) -> None:
    x, y = train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int)
    fitted = make_model().fit(x, y)
    ok = ~np.isnan(x).any(axis=1)
    if mask is not None:
        ok &= mask
    base = x[ok]
    new = base.copy()
    j = feats.index(col)
    new[:, j] += delta
    lo, hi = np.nanmin(x[:, j]), np.nanmax(x[:, j])
    inside = (new[:, j] >= lo) & (new[:, j] <= hi)
    p0, p1 = fitted.predict_proba(base[inside])[:, 1], fitted.predict_proba(new[inside])[:, 1]
    d = (p1 - p0) * 100
    q = np.percentile(d, [25, 50, 75])
    big = (np.abs(d) >= 5).mean() * 100
    out = int((~inside).sum())
    print(
        f"    {label}: n={ok.sum()} 중 바꾼 값이 학습 범위({lo:g}~{hi:g}) 밖 {out}명({out / ok.sum() * 100:.1f}%, C 분기) 제외 → "
        f"n={inside.sum()}, 예측 변화 중앙값 {q[1]:+.1f}%p (사분위 {q[0]:+.1f}~{q[2]:+.1f}), |변화| ≥5%p {big:.1f}%"
    )


def baseline_pred(train: pd.DataFrame, feats: list[str]) -> None:
    x, y = train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int)
    p = make_model().fit(x, y).predict_proba(x[~np.isnan(x).any(axis=1)])[:, 1] * 100
    q = np.percentile(p, [25, 50, 75])
    print(f"  학습 세트 예측 확률(입력 완비자): 중앙값 {q[1]:.1f}% (사분위 {q[0]:.1f}~{q[2]:.1f}%)")


def main() -> None:
    for model, title in [("m1", "모델 1 (5년, C3 8변수)"), ("m2", "모델 2 (3년, 6변수)")]:
        train, feats = load(model)
        print(f"\n=== {title}: 학습 세트 n={len(train)}, 발생 {int(train.y.sum())} ===")
        baseline_pred(train, feats)
        print("\n[1] 단위당 오즈비 (다른 입력 고정)")
        odds_ratios(train, feats)
        print("\n[2] what-if: 한 입력만 바꿨을 때 예측 변화")
        what_if(train, feats, "허리둘레 −5cm", "WAIST0", -5)
        what_if(train, feats, "LDL −10mg/dL", "LDLRESU0", -10)
        what_if(train, feats, "LDL −20mg/dL", "LDLRESU0", -20)
        if "smoke_now" in feats:
            smokers = (train["smoke_now"] == 1).to_numpy()
            what_if(train, feats, "흡연자가 금연 (흡연 1→0)", "smoke_now", -1, smokers)
        print("\n[3] 가정혈압 대체 민감도: 수축기 혈압을 일부러 −5·−10mmHg 낮춘 조건 (실제 측정 출처 비교 아님)")
        what_if(train, feats, "수축기 혈압 −5mmHg", "sbp", -5)
        what_if(train, feats, "수축기 혈압 −10mmHg", "sbp", -10)


if __name__ == "__main__":
    main()
