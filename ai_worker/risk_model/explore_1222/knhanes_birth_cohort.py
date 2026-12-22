# ruff: noqa: B023  (반복문 안의 함수는 같은 회차에서 바로 호출한다)
"""국건영 두 시기(2008~2011, 2021~2024)에서 같은 해에 태어난 여성 집단을 따라가 본다.

같은 사람을 따라간 것이 아니다(표본은 매번 새로 뽑힌다). 집계만 출력한다.

실행 (저장소 루트):
PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/knhanes_birth_cohort.py
"""

import glob

import numpy as np
import pandas as pd
import pyreadstat

from app.ai import unified_model as svc

DIR = "data/raw/knhanes"
COLS = ["sex", "age", "wt_itvex", "DI2_2", "HE_LDL_drct", "HE_chol", "HE_HDL_st2", "HE_TG"]
P1, P2 = (8, 9, 10, 11), (21, 22, 23, 24)
SEED = 20261222


def load(years):
    fr = []
    for y in years:
        path = [p for p in glob.glob(f"{DIR}/HN{y:02d}_*.sav") if p.lower().endswith("_all.sav")][0]
        _, meta = pyreadstat.read_sav(path, metadataonly=True)
        names = {c.lower(): c for c in meta.column_names}
        miss = [c for c in COLS if c.lower() not in names]
        if miss:
            print(f"  20{y:02d}: 없는 변수 {miss}")
        df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in COLS if c.lower() in names])
        df.columns = [c.lower() for c in df.columns]
        fr.append(df.assign(year=2000 + y))
    d = pd.concat(fr, ignore_index=True)
    d = d[(d.sex == 2) & d.wt_itvex.notna()].copy()
    ok = d.he_chol.notna() & d.he_hdl_st2.notna() & d.he_tg.notna() & (d.he_tg < 400)
    d["ldl"] = (d.he_chol - d.he_hdl_st2 - d.he_tg / 5).where(ok)
    d["birth"] = d.year - d.age
    return d


def wavg(x, w):
    return float(np.average(x, weights=w))


d1, d2 = load(P1), load(P2)
for nm, d in (("2008~2011", d1), ("2021~2024", d2)):
    g = d[d.age.between(40, 62)]
    print(
        f"{nm} 여성 40~62세 {len(g):,}명. 약 문항 코드별 가중 비율: "
        + ", ".join(f"{c}: {w / g.wt_itvex.sum():.1%}" for c, w in g.groupby(g.di2_2.fillna(-1)).wt_itvex.sum().items())
        + f" / 계산 LDL 있음 {g.ldl.notna().mean():.1%}, 직접 LDL 있음 {g.he_ldl_drct.notna().mean():.1%}"
    )


def prep(d):
    d = d[d.ldl.notna() & d.di2_2.notna() & (d.di2_2 != 9)].copy()
    d["med"] = d.di2_2.isin([1, 2, 3, 4])
    d["state"] = d.med | (d.ldl >= 160)
    d["hi"] = (d.ldl >= 160) & ~d.med
    return d


d1, d2 = prep(d1), prep(d2)
rng = np.random.default_rng(SEED)


def stats(g):
    return dict(
        n=len(g),
        age=wavg(g.age, g.wt_itvex),
        state=wavg(g.state, g.wt_itvex),
        med=wavg(g.med, g.wt_itvex),
        hi=wavg(g.hi, g.wt_itvex),
        ldl_all=wavg(g.ldl, g.wt_itvex),
        ldl_nomed=wavg(g.ldl[~g.med], g.wt_itvex[~g.med]),
    )


def boot(g1, g2, f, n=500):
    out = []
    for _ in range(n):
        a = g1.iloc[rng.integers(0, len(g1), len(g1))]
        b = g2.iloc[rng.integers(0, len(g2), len(g2))]
        out.append(f(stats(a), stats(b)))
    return np.percentile(out, [2.5, 97.5])


print("\n===== A. 같은 출생 연도 집단: 2008~2011 → 2021~2024 (약 13년) =====")
print(
    "| 출생 연도 | 시기 | 여성 수 | 평균 나이 | 약 복용 | 약 없이 160 이상 | 둘 중 하나 | LDL-C 평균(전체) | LDL-C 평균(약 안 먹는 사람) |"
)
print("|---|---|---|---|---|---|---|---|---|")
rows = []
for b0, b1 in ((1959, 1961), (1962, 1964), (1965, 1967), (1968, 1970)):
    g1, g2 = d1[d1.birth.between(b0, b1)], d2[d2.birth.between(b0, b1)]
    s1, s2 = stats(g1), stats(g2)
    for nm, s in (("2008~2011", s1), ("2021~2024", s2)):
        print(
            f"| {b0}~{b1} | {nm} | {s['n']:,} | {s['age']:.1f} | {s['med']:.1%} | {s['hi']:.1%} | {s['state']:.1%} | {s['ldl_all']:.1f} | {s['ldl_nomed']:.1f} |"
        )
    yrs = s2["age"] - s1["age"]
    net = lambda a, b: (b["state"] - a["state"]) / (1 - a["state"])  # noqa: E731
    n0 = net(s1, s2)
    lo, hi = boot(g1, g2, net)
    to3 = lambda v: 1 - (1 - v) ** (3 / yrs)  # noqa: E731
    dl = lambda a, b: b["ldl_nomed"] - a["ldl_nomed"]  # noqa: E731
    l0, l1 = boot(g1, g2, dl)
    rows.append((b0, b1, s1["age"], s2["age"], yrs, n0, lo, hi, to3(n0), to3(lo), to3(hi), dl(s1, s2), l0, l1))
print(
    "\n| 출생 연도 | 나이 | 간격 | 순증가 (95%) | 3년으로 환산 (95%) | 약 안 먹는 사람 LDL-C 평균 변화 (95%) | 연간 |"
)
print("|---|---|---|---|---|---|---|")
for b0, b1, a1, a2, yrs, n0, lo, hi, t0, tl, th, dl0, l0, l1 in rows:
    print(
        f"| {b0}~{b1} | {a1:.1f} → {a2:.1f} | {yrs:.1f}년 | {n0:.1%} ({lo:.1%}~{hi:.1%}) | {t0:.1%} ({tl:.1%}~{th:.1%}) | {dl0:+.1f} ({l0:+.1f}~{l1:+.1f}) | {dl0 / yrs:+.2f} |"
    )

print("\n===== B. 같은 나이, 다른 시기 (시대 변화) =====")
print("| 나이 | 시기 | 여성 수 | 약 복용 | 약 없이 160 이상 | 둘 중 하나 | LDL-C 평균(약 안 먹는 사람) |")
print("|---|---|---|---|---|---|---|")
for a, b in ((42, 44), (45, 47), (48, 50), (51, 53), (54, 56), (57, 59)):
    for nm, d in (("2008~2011", d1), ("2021~2024", d2)):
        s = stats(d[d.age.between(a, b)])
        print(
            f"| {a}~{b} | {nm} | {s['n']:,} | {s['med']:.1%} | {s['hi']:.1%} | {s['state']:.1%} | {s['ldl_nomed']:.1f} |"
        )

print("\n===== C. 한 시기 안의 나이대 차이로 역산 (22절 방식) 과 비교 =====")
for nm, d in (("2008~2011", d1), ("2021~2024", d2)):
    s0, s1_ = stats(d[d.age.between(42, 44)]), stats(d[d.age.between(54, 56)])
    v = (s1_["state"] - s0["state"]) / (1 - s0["state"])
    print(f"{nm}: 42~44세 → 54~56세 순증가 {v:.1%}, 3년 환산 {1 - (1 - v) ** 0.25:.1%}")

print("\n===== D. 3년 확률 모델을 2008~2011년 여성에게 적용 (아직 해당하지 않는 여성, 42~56세) =====")
at = d1[~d1.state & d1.ldl.between(25, 159.999) & d1.age.between(42, 56)]
for b0, b1 in ((1959, 1961), (1962, 1964), (1965, 1967), (1968, 1970)):
    g = at[at.birth.between(b0, b1)]
    if len(g) < 30:
        print(f"{b0}~{b1}: 대상 {len(g)}명, 적어서 생략")
        continue
    pr = {
        st: wavg([svc.predict(float(v), int(x), st).probability for v, x in zip(g.ldl, g.age, strict=True)], g.wt_itvex)
        for st in ("pre", "post")
    }
    print(
        f"{b0}~{b1}: 대상 {len(g):,}명, 평균 나이 {wavg(g.age, g.wt_itvex):.1f}, 예측 평균 {pr['pre']:.1%}~{pr['post']:.1%} (모두 폐경 전~모두 폐경 후)"
    )

print("\n===== E. 모델의 3년 확률을 나이대별로 이어 붙인 13년 누적과 비교 =====")
print("각 나이대의 '아직 해당하지 않는 여성'에게 서비스 모듈을 적용한 평균을 3년씩 네 번, 1년 한 번 이어 붙였다.")
both = pd.concat([d1, d2], ignore_index=True)
risk = both[~both.state & both.ldl.between(25, 159.999)]


def band_p(a0, st, src):
    g = src[src.age.between(a0, a0 + 2)]
    return wavg(
        [svc.predict(float(v), int(min(x, 59)), st).probability for v, x in zip(g.ldl, g.age, strict=True)], g.wt_itvex
    )


for b0, b1, a1, a2, _yrs, n0, lo, hi, *_ in rows:
    start = int(round(a1)) - 1
    for src_nm, src in (
        ("두 시기 합침", risk),
        ("2021~2024만", risk[risk.year >= 2021]),
        ("2008~2011만", risk[risk.year <= 2011]),
    ):
        out = {}
        for st_rule in ("pre", "post", "나이로"):
            surv = 1.0
            for k in range(4):
                a0 = start + 3 * k
                st = (
                    st_rule
                    if st_rule != "나이로"
                    else ("pre" if a0 + 1 < 47 else "early" if a0 + 1 < 50 else "late" if a0 + 1 < 52 else "post")
                )
                surv *= 1 - band_p(a0, st, src)
            a0 = start + 12
            st = st_rule if st_rule != "나이로" else "post"
            surv *= (1 - band_p(a0, st, src)) ** (1 / 3)
            out[st_rule] = 1 - surv
        print(
            f"{b0}~{b1} ({a1:.1f}→{a2:.1f}세) [{src_nm}] 모델 누적: 모두 폐경 전 {out['pre']:.1%}, 나이로 단계 가정 {out['나이로']:.1%}, 모두 폐경 후 {out['post']:.1%} / 출생 세대 순증가 {n0:.1%} ({lo:.1%}~{hi:.1%})"
        )
