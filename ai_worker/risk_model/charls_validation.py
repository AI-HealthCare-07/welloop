"""CHARLS 외부 검증 — 통합 후보 모델(unified-pct-v0.1-candidate)을 고정한 채 한 번 적용한다.

사전 기록: docs/planning/WELLOOP_CHARLS_외부검증_사전기록.md (커밋 b1abfa1, 결과 확인 전 고정)
고정 모델: 커밋 7f34ad8의 artifacts/unified_pct_candidate_v0.1.json, ldl_pct_by_age_v1.json

절차 (사전 기록 8절)
    1. 대상 선정 단계별 인원, 결과 판정 가능/불가, 나이대·폐경·공복별 인원과 발생률을 먼저 출력한다 (편중 점검표).
    2. 멈춤 조건(판정 불가 > 40% 또는 발생 < 50건)이면 모델을 적용하지 않고 끝낸다.
    3. 고정 모델을 적용해 주 분석(6절)과 민감도 S1~S5(7절)를 계산한다.

코드북 근거 (CHARLS 2011·2015 value label)
    rgender 1 남 / 2 여, da027 1 예 / 2 아니오, da007_2_ 1 예 / 2 아니오 (2 = 이상지질혈증),
    da010_2_s1~s4는 복수 응답: s1 == 1 한약, s2 == 2 양약, s3 == 3 기타, s4 == 4 해당 없음.
    died 0 생존 / 1 사망. bl_fasting 1 공복 / 2 비공복. 2011 qc1_va003(Fasting)은 값 레이블이 없어 1 = 공복으로 본다.
    ID: 2011은 11자리(가구 9 + 개인 2), 2013 이후는 12자리. 2011 ID → 가구 9자리 + "0" + 개인 2자리 (CHARLS 사용자 가이드).

주의
    - 집계 수치만 출력한다. 개인 단위 값은 출력·저장하지 않는다 (CHARLS 이용 약관, DR-016).
    - 계수는 바꾸지 않는다 (DR-026). 결과와 관계없이 모두 보고한다.

실행
    uv run python -m ai_worker.risk_model.charls_validation
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

DATA = Path("data/raw/charls")
ART = Path(__file__).parent / "artifacts"
SEED = 20261207
N_BOOT = 2000
AGE_LO, AGE_HI = 45, 56
YEARS = 4.0
MODEL_YEARS = 3.0
AUROC_MIN = 0.75
CAL_TOL = 7.5  # %p
STOP_UNDETERMINED = 0.40
STOP_EVENTS = 50
MIN_EVENTS = 100


def read(path: str, cols: list[str]) -> pd.DataFrame:
    return pd.read_stata(DATA / path, columns=cols, convert_categoricals=False)


def id2015(s: pd.Series) -> pd.Series:
    s = s.astype(str)
    return s.str[:9] + "0" + s.str[9:]


# ---------- 자료 ----------
def load() -> pd.DataFrame:
    demo = read("2011/questionnaire/demographic_background.dta", ["ID", "rgender", "ba002_1"])
    hs = read(
        "2011/questionnaire/health_status_and_functioning.dta",
        ["ID", "da027", "da007_2_", "da010_2_s1", "da010_2_s2", "da010_2_s3"],
    )
    bl = read("2011/blood/Blood_20140429.dta", ["ID", "newldl", "newtg", "newhdl", "newcho", "qc1_va003"])
    d = demo.merge(hs, on="ID", how="left").merge(bl, on="ID", how="left")
    d["id15"] = id2015(d.ID)

    hs15 = read("2015/questionnaire/Health_Status_and_Functioning.dta", ["ID", "da007_2_", "da010_2_s2"])
    hs15 = hs15.rename(columns={"ID": "id15", "da007_2_": "dx15", "da010_2_s2": "west15"})
    bl15 = read("2015/blood/Blood.dta", ["ID", "bl_ldl", "bl_tg", "bl_hdl", "bl_cho", "bl_fasting"])
    bl15 = bl15.rename(columns={"ID": "id15"})
    si15 = read("2015/questionnaire/Sample_Infor.dta", ["ID", "died"]).rename(columns={"ID": "id15"})
    for t in (hs15, bl15, si15):
        t.drop_duplicates("id15", inplace=True)
    d = d.merge(hs15, on="id15", how="left").merge(bl15, on="id15", how="left").merge(si15, on="id15", how="left")

    d["age"] = 2011 - d.ba002_1
    d["post"] = d.da027 == 1
    d["fried11"] = (d.newcho - d.newhdl - d.newtg / 5).where(d.newtg < 400)
    d["fried15"] = (d.bl_cho - d.bl_hdl - d.bl_tg / 5).where(d.bl_tg < 400)
    d["treat11"] = (d.da010_2_s1 == 1) | (d.da010_2_s2 == 2) | (d.da010_2_s3 == 3)
    d["west15_yes"] = d.west15 == 2
    d["fast11"] = d.qc1_va003 == 1
    d["fast15"] = d.bl_fasting == 1
    return d


def select(d: pd.DataFrame, ldl_col: str, verbose: bool) -> pd.DataFrame:
    steps = [
        ("2011 응답자 전체", d.index == d.index),
        ("여성", d.rgender == 2),
        (f"2011년 나이 {AGE_LO}~{AGE_HI}세", d.age.between(AGE_LO, AGE_HI)),
        (f"2011 LDL-C({ldl_col}) 25 이상 160 미만", d[ldl_col].between(25, 159.999)),
        ("2011 TG 400 미만", d.newtg < 400),
        ("2011 이상지질혈증 진단·치료 없음", (d.da007_2_ != 1) & ~d.treat11),
        ("2011 폐경 여부 응답", d.da027.isin([1, 2])),
    ]
    m = pd.Series(True, index=d.index)
    if verbose:
        print("| 단계 | 남은 인원 |")
        print("|---|---|")
    for name, cond in steps:
        m &= cond
        if verbose:
            print(f"| {name} | {int(m.sum()):,} |")
    return d[m].copy()


def outcome(c: pd.DataFrame, ldl15: str, with_med: bool) -> pd.Series:
    """1 = 발생, 0 = 미발생, NaN = 판정 불가 (사전 기록 5절)."""
    high = c[ldl15] >= 160
    med = c.west15_yes if with_med else pd.Series(False, index=c.index)
    pos = high | med
    neg = c[ldl15].notna() & (c[ldl15] < 160) & ~med
    y = pd.Series(np.nan, index=c.index)
    y[neg] = 0.0
    y[pos] = 1.0
    y[c.died == 1] = np.nan
    return y


# ---------- 고정 모델 ----------
def load_model() -> tuple[dict, dict]:
    model = json.loads((ART / "unified_pct_candidate_v0.1.json").read_text(encoding="utf-8"))
    pct = json.loads((ART / "ldl_pct_by_age_v1.json").read_text(encoding="utf-8"))
    return model, pct


def to_pct(ldl: np.ndarray, age: np.ndarray, table: dict, qs: list[int]) -> np.ndarray:
    """unified_pct_model.to_pct와 같은 규칙: 나이 40~59로 자르고, 2·98 백분위 밖은 1·99로 묶는다."""
    out = np.empty(len(ldl))
    for i, (v, a) in enumerate(zip(ldl, np.clip(np.round(age), 40, 59), strict=True)):
        cuts = np.array(table[str(int(a))])
        out[i] = 1.0 if v < cuts[0] else 99.0 if v > cuts[-1] else float(np.interp(v, cuts, qs))
    return out


def predict3(c: pd.DataFrame, ldl_col: str, table_name: str, pre_as: str, model: dict, pct: dict) -> np.ndarray:
    z = norm.ppf(to_pct(c[ldl_col].to_numpy(float), c.age.to_numpy(float), pct[table_name], pct["percentiles"]) / 100)
    stage = np.where(c.post, "post", pre_as)
    x = {
        "z": z,
        "age": c.age.to_numpy(float),
        "early": (stage == "early").astype(float),
        "late": (stage == "late").astype(float),
        "post": (stage == "post").astype(float),
    }
    mat = np.column_stack([x[f] for f in model["features"]])
    std = (mat - np.array(model["scaler_mean"])) / np.array(model["scaler_scale"])
    logit = model["intercept"] + std @ np.array(model["coef"])
    return 1 / (1 + np.exp(-logit))


def to4(p3: np.ndarray) -> np.ndarray:
    return 1 - (1 - p3) ** (YEARS / MODEL_YEARS)


# ---------- 평가 ----------
def boot_auc(y: np.ndarray, p: np.ndarray, q: np.ndarray | None = None) -> tuple[float, float, float]:
    rng = np.random.default_rng(SEED)
    stats = []
    n = len(y)
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        if y[i].min() == y[i].max():
            continue
        a = roc_auc_score(y[i], p[i])
        stats.append(a - roc_auc_score(y[i], q[i]) if q is not None else a)
    point = roc_auc_score(y, p) - (roc_auc_score(y, q) if q is not None else 0)
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(point), float(lo), float(hi)


def cal_slope(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    lp = np.log(p / (1 - p)).reshape(-1, 1)
    m = LogisticRegression(C=1e6, max_iter=1000).fit(lp, y)
    return float(m.intercept_[0]), float(m.coef_[0, 0])


def capture(y: np.ndarray, score: np.ndarray, top: float = 0.2) -> float:
    k = int(round(len(y) * top))
    idx = np.argsort(-score, kind="stable")[:k]
    return float(y[idx].sum() / y.sum())


def evaluate(name: str, y: np.ndarray, p3: np.ndarray, ldl: np.ndarray, convert: bool = True) -> dict:
    p = to4(p3) if convert else p3
    auc, lo, hi = boot_auc(y, p)
    d, dlo, dhi = boot_auc(y, p, ldl)
    a, b = cal_slope(y, p)
    gap = (p.mean() - y.mean()) * 100
    return {
        "name": name,
        "n": len(y),
        "events": int(y.sum()),
        "auc": (auc, lo, hi),
        "auc_ldl": roc_auc_score(y, ldl),
        "diff": (d, dlo, dhi),
        "pred": p.mean() * 100,
        "obs": y.mean() * 100,
        "gap": gap,
        "cal": (a, b),
        "cap_model": capture(y, p),
        "cap_ldl": capture(y, ldl),
    }


def print_row(r: dict) -> None:
    a, lo, hi = r["auc"]
    d, dlo, dhi = r["diff"]
    print(
        f"| {r['name']} | {r['n']:,} | {r['events']} | {a:.3f} ({lo:.3f}~{hi:.3f}) | {r['auc_ldl']:.3f} | "
        f"{d:+.3f} ({dlo:+.3f}~{dhi:+.3f}) | {r['pred']:.1f}% / {r['obs']:.1f}% ({r['gap']:+.1f}%p) | "
        f"{r['cal'][0]:+.2f} / {r['cal'][1]:.2f} | {r['cap_model'] * 100:.1f}% / {r['cap_ldl'] * 100:.1f}% |"
    )


def deciles(y: np.ndarray, p: np.ndarray) -> None:
    q = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False).to_numpy()
    print("| 구간 | 인원 | 예측 평균 | 실제 발생률 |")
    print("|---|---|---|---|")
    for k in range(10):
        m = q == k
        print(f"| {k + 1} | {int(m.sum())} | {p[m].mean() * 100:.1f}% | {y[m].mean() * 100:.1f}% |")


def main() -> None:
    warnings.filterwarnings("ignore")
    d = load()
    print("=== 1. 대상 선정 (주 분석: 2011 직접 측정 LDL-C) ===")
    c = select(d, "newldl", verbose=True)
    c["y"] = outcome(c, "bl_ldl", with_med=True)

    det = c.y.notna()
    n_und = int((~det).sum())
    print("\n=== 2. 결과 판정 (2015) ===")
    print(f"  판정 가능 {int(det.sum()):,}명 (발생 {int(c.y.sum())}건, {c.y.mean() * 100:.1f}%)")
    print(f"  판정 불가 {n_und:,}명 ({n_und / len(c) * 100:.1f}%) — 그중 사망 {int((c.died == 1).sum())}명")
    for name, g in [("판정 가능", c[det]), ("판정 불가", c[~det])]:
        print(
            f"  {name}: 나이 평균 {g.age.mean():.1f}, 2011 LDL-C 평균 {g.newldl.mean():.1f}, "
            f"폐경 {g.post.mean() * 100:.0f}%"
        )

    cd = c[det]
    print("\n=== 3. 편중 점검표 (모델 적용 전) ===")
    print("| 구분 | 인원 | 발생 | 발생률 |")
    print("|---|---|---|---|")
    groups = [
        ("45~49세", cd.age.between(45, 49)),
        ("50~54세", cd.age.between(50, 54)),
        ("55~56세", cd.age.between(55, 56)),
        ("폐경 아니오", ~cd.post),
        ("폐경 예", cd.post),
        ("2011 공복", cd.fast11),
        ("2011 비공복·미상", ~cd.fast11),
        ("2015 LDL-C 있음", cd.bl_ldl.notna()),
        ("2015 LDL-C 없음 (양약으로만 판정)", cd.bl_ldl.isna()),
    ]
    for name, m in groups:
        s = cd[m]
        rate = f"{s.y.mean() * 100:.1f}%" if len(s) else "-"
        print(f"| {name} | {len(s):,} | {int(s.y.sum())} | {rate} |")

    events = int(cd.y.sum())
    if n_und / len(c) > STOP_UNDETERMINED or events < STOP_EVENTS:
        print(f"\n멈춤 조건 해당 (판정 불가 {n_und / len(c) * 100:.1f}%, 발생 {events}건). 모델을 적용하지 않는다.")
        return
    if events < MIN_EVENTS:
        print(f"\n발생 {events}건: 최소 규모(100건) 미달로 표시하고 계속한다.")

    model, pct = load_model()
    print(f"\n=== 4. 고정 모델 적용 ({model['version']}) ===")
    print(
        "| 분석 | 인원 | 발생 | AUROC (95%) | LDL 단독 AUROC | 차이 (95%) | 예측/실제 (차이) | "
        "보정 절편/기울기 | 상위 20% 포착 모델/LDL |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    y = cd.y.to_numpy()
    p3 = predict3(cd, "newldl", "direct", "pre", model, pct)
    main_r = evaluate("주 분석", y, p3, cd.newldl.to_numpy(float))
    print_row(main_r)

    # S1: LDL 160 이상만
    s1 = c.assign(y1=outcome(c, "bl_ldl", with_med=False))
    s1 = s1[s1.y1.notna()]
    print_row(
        evaluate(
            "S1 결과 LDL 160 이상만",
            s1.y1.to_numpy(),
            predict3(s1, "newldl", "direct", "pre", model, pct),
            s1.newldl.to_numpy(float),
        )
    )
    # S2: 폐경 아니오 → 이행기 초기
    print_row(
        evaluate(
            "S2 폐경 아니오→초기", y, predict3(cd, "newldl", "direct", "early", model, pct), cd.newldl.to_numpy(float)
        )
    )
    # S3: Friedewald 입력·결과
    f = select(d, "fried11", verbose=False)
    f["y"] = outcome(f, "fried15", with_med=True)
    f = f[f.y.notna()]
    s3 = evaluate(
        "S3 Friedewald 입력·결과",
        f.y.to_numpy(),
        predict3(f, "fried11", "friedewald", "pre", model, pct),
        f.fried11.to_numpy(float),
    )
    print_row(s3)
    # S4: S3 + 2011·2015 공복
    f4 = f[f.fast11 & f.fast15]
    print_row(
        evaluate(
            "S4 S3 + 공복만",
            f4.y.to_numpy(),
            predict3(f4, "fried11", "friedewald", "pre", model, pct),
            f4.fried11.to_numpy(float),
        )
    )
    # S5: 기간 변환 없음
    print_row(evaluate("S5 p3 그대로 (기간 변환 없음)", y, p3, cd.newldl.to_numpy(float), convert=False))

    print("\n=== 5. 판정 (사전 기록 6절) ===")
    a, lo, _ = main_r["auc"]
    d_, dlo, dhi = main_r["diff"]
    print(f"  변별력: AUROC {a:.3f} (하한 {lo:.3f}) → 기준 {AUROC_MIN} {'통과' if a >= AUROC_MIN else '미달'}")
    print(
        f"  LDL 단독 대비: 차이 {d_:+.3f} ({dlo:+.3f}~{dhi:+.3f}) → "
        f"{'구간이 0을 포함: 모델이 LDL보다 낫다고 쓰지 않는다' if dlo <= 0 <= dhi else '구간이 0을 포함하지 않음'}"
    )
    print(
        f"  보정(평균): 예측 {main_r['pred']:.1f}% vs 실제 {main_r['obs']:.1f}% (차이 {main_r['gap']:+.1f}%p) → "
        f"기준 ±{CAL_TOL}%p {'통과' if abs(main_r['gap']) <= CAL_TOL else '미달'}"
    )
    print("\n=== 6. 10구간 보정표 (주 분석, p4) ===")
    deciles(y, to4(p3))


if __name__ == "__main__":
    main()
