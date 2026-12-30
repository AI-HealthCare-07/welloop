"""LDL-C 측정 방법 차이 점검 — 직접 측정값 vs Friedewald 계산값 (TBD-005, DR-022, 탐색, 모델 불변).

배경
    SWAN 학습 LDL은 Friedewald 계산값이다(TC − HDL − TG/5). 서비스 사용자의 검진 결과지에는
    직접 측정값이 들어올 수 있고, 사용자에게 측정 방법을 묻지 않는다(DR-022).
    국건영 2022~2024년은 같은 사람에게 직접 측정 LDL과 계산에 필요한 TC·HDL·TG가 함께 있어
    두 방식의 차이를 같은 사람 안에서 잴 수 있다.

점검
    1. 두 값의 차이 (직접 − 계산): 평균, 중앙값, 일치 한계(평균 ± 1.96 SD), 중성지방 구간별
    2. 적용 조건 경계(LDL 160) 재분류: 계산값으로는 160 미만인데 직접값으로는 160 이상인 사람, 그 반대
    3. 모델 1·2 예측 변화: SWAN 학습 세트로 적합한 모델에 국건영 여성의 입력을 넣고 LDL만 바꿔 예측 차이를 본다.
       증상·폐경 단계는 국건영에 없어 학습 세트 중위수로 채운다(korea_check.py와 같은 방식).

주의
    - 국건영 대상은 만 40~59세 여성, 중성지방 400 미만(Friedewald 적용 가능), 지질강하제 비복용자다.
    - 3은 측정 방법만 바꿨을 때 예측이 얼마나 움직이는지 보는 민감도 분석이며 성능 검증이 아니다.
    - 홀드아웃은 쓰지 않는다 (DR-019). 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.ldl_method
"""

from __future__ import annotations

import contextlib
import glob
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.korea_check import COLS, KNHANES_DIR, apply_model
from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import load_train
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

YEARS = [22, 23, 24]  # 직접 측정 LDL이 전원에게 있는 연도
TG_BINS = [(0, 150, "150 미만"), (150, 200, "150~199"), (200, 400, "200~399")]
MODELS = {"모델 1 (42~52세)": (42, 52), "모델 2 (44~56세)": (44, 56)}


def load() -> pd.DataFrame:
    frames = []
    for y in YEARS:
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df.assign(year=y))
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(40, 59) & (d.di2_2 != 1)]  # 여성, 40~59세, 지질강하제 매일 복용 제외
    d = d[d.he_ldl_drct.notna() & d.he_chol.notna() & d.he_hdl_st2.notna() & d.he_tg.notna() & (d.he_tg < 400)].copy()
    d["direct"] = d.he_ldl_drct
    d["fried"] = d.he_chol - d.he_hdl_st2 - d.he_tg / 5
    d["diff"] = d.direct - d.fried
    return d


def agreement(d: pd.DataFrame) -> None:
    print(f"=== 1. 직접 측정 − Friedewald 계산 (국건영 2022~2024 여성 40~59세, n={len(d)}) ===")
    print("| 중성지방 | 인원 | 평균 차이 | 중앙값 | 일치 한계 (평균 ± 1.96 SD) | 직접값이 더 높은 비율 |")
    print("|---|---|---|---|---|---|")
    for lo, hi, name in [(0, 400, "전체")] + TG_BINS:
        s = d[(d.he_tg >= lo) & (d.he_tg < hi)]["diff"]
        m, sd = s.mean(), s.std()
        print(
            f"| {name} | {len(s)} | {m:+.1f} | {s.median():+.1f} | {m - 1.96 * sd:+.1f} ~ {m + 1.96 * sd:+.1f} | "
            f"{(s > 0).mean() * 100:.0f}% |"
        )


def reclassify(d: pd.DataFrame) -> None:
    print("\n=== 2. 적용 조건 경계 재분류 ===")
    print(
        "| 경계 | 계산값 기준 해당 | 직접값 기준 해당 | 계산 < 경계 ≤ 직접 | 직접 < 경계 ≤ 계산 | 판정이 바뀌는 비율 |"
    )
    print("|---|---|---|---|---|---|")
    for cut in (160, 190):
        up = ((d.fried < cut) & (d.direct >= cut)).sum()
        down = ((d.direct < cut) & (d.fried >= cut)).sum()
        print(
            f"| LDL {cut} 이상 | {int((d.fried >= cut).sum())} | {int((d.direct >= cut).sum())} | {int(up)} | "
            f"{int(down)} | {(up + down) / len(d) * 100:.1f}% |"
        )


def prediction_shift(d: pd.DataFrame) -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        t1 = load_train()
        d2, _ = build()
    t2, _ = train_test_split(d2, test_size=0.3, stratify=d2.y, random_state=M2_SPLIT_SEED)
    print("\n=== 3. 모델 예측 변화 (LDL만 직접값 ↔ 계산값으로 바꿈, 둘 다 25~160 미만이고 다른 입력이 있는 사람) ===")
    print("| 모델 | 인원 | 예측 평균 (계산값) | 예측 평균 (직접값) | 개인 변화 중앙값 (사분위) | 5%p 이상 변화 |")
    print("|---|---|---|---|---|---|")
    for (name, (lo, hi)), (train, feats) in zip(MODELS.items(), [(t1, M1_FEATURES), (t2, M2_FEATURES)], strict=True):
        k = d[d.age.between(lo, hi) & d.he_wc.notna() & d.he_sbp.notna()]
        k = k[k.direct.between(25, 159.99) & k.fried.between(25, 159.99)]
        if "smoke_now" in feats:
            k = k[k.sm_presnt.notna()]
        p_f = apply_model(train, feats, k.assign(ldl=k.fried))
        p_d = apply_model(train, feats, k.assign(ldl=k.direct))
        dd = (p_d - p_f) * 100
        q = np.percentile(dd, [25, 50, 75])
        print(
            f"| {name} | {len(k)} | {p_f.mean() * 100:.1f}% | {p_d.mean() * 100:.1f}% | "
            f"{q[1]:+.1f}%p ({q[0]:+.1f}~{q[2]:+.1f}) | {(np.abs(dd) >= 5).mean() * 100:.0f}% |"
        )


def main() -> None:
    warnings.filterwarnings("ignore")
    d = load()
    agreement(d)
    reclassify(d)
    prediction_shift(d)


if __name__ == "__main__":
    main()
