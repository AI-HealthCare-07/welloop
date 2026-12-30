"""고LDL 예측 후보 입력 발견 — SWAN 학습 자료, 세 가지 각도 (탐색, 모델 불변).

배경
    feature_candidates.py(#83)에서 15개 후보를 시험했고 중성지방만 차이가 보였다(+0.011).
    여기서는 아직 안 본 후보(지질 비율, 갑상선, 월경 패턴, 식이·수면·교대근무, 출산력, CRP)를 더하고,
    "160을 넘었나"보다 신호를 잘 잡는 "LDL이 얼마나 올랐나"(연속값)도 결과로 쓴다.

자료
    SWAN 모델 1 코호트(V0 출발: 폐경 전·이행기 초기, 지질강하제·호르몬제 미사용, LDL < 160).
    **모델 1·2 홀드아웃 합집합을 뺀다**(unified_pct_model.holdout_ids). CHARLS는 쓰지 않는다(확인용으로 남김).

세 가지 각도
    A. 증분 AUROC: LDL + 나이에 후보 하나씩. 결과 = 5년 내 LDL 160 이상 또는 지질강하제 시작(모델 1과 같음).
       5겹 × 10회 반복 교차검증, 짝지은 부트스트랩 2,000회로 차이의 95% 구간.
    B. LDL 변화 회귀: 결과 = V3~V5(약 3~5년 뒤) 약 미복용 방문 LDL 평균. 기저 LDL·나이를 보정한 뒤
       후보 1 SD당 계수(mg/dL)와 95% 구간, p값, 벤저민-호흐베르크 FDR q값. 기간 안에 약을 시작한 사람은 뺀다.
    C. 비선형·상호작용: 모든 후보 + LDL + 나이로 부스팅(HistGradientBoosting) vs LDL + 나이 로지스틱 AUROC,
       교차검증 순열 중요도(AUROC 감소)로 LDL 외에 기여하는 후보가 있는지 본다.

주의
    - 후보가 많아 우연히 좋아 보이는 것이 나온다. B는 FDR로 거르고, A는 구간을 함께 본다.
    - 결과에 약 시작이 들어 있어, 의료 이용과 관련된 변수는 해석에 주의한다.
    - 좋은 후보가 나와도 다음 모델 후보로만 기록한다(DR-026). 문진 후보의 실제 수집은 별도 판단(TBD-009).
    - 집계 수치만 출력한다(DR-015·016).

실행
    uv run python -m ai_worker.risk_model.feature_discovery
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model.eda.swan_eda import build_cohort, clean, label, load_baseline, load_followup, sav_path
from ai_worker.risk_model.unified_pct_model import holdout_ids

SEED = 20261207
REPEATS = 10
N_BOOT = 2000
BASE = ["LDLRESU0", "AGE0"]

RAW = [
    "TRIGRES0", "HDLRESU0", "CHOLRES0", "GLUCRES0", "CRPRESU0", "UATHYRO0", "THYROID0", "INTERVA0", "USUALDA0",
    "STARTAG0", "DTTKCAL0", "DTTSFAT0", "DTTDFIB0", "DTTRANS0", "DTTCHOL0", "PCTALCH0", "SPORTS0", "DEPRESS0",
    "RESTLES0", "TRBLSLE0", "NGHTSHF0", "ROTSHFT0", "NUMPREG0", "AGFIRPR0", "WAIST0", "HIP0", "BMI0", "DIABP10",
    "DIABP20", "SYSBP10", "SYSBP20", "HOTFLAS0", "NITESWE0", "STATUS0", "SMOKERE0", "SMOKENO0", "HHMEMSM0",
]  # fmt: skip

# (이름, 한국어, 서비스 수집 경로)
CANDIDATES = [
    ("log_tg", "중성지방 (로그)", "결과지"),
    ("tg_hdl", "TG/HDL 비 (로그)", "결과지"),
    ("tc_hdl", "TC/HDL 비", "결과지"),
    ("nonhdl", "non-HDL (TC−HDL)", "결과지"),
    ("hdl", "HDL", "결과지"),
    ("glucose", "공복혈당", "결과지"),
    ("log_crp", "CRP (로그)", "참고"),
    ("hypothyroid", "갑상선 기능저하 진단", "문진"),
    ("thyroid_med", "갑상선약 복용", "문진"),
    ("cycle_irregular", "지난 1년 주기 변화 (길어짐·불규칙)", "문진"),
    ("cycle_long", "주기 36일 이상·너무 불규칙", "문진"),
    ("menarche", "초경 나이", "문진"),
    ("sfat_pct", "포화지방 열량 %", "문진"),
    ("fiber_1000", "식이섬유 g/1000kcal", "문진"),
    ("trans_pct", "트랜스지방 열량 %", "문진"),
    ("chol_1000", "식이 콜레스테롤 mg/1000kcal", "문진"),
    ("alcohol_pct", "음주 열량 %", "문진"),
    ("sports", "운동 시간 (범주)", "문진"),
    ("depressed", "우울 (지난주)", "문진"),
    ("sleep_trouble", "잠들기 어려움", "문진"),
    ("shift", "야간·교대 근무", "문진"),
    ("pregnancies", "임신 횟수", "문진"),
    ("first_preg_age", "첫 임신 나이", "문진"),
    ("waist", "허리둘레", "측정"),
    ("whr", "허리/엉덩이 비", "측정"),
    ("bmi", "체질량지수", "측정"),
    ("sbp", "수축기 혈압", "측정"),
    ("dbp", "이완기 혈압", "측정"),
    ("hotflash", "안면홍조 빈도", "문진"),
    ("peri", "이행기 초기", "문진"),
    ("smoke_now", "현재 흡연", "문진"),
    ("household_smoke", "가족 흡연자", "문진"),
]


def build() -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        base, fu = load_baseline(), load_followup()
        cohort = build_cohort(base, fu)
        c5 = label(fu, cohort, window=5, include_med=True)
        h1, h2 = holdout_ids()
    raw, _ = pyreadstat.read_sav(sav_path(0), usecols=["SWANID", *RAW])
    r = pd.DataFrame({c: clean(raw[c]).to_numpy() for c in RAW}, index=pd.Index(raw.SWANID, name="SWANID"))
    d = cohort[~cohort.index.isin(h1 | h2)][["LDLRESU0", "AGE0"]].join(r)

    yes = lambda s: (s == 2).astype(float).where(s.notna())  # noqa: E731
    d["log_tg"] = np.log(d.TRIGRES0)
    d["tg_hdl"] = np.log(d.TRIGRES0 / d.HDLRESU0)
    d["tc_hdl"] = d.CHOLRES0 / d.HDLRESU0
    d["nonhdl"] = d.CHOLRES0 - d.HDLRESU0
    d["hdl"] = d.HDLRESU0
    d["glucose"] = d.GLUCRES0
    d["log_crp"] = np.log(d.CRPRESU0.where(d.CRPRESU0 > 0))
    d["hypothyroid"] = yes(d.UATHYRO0)
    d["thyroid_med"] = yes(d.THYROID0)
    d["cycle_irregular"] = d.INTERVA0.isin([1, 3]).astype(float).where(d.INTERVA0.notna())
    d["cycle_long"] = d.USUALDA0.isin([5, 6, 7]).astype(float).where(d.USUALDA0.notna())
    d["menarche"] = d.STARTAG0
    kcal = d.DTTKCAL0.where(d.DTTKCAL0 > 500)
    d["sfat_pct"] = 9 * d.DTTSFAT0 / kcal * 100
    d["fiber_1000"] = d.DTTDFIB0 / kcal * 1000
    d["trans_pct"] = 9 * d.DTTRANS0 / kcal * 100
    d["chol_1000"] = d.DTTCHOL0 / kcal * 1000
    d["alcohol_pct"] = d.PCTALCH0
    d["sports"] = d.SPORTS0
    d["depressed"] = d.DEPRESS0
    d["sleep_trouble"] = d.TRBLSLE0
    d["shift"] = ((d.NGHTSHF0 == 2) | (d.ROTSHFT0 == 2)).astype(float).where(d.NGHTSHF0.notna() | d.ROTSHFT0.notna())
    d["pregnancies"] = d.NUMPREG0
    d["first_preg_age"] = d.AGFIRPR0
    d["waist"] = d.WAIST0
    d["whr"] = d.WAIST0 / d.HIP0
    d["bmi"] = d.BMI0
    d["sbp"] = d[["SYSBP10", "SYSBP20"]].mean(axis=1)
    d["dbp"] = d[["DIABP10", "DIABP20"]].mean(axis=1)
    d["hotflash"] = d.HOTFLAS0
    d["peri"] = (d.STATUS0 == 4).astype(float)
    d["smoke_now"] = np.where(
        d.SMOKERE0 == 1, 0.0, np.where(d.SMOKENO0 == 2, 1.0, np.where(d.SMOKENO0 == 1, 0.0, np.nan))
    )
    d["household_smoke"] = (d.HHMEMSM0 > 0).astype(float).where(d.HHMEMSM0.notna())

    # 결과 A: 5년 복합
    d["y5"] = c5.y.reindex(d.index).astype(float)
    # 결과 B: V3~V5 약 미복용 방문 LDL 평균, 기간 안 약 시작자 제외
    w = fu[fu.visit.isin([3, 4, 5])]
    med_any = w.groupby("SWANID").med.any()
    fut = w[~w.med.astype(bool) & w.ldl.notna()].groupby("SWANID").ldl.mean()
    d["ldl_future"] = fut.reindex(d.index).where(~med_any.reindex(d.index).fillna(False).astype(bool))
    return d


def make_lr():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


def oof(d: pd.DataFrame, cols: list[str], model_fn=make_lr) -> np.ndarray:
    y = d.y5.to_numpy().astype(int)
    out = np.zeros(len(d))
    for s in range(REPEATS):
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=s).split(d, y):
            m = model_fn().fit(d.iloc[tr][cols].to_numpy(float), y[tr])
            out[te] += m.predict_proba(d.iloc[te][cols].to_numpy(float))[:, 1]
    return out / REPEATS


def boot_diff(y: np.ndarray, p: np.ndarray, q: np.ndarray) -> tuple[float, float, float]:
    rng = np.random.default_rng(SEED)
    n, diffs = len(y), []
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        if y[i].min() != y[i].max():
            diffs.append(roc_auc_score(y[i], p[i]) - roc_auc_score(y[i], q[i]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return roc_auc_score(y, p) - roc_auc_score(y, q), float(lo), float(hi)


def ols(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """계수, 표준오차, 양측 p값 (절편 포함)."""
    X1 = np.column_stack([np.ones(len(x)), x])  # noqa: N806
    beta, *_ = np.linalg.lstsq(X1, y, rcond=None)
    resid = y - X1 @ beta
    dof = len(y) - X1.shape[1]
    se = np.sqrt(np.diag(resid @ resid / dof * np.linalg.inv(X1.T @ X1)))
    p = 2 * stats.t.sf(np.abs(beta / se), dof)
    return beta, se, p


def bh(p: np.ndarray) -> np.ndarray:
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n)
    prev = 1.0
    for rank, i in reversed(list(enumerate(order, start=1))):
        prev = min(prev, p[i] * n / rank)
        q[i] = prev
    return q


def main() -> None:
    warnings.filterwarnings("ignore")
    d = build()
    a = d[d.y5.notna()].copy()
    b = d[d.ldl_future.notna()].copy()
    print(f"코호트 {len(d):,}명 (홀드아웃 합집합 제외). A: 5년 결과 판정 {len(a):,}명, 발생 {int(a.y5.sum())}건.")
    print(
        f"B: V3~V5 약 미복용 LDL 있음 {len(b):,}명, 기저 → 미래 평균 {b.LDLRESU0.mean():.1f} → {b.ldl_future.mean():.1f}"
    )
    print(
        "\n결측률 (A 대상): "
        + ", ".join(f"{k} {a[k].isna().mean() * 100:.0f}%" for k, *_ in CANDIDATES if a[k].isna().mean() > 0.05)
    )

    print("\n=== A. 증분 AUROC (LDL + 나이에 하나씩, 5겹 × 10회) ===")
    y = a.y5.to_numpy().astype(int)
    ref = oof(a, BASE)
    print(f"기준 LDL + 나이: {roc_auc_score(y, ref):.3f}")
    rows_a = {}
    for k, _ko, _src in CANDIDATES:
        p = oof(a, [*BASE, k])
        rows_a[k] = boot_diff(y, p, ref)

    print("\n=== B. LDL 변화 회귀 (기저 LDL·나이 보정, 후보 1 SD당 미래 LDL 차이 mg/dL) ===")
    rows_b = {}
    for k, *_ in CANDIDATES:
        s = b[[*BASE, k, "ldl_future"]].dropna()
        x = (s[k] - s[k].mean()) / s[k].std()
        beta, se, p = ols(s.ldl_future.to_numpy(), np.column_stack([s.LDLRESU0, s.AGE0, x]))
        rows_b[k] = (len(s), beta[3], beta[3] - 1.96 * se[3], beta[3] + 1.96 * se[3], p[3])
    q = bh(np.array([rows_b[k][4] for k, *_ in CANDIDATES]))

    print("| 후보 | 수집 | A: AUROC 차이 (95%) | B: n | B: 1 SD당 (95%) | B: p | B: FDR q |")
    print("|---|---|---|---|---|---|---|")
    order = sorted(range(len(CANDIDATES)), key=lambda i: rows_b[CANDIDATES[i][0]][4])
    for i in order:
        k, ko, src = CANDIDATES[i]
        da, lo, hi = rows_a[k]
        n, be, blo, bhi, p = rows_b[k]
        mark = " **" if q[i] < 0.10 else ""
        print(
            f"| {ko}{mark} | {src} | {da:+.3f} ({lo:+.3f}~{hi:+.3f}) | {n:,} | {be:+.1f} ({blo:+.1f}~{bhi:+.1f}) | "
            f"{p:.3f} | {q[i]:.3f} |"
        )
    print("  ** = FDR q < 0.10")

    print("\n=== B2. 선택 편향 점검: 약 시작 여부와 민감도 (FDR q < 0.10 후보) ===")
    with contextlib.redirect_stdout(io.StringIO()):
        fu = load_followup()
    med = fu[fu.visit.isin([3, 4, 5])].groupby("SWANID").med.any().reindex(d.index)
    d["med_start"] = med.astype(float)
    d["ldl_future2"] = d.ldl_future.where(d.med_start != 1, np.fmax(160, d.LDLRESU0))
    hits = [k for i, (k, *_) in enumerate(CANDIDATES) if q[i] < 0.10]
    print("| 후보 | 약 시작 확률 1 SD당 (p) | 약 시작자 포함 B: 1 SD당 (95%) | p |")
    print("|---|---|---|---|")
    for k in hits:
        t = d[[*BASE, k, "med_start"]].dropna()
        x = (t[k] - t[k].mean()) / t[k].std()
        bm, _, pm = ols(t.med_start.to_numpy(), np.column_stack([t.LDLRESU0, t.AGE0, x]))
        t2 = d[[*BASE, k, "ldl_future2"]].dropna()
        x2 = (t2[k] - t2[k].mean()) / t2[k].std()
        b2, se2, p2 = ols(t2.ldl_future2.to_numpy(), np.column_stack([t2.LDLRESU0, t2.AGE0, x2]))
        print(
            f"| {dict((c[0], c[1]) for c in CANDIDATES)[k]} | {bm[3] * 100:+.1f}%p ({pm[3]:.3f}) | "
            f"{b2[3]:+.1f} ({b2[3] - 1.96 * se2[3]:+.1f}~{b2[3] + 1.96 * se2[3]:+.1f}) | {p2[3]:.3f} |"
        )
    print(
        f"  (약 시작자 {int(d.med_start.sum())}명은 미래 LDL을 max(160, 기저 LDL)로 둠. 기간 안 약 시작 비율 {d.med_start.mean() * 100:.1f}%)"
    )

    print("\n=== C. 비선형·상호작용 (모든 후보 + LDL + 나이) ===")
    allc = [*BASE, *[k for k, *_ in CANDIDATES]]
    gb = lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300, random_state=SEED)  # noqa: E731
    p_gb = oof(a, allc, gb)
    p_lr_all = oof(a, allc)
    for name, p in [("부스팅 (전체)", p_gb), ("로지스틱 (전체)", p_lr_all)]:
        dd, lo, hi = boot_diff(y, p, ref)
        print(f"  {name}: AUROC {roc_auc_score(y, p):.3f}, LDL + 나이 대비 {dd:+.3f} ({lo:+.3f}~{hi:+.3f})")
    # 순열 중요도: 5겹 각 폴드의 검증 세트에서 AUROC 감소
    imp = np.zeros(len(allc))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(a, y):
        m = gb().fit(a.iloc[tr][allc].to_numpy(float), y[tr])
        r = permutation_importance(
            m, a.iloc[te][allc].to_numpy(float), y[te], scoring="roc_auc", n_repeats=10, random_state=SEED
        )
        imp += r.importances_mean / 5
    names = dict([(k, ko) for k, ko, _ in CANDIDATES] + [("LDLRESU0", "LDL"), ("AGE0", "나이")])
    top = np.argsort(-imp)[:10]
    print("  부스팅 순열 중요도 상위 10 (AUROC 감소): " + ", ".join(f"{names[allc[i]]} {imp[i]:+.3f}" for i in top))


if __name__ == "__main__":
    main()
