"""CHARLS 외부 검증 실패 원인 진단 — **사후 탐색** (검증 결과를 본 뒤에 정한 분석, 모델 불변).

배경
    CHARLS 외부 검증(사전 기록 b1abfa1, 결과 f64c6f4)에서 통합 후보 AUROC 0.608, LDL 단독 0.620으로
    사전 기준(0.75)에 못 미쳤다. 이 스크립트는 "왜 LDL조차 약했나"를 설명할 단서를 찾는다.
    결과는 검증 결과를 바꾸지 않으며, 여기서 나온 아이디어로 모델을 고치면 새 검증이 필요하다(DR-026).

질문
    D1. 약 복용만으로 잡힌 발생자는 누구인가 — 2011 특성(TG·혈당·고혈압·당뇨·심장질환) 비교
    D2. 2011→2015 사이 LDL 측정이 달라졌나 — 같은 사람의 (직접값 − 계산값) 차이, 같은 나이대 평균
    D3. 같은 사람의 LDL이 4년 사이 얼마나 유지되나 — CHARLS 2011→2015 vs SWAN V0→V4 상관
    D4. 4년 안에 LDL 160을 넘는 비율 — CHARLS vs SWAN
    D5. 상관(D3)만으로 설명되는 LDL 단독 AUROC 상한 — 이변량 정규 모의실험 vs 실제

주의
    - SWAN은 두 홀드아웃 합집합을 뺀다(unified_pct_model.holdout_ids). 모델 선택에 쓰지 않는 기술 통계다.
    - 집계 수치만 출력한다(DR-015·016, CHARLS 이용 약관).

실행
    uv run python -m ai_worker.risk_model.charls_diagnostics
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ai_worker.risk_model.charls_validation import load, outcome, read, select
from ai_worker.risk_model.eda.swan_eda import build_cohort, label, load_baseline, load_followup
from ai_worker.risk_model.unified_pct_model import holdout_ids

SEED = 20261207


def extra(d: pd.DataFrame) -> pd.DataFrame:
    hs = read(
        "2011/questionnaire/health_status_and_functioning.dta", ["ID", "da007_1_", "da007_3_", "da007_7_", "da007_8_"]
    )
    bl = read("2011/blood/Blood_20140429.dta", ["ID", "newglu", "newhba1c"])
    bio = read("2011/questionnaire/biomarkers.dta", ["ID", "qi002", "ql002", "qa003", "qa007", "qa011"])
    hs15 = read("2015/questionnaire/Health_Status_and_Functioning.dta", ["ID", "da007_1_", "da007_3_"])
    hs15 = hs15.rename(columns={"ID": "id15", "da007_1_": "htn15", "da007_3_": "dm15"}).drop_duplicates("id15")
    out = (
        d.merge(hs, on="ID", how="left", suffixes=("", "_x"))
        .merge(bl, on="ID", how="left")
        .merge(bio, on="ID", how="left")
    )
    out = out.merge(hs15, on="id15", how="left")
    h = out.qi002.where(out.qi002.between(120, 200)) / 100
    w = out.ql002.where(out.ql002.between(25, 200))
    out["bmi"] = w / h**2
    bp = out[["qa003", "qa007", "qa011"]]
    out["sbp"] = bp.where((bp >= 60) & (bp <= 260)).mean(axis=1)
    return out


def pct(s: pd.Series) -> str:
    return f"{s.mean() * 100:.0f}%" if len(s) else "-"


def d1(c: pd.DataFrame) -> None:
    print("=== D1. 발생 유형별 2011 특성 (주 분석 대상, 판정 가능자) ===")
    high = c.bl_ldl >= 160
    groups = {
        "미발생": c.y == 0,
        "LDL 160 이상 발생": (c.y == 1) & high,
        "양약 응답만으로 발생": (c.y == 1) & ~high,
    }
    print(
        "| 구분 | 인원 | 나이 | 2011 LDL | 2011 TG 중앙값 | 2011 HDL | 공복혈당 | HbA1c | BMI | 수축기 | 고혈압 진단 | 당뇨 진단 | 심장질환 | 2015 LDL |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, m in groups.items():
        s = c[m]
        print(
            f"| {name} | {len(s)} | {s.age.mean():.1f} | {s.newldl.mean():.0f} | {s.newtg.median():.0f} | "
            f"{s.newhdl.mean():.0f} | {s.newglu.mean():.0f} | {s.newhba1c.mean():.1f} | {s.bmi.mean():.1f} | "
            f"{s.sbp.mean():.0f} | {pct(s.da007_1_ == 1)} | {pct(s.da007_3_ == 1)} | {pct(s.da007_7_ == 1)} | "
            f"{s.bl_ldl.mean():.0f} |"
        )
    s = c[groups["양약 응답만으로 발생"]]
    print(
        f"  양약 응답만 발생자의 2015 상태: 2015 LDL 있음 {int(s.bl_ldl.notna().sum())}명(평균 {s.bl_ldl.mean():.0f}), "
        f"2015 고혈압 진단 {pct(s.htn15 == 1)}, 2015 당뇨 진단 {pct(s.dm15 == 1)}"
    )
    tg_hi = c.newtg >= 150
    print(
        f"  2011 TG 150 이상 비율: 미발생 {pct(tg_hi[groups['미발생']])}, LDL 발생 {pct(tg_hi[groups['LDL 160 이상 발생']])}, "
        f"양약만 {pct(tg_hi[groups['양약 응답만으로 발생']])}"
    )


def d2(d: pd.DataFrame, c: pd.DataFrame) -> None:
    print("\n=== D2. 2011→2015 LDL 측정 비교 ===")
    both = c[c.newldl.notna() & c.bl_ldl.notna() & ~c.west15_yes & c.fried11.notna() & c.fried15.notna()]
    g11, g15 = both.newldl - both.fried11, both.bl_ldl - both.fried15
    print(
        f"  같은 사람(주 대상, 2015 약 없음, n={len(both)}): (직접 − 계산) 2011 평균 {g11.mean():+.1f}, 2015 평균 {g15.mean():+.1f}"
    )
    print(
        f"  같은 사람의 4년 변화: 직접 LDL {(both.bl_ldl - both.newldl).mean():+.1f}, 계산 LDL {(both.fried15 - both.fried11).mean():+.1f}, "
        f"TC {(both.bl_cho - both.newcho).mean():+.1f}, HDL {(both.bl_hdl - both.newhdl).mean():+.1f}, "
        f"TG 중앙값 {both.newtg.median():.0f}→{both.bl_tg.median():.0f}"
    )
    # 같은 나이대 단면 비교 (모든 여성, 약 복용 정보와 관계없이 혈액이 있는 사람)
    bl15 = read("2015/blood/Blood.dta", ["ID", "bl_ldl"]).rename(columns={"ID": "id15"})
    demo15 = read("2015/questionnaire/Demographic_Background.dta", ["ID", "ba000_w2_3", "ba004_w3_1"]).rename(
        columns={"ID": "id15"}
    )
    w15 = demo15.merge(bl15, on="id15")
    w15 = w15[(w15.ba000_w2_3 == 2) & w15.bl_ldl.notna()].assign(age=lambda x: 2015 - x.ba004_w3_1)
    w11 = d[(d.rgender == 2) & d.newldl.notna()]
    print("  같은 나이대 여성 단면 평균 LDL (직접값): | 나이 | 2011 | 2015 |")
    for lo, hi in [(45, 49), (50, 54), (55, 59)]:
        a, b = w11[w11.age.between(lo, hi)].newldl, w15[w15.age.between(lo, hi)].bl_ldl
        print(f"    | {lo}~{hi} | {a.mean():.1f} (n={len(a)}) | {b.mean():.1f} (n={len(b)}) |")


def swan_pairs() -> tuple[pd.DataFrame, pd.DataFrame]:
    """SWAN 모델 1 코호트(홀드아웃 합집합 제외): V0 LDL과 V4 LDL(약 미복용), 4년 LDL 160 이상 결과."""
    with contextlib.redirect_stdout(io.StringIO()):
        base, fu = load_baseline(), load_followup()
        cohort = build_cohort(base, fu)
        h1, h2 = holdout_ids()
    keep = cohort[~cohort.index.isin(h1 | h2)]
    v4 = fu[(fu.visit == 4)].set_index("SWANID")
    pair = keep.join(v4[["ldl", "med"]], how="inner")
    pair = pair[pair.ldl.notna() & ~pair.med.astype(bool)]
    with contextlib.redirect_stdout(io.StringIO()):
        lab4 = label(fu, keep, window=4, include_med=False)
        lab4c = label(fu, keep, window=4, include_med=True)
    return pair, lab4.assign(yc=lab4c.y.reindex(lab4.index))


def ceiling_auc(mu0: float, sd0: float, mu1: float, sd1: float, r: float, n: int = 200_000) -> tuple[float, float]:
    """기저 LDL < 160인 사람에서, 4년 뒤 LDL >= 160을 기저 LDL로 가려낼 때의 AUROC (이변량 정규 가정)."""
    rng = np.random.default_rng(SEED)
    z0 = rng.standard_normal(n)
    z1 = r * z0 + np.sqrt(1 - r**2) * rng.standard_normal(n)
    x0, x1 = mu0 + sd0 * z0, mu1 + sd1 * z1
    m = x0 < 160
    y = (x1[m] >= 160).astype(int)
    return float(roc_auc_score(y, x0[m])), float(y.mean())


def main() -> None:
    warnings.filterwarnings("ignore")
    d = extra(load())
    c = select(d, "newldl", verbose=False)
    c["y"] = outcome(c, "bl_ldl", with_med=True)
    cd = c[c.y.notna()]
    d1(cd)
    d2(d, c)

    print("\n=== D3. 같은 사람의 LDL 4년 안정성 (약 미복용, 기저 LDL < 160 대상) ===")
    ch = c[c.bl_ldl.notna() & ~c.west15_yes]
    r_ch = ch.newldl.corr(ch.bl_ldl)
    rs_ch = ch.newldl.corr(ch.bl_ldl, method="spearman")
    rf = ch.dropna(subset=["fried11", "fried15"])
    sw, sw_lab = swan_pairs()
    r_sw = sw.LDLRESU0.corr(sw.ldl)
    rs_sw = sw.LDLRESU0.corr(sw.ldl, method="spearman")
    print("| 자료 | 인원 | 기저 평균 (SD) | 4년 뒤 평균 (SD) | 피어슨 r | 스피어만 |")
    print("|---|---|---|---|---|---|")
    print(
        f"| CHARLS 직접값 2011→2015 | {len(ch)} | {ch.newldl.mean():.1f} ({ch.newldl.std():.1f}) | "
        f"{ch.bl_ldl.mean():.1f} ({ch.bl_ldl.std():.1f}) | {r_ch:.2f} | {rs_ch:.2f} |"
    )
    print(
        f"| CHARLS 계산값 2011→2015 | {len(rf)} | {rf.fried11.mean():.1f} ({rf.fried11.std():.1f}) | "
        f"{rf.fried15.mean():.1f} ({rf.fried15.std():.1f}) | {rf.fried11.corr(rf.fried15):.2f} | "
        f"{rf.fried11.corr(rf.fried15, method='spearman'):.2f} |"
    )
    print(
        f"| SWAN 계산값 V0→V4 | {len(sw)} | {sw.LDLRESU0.mean():.1f} ({sw.LDLRESU0.std():.1f}) | "
        f"{sw.ldl.mean():.1f} ({sw.ldl.std():.1f}) | {r_sw:.2f} | {rs_sw:.2f} |"
    )

    print("\n=== D4·D5. 4년 뒤 한 번 잰 LDL이 160 이상인 비율과 LDL 단독 AUROC (D3와 같은 대상: 약 미복용) ===")
    print("| 자료 | 인원 | 4년 뒤 LDL 160 이상 | 비율 | LDL 단독 AUROC (실제) | 상관만으로 본 값 (모의) | 모의 비율 |")
    print("|---|---|---|---|---|---|---|")
    for name, x0, x1, r in [
        ("CHARLS 직접값", ch.newldl, ch.bl_ldl, r_ch),
        ("CHARLS 계산값", rf.fried11, rf.fried15, rf.fried11.corr(rf.fried15)),
        ("SWAN 계산값", sw.LDLRESU0, sw.ldl, r_sw),
    ]:
        y = (x1 >= 160).astype(int).to_numpy()
        cap, rate = ceiling_auc(x0.mean(), x0.std(), x1.mean(), x1.std(), r)
        print(
            f"| {name} | {len(y):,} | {int(y.sum())} | {y.mean() * 100:.1f}% | {roc_auc_score(y, x0):.3f} | "
            f"{cap:.3f} | {rate * 100:.1f}% |"
        )
    print("  (모의: 기저 < 160 대상의 기저·4년 뒤 평균·SD·상관을 이변량 정규로 놓고 20만 명을 뽑아 계산)")
    print(
        f"  참고 — SWAN 1~4년 중 어느 방문이든 LDL 160 이상: {sw_lab.y.mean() * 100:.1f}% (n={len(sw_lab)}), "
        f"약 시작 포함 복합: {sw_lab.yc.mean() * 100:.1f}% / CHARLS 주 분석 복합(4년 한 시점): {cd.y.mean() * 100:.1f}%"
    )


if __name__ == "__main__":
    main()
