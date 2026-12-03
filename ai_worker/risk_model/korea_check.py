"""한국인 적용성 탐색 점검 — 모델 1·2를 국건영 2021~2024 여성에 적용 (설계 v0.4 4장 방법, 검증 아님).

목적
    한국인 종단(추적) 자료가 없어서, 국건영 단면 자료로 할 수 있는 점검만 한다.
    1. 분포 비교: SWAN 학습 세트와 국건영 적용 대상의 입력 분포
    2. 가상 코호트: 국건영 나이별 유병률 차이로 한국 여성의 발생률을 추정해 모델 예측 평균과 비교
       추정 발생률(a) = (P(a+k) − P(a)) / (1 − P(a)), k = 예측 기간(모델 1 5년, 모델 2 3년)
       P(a) = 나이 a의 유병률(LDL 160 이상 또는 이상지질혈증 약 매일 복용, wt_itvex 가중), 3세 이동평균
    3. SWAN 동아시아계(중국·일본계) 점검: 동아시아계를 빼고 학습한 모델을 동아시아계에 적용

이 점검의 성격 (설계 v0.4 4.3과 같음)
    - 실제 추적 결과로 채점한 것이 아니다. 세대 차이가 없다고 가정하며(SWAN 1996~2006 vs 국건영 2021~2024),
      나이 한 살 단위 추정은 불안정하다. 재보정·적용 조건·위험 등급의 근거로 쓰지 않는다.
    - 국건영에 없는 입력(이행기 초기 여부·안면홍조·야간발한)은 SWAN 학습 세트 중앙값으로 채운다.
    - 모델 2 대상은 국건영 자연폐경(LW_ms=5)으로 본다. 국건영으로는 이행기 후기를 구분할 수 없다.
    - 동아시아계 점검: 모델 1은 v0.4와 같이 전체 코호트(홀드아웃 구성원 포함, 독립 검증 아님),
      모델 2는 학습 세트만 쓴다(모델 2 홀드아웃 미사용).

국건영 변수 (9기 이용지침서 확인)
    LW_ms 2=월경중, 5=자연폐경 / DI2_2 1=매일 복용 … 5=복용 안 함, 8=비해당 / sm_presnt 현재흡연(0·1)
    HE_LDL_drct 직접측정 LDL(2021년은 TG 200 이상만, 2022년부터 전원) — 없으면 Friedewald(TC − HDL − TG/5, TG<400)

주의
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.korea_check
"""

from __future__ import annotations

import contextlib
import glob
import io

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.eda.swan_eda import build_cohort, label, load_baseline, load_followup
from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import load_train, make_model
from ai_worker.risk_model.model2_cohort import visit_file
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

KNHANES_DIR = "data/raw/knhanes"
YEARS = [21, 22, 23, 24]
BOOT_SEED = 20261202
N_BOOT = 2000
COLS = [
    "sex",
    "age",
    "wt_itvex",
    "LW_ms",
    "DI2_2",
    "sm_presnt",
    "HE_wc",
    "HE_sbp",
    "HE_LDL_drct",
    "HE_chol",
    "HE_HDL_st2",
    "HE_TG",
]


def load_knhanes() -> pd.DataFrame:
    frames = []
    for y in YEARS:
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        raw, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df.assign(year=y))
    d = pd.concat(frames, ignore_index=True)
    d = d[d.sex == 2].copy()
    fried = d.he_chol - d.he_hdl_st2 - d.he_tg / 5
    d["ldl"] = d.he_ldl_drct.where(d.he_ldl_drct.notna(), fried.where(d.he_tg < 400))
    d["med_daily"] = d.di2_2 == 1
    d["med_any"] = d.di2_2.isin([1, 2, 3, 4])
    case = ((d.ldl >= 160) | d.med_daily).astype(float)
    d["case"] = case.where(d.ldl.notna() | d.med_daily)  # LDL을 모르고 약도 안 먹으면 판단 불가
    return d


def prevalence_curve(d: pd.DataFrame, ages: range) -> pd.Series:
    w = d[d.case.notna() & d.wt_itvex.notna()]
    p = pd.Series(
        {
            a: np.average(w.case[w.age == a].astype(float), weights=w.wt_itvex[w.age == a])
            for a in ages
            if (w.age == a).any()
        }
    )
    return p.rolling(3, center=True).mean()


def apply_model(train: pd.DataFrame, feats: list[str], kn: pd.DataFrame) -> np.ndarray:
    model = make_model().fit(train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int))
    x = pd.DataFrame(
        {
            "AGE0": kn.age,
            "WAIST0": kn.he_wc,
            "peri": np.nan,
            "HOTFLAS0": np.nan,
            "NITESWE0": np.nan,
            "smoke_now": kn.sm_presnt,
            "sbp": kn.he_sbp,
            "LDLRESU0": kn.ldl,
        }
    )[feats]
    for c in ["peri", "HOTFLAS0", "NITESWE0"]:
        if c in feats:
            x[c] = float(np.nanmedian(train[c]))
    return model.predict_proba(x.to_numpy(dtype=float))[:, 1]


def distribution(train: pd.DataFrame, kn: pd.DataFrame) -> None:
    w = kn.wt_itvex
    rows = [
        ("나이", "AGE0", "age"),
        ("허리둘레 cm", "WAIST0", "he_wc"),
        ("수축기 혈압", "sbp", "he_sbp"),
        ("LDL", "LDLRESU0", "ldl"),
    ]
    print("  항목 | SWAN 학습 세트 평균 | 국건영 가중 평균")
    for name, s, k in rows:
        print(f"    {name} | {np.nanmean(train[s]):.1f} | {np.average(kn[k], weights=w):.1f}")
    if "smoke_now" in train:
        print(
            f"    현재 흡연 | {np.nanmean(train['smoke_now']) * 100:.1f}% | {np.average(kn.sm_presnt, weights=w) * 100:.1f}%"
        )


def virtual_cohort(train, feats, kn_all, eligible, k: int, bands: list[tuple[int, int]], ages: range) -> None:
    prev = prevalence_curve(kn_all, ages)
    inc = (prev.shift(-k) - prev) / (1 - prev)
    pred = apply_model(train, feats, eligible)
    print(f"  나이 | 적용 n | 모델 예측 평균 | 한국 추정 {k}년 발생률 | 추정/예측")
    for lo, hi in bands:
        m = eligible.age.between(lo, hi).to_numpy()
        est = inc.loc[lo:hi].mean()
        mean_pred = np.average(pred[m], weights=eligible.wt_itvex[m]) if m.any() else np.nan
        print(f"    {lo}~{hi}세 | {m.sum()} | {mean_pred * 100:.1f}% | {est * 100:.1f}% | {est / mean_pred:.2f}")
    tot = np.average(pred, weights=eligible.wt_itvex)
    model = make_model().fit(train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int))
    swan = model.predict_proba(train[feats].to_numpy(dtype=float))[:, 1]
    print(f"  전체 적용 n={len(eligible)}, 모델 예측 가중 평균 {tot * 100:.1f}%")
    print(f"  같은 통계량 비교: SWAN 학습 세트 예측 평균 {swan.mean() * 100:.1f}% (n={len(train)}, 가중치 없음)")
    n_age = kn_all[kn_all.case.notna()].groupby("age").size()
    print(
        f"  유병률 계산 나이별 n: 최소 {n_age.loc[ages.start : ages.stop - 1].min()}, 중앙 {int(n_age.loc[ages.start : ages.stop - 1].median())}"
    )


def east_asian(train: pd.DataFrame, test: pd.DataFrame, feats: list[str]) -> None:
    model = make_model().fit(train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int))
    y = test.y.to_numpy().astype(int)
    p = model.predict_proba(test[feats].to_numpy(dtype=float))[:, 1]
    rng = np.random.default_rng(BOOT_SEED)
    boots = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() != y[idx].max():
            boots.append(roc_auc_score(y[idx], p[idx]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    print(f"  학습: 동아시아계 제외 n={len(train)} (발생 {train.y.mean() * 100:.1f}%)")
    print(f"  점검: 동아시아계 n={len(test)}, 발생 {int(y.sum())}건 ({y.mean() * 100:.1f}%)")
    print(
        f"  AUROC {roc_auc_score(y, p):.3f} (95% CI {lo:.3f}~{hi:.3f}), 예측 평균 {p.mean() * 100:.1f}% / 실제 {y.mean() * 100:.1f}%"
    )


def race() -> pd.Series:
    raw, _ = pyreadstat.read_sav(visit_file(0), usecols=["SWANID", "RACE"])
    return pd.Series(raw.RACE.to_numpy(), index=raw.SWANID)


def main() -> None:
    kn = load_knhanes()
    r = race()
    with contextlib.redirect_stdout(io.StringIO()):
        m1_train = load_train()
        base, fu = load_baseline(), load_followup()
        m1_all = label(fu, build_cohort(base, fu), window=5, include_med=True)
        d2, _ = build()
    m2_train, _ = train_test_split(d2, test_size=0.3, stratify=d2.y, random_state=M2_SPLIT_SEED)

    need = ["he_wc", "he_sbp", "ldl", "sm_presnt", "wt_itvex"]
    no_med = ~kn.med_any & kn.di2_2.isin([5, 8])

    print("=== 모델 1 (5년): 국건영 월경 중 여성 42~52세, 지질약 미복용, LDL 25 이상 160 미만 ===")
    e1 = kn[(kn.lw_ms == 2) & kn.age.between(42, 52) & no_med & kn.ldl.between(25, 159.999)].dropna(subset=need)
    distribution(m1_train, e1)
    print("\n  [가상 코호트] 유병률은 국건영 여성 전체 나이별")
    virtual_cohort(m1_train, M1_FEATURES, kn, e1, 5, [(42, 43), (44, 45), (46, 47), (48, 49), (50, 52)], range(40, 60))

    print("\n=== 모델 2 (3년): 국건영 자연폐경 여성 44~56세, 지질약 미복용, LDL 42 이상 160 미만 ===")
    e2 = kn[(kn.lw_ms == 5) & kn.age.between(44, 56) & no_med & kn.ldl.between(42, 159.999)].dropna(subset=need)
    distribution(m2_train, e2)
    print("\n  [가상 코호트] 유병률은 국건영 자연폐경 여성 나이별")
    kn_post = kn[kn.lw_ms == 5]
    virtual_cohort(m2_train, M2_FEATURES, kn_post, e2, 3, [(44, 49), (50, 52), (53, 56)], range(42, 62))
    print("\n  [근거] 나이별 유병률(3세 이동평균)과 계산 인원 — 차이 방법이 성립하는지 확인")
    post_p, all_p = prevalence_curve(kn_post, range(40, 63)), prevalence_curve(kn, range(40, 63))
    n_post = kn_post[kn_post.case.notna()].groupby("age").size()
    for a in [44, 46, 48, 50, 52, 54, 56, 58, 59]:
        print(
            f"    {a}세: 자연폐경 여성 {post_p.get(a, np.nan) * 100:.1f}% (n={n_post.get(a, 0)}), 여성 전체 {all_p.get(a, np.nan) * 100:.1f}%"
        )
    print("  ※ 49세 이하는 자연폐경 여성이 나이별 25명 이하라 유병률이 불안정하고, 53세 이상은 유병률이 평탄해져")
    print("    차이(P(a+3) − P(a))가 0에 가까워진다. 이 구간에서는 차이 방법으로 발생률을 추정할 수 없다.")

    print("\n=== SWAN 동아시아계 점검 ===")
    print("  모델 1 (전체 코호트, 홀드아웃 구성원 포함 — v0.4와 같은 조건, 독립 검증 아님)")
    ea1 = r.reindex(m1_all.index).isin([2, 3]).to_numpy()
    east_asian(m1_all[~ea1], m1_all[ea1], M1_FEATURES)
    print("  모델 2 (학습 세트만, 홀드아웃 미사용)")
    ea2 = r.reindex(m2_train.index).isin([2, 3]).to_numpy()
    east_asian(m2_train[~ea2], m2_train[ea2], M2_FEATURES)


if __name__ == "__main__":
    main()
