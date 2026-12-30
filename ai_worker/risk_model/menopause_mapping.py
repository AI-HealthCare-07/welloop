"""TBD-010 폐경 단계 문항 ↔ SWAN STATUS 정합성 점검 — 집계 수치 (탐색, 모델 불변).

목적
    서비스 문항(Q0~Q3)이 SWAN 폐경 단계(STATUS) 산출 기준과 어디서 어긋나는지 숫자로 확인한다.
    1. 모델 2 코호트의 출발 단계 구성: 이행기 후기(STATUS 3) / 자연 폐경(2) / 양측 난소 절제 후 폐경(1, BSO).
       서비스 Q0는 난소 절제를 '해당 있음'으로 보아 C 분기로 보내므로, BSO 출발자가 학습에 얼마나 있는지 센다.
    2. 모델 1의 이행기 초기 여부(peri) 오분류 영향: 서비스에서 검사 당시 폐경 전/이행기 초기를 구분하지 못해
       현재 응답(Q2)으로 대신할 경우를 가정해, peri를 0↔1로 뒤집었을 때 예측 변화(학습 세트, 입력 완비자)를 본다.
    3. 모델 2에 단계 진입 '전' LDL 검사값이 들어가면 어떻게 되는가 (Q3 필요성, PR #82 리뷰).
       학습 세트 여성의 출발(진입) 방문 LDL·나이를 직전 지질 검사 방문의 값으로 바꿔 넣고,
       교차검증 예측의 변별력·예측 평균 변화를 본다.

    2·3은 민감도 분석이다. 대체 입력의 예측 성능을 새 자료로 검증한 것이 아니다.

주의
    - 집계 수치만 출력한다 (DR-015·DR-016). 모델 2 홀드아웃 구성은 인원만 세고 예측은 하지 않는다.
    - SWAN STATUS 정의는 ICPSR 코드북 원문(예: 29221 Follow-Up 01 Additional Measures)을 따른다.

실행
    uv run python -m ai_worker.risk_model.menopause_mapping
"""

from __future__ import annotations

import contextlib
import io

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import load_baseline
from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import load_train, make_model
from ai_worker.risk_model.model2_cohort import LATE_PERI, POST, index_cohort
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

NAMES = {1: "양측 난소 절제 후 폐경(BSO)", 2: "자연 폐경", 3: "이행기 후기"}


def model2_entry_status() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        d, visits = build()
        late = index_cohort(visits, LATE_PERI, "이행기 후기")
        post = index_cohort(visits, POST, "폐경 후")
    both = pd.concat([late, post]).reset_index().sort_values(["SWANID", "visit"])
    first = both.drop_duplicates("SWANID", keep="first").set_index("SWANID")
    status = first.status.reindex(d.index)
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
    print("=== 모델 2 코호트의 출발 단계 구성 ===")
    for label, idx in [("전체", d.index), ("학습 세트", train.index), ("홀드아웃(인원만)", hold.index)]:
        s = status.reindex(idx)
        parts = ", ".join(f"{NAMES[k]} {int((s == k).sum())}명" for k in (3, 2, 1))
        print(f"  {label} n={len(idx)}: {parts}, 미상 {int(s.isna().sum())}명")
    bso = train.index[status.reindex(train.index) == 1]
    if len(bso):
        print(f"  학습 세트 BSO 출발자 발생: {int(train.y.reindex(bso).sum())}/{len(bso)}건")


def model1_peri_flip() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        train = load_train()
    x, y = train[M1_FEATURES].to_numpy(dtype=float), train.y.to_numpy().astype(int)
    model = make_model().fit(x, y)
    ok = ~np.isnan(x).any(axis=1)
    j = M1_FEATURES.index("peri")
    print("\n=== 모델 1: 이행기 초기 여부(peri)를 반대로 넣었을 때 예측 변화 (학습 세트, 입력 완비자) ===")
    for v, label in [(0, "폐경 전(0)인 사람을 이행기 초기(1)로"), (1, "이행기 초기(1)인 사람을 폐경 전(0)으로")]:
        base = x[ok & (x[:, j] == v)]
        new = base.copy()
        new[:, j] = 1 - v
        d = (model.predict_proba(new)[:, 1] - model.predict_proba(base)[:, 1]) * 100
        q = np.percentile(d, [25, 50, 75])
        print(
            f"  {label}: n={len(base)}, 예측 변화 중앙값 {q[1]:+.1f}%p (사분위 {q[0]:+.1f}~{q[2]:+.1f}), "
            f"|변화| ≥5%p {(np.abs(d) >= 5).mean() * 100:.1f}%"
        )


def model2_preentry_ldl() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        d, visits = build()
        base = load_baseline()
    train, _ = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
    allv = pd.concat(visits).reset_index()[["SWANID", "visit", "ldl", "age0"]]
    v0 = pd.DataFrame({"SWANID": base.index, "visit": 0, "ldl": base.LDLRESU0.to_numpy(), "age0": base.AGE0.to_numpy()})
    hist = pd.concat([v0, allv], ignore_index=True)
    hist = hist[hist.ldl.notna() & hist.age0.notna()].join(train.visit.rename("start"), on="SWANID", how="inner")
    prev = hist[hist.visit < hist.start].sort_values("visit").groupby("SWANID").last()
    t = train.join(prev[["ldl", "age0"]].rename(columns={"ldl": "prev_ldl", "age0": "prev_age"}))
    t["gap"] = t.AGE0 - t.prev_age
    has = t.prev_ldl.notna().to_numpy()

    x, y = t[M2_FEATURES].to_numpy(dtype=float), t.y.to_numpy().astype(int)
    alt = x.copy()
    alt[:, M2_FEATURES.index("LDLRESU0")] = np.where(has, t.prev_ldl, x[:, M2_FEATURES.index("LDLRESU0")])
    alt[:, M2_FEATURES.index("AGE0")] = np.where(has, t.prev_age, x[:, M2_FEATURES.index("AGE0")])
    p_true, p_alt = np.zeros(len(y)), np.zeros(len(y))
    for seed in range(10):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y):
            m = make_model().fit(x[fit_idx], y[fit_idx])
            p_true[test_idx] += m.predict_proba(x[test_idx])[:, 1]
            p_alt[test_idx] += m.predict_proba(alt[test_idx])[:, 1]
    p_true, p_alt = p_true / 10, p_alt / 10

    print("\n=== 모델 2: 진입 전 LDL 검사값을 넣었을 때 (학습 세트, 5겹×10회, 학습은 진입 시점 값으로) ===")
    g = t.gap[has]
    print(
        f"  직전 지질 검사가 있는 사람 {int(has.sum())}/{len(t)}명, 진입까지 간격 중앙값 {g.median():.1f}년 "
        f"(사분위 {g.quantile(0.25):.1f}~{g.quantile(0.75):.1f}), 1.5년 이하 {int((g <= 1.5).sum())}명"
    )
    print(f"  LDL 차이(진입 − 직전) 중앙값 {(t.LDLRESU0 - t.prev_ldl)[has].median():+.0f} mg/dL")
    print(
        "| 대상 | 인원 (발생) | AUROC 진입 시점 값 | AUROC 진입 전 값 | 예측 평균 변화 | 개인 변화 중앙값 (사분위) | 5%p 이상 변화 |"
    )
    print("|---|---|---|---|---|---|---|")
    for name, m in (("직전 검사 있음", has), ("간격 1.5년 이하", has & (t.gap <= 1.5).to_numpy())):
        yy, a, b = y[m], p_true[m], p_alt[m]
        dd = (b - a) * 100
        q = np.percentile(dd, [25, 50, 75])
        print(
            f"| {name} | {m.sum()} ({int(yy.sum())}) | {roc_auc_score(yy, a):.3f} | {roc_auc_score(yy, b):.3f} | "
            f"{dd.mean():+.1f}%p | {q[1]:+.1f}%p ({q[0]:+.1f}~{q[2]:+.1f}) | {(np.abs(dd) >= 5).mean() * 100:.0f}% |"
        )


def main() -> None:
    model2_entry_status()
    model1_peri_flip()
    model2_preentry_ldl()


if __name__ == "__main__":
    main()
