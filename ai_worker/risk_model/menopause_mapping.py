"""TBD-010 폐경 단계 문항 ↔ SWAN STATUS 정합성 점검 — 집계 수치 (탐색, 모델 불변).

목적
    서비스 문항(Q0~Q3)이 SWAN 폐경 단계(STATUS) 산출 기준과 어디서 어긋나는지 숫자로 확인한다.
    1. 모델 2 코호트의 출발 단계 구성: 이행기 후기(STATUS 3) / 자연 폐경(2) / 양측 난소 절제 후 폐경(1, BSO).
       서비스 Q0는 난소 절제를 '해당 있음'으로 보아 C 분기로 보내므로, BSO 출발자가 학습에 얼마나 있는지 센다.
    2. 모델 1의 이행기 초기 여부(peri) 오분류 영향: 서비스에서 검사 당시 폐경 전/이행기 초기를 구분하지 못해
       현재 응답(Q2)으로 대신할 경우를 가정해, peri를 0↔1로 뒤집었을 때 예측 변화(학습 세트, 입력 완비자)를 본다.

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
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import load_train, make_model
from ai_worker.risk_model.model2_cohort import LATE_PERI, POST, index_cohort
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


def main() -> None:
    model2_entry_status()
    model1_peri_flip()


if __name__ == "__main__":
    main()
