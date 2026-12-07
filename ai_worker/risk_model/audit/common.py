"""재검증 공통 자료 — SWAN 통합 코호트(학습·잠긴 홀드아웃)와 국건영 P2 자료.

기존 코드(unified_pct_model 등)는 수정하지 않고 함수만 불러 쓴다.
"""

from __future__ import annotations

import contextlib
import glob
import io

import numpy as np
import pandas as pd
import pyreadstat

from ai_worker.risk_model import unified_pct_model as U  # noqa: N812

STAGES = ["early", "late", "post"]


def _quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


def swan_all() -> tuple[pd.DataFrame, dict]:
    """통합 코호트 전체(홀드아웃 포함). hold=True 행은 최종 평가 전까지 쓰지 않는다."""
    kn = _quiet(U.load_knhanes)
    table = U.pct_table(kn, "fried")
    h1, h2 = _quiet(U.holdout_ids)
    hold = h1 | h2
    a = _quiet(U.cohort_a, set())
    b = _quiet(U.cohort_b, set())
    u = pd.concat([a, b], ignore_index=True)
    u["ldl"] = pd.to_numeric(u.ldl, errors="coerce").astype(float)  # 기존 통합 코호트는 object 형(재현 보고 1)
    u["age"] = u.age.astype(float)
    u["y"] = u.y.astype(int)
    u["pct"] = U.to_pct(u.ldl.to_numpy(), u.age.to_numpy(), table)
    u["z"] = U.to_z(u.pct.to_numpy())
    for s in STAGES:
        u[s] = (u.stage == s).astype(float)
    u["hold"] = u.sid.isin(hold)
    return u, table


def train_rows(u: pd.DataFrame) -> pd.DataFrame:
    return u[~u.hold].reset_index(drop=True)


# ---------- 국건영 P2 ----------
KN_P2 = [
    "id", "sex", "age", "wt_itvex", "psu", "kstrata", "he_ldl_drct", "di2_2", "di2_dg",
    "lw_ms", "lw_mp_a", "lw_ms_a", "lw_pr_1", "lw_oc",
    "he_bmi", "he_wc", "he_sbp", "he_dbp", "bs3_1", "bd1_11", "pa_aerobic", "edu", "ho_incm",
    "di1_dg", "di1_2", "de1_dg", "he_hlfh1", "he_hlfh2", "he_hlfh3",
    "n_en", "n_fat", "n_sfa", "n_chol",
]  # fmt: skip


def knhanes_p2() -> pd.DataFrame:
    """P2 대상: 여성 40~64세, 이상지질혈증 진단·약 없음, 직접 LDL 측정. 결과 = 직접 LDL ≥ 160."""
    fr = []
    for y in U.KN_YEARS:
        p = [p for p in glob.glob(f"{U.KNHANES_DIR}/HN{y}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, m = pyreadstat.read_sav(p, metadataonly=True)
        n = {c.lower(): c for c in m.column_names}
        d, _ = pyreadstat.read_sav(p, usecols=[n[c] for c in KN_P2 if c in n])
        d.columns = [c.lower() for c in d.columns]
        d["year"] = 2000 + y
        fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    d = d[(d.sex == 2) & d.age.between(40, 64) & (d.di2_dg != 1) & (d.di2_2 != 1) & d.he_ldl_drct.notna()].copy()
    d["y"] = (d.he_ldl_drct >= 160).astype(int)
    return d.reset_index(drop=True)


# ---------- P1 타깃 (사전 기록 2절) ----------
def p1_labels(u: pd.DataFrame) -> pd.DataFrame:
    """행마다 P1a(확인된 발생)·P1b(LDL 160만) 라벨과 확인 상태를 붙인다.

    status: neg(P0 음성) / med(약 시작 발생) / confirmed / disconfirmed(다음 측정 < 160, 약 없음) / unconfirmable(다음 측정 없음)
    P1a: confirmed·med = 1, neg·disconfirmed = 0, unconfirmable = 결측(주 분석 제외)
    P1b: 창 안 LDL 160 이상 기록이 있으면 1, P0 음성 0, 약 시작으로만 잡힌 발생은 결측(제외)
    """
    from ai_worker.risk_model.eda.swan_eda import load_followup
    from ai_worker.risk_model.model2_cohort import followup as m2_followup

    fa = _quiet(load_followup)
    fa = fa[fa.ldl.notna() | fa.med].sort_values(["SWANID", "visit"])
    fb = _quiet(m2_followup).sort_values(["SWANID", "age"])
    by_a = {s: g for s, g in fa.groupby("SWANID")}
    by_b = {s: g for s, g in fb.groupby("SWANID")}
    status, ldl_hit = [], []
    for r in u.itertuples():
        if r.y == 0:
            status.append("neg")
            ldl_hit.append(False)
            continue
        if r.src == "A":
            g = by_a.get(r.sid, pd.DataFrame(columns=fa.columns))
            inside, t = g[g.visit.between(1, 3)], "visit"
        else:
            g = by_b.get(r.sid, pd.DataFrame(columns=fb.columns))
            g = g[g.age > r.age + 0.25]
            inside, t = g[(g.age - r.age) <= 3], "age"
        hits = inside[inside.ldl >= 160]
        ldl_hit.append(len(hits) > 0)
        first_med = inside[inside.med == True]  # noqa: E712
        if len(hits) == 0 or (len(first_med) and first_med[t].iloc[0] <= hits[t].iloc[0]):
            status.append("med")  # 약 시작이 먼저(또는 약으로만) 잡힌 발생
            continue
        nxt = g[g[t] > hits[t].iloc[0]]
        if nxt.empty:
            status.append("unconfirmable")
        elif bool(nxt.med.iloc[0]) or (nxt.ldl.iloc[0] >= 160):
            status.append("confirmed")
        else:
            status.append("disconfirmed")
    out = u.copy()
    out["p1_status"] = status
    out["ldl_hit"] = ldl_hit
    out["y_p1a"] = out.p1_status.map({"neg": 0, "disconfirmed": 0, "confirmed": 1, "med": 1, "unconfirmable": np.nan})
    out["y_p1b"] = np.where(out.y == 0, 0, np.where(out.ldl_hit, 1, np.nan))
    return out


# ---------- P2 변수 (사전 기록 2절 코드 처리) ----------
P2_SETS = {
    "K0": ["age"],
    "K1": ["age", "meno_nat", "meno_surg", "meno_oth", "ysm"],
}
P2_SETS["K2"] = P2_SETS["K1"] + [
    "bmi", "waist", "sbp", "dbp", "smoke", "alc", "aerobic", "edu", "inc",
    "htn", "bpmed", "dm", "fhx", "menarche", "preg", "oc",
]  # fmt: skip
P2_SETS["K3"] = P2_SETS["K2"] + ["l_en", "l_fat", "l_sfa", "l_chol"]


def p2_features(d: pd.DataFrame) -> pd.DataFrame:
    x = pd.DataFrame(index=d.index)
    x["age"] = d.age.astype(float)
    ms = d.lw_ms
    x["meno_nat"] = (ms == 5).astype(float)
    x["meno_surg"] = (ms == 6).astype(float)
    x["meno_oth"] = ms.isin([3, 4, 7]).astype(float)
    unk = ms == 9
    for c in ["meno_nat", "meno_surg", "meno_oth"]:
        x.loc[unk, c] = np.nan
    mpa = d.lw_mp_a.where(d.lw_mp_a.between(25, 64))
    x["ysm"] = np.where(ms == 2, 0.0, np.where(ms.isin([5, 6]), d.age - mpa, np.nan))
    x.loc[x.ysm < 0, "ysm"] = np.nan
    x["bmi"], x["waist"], x["sbp"], x["dbp"] = d.he_bmi, d.he_wc, d.he_sbp, d.he_dbp
    x["smoke"] = np.select([d.bs3_1.isin([1, 2]), d.bs3_1.isin([3, 8])], [1.0, 0.0], np.nan)
    x["alc"] = np.select([d.bd1_11.between(1, 6), d.bd1_11 == 8], [d.bd1_11, 1.0], np.nan)
    x["aerobic"] = d.pa_aerobic.where(d.pa_aerobic.isin([0, 1]))
    x["edu"] = d.edu.where(d.edu.between(1, 4))
    x["inc"] = d.ho_incm.where(d.ho_incm.between(1, 4))
    x["htn"] = d.di1_dg.where(d.di1_dg.isin([0, 1]))
    x["bpmed"] = np.select([d.di1_2 == 1, d.di1_2.isin([2, 3, 4, 5, 8])], [1.0, 0.0], np.nan)
    x["dm"] = d.de1_dg.where(d.de1_dg.isin([0, 1]))
    fh = d[["he_hlfh1", "he_hlfh2", "he_hlfh3"]]
    x["fhx"] = np.where((fh == 1).any(axis=1), 1.0, np.where(fh.isin([0, 8]).all(axis=1), 0.0, np.nan))
    x["menarche"] = d.lw_ms_a.where(d.lw_ms_a.between(9, 25))
    x["preg"] = np.select([d.lw_pr_1.between(0, 30), d.lw_pr_1 == 88], [d.lw_pr_1, 0.0], np.nan)
    x["oc"] = np.select([d.lw_oc == 1, d.lw_oc == 2], [1.0, 0.0], np.nan)
    for c, s in [("l_en", "n_en"), ("l_fat", "n_fat"), ("l_sfa", "n_sfa"), ("l_chol", "n_chol")]:
        x[c] = np.log1p(d[s].where(d[s] >= 0))
    for c in ["y", "year", "psu", "kstrata", "wt_itvex", "id"]:
        x[c] = d[c].to_numpy()
    return x
