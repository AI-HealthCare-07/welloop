"""모델 2 출발 회차 점검 — 늦게 출발한 여성은 발생자만 남는가 (탐색, 모델 불변).

배경
    SWAN의 지질 검사는 V7에서 끝난다. 모델 2는 출발 방문이 V1~V7로 흩어져 있고,
    '발생 없음'은 출발 후 3년 뒤까지 판정 가능한 방문이 있어야 인정된다.
    그래서 늦게 출발한 여성은 발생자만 코호트에 남을 수 있다 (설계 v0.7·홀드아웃 결과의 '선택 편향 가능성').
    이 스크립트는 그 크기를 학습 세트에서 센다.

점검
    1. 출발 회차별 인원과 발생
    2. V4 이하 출발자만 봤을 때의 발생률과 변별력 (현재 모델의 교차검증 예측을 그대로 평가 / V4 이하만으로 다시 학습)
    3. 현재 방식 모델의 예측 평균과 V4 이하 출발자의 실제 발생률 차이
    4. 홀드아웃 137명의 출발 회차 구성 — 인원과 발생만 센다. 모델 적합·예측은 하지 않는다 (PR #83 리뷰)

주의
    - 홀드아웃으로 모델을 적합하거나 예측하지 않는다 (DR-019). 4번은 구성 집계만 한다. 모델은 바꾸지 않는다. 코호트를 바꾸려면 새 검증 자료가 필요하다 (DR-026).
    - V4 출발자도 3년을 조금 못 채운 미발생자가 빠질 수 있어 V4 이하가 편향이 전혀 없는 기준은 아니다.
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.model2_late_start
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.lag_validation import ece10, make_model
from ai_worker.risk_model.model2_model import FINAL, SPLIT_SEED, build

REPEATS = 10
K = 5
N_BOOT = 2000
BOOT_SEED = 20261203
EARLY = 4  # 이 회차 이하 출발자는 3년 뒤(V7 이하)에 지질 검사가 있다


def oof(t: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    x, y = t[FINAL].to_numpy(dtype=float), t.y.to_numpy().astype(int)
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += make_model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return total / REPEATS, y


def auc_ci(y: np.ndarray, p: np.ndarray) -> str:
    rng = np.random.default_rng(BOOT_SEED)
    vals = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() != y[idx].max():
            vals.append(roc_auc_score(y[idx], p[idx]))
    return f"{roc_auc_score(y, p):.3f} ({np.percentile(vals, 2.5):.3f}~{np.percentile(vals, 97.5):.3f})"


def main() -> None:
    warnings.filterwarnings("ignore")
    with contextlib.redirect_stdout(io.StringIO()):
        d, _ = build()
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    y_all = train.y.to_numpy().astype(int)
    print(f"=== 모델 2 학습 세트 n={len(train)}, 발생 {int(y_all.sum())}건 ({y_all.mean() * 100:.1f}%) ===")

    print("\n1. 출발 회차별 인원과 발생")
    print("| 출발 회차 | 인원 | 발생 | 발생률 |")
    print("|---|---|---|---|")
    for v, g in train.groupby("visit"):
        print(f"| V{int(v)} | {len(g)} | {int(g.y.sum())} | {g.y.mean() * 100:.0f}% |")
    early = (train.visit <= EARLY).to_numpy()
    for name, m in ((f"V{EARLY} 이하", early), (f"V{EARLY + 1} 이상", ~early)):
        print(f"| {name} 합계 | {int(m.sum())} | {int(y_all[m].sum())} | {y_all[m].mean() * 100:.1f}% |")

    p_all, _ = oof(train)
    p_early, y_early = oof(train[early])
    print(f"\n2. 변별력 ({K}겹×{REPEATS}회, AUROC와 95% 구간)")
    print("| 학습 | 평가 | 인원 (발생) | AUROC | ECE(%) |")
    print("|---|---|---|---|---|")
    print(
        f"| 전체 (현재 방식) | 전체 | {len(y_all)} ({int(y_all.sum())}) | {auc_ci(y_all, p_all)} | {ece10(y_all, p_all):.2f} |"
    )
    ye, pe = y_all[early], p_all[early]
    print(
        f"| 전체 (현재 방식) | V{EARLY} 이하 출발자 | {len(ye)} ({int(ye.sum())}) | {auc_ci(ye, pe)} | {ece10(ye, pe):.2f} |"
    )
    n, ev = len(y_early), int(y_early.sum())
    print(
        f"| V{EARLY} 이하 출발자 | V{EARLY} 이하 출발자 | {n} ({ev}) | {auc_ci(y_early, p_early)} | {ece10(y_early, p_early):.2f} |"
    )

    print(f"\n3. V{EARLY} 이하 출발자 {len(ye)}명에서 예측 평균과 실제 발생률")
    print(f"  실제 발생률 {ye.mean() * 100:.1f}%")
    print(f"  현재 방식(전체로 학습) 예측 평균 {pe.mean() * 100:.1f}% → 차이 {(pe.mean() - ye.mean()) * 100:+.1f}%p")
    print(
        f"  V{EARLY} 이하만으로 학습한 예측 평균 {p_early.mean() * 100:.1f}% → 차이 {(p_early.mean() - y_early.mean()) * 100:+.1f}%p"
    )
    late = train[~early]
    print(
        f"\n참고: 출발 시점 평균 — V{EARLY} 이하 나이 {train[early].AGE0.mean():.1f}세·LDL {train[early].LDLRESU0.mean():.0f}, "
        f"V{EARLY + 1} 이상 나이 {late.AGE0.mean():.1f}세·LDL {late.LDLRESU0.mean():.0f}"
    )

    print(f"\n4. 홀드아웃 n={len(hold)}의 출발 회차 구성 (집계만, 예측 없음)")
    print("| 출발 회차 | 인원 | 발생 | 발생률 |")
    print("|---|---|---|---|")
    for v, g in hold.groupby("visit"):
        print(f"| V{int(v)} | {len(g)} | {int(g.y.sum())} | {g.y.mean() * 100:.0f}% |")
    h_early = hold.visit <= EARLY
    for name, m in ((f"V{EARLY} 이하", h_early), (f"V{EARLY + 1} 이상", ~h_early)):
        g = hold[m]
        print(f"| {name} 합계 | {len(g)} | {int(g.y.sum())} | {g.y.mean() * 100:.1f}% |")
    late_ev = int(hold[~h_early].y.sum())
    print(
        f"  홀드아웃 발생 {int(hold.y.sum())}건 중 V{EARLY + 1} 이상 출발자 {late_ev}건 ({late_ev / hold.y.sum() * 100:.0f}%)"
    )


if __name__ == "__main__":
    main()
