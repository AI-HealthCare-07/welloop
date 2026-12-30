"""모델 입력 기준 근거 분석 — 허용 기간, 결측 영향, 변수 범위 (설계 v0.6).

배경
    요구사항 v3.0의 TBD-005 잔여분(허리둘레·혈압 최근 실측값 허용 기간, 변수별 필수 여부와 결측 처리,
    입력 허용 범위)을 정하기 위한 근거를 학습 세트에서 낸다.

분석
    1. 변수별 분포와 결측 — 입력 허용 범위 기준안의 근거
    2. 결측 없는 사람만의 성능 — 학습(중위수 대치)과 서비스(예측 보류)의 차이 점검
    3. 변수 하나가 없을 때(학습 폴드 중위수로 대치)의 성능·개인별 예측 변화 — 필수 여부 근거
    4. 같은 사람의 허리둘레·혈압이 1·2년 뒤 얼마나 달라지는지
    5. 허리둘레·혈압만 1·2년 뒤 값으로 바꿨을 때의 성능·개인별 예측 변화 — 허용 기간 근거
       (뒤 방문 값이 둘 다 있는 사람만 비교한다. 대치값이 섞이지 않게 하기 위함)
       한 변수씩 따로 바꾼 결과도 낸다 (변수별 허용 기간 검토). 모두 'LDL 검사 이후' 측정값이다.
    6. 나이 — 연령대별 발생률, 나이 1세 차이의 예측 영향, 학습 범위 밖 사용자 규모(국건영),
       적용 연령 확대 검증에 쓸 수 있는 SWAN 후속 방문 인원

주의
    - 홀드아웃을 쓰지 않는다 (DR-019). 학습 세트만 쓴다.
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - 등급은 쓰지 않는다 (요구사항 v3.0 TBD-009). 개인별 변화는 예측 확률의 %p 차이로만 본다.

실행
    uv run python -m ai_worker.risk_model.input_policy
"""

from __future__ import annotations

import glob

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score

from ai_worker.risk_model.eda.swan_eda import clean, sav_path
from ai_worker.risk_model.lag_validation import (
    ALIGNED,
    FEATURES,
    LATER,
    ece10,
    load_later,
    load_train,
    make_model,
    oof_predictions,
    paired_bootstrap,
    yes,
)

KNHANES_DIR = "data/raw/knhanes"
KNHANES_YEARS = [21, 22, 23, 24]

CONTINUOUS = {"AGE0": "나이(세)", "WAIST0": "허리둘레(cm)", "sbp": "수축기 혈압(mmHg)", "LDLRESU0": "LDL(mg/dL)"}
# 결측 영향을 볼 변수 — 적용 조건 판정용(나이·폐경 단계·LDL)은 대치 대상이 아니므로 제외한다
DROPPABLE = {
    "WAIST0": "허리둘레",
    "HOTFLAS0": "안면홍조",
    "NITESWE0": "야간 발한",
    "smoke_now": "현재 흡연",
    "sbp": "수축기 혈압",
}
CHANGE_LIMITS = {"WAIST0": 5, "sbp": 10}  # 개인 변화 집계 기준 (cm, mmHg)


def change_line(p_ref: np.ndarray, p_new: np.ndarray) -> str:
    diff = np.abs(p_new - p_ref) * 100
    return (
        f"개인별 |예측 변화| 평균 {diff.mean():.2f}%p, 95% 분위 {np.percentile(diff, 95):.2f}%p, "
        f"최대 {diff.max():.1f}%p, 5%p 이상 {np.mean(diff >= 5) * 100:.1f}%"
    )


def range_report(train: pd.DataFrame) -> None:
    print("\n=== 1. 변수별 분포 (학습 세트) ===")
    for col, name in CONTINUOUS.items():
        s = train[col].dropna()
        q = s.quantile([0.01, 0.05, 0.5, 0.95, 0.99])
        print(
            f"  {name:16s} n={len(s)}, 결측 {train[col].isna().sum()}, 최소 {s.min():.0f}, 1% {q[0.01]:.0f}, "
            f"5% {q[0.05]:.0f}, 중앙 {q[0.5]:.0f}, 95% {q[0.95]:.0f}, 99% {q[0.99]:.0f}, 최대 {s.max():.0f}"
        )
    for col in ["peri", "HOTFLAS0", "NITESWE0", "smoke_now"]:
        print(f"  {col:16s} 결측 {train[col].isna().sum()}")


def complete_case_report(train: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    y = train.y.to_numpy()
    p = pred[ALIGNED]
    cc = train[FEATURES].notna().all(axis=1).to_numpy()
    print("\n=== 2. 결측 없는 사람만의 성능 (학습 세트 교차검증) ===")
    print(f"  결측이 하나라도 있는 사람 {int((~cc).sum())}명 / {len(y)}명")
    for title, m in [("전체", np.ones(len(y), bool)), ("결측 없음", cc)]:
        print(
            f"  {title:8s} n={m.sum()}, 발생 {int(y[m].sum())}건, AUROC {roc_auc_score(y[m], p[m]):.3f}, "
            f"ECE {ece10(y[m], p[m]):.1f}%"
        )


def missing_report(train: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    y = train.y.to_numpy()
    print("\n=== 3. 변수 하나가 없을 때 (학습 폴드 중위수로 대치) ===")
    for col, name in DROPPABLE.items():
        new = pred[f"결측:{col}"]
        d_auc, d_ece = paired_bootstrap(y, pred[ALIGNED], new)
        print(f"  [{name}] AUROC {roc_auc_score(y, new):.3f} 차이 {d_auc}, ECE {ece10(y, new):.1f}% 차이(%p) {d_ece}")
        print(f"    {change_line(pred[ALIGNED], new)}")


def drift_report(train: pd.DataFrame, later: dict[int, pd.DataFrame]) -> None:
    print("\n=== 4. 같은 사람의 허리둘레·혈압 변화 (학습 세트) ===")
    for v in LATER:
        now = later[v].reindex(train.index)
        for col, limit in CHANGE_LIMITS.items():
            d = (now[col] - train[col]).dropna()
            print(
                f"  {v}년 뒤 {DROPPABLE[col]:6s} n={len(d)}, 평균 {d.mean():+.1f}, 절대 변화 중앙값 {d.abs().median():.1f}, "
                f"{limit} 이상 변한 비율 {np.mean(d.abs() >= limit) * 100:.0f}%"
            )


def lag_inputs(train: pd.DataFrame, later: dict[int, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    inputs = {}
    for v in LATER:
        mixed = train[FEATURES].copy()
        now = later[v].reindex(train.index)
        for col in CHANGE_LIMITS:
            mixed[col] = now[col]
        inputs[f"시차:{v}"] = mixed
        for col in CHANGE_LIMITS:
            single = train[FEATURES].copy()
            single[col] = now[col]
            inputs[f"시차:{v}:{col}"] = single
    return inputs


def lag_report(train: pd.DataFrame, later: dict[int, pd.DataFrame], pred: dict[str, np.ndarray]) -> None:
    y = train.y.to_numpy()
    print("\n=== 5. 허리둘레·혈압만 1·2년 뒤 값으로 바꿨을 때 ===")
    for v in LATER:
        now = later[v].reindex(train.index)
        m = (now[list(CHANGE_LIMITS)].notna().all(axis=1) & train[list(CHANGE_LIMITS)].notna().all(axis=1)).to_numpy()
        ref, new = pred[ALIGNED][m], pred[f"시차:{v}"][m]
        d_auc, d_ece = paired_bootstrap(y[m], ref, new)
        print(f"  {v}년 뒤 (두 값 모두 있는 n={m.sum()}, 발생 {int(y[m].sum())}건)")
        print(f"    AUROC {roc_auc_score(y[m], ref):.3f} → {roc_auc_score(y[m], new):.3f}, 차이 {d_auc}")
        print(f"    ECE   {ece10(y[m], ref):.1f}% → {ece10(y[m], new):.1f}%, 차이(%p) {d_ece}")
        print(f"    {change_line(ref, new)}")
        for col in CHANGE_LIMITS:
            m1 = (now[col].notna() & train[col].notna()).to_numpy()
            ref1, new1 = pred[ALIGNED][m1], pred[f"시차:{v}:{col}"][m1]
            d_auc1, _ = paired_bootstrap(y[m1], ref1, new1)
            print(f"    - {DROPPABLE[col]}만 (n={m1.sum()}) AUROC 차이 {d_auc1}, {change_line(ref1, new1)}")


def age_report(train: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    y = train.y.to_numpy()
    print("\n=== 6. 나이 ===")
    bands = pd.cut(train.AGE0, [41, 44, 47, 50, 52], labels=["42-44", "45-47", "48-50", "51-52"])
    for band in bands.cat.categories:
        m = (bands == band).to_numpy()
        print(f"  {band}세 n={m.sum()}, 발생 {y[m].mean() * 100:.1f}%, 예측 평균 {pred[ALIGNED][m].mean() * 100:.1f}%")
    model = make_model().fit(train[FEATURES], train.y)
    base = model.predict_proba(train[FEATURES])[:, 1]
    older = train[FEATURES].copy()
    older["AGE0"] = older["AGE0"] + 1
    diff = (model.predict_proba(older)[:, 1] - base) * 100
    print(f"  나이 +1세의 예측 변화: 평균 {diff.mean():+.2f}%p, 범위 {diff.min():+.2f}~{diff.max():+.2f}%p")


def knhanes_menstruating(year: int) -> pd.DataFrame:
    """국건영 기본 파일(HN{yy}_all.sav, 연도별로 대소문자가 다르다)에서 필요한 열만 읽는다."""
    hits = [p for p in glob.glob(f"{KNHANES_DIR}/HN{year}_*.sav") if p.lower().endswith("_all.sav")]
    if len(hits) != 1:
        raise FileNotFoundError(f"국건영 20{year} 기본 파일을 찾지 못했습니다: {hits}")
    path = hits[0]
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    names = {c.lower(): c for c in meta.column_names}
    cols = [names[c] for c in ("sex", "age", "lw_ms", "wt_itvex")]
    raw, _ = pyreadstat.read_sav(path, usecols=cols)
    raw.columns = [c.lower() for c in raw.columns]
    return raw


def knhanes_age_report() -> None:
    """국건영 2021~2024 여성 중 '현재 월경 있음' 응답자의 나이 분포 (가중치 적용).

    LW_ms("현재 월경을 하고 있습니까?") 2 = 월경중. 파일에 값 레이블이 없어
    국민건강영양조사 원시자료 이용지침서 제8기(2019-2021)·제9기(2022-2024) 여성건강 항목으로 확인했다
    (1 초경 전, 2 월경중, 3 임신중, 4 수유 중, 5 자연폐경, 6 인공폐경, 7 기타, 8 비해당, 9 모름·무응답).
    """
    frames = [knhanes_menstruating(yr) for yr in KNHANES_YEARS]
    d = pd.concat(frames, ignore_index=True)
    w = d[(d.sex == 2) & (d.lw_ms == 2) & d.age.between(40, 59) & d.wt_itvex.notna()]
    total = w.wt_itvex.sum()
    print(f"  국건영 2021~2024 여성 40~59세 현재 월경 있음 n={len(w)} (가중 비율)")
    for lo, hi in [(40, 41), (42, 52), (53, 53), (54, 55), (56, 59)]:
        m = w.age.between(lo, hi)
        print(f"    {lo}~{hi}세 n={m.sum()}, {w.wt_itvex[m].sum() / total * 100:.1f}%")


def extension_feasibility(train: pd.DataFrame) -> None:
    """적용 연령 확대 검증 후보: 학습 세트 참여자의 후속 방문 중 53세 이상이면서 모델 1 조건에 맞는 방문 수."""
    print(
        "  적용 연령 확대 검증 후보 (학습 세트 참여자의 후속 방문, 53세 이상·폐경 전/이행기 초기·LDL<160·약 미복용 확인)"
    )
    for v in (1, 3):
        cols = ["SWANID", f"AGE{v}", f"STATUS{v}", f"LDLRESU{v}", f"CHOLST1{v}"]
        raw, _ = pyreadstat.read_sav(sav_path(v), usecols=cols)
        raw = raw.set_index("SWANID").reindex(train.index)
        age, status, ldl = clean(raw[f"AGE{v}"]), clean(raw[f"STATUS{v}"]), clean(raw[f"LDLRESU{v}"])
        off = yes(clean(raw[f"CHOLST1{v}"])) == False  # noqa: E712
        ok = status.isin([4, 5]) & (ldl < 160) & off
        print(f"    V{v}: 53세 이상 {int((ok & (age >= 53)).sum())}명 (전체 조건 충족 {int(ok.sum())}명)")


def main() -> None:
    train = load_train()
    later = {v: load_later(v) for v in LATER}
    print(f"학습 세트 {len(train)}명, 5년 발생 {int(train.y.sum())}건 ({train.y.mean() * 100:.1f}%) — 홀드아웃 미사용")
    inputs = {ALIGNED: train[FEATURES]}
    for col in DROPPABLE:
        dropped = train[FEATURES].copy()
        dropped[col] = np.nan
        inputs[f"결측:{col}"] = dropped
    inputs.update(lag_inputs(train, later))
    pred = oof_predictions(train, inputs)
    range_report(train)
    complete_case_report(train, pred)
    missing_report(train, pred)
    drift_report(train, later)
    lag_report(train, later, pred)
    age_report(train, pred)
    knhanes_age_report()
    extension_feasibility(train)


if __name__ == "__main__":
    main()
