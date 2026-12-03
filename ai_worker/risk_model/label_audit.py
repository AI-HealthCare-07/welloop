"""모델 1 라벨·코호트 감사 — 발생 정의와 탈락이 결과를 만들고 있지 않은가 (탐색, 모델 불변).

배경
    모델 2에서 출발 회차에 따라 발생자만 남는 선택 편향을 뒤늦게 찾았다(모델 고도화 탐색 결과 5절).
    같은 종류의 문제가 모델 1에도 있는지 코호트·라벨 쪽에서 점검한다.

점검 (학습 세트. 4번만 분할 전 코호트의 인원·기저 특성 집계)
    1. 발생의 구성: LDL 160 이상으로 잡힌 발생 vs 지질강하제 복용 시작으로만 잡힌 발생
    2. 약 복용으로만 잡힌 발생자의 기저 LDL — LDL이 낮은데 약을 시작했다면 다른 이유(당뇨 등)일 수 있다
    3. 처음 발생이 확인된 회차, 5년 안 판정 가능 방문 수와 발생률
    4. 라벨 단계에서 빠진 사람(5년 추적 미충족 미발생자 등)의 기저 특성 — 남은 사람과 다른가
    5. 발생 정의를 'LDL 160 이상'만으로 좁혔을 때 변별력 (교차검증) — 결과가 약 복용 정의에 기대고 있는가

주의
    - 홀드아웃으로 모델을 적합·예측하지 않는다 (DR-019). 4번은 라벨 부여 전 단계의 기저 특성 집계다.
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.label_audit
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import build_cohort, judgeable, label, load_baseline, load_followup
from ai_worker.risk_model.lag_validation import FEATURES, SPLIT_SEED, make_model

WINDOW = 5
REPEATS = 10


def oof_auc(d: pd.DataFrame, cols: list[str]) -> float:
    x, y = d[cols].to_numpy(dtype=float), d.y.to_numpy().astype(int)
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += make_model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return roc_auc_score(y, total / REPEATS)


def main() -> None:
    warnings.filterwarnings("ignore")
    with contextlib.redirect_stdout(io.StringIO()):
        base = load_baseline()
        fu = load_followup()
        cohort = build_cohort(base, fu)
        lab = label(fu, cohort, window=WINDOW, include_med=True)
    train, _ = train_test_split(lab, test_size=0.3, stratify=lab.y, random_state=SPLIT_SEED)
    f = fu[fu.visit.between(1, WINDOW) & fu.SWANID.isin(train.index)]
    g = f.groupby("SWANID")
    hi = g.apply(lambda v: bool((v.ldl >= 160).any())).reindex(train.index).fillna(False)
    med = g.apply(lambda v: bool(v.med.any())).reindex(train.index).fillna(False)
    ev = train.y.to_numpy()
    n_ev = int(ev.sum())
    print(f"=== 모델 1 학습 세트 n={len(train)}, 발생 {n_ev}건 ({ev.mean() * 100:.1f}%) ===")

    print("\n1. 발생의 구성")
    both, only_hi, only_med = hi & med, hi & ~med, ~hi & med
    for name, m in (
        ("LDL 160 이상만", only_hi),
        ("LDL 160 이상 + 약 복용", both),
        ("약 복용만 (LDL 160 이상 기록 없음)", only_med),
    ):
        print(f"  {name}: {int(m.sum())}건 ({m.sum() / n_ev * 100:.0f}%)")

    print("\n2. 발생 유형별 기저 LDL (mg/dL)")
    print("| 유형 | 인원 | 평균 | 중앙값 | 130 미만 비율 |")
    print("|---|---|---|---|---|")
    for name, m in (("미발생", ~train.y), ("LDL 160 이상으로 발생", hi), ("약 복용만으로 발생", only_med)):
        s = train.LDLRESU0[m.to_numpy() if hasattr(m, "to_numpy") else m]
        print(f"| {name} | {len(s)} | {s.mean():.0f} | {s.median():.0f} | {(s < 130).mean() * 100:.0f}% |")

    print("\n3-1. 처음 발생이 확인된 회차")
    pos = f[(f.ldl >= 160) | f.med].groupby("SWANID").visit.min().reindex(train.index[train.y])
    print("  " + ", ".join(f"V{int(v)} {int(n)}건" for v, n in pos.value_counts().sort_index().items()))
    print("3-2. 5년 안 판정 가능 방문 수별 발생률 (방문이 많을수록 발생이 잡히기 쉬운가)")
    nvis = f[judgeable(f)].groupby("SWANID").visit.nunique().reindex(train.index).fillna(0).astype(int)
    print("| 판정 가능 방문 수 | 인원 | 발생 | 발생률 |")
    print("|---|---|---|---|")
    for k, grp in train.groupby(nvis):
        print(f"| {k}회 | {len(grp)} | {int(grp.y.sum())} | {grp.y.mean() * 100:.0f}% |")

    print(
        f"\n4. 라벨 단계에서 빠진 사람 (분할 전 코호트 {len(cohort)}명 → 라벨 부여 {len(lab)}명, 제외 {len(cohort) - len(lab)}명)"
    )
    out = cohort[~cohort.index.isin(lab.index)]
    print("| 집단 | 인원 | 나이 | 기저 LDL | 허리둘레 | 수축기 혈압 | 현재 흡연 |")
    print("|---|---|---|---|---|---|---|")
    for name, d in (("라벨 부여 (남은 사람)", lab), ("제외 (5년 판정 근거 없음)", out)):
        print(
            f"| {name} | {len(d)} | {d.AGE0.mean():.1f} | {d.LDLRESU0.mean():.0f} | {d.WAIST0.mean():.1f} | "
            f"{d.sbp.mean():.0f} | {d.smoke_now.mean() * 100:.0f}% |"
        )
    print(
        f"  제외자 중 기저 LDL 130 이상: {(out.LDLRESU0 >= 130).mean() * 100:.0f}% (남은 사람 {(lab.LDLRESU0 >= 130).mean() * 100:.0f}%)"
    )

    print("\n5. 발생 정의를 바꿨을 때 변별력 (학습 세트, 5겹×10회)")
    print("| 발생 정의 | 인원 | 발생 | AUROC 8변수 | AUROC LDL 단독 |")
    print("|---|---|---|---|---|")
    print(
        f"| LDL 160 이상 또는 약 복용 (현재) | {len(train)} | {n_ev} | {oof_auc(train, FEATURES):.3f} | {oof_auc(train, ['LDLRESU0']):.3f} |"
    )
    with contextlib.redirect_stdout(io.StringIO()):
        lab2 = label(fu, cohort, window=WINDOW, include_med=False)
    t2 = lab2[lab2.index.isin(train.index)]
    print(
        f"| LDL 160 이상만 | {len(t2)} | {int(t2.y.sum())} | {oof_auc(t2, FEATURES):.3f} | {oof_auc(t2, ['LDLRESU0']):.3f} |"
    )
    t3 = train[~only_med.to_numpy()]
    print(
        f"| 현재 정의에서 '약 복용만' 발생자 제외 | {len(t3)} | {int(t3.y.sum())} | {oof_auc(t3, FEATURES):.3f} | {oof_auc(t3, ['LDLRESU0']):.3f} |"
    )


if __name__ == "__main__":
    main()
