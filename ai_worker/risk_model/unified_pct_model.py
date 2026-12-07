"""통합 모델 탐색 — 모델 1·2를 하나로 합치고 LDL-C를 한국 여성 나이별 백분위로 넣는다 (12/7 팀 방향, 탐색).

배경
    12/3 멘토링 후 팀 방향: 모델 1(폐경 전·이행기 초기, 5년)과 모델 2(이행기 후기·폐경 후, 3년)를 하나로 합치고,
    LDL-C를 원래 수치 대신 "같은 나이 한국 여성 중 몇 번째인지"(백분위)로 넣어 한국인 기준에 맞춘다.

설계
    1. 백분위 기준 분포: 국건영 2022~2024 여성(이상지질혈증 약 매일 복용 제외, 가중치 wt_itvex).
       나이 a의 분포는 a ± 2세 창으로 만든다(만 40~59세 표, 2~98 백분위).
       - SWAN 학습 LDL(Friedewald 계산값)은 국건영 **계산값** 분포로 백분위를 구한다.
       - 서비스 입력(직접 측정값일 수 있음)은 국건영 **직접값** 분포로 백분위를 구한다.
         같은 백분위 = 같은 위치이므로 측정 방법 차이(DR-022, 평균 +9.3 mg/dL)가 분위 맞춤으로 정리된다.
       - 모델 입력은 백분위를 표준정규 점수로 바꾼 값(z)이다. 백분위(0~100)를 그대로 넣으면 양 끝이 눌려
         고LDL 쪽 구분이 약해진다(3절에서 둘을 비교).
    2. 통합 코호트 (홀드아웃 제외, DR-019):
       - **모델 1·2 홀드아웃 참여자의 합집합을 A·B 모두에서 뺀다.** 같은 사람이 A·B에 둘 다 들어갈 수 있어서,
         한쪽 홀드아웃만 빼면 다른 모델의 홀드아웃 참여자가 학습 행으로 섞인다(PR #94 리뷰).
       - A (폐경 전·이행기 초기): 기저(V0) 출발. swan_eda.build_cohort와 같은 제외 기준.
       - B (이행기 후기·폐경 후): model2_model.build()와 같은 출발점·제외 기준.
         **출발 회차 V4 이하만** 쓴다. V5 이후 출발자는 지질 검사가 V7에서 끝나 발생자만 남는 선택 편향이 있다
         (DR-010, 모델 2 편향 완화 결과: V4 이하 16.5%, 생존분석 15.6%로 비슷).
       - 같은 사람이 A·B에 둘 다 들어갈 수 있다(다른 시점). 교차검증은 사람 단위로 묶는다.
    3. 예측 기간: **3년** (두 집단에 공통으로 가능한 가장 긴 기간, DR-004의 모델 2 근거와 같음).
       결과는 기존과 같다: LDL-C 160 이상 또는 지질강하제 시작.
    4. 입력 후보: LDL 백분위(z), 나이, 폐경 단계(폐경 전/초기/후기/폐경 후), 허리둘레, 수축기 혈압.
       안면홍조·야간발한(모델 전용 문항, 12/3 수집 제외 방향)과 흡연(후속 방문 정의 다름)은 넣지 않는다.

분석
    1. 통합 코호트 규모
    2. 백분위 변환 점검 — 국건영 안에서 직접값·계산값 백분위 차이
    3. 학습 세트 사람 단위 교차검증 (5겹 × 20회): 입력 구성별 AUROC·AUPRC·ECE·Brier, 집단별 AUROC·보정
    4. 기준 구성 대비 AUROC 차이 (사람 단위 부트스트랩)
    5. 한국 여성에게 넣었을 때 — 같은 사람의 직접값·계산값으로 예측이 얼마나 달라지는가 (원값 모델 vs 백분위 모델)

주의
    - 두 모델의 홀드아웃은 이미 썼다(DR-019). 이 통합 모델은 **교차검증 결과만 있고 독립 검증이 없다**.
      채택하면 새 모델이므로 DR-026에 따라 검증 범위를 따로 정해야 한다.
    - 백분위는 국건영 기준이지만, 발생 위험(결과)은 SWAN(미국 여성)에서 배운 것이다.
      백분위 입력이 한국 여성의 발생률을 보정해 주지는 않는다(5절·결과 문서 한계).
    - 집계 수치만 출력한다(DR-015·016). 저장하는 백분위 표에는 나이별 2~98 백분위 경계값만 있다.
      1·99 백분위는 창(약 700명)마다 양 끝 약 7명 근처의 값이라 개인 값에 가까워 저장하지 않는다
      (ldl_percentile.py와 같은 이유). 2 미만·98 초과는 1·99로 묶는다.

실행
    uv run python -m ai_worker.risk_model.unified_pct_model
"""

from __future__ import annotations

import contextlib
import glob
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
from scipy.stats import norm
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import build_cohort, load_baseline, load_followup
from ai_worker.risk_model.eda.swan_eda import label as label_m1
from ai_worker.risk_model.korea_check import KNHANES_DIR
from ai_worker.risk_model.lag_validation import ece10, make_model
from ai_worker.risk_model.ldl_percentile import weighted_quantiles
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build as build_m2

M1_SPLIT_SEED = 20261125
BOOT_SEED = 20261207
WINDOW = 3
MAX_START_VISIT = 4
REPEATS = 20
N_BOOT = 2000
AGES = range(40, 60)
AGE_HALF = 2
QS = list(range(2, 99))  # 저장 범위 2~98 (양 끝은 개인 값에 가까워 제외, DR-016)
PCT_FLOOR, PCT_CEIL = 1.0, 99.0  # 2 미만·98 초과를 묶는 값
PCT_OUT = Path(__file__).parent / "artifacts" / "ldl_pct_by_age_v1.json"
MODEL_OUT = Path(__file__).parent / "artifacts" / "unified_pct_candidate_v0.1.json"
CANDIDATE_VERSION = "unified-pct-v0.1-candidate"
KN_YEARS = [22, 23, 24]
KN_COLS = [
    "sex",
    "age",
    "wt_itvex",
    "DI2_2",
    "LW_ms",
    "HE_LDL_drct",
    "HE_chol",
    "HE_HDL_st2",
    "HE_TG",
    "HE_wc",
    "HE_sbp",
]

STAGES = ["early", "late", "post"]  # 기준 = 폐경 전
SETS = {
    "LDL 원값": ["ldl"],
    "LDL 원값 + 나이": ["ldl", "age"],
    "LDL 백분위(z)": ["z"],
    "LDL 백분위(z) + 나이": ["z", "age"],
    "LDL 백분위(%) + 나이 + 단계": ["pct", "age", *STAGES],
    "LDL 백분위(z) + 나이 + 단계": ["z", "age", *STAGES],
    "LDL 백분위(z) + 나이 + 단계 + 허리 + 혈압": ["z", "age", *STAGES, "waist", "sbp"],
    "참고: LDL 원값 + 나이 + 단계 + 허리 + 혈압": ["ldl", "age", *STAGES, "waist", "sbp"],
}
REF = "LDL 백분위(z) + 나이 + 단계"


# ---------- 1. 국건영 나이별 백분위 표 ----------
def load_knhanes() -> pd.DataFrame:
    frames = []
    for y in KN_YEARS:
        path = [p for p in glob.glob(f"{KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in KN_COLS])
        df.columns = [c.lower() for c in df.columns]
        frames.append(df)
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(AGES[0] - AGE_HALF, AGES[-1] + AGE_HALF) & (d.di2_2 != 1)]
    d = d[d.wt_itvex.notna()].copy()
    tg_ok = d.he_chol.notna() & d.he_hdl_st2.notna() & d.he_tg.notna() & (d.he_tg < 400)
    d["direct"] = d.he_ldl_drct
    d["fried"] = (d.he_chol - d.he_hdl_st2 - d.he_tg / 5).where(tg_ok)
    return d


def pct_table(kn: pd.DataFrame, col: str) -> dict[int, list[float]]:
    table = {}
    for a in AGES:
        m = kn.age.between(a - AGE_HALF, a + AGE_HALF) & kn[col].notna()
        table[a] = weighted_quantiles(kn.loc[m, col].to_numpy(float), kn.loc[m, "wt_itvex"].to_numpy(float), QS)
    return table


def to_pct(ldl: np.ndarray, age: np.ndarray, table: dict[int, list[float]]) -> np.ndarray:
    """LDL을 같은 나이 백분위(1~99)로 바꾼다. 나이는 40~59로 자르고, 2·98 백분위 밖은 1·99로 묶는다."""
    out = np.full(len(ldl), np.nan)
    ages = np.clip(np.round(age), AGES[0], AGES[-1])
    for i, (v, a) in enumerate(zip(ldl, ages, strict=True)):
        if np.isnan(v) or np.isnan(a):
            continue
        cuts = np.array(table[int(a)])
        out[i] = PCT_FLOOR if v < cuts[0] else PCT_CEIL if v > cuts[-1] else float(np.interp(v, cuts, QS))
    return out


def to_z(pct: np.ndarray) -> np.ndarray:
    return norm.ppf(pct / 100)


# ---------- 2. 통합 코호트 ----------
def holdout_ids() -> tuple[set, set]:
    """모델 1·2 홀드아웃 참여자 SWANID (각 모델의 원래 분할 시드·방식 그대로)."""
    with contextlib.redirect_stdout(io.StringIO()):
        base, fu = load_baseline(), load_followup()
        c5 = label_m1(fu, build_cohort(base, fu), window=5, include_med=True)
        d, _ = build_m2()
    _, h1 = train_test_split(c5, test_size=0.3, stratify=c5.y, random_state=M1_SPLIT_SEED)
    _, h2 = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
    return set(h1.index), set(h2.index)


def cohort_a(exclude: set) -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        base, fu = load_baseline(), load_followup()
        cohort = build_cohort(base, fu)
        c3 = label_m1(fu, cohort, window=WINDOW, include_med=True)
    a = c3[~c3.index.isin(exclude)]
    stage = a.STATUS0.map({5: "pre", 4: "early", 3: "late"})
    return pd.DataFrame(
        {
            "sid": a.index,
            "src": "A",
            "start": 0,
            "age": a.AGE0.to_numpy(),
            "ldl": a.LDLRESU0.to_numpy(),
            "waist": a.WAIST0.to_numpy(),
            "sbp": a.sbp.to_numpy(),
            "stage": stage.to_numpy(),
            "y": a.y.to_numpy(),
        }
    )


def cohort_b(exclude: set) -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        d, _ = build_m2()
    b = d[~d.index.isin(exclude) & (d.visit <= MAX_START_VISIT)]
    return pd.DataFrame(
        {
            "sid": b.index,
            "src": "B",
            "start": b.visit.to_numpy(),
            "age": b.AGE0.to_numpy(),
            "ldl": b.LDLRESU0.to_numpy(),
            "waist": b.WAIST0.to_numpy(),
            "sbp": b.sbp.to_numpy(),
            "stage": np.where(b.post == 1, "post", "late"),
            "y": b.y.to_numpy(),
        }
    )


def build_unified(fried_table: dict[int, list[float]]) -> pd.DataFrame:
    h1, h2 = holdout_ids()
    exclude = h1 | h2
    u = pd.concat([cohort_a(exclude), cohort_b(exclude)], ignore_index=True)
    u.attrs["holdout"] = {"m1": len(h1), "m2": len(h2), "union": len(exclude)}
    u["y"] = u.y.astype(int)
    u["pct"] = to_pct(u.ldl.to_numpy(float), u.age.to_numpy(float), fried_table)
    u["z"] = to_z(u.pct.to_numpy())
    for s in STAGES:
        u[s] = (u.stage == s).astype(float)
    return u


# ---------- 3·4. 교차검증 ----------
def oof(u: pd.DataFrame, cols: list[str]) -> np.ndarray:
    y, g = u.y.to_numpy(), u.sid.to_numpy()
    total = np.zeros(len(u))
    for seed in range(REPEATS):
        cv = StratifiedGroupKFold(5, shuffle=True, random_state=seed)
        for fit_idx, test_idx in cv.split(u, y, g):
            m = make_model().fit(u.iloc[fit_idx][cols].to_numpy(float), y[fit_idx])
            total[test_idx] += m.predict_proba(u.iloc[test_idx][cols].to_numpy(float))[:, 1]
    return total / REPEATS


def cluster_boot_diff(u: pd.DataFrame, p: np.ndarray, q: np.ndarray) -> tuple[float, float, float]:
    rng = np.random.default_rng(BOOT_SEED)
    y = u.y.to_numpy()
    groups = u.groupby("sid").indices
    keys = np.array(list(groups))
    diffs = []
    for _ in range(N_BOOT):
        idx = np.concatenate([groups[k] for k in rng.choice(keys, len(keys))])
        if y[idx].min() == y[idx].max():
            continue
        diffs.append(roc_auc_score(y[idx], p[idx]) - roc_auc_score(y[idx], q[idx]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return roc_auc_score(y, p) - roc_auc_score(y, q), float(lo), float(hi)


def report_cv(u: pd.DataFrame) -> dict[str, np.ndarray]:
    y = u.y.to_numpy()
    preds = {name: oof(u, cols) for name, cols in SETS.items()}
    print(f"\n=== 3. 사람 단위 교차검증 (5겹 × {REPEATS}회, n={len(u)}, 발생 {int(y.sum())}) ===")
    print("| 입력 구성 | AUROC | AUPRC | ECE (10분위) | Brier | A AUROC | B AUROC | A 예측/실제 | B 예측/실제 |")
    print("|---|---|---|---|---|---|---|---|---|")
    a, b = (u.src == "A").to_numpy(), (u.src == "B").to_numpy()
    for name, p in preds.items():
        print(
            f"| {name} | {roc_auc_score(y, p):.3f} | {average_precision_score(y, p):.3f} | {ece10(y, p):.1f}% | "
            f"{brier_score_loss(y, p):.4f} | {roc_auc_score(y[a], p[a]):.3f} | {roc_auc_score(y[b], p[b]):.3f} | "
            f"{p[a].mean() * 100:.1f}% / {y[a].mean() * 100:.1f}% | {p[b].mean() * 100:.1f}% / {y[b].mean() * 100:.1f}% |"
        )
    print(f"\n=== 4. 기준 구성({REF}) 대비 AUROC 차이 (사람 단위 부트스트랩 {N_BOOT}회) ===")
    print("| 입력 구성 | 차이 | 95% 구간 |")
    print("|---|---|---|")
    for name, p in preds.items():
        if name == REF:
            continue
        diff, lo, hi = cluster_boot_diff(u, p, preds[REF])
        print(f"| {name} | {diff:+.3f} | {lo:+.3f} ~ {hi:+.3f} |")
    return preds


# ---------- 5. 한국 여성 적용 ----------
def korea_check(u: pd.DataFrame, kn: pd.DataFrame, tables: dict[str, dict[int, list[float]]]) -> None:
    k = kn[
        kn.age.between(42, 59)
        & kn.direct.between(25, 159.99)
        & kn.fried.between(25, 159.99)
        & kn.he_wc.notna()
        & kn.he_sbp.notna()
    ].copy()
    k["age_"], k["waist"], k["sbp"] = k.age.astype(float), k.he_wc, k.he_sbp
    print(f"\n=== 5. 한국 여성 적용: 같은 사람의 직접값 vs 계산값 (국건영 42~59세, n={len(k)}, 가중 평균) ===")
    print("| 모델 | 입력 | 예측 평균 (계산값) | 예측 평균 (직접값) | 개인 변화 중앙값 | 5%p 이상 변화 |")
    print("|---|---|---|---|---|---|")
    w = k.wt_itvex.to_numpy()
    for name, cols in [("원값", ["ldl", "age", "waist", "sbp"]), ("백분위(z)", ["z", "age", "waist", "sbp"])]:
        m = make_model().fit(u[cols].to_numpy(float), u.y.to_numpy())
        res = {}
        for src, table in [("fried", tables["fried"]), ("direct", tables["direct"])]:
            x = pd.DataFrame({"ldl": k[src], "age": k.age_, "waist": k.waist, "sbp": k.sbp})
            x["z"] = to_z(to_pct(k[src].to_numpy(float), k.age_.to_numpy(float), table))
            res[src] = m.predict_proba(x[cols].to_numpy(float))[:, 1]
        d = (res["direct"] - res["fried"]) * 100
        print(
            f"| {name} | {' + '.join(cols)} | {np.average(res['fried'], weights=w) * 100:.1f}% | "
            f"{np.average(res['direct'], weights=w) * 100:.1f}% | {np.median(d):+.1f}%p | "
            f"{np.average(np.abs(d) >= 5, weights=w) * 100:.0f}% |"
        )
    print("  (원값 모델은 각 LDL을 그대로, 백분위 모델은 계산값→계산값 표, 직접값→직접값 표로 백분위를 구했다)")


def main() -> None:
    warnings.filterwarnings("ignore")
    kn = load_knhanes()
    tables = {"direct": pct_table(kn, "direct"), "fried": pct_table(kn, "fried")}
    PCT_OUT.write_text(
        json.dumps(
            {
                "version": "ldl-pct-age-v1",
                "citation": "국민건강영양조사, 2022-2024. 질병관리청",
                "citation_en": "The Korea National Health and Nutrition Examination Survey (KNHANES), 2022-2024. Korea Disease Control and Prevention Agency",
                "purpose": "통합 모델 탐색용 LDL-C 나이별 백분위 경계값 (집계값만)",
                "source": "국건영 2022~2024 여성, 이상지질혈증 약 매일 복용 제외, 가중치 wt_itvex, 나이 ±2세 창",
                "percentiles": QS,
                "direct": {str(a): v for a, v in tables["direct"].items()},
                "friedewald": {str(a): v for a, v in tables["fried"].items()},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    u = build_unified(tables["fried"])
    print("=== 1. 통합 코호트 (3년, 홀드아웃 제외, B는 출발 V4 이하) ===")
    print("| 집단 | 인원 | 발생 | 발생률 | 나이 범위 | LDL 중앙값 |")
    print("|---|---|---|---|---|---|")
    for name, m in [("A 폐경 전·초기", u.src == "A"), ("B 후기·폐경 후", u.src == "B"), ("전체", u.src.notna())]:
        s = u[m]
        print(
            f"| {name} | {len(s)} | {int(s.y.sum())} | {s.y.mean() * 100:.1f}% | "
            f"{s.age.min():.0f}~{s.age.max():.0f} | {s.ldl.median():.0f} |"
        )
    print(f"  단계별 인원 {u.stage.value_counts().to_dict()}, A·B 모두 포함된 사람 {int(u.sid.duplicated().sum())}명")
    print(
        f"  관측 {len(u):,}건 = 고유 참여자 {u.sid.nunique():,}명 / 발생: 관측 기준 {int(u.y.sum())}건, "
        f"사람 기준 {int(u.groupby('sid').y.max().sum())}명"
    )
    h = u.attrs["holdout"]
    print(f"  제외한 홀드아웃: 모델 1 {h['m1']}명 + 모델 2 {h['m2']}명 = 합집합 {h['union']}명 (A·B 모두에서 제외)")
    print(f"  허리·혈압 결측 {int(u[['waist', 'sbp']].isna().any(axis=1).sum())}명 (폴드 안 중앙값 대치)")

    k = kn[kn.direct.notna() & kn.fried.notna() & kn.age.between(40, 59)]
    pd_ = to_pct(k.direct.to_numpy(float), k.age.to_numpy(float), tables["direct"])
    pf_ = to_pct(k.fried.to_numpy(float), k.age.to_numpy(float), tables["fried"])
    diff_raw, diff_pct = (k.direct - k.fried).to_numpy(), pd_ - pf_
    print("\n=== 2. 백분위 변환 점검 (국건영 40~59세, 같은 사람의 직접값·계산값) ===")
    print(f"  원값 차이(직접 − 계산): 평균 {diff_raw.mean():+.1f} mg/dL")
    print(
        f"  백분위 차이(직접 표 − 계산 표): 평균 {diff_pct.mean():+.1f}, 중앙값 {np.median(diff_pct):+.1f}, "
        f"절댓값 10 이상 {(np.abs(diff_pct) >= 10).mean() * 100:.0f}%"
    )

    report_cv(u)
    korea_check(u, kn, tables)
    export_candidate(u)
    print(f"\n백분위 표 저장: {PCT_OUT}")


def export_candidate(u: pd.DataFrame) -> None:
    """기준 구성을 통합 코호트 전체(홀드아웃 제외)로 적합해 계수를 저장한다. 채택 전 후보이며 독립 검증 없음."""
    cols = SETS[REF]
    m = make_model().fit(u[cols].to_numpy(float), u.y.to_numpy())
    imp, sc, lr = (m.named_steps[k] for k in ("simpleimputer", "standardscaler", "logisticregression"))
    out = {
        "version": CANDIDATE_VERSION,
        "status": "후보 (팀 채택 전, 교차검증만, 독립 검증 없음 — DR-019·026)",
        "outcome": f"{WINDOW}년 내 LDL-C 160 mg/dL 이상 또는 지질강하제 시작 (연구용 복합 결과)",
        "features": cols,
        "feature_notes": {
            "z": "LDL-C 나이별 백분위의 표준정규 점수. 계산값은 friedewald 표, 직접값은 direct 표 (ldl_pct_by_age_v1.json)",
            "age": "LDL-C 검사 당시 만 나이",
            "early/late/post": "폐경 단계 (기준 = 폐경 전)",
        },
        "imputer_median": [round(float(v), 6) for v in imp.statistics_],
        "scaler_mean": [round(float(v), 6) for v in sc.mean_],
        "scaler_scale": [round(float(v), 6) for v in sc.scale_],
        "coef": [round(float(v), 6) for v in lr.coef_[0]],
        "intercept": round(float(lr.intercept_[0]), 6),
        "train": {
            "n": len(u),
            "events": int(u.y.sum()),
            "age_range": [int(u.age.min()), int(u.age.max())],
            "ldl_friedewald_range": [round(float(u.ldl.min()), 1), round(float(u.ldl.max()), 1)],
            "stages": sorted(u.stage.unique().tolist()),
            "excluded_holdout_ids": "모델 1·2 홀드아웃 합집합",
        },
    }
    MODEL_OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    per_sd = dict(zip(cols, np.exp(lr.coef_[0]).round(2), strict=True))
    print(f"\n=== 6. 후보 모델 저장 ({CANDIDATE_VERSION}) — 표준편차 1 증가당 오즈비 {per_sd} ===")
    print(f"저장: {MODEL_OUT}")


if __name__ == "__main__":
    main()
