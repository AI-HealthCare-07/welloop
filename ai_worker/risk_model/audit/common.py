"""재검증 공통 자료 — SWAN 통합 코호트(학습·잠긴 홀드아웃)와 국건영 P2 자료.

기존 코드(unified_pct_model 등)는 수정하지 않고 함수만 불러 쓴다.
"""

from __future__ import annotations

import contextlib
import glob
import io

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
    "sex", "age", "wt_itvex", "psu", "kstrata", "he_ldl_drct", "di2_2", "di2_dg",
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
