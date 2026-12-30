"""12/22 추가 탐색: 지금까지 안 해 본 세 가지. 집계만 출력. 홀드아웃 참여자(모델 1·2 합집합) 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222.py

E1. 약 시작으로 빠진 쌍 보정 — 값 예측 선이 낮게 치우쳤나 (가중 보정, 절단 회귀, 약 효과 되돌림)
E2. 검사 시기(회차) 효과 분리 — 예측 선의 오름세에 시기 효과가 섞였나
E3. 아직 넣어 보지 않은 검사 항목(인슐린·SHBG·테스토스테론·DHEAS·ApoA1·Lp(a)·PAI-1·tPA·피브리노겐·VII인자·인종)
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from scipy import optimize, stats
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model.model2_cohort import clean, visit_file
from ai_worker.risk_model.unified_pct_model import holdout_ids

warnings.filterwarnings("ignore")
ST = lf.STAGES
BASE = ["ldl", "age", *ST]
PERSONAS = [
    (48, "early", 100),
    (48, "early", 130),
    (48, "early", 150),
    (52, "late", 130),
    (52, "late", 150),
    (55, "post", 130),
    (55, "post", 150),
]


def panel_all() -> pd.DataFrame:
    """약·호르몬제 방문을 빼지 않고 표시만 한 전체 방문."""
    with contextlib.redirect_stdout(io.StringIO()):
        b = lf.load_baseline()
    rows = [
        pd.DataFrame(
            {
                "sid": b.index,
                "visit": 0,
                "age": b.AGE0.to_numpy(),
                "status": b.STATUS0.to_numpy(),
                "ldl": b.LDLRESU0.to_numpy(),
                "med": b.med0.to_numpy(),
                "hrt": b.hrt0.to_numpy(),
            }
        )
    ]
    for v in lf.LIPID_VISITS:
        d = lf.read_visit(v)
        rows.append(
            pd.DataFrame(
                {
                    "sid": d.index,
                    "visit": v,
                    "age": d.age0.to_numpy(),
                    "status": d.status.to_numpy(),
                    "ldl": d.ldl.to_numpy(),
                    "med": d.med.to_numpy(),
                    "hrt": d.hrt.to_numpy(),
                }
            )
        )
    p = pd.concat(rows, ignore_index=True).sort_values(["sid", "visit"])
    p["med"] = p.med.fillna(False).astype(bool)
    p["hrt"] = p.hrt.fillna(False).astype(bool)
    p["med_ever"] = p.groupby("sid").med.cummax()
    p["stage"] = p.status.map(lf.STAGE)
    return p[p.age.notna()]


def design(d: pd.DataFrame, cols: tuple[str, ...] | list[str] = ()) -> np.ndarray:
    h = d.h.to_numpy(float)
    base = [d[c].to_numpy(float) for c in [*BASE, *cols]]
    return np.column_stack([*base, h, *[b * h for b in base]])


def persona_frame(h: int) -> pd.DataFrame:
    d = pd.DataFrame(PERSONAS, columns=["age", "stage", "ldl"]).astype({"age": float, "ldl": float})
    for s in ST:
        d[s] = (d.stage == s).astype(float)
    d["h"] = float(h)
    return d


def cv_pred(d: pd.DataFrame, cols: tuple[str, ...] | list[str] = (), w: np.ndarray | None = None) -> np.ndarray:
    out = np.full(len(d), np.nan)
    for tr, te in GroupKFold(5).split(d, groups=d.sid):
        a, b = d.iloc[tr], d.iloc[te]
        out[te] = (
            LinearRegression()
            .fit(design(a, cols), a.ldl_t, sample_weight=None if w is None else w[tr])
            .predict(design(b, cols))
        )
    return out


def boot_ci(sid: np.ndarray, fn, n: int = 500, seed: int = 20261222) -> tuple[float, float]:
    ids = np.unique(sid)
    idx = {u: np.where(sid == u)[0] for u in ids}
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        k = np.concatenate([idx[u] for u in rng.choice(ids, len(ids))])
        with contextlib.suppress(ValueError):
            out.append(fn(k))
    return tuple(np.percentile(out, [2.5, 97.5]))


pa = panel_all()
h1, h2 = holdout_ids()
pa = pa[~pa.sid.isin(h1 | h2)].copy()
p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt].copy()
m = lf.build_pairs(p)
print(f"쌍 {len(m):,}, 사람 {m.sid.nunique():,} (약 전·호르몬제 미사용, 지금 학습과 같은 쌍)")

# ======================= E1 =======================
print("\n===== E1. 약 시작으로 빠진 쌍 보정 =====")
s = p[p.age.between(*lf.START_AGE) & (p.ldl >= lf.START_LDL[0]) & (p.ldl < lf.START_LDL[1]) & p.stage.notna()]
c = s.merge(
    pa[["sid", "visit", "age", "ldl", "med_ever", "hrt"]].rename(
        columns={"visit": "visit_t", "age": "age_t", "ldl": "ldl_t", "med_ever": "med_t", "hrt": "hrt_t"}
    ),
    on="sid",
)
c = c[(c.visit_t > c.visit) & (c.age_t <= lf.END_AGE_MAX) & ~c.hrt_t]
c["h"] = c.age_t - c.age
c = c[c.h.between(*lf.HORIZON)].copy()
for st in ST:
    c[st] = (c.stage == st).astype(float)
c = c[c.med_t | c.ldl_t.notna()].reset_index(drop=True)  # 약 전인데 LDL이 없는 방문은 원래도 쌍이 아니다
c["cens"] = c.med_t.astype(int)
print(
    f"도착 방문에 온 쌍 {len(c):,}개 가운데 약 시작으로 빠진 쌍 {int(c.cens.sum()):,}개 ({c.cens.mean():.1%}), 사람 {c[c.cens == 1].sid.nunique():,}명"
)
print("| 출발 LDL-C | 3년 쌍 | 약 시작으로 빠짐 | 5년 쌍 | 약 시작으로 빠짐 |\n|---|---|---|---|---|")
for lo, hi in lf.LDL_BINS:
    k3, k5 = c[(c.h == 3) & c.ldl.between(lo, hi - 0.01)], c[(c.h == 5) & c.ldl.between(lo, hi - 0.01)]
    print(f"| {lo}~{hi - 1} | {len(k3):,} | {k3.cens.mean():.1%} | {len(k5):,} | {k5.cens.mean():.1%} |")
cm = c[(c.cens == 1) & c.ldl_t.notna()]
# 약 시작 직전(약 전 마지막) LDL
last = p.sort_values("visit").groupby("sid").tail(1).set_index("sid").ldl
starters = c[c.cens == 1].sid.unique()
print(
    f"약 시작한 사람의 약 전 마지막 LDL-C: 평균 {last.reindex(starters).mean():.0f}, 160 이상 {np.mean(last.reindex(starters) >= 160):.0%} / 약 복용 중 도착 LDL-C 평균 {cm.ldl_t.mean():.0f} (n={len(cm):,})"
)

u = c[c.cens == 0].reset_index(drop=True)
X_all, X_u = design(c), design(u)
base_fit = LinearRegression().fit(X_u, u.ldl_t)
# (b) 가중 보정: 약 시작 안 할 확률의 역수
pm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X_all, 1 - c.cens)
pu = pm.predict_proba(X_u)[:, 1]
w = np.clip(1 / pu, None, 10)
print(f"가중 보정: 가중치 중앙값 {np.median(w):.2f}, 95번째 {np.percentile(w, 95):.2f}, 최대 {w.max():.2f}")
ipcw_fit = LinearRegression().fit(X_u, u.ldl_t, sample_weight=w)
# (c) 절단 회귀: 약 복용 중 값은 '약 없었으면 이 값 이상'으로 본다
ct = c[(c.cens == 0) | c.ldl_t.notna()].reset_index(drop=True)
Xt = design(ct)
mu_, sd_ = Xt.mean(0), Xt.std(0)
Z = np.column_stack([np.ones(len(ct)), (Xt - mu_) / sd_])
y, cen = ct.ldl_t.to_numpy(float), ct.cens.to_numpy(bool)


def nll(th: np.ndarray) -> float:
    b, ls = th[:-1], th[-1]
    r = (y - Z @ b) / np.exp(ls)
    return -(stats.norm.logpdf(r[~cen]).sum() - ls * (~cen).sum() + stats.norm.logsf(r[cen]).sum())


b0 = np.linalg.lstsq(Z[~cen], y[~cen], rcond=None)[0]
res = optimize.minimize(nll, np.r_[b0, np.log(np.std(y[~cen] - Z[~cen] @ b0))], method="L-BFGS-B")
tb, tsig = res.x[:-1], float(np.exp(res.x[-1]))
print(
    f"절단 회귀: 수렴 {res.success}, 오차 SD {tsig:.1f} (기준 회귀 잔차 SD {np.std(u.ldl_t - base_fit.predict(X_u)):.1f})"
)
# (d) 약 효과 되돌림: 약 복용 중 값 ÷ 0.7 (약 30% 낮춘다고 가정한 민감도)
ci = ct.copy()
ci.loc[ci.cens == 1, "ldl_t"] = ci.loc[ci.cens == 1, "ldl_t"] / 0.7
imp_fit = LinearRegression().fit(design(ci), ci.ldl_t)

print("\n가상 인물의 예측값 (기준 = 지금 방식. 뒤 숫자는 기준과의 차이)")
print(
    "| 나이·단계·출발 LDL-C | 3년 뒤 기준 | 가중 보정 | 절단 회귀 | 약 효과 되돌림 | 5년 뒤 기준 | 가중 보정 | 절단 회귀 | 약 효과 되돌림 |\n|---|---|---|---|---|---|---|---|---|"
)
out = {}
for hh in (3, 5):
    d = persona_frame(hh)
    X = design(d)
    out[hh] = (
        base_fit.predict(X),
        ipcw_fit.predict(X),
        np.column_stack([np.ones(len(d)), (X - mu_) / sd_]) @ tb,
        imp_fit.predict(X),
    )
for i, (a, stg, l0) in enumerate(PERSONAS):
    cells = []
    for hh in (3, 5):
        b_, i_, t_, d_ = (o[i] for o in out[hh])
        cells += [f"{b_:.1f}", f"{i_ - b_:+.1f}", f"{t_ - b_:+.1f}", f"{d_ - b_:+.1f}"]
    print(f"| {a}세·{stg}·{l0} | " + " | ".join(cells) + " |")
# 범위 위쪽: 기준 잔차 90번째 vs 절단 회귀의 90번째(정규 가정)
r = u.ldl_t - base_fit.predict(X_u)
print(f"범위 위쪽 끝(오차 90번째): 기준 {np.percentile(r, 90):+.1f}, 절단 회귀(정규 가정) {1.2816 * tsig:+.1f}")
# 3년 안 160 이상(또는 약 시작) 비율: 기준 예측이 얼마나 놓치나
k = c[c.h == 3].copy()
k["ev"] = (k.cens == 1) | (k.ldl_t >= 160)
k["p_base"] = 1 - stats.norm.cdf((160 - base_fit.predict(design(k))) / np.std(r))
Xk = design(k)
k["p_tobit"] = 1 - stats.norm.cdf((160 - np.column_stack([np.ones(len(k)), (Xk - mu_) / sd_]) @ tb) / tsig)
print(
    "| 출발 LDL-C (3년 쌍) | 쌍 | 실제 160 이상 또는 약 시작 | 기준 선+범위로 계산한 160 이상 | 절단 회귀로 계산 |\n|---|---|---|---|---|"
)
for lo, hi in lf.LDL_BINS:
    q = k[k.ldl.between(lo, hi - 0.01)]
    print(f"| {lo}~{hi - 1} | {len(q):,} | {q.ev.mean():.1%} | {q.p_base.mean():.1%} | {q.p_tobit.mean():.1%} |")

# ======================= E2 =======================
print("\n===== E2. 검사 시기(회차) 효과 분리 =====")
m = m.reset_index(drop=True)
Xb = design(m)
fb = LinearRegression().fit(Xb, m.ldl_t)
Dt = pd.get_dummies(m.visit_t, prefix="t", drop_first=True).astype(float)
Ds = pd.get_dummies(m.visit, prefix="s", drop_first=True).astype(float)
ft = LinearRegression().fit(np.column_stack([Xb, Dt]), m.ldl_t)
fst = LinearRegression().fit(np.column_stack([Xb, Dt, Ds]), m.ldl_t)
nb = Xb.shape[1]
print(
    "도착 회차 효과(가장 이른 도착 회차 대비, 다른 입력 보정 뒤):",
    {c_: round(float(v), 1) for c_, v in zip(Dt.columns, ft.coef_[nb:], strict=True)},
)
avg_t = float(Dt.mean(0).to_numpy() @ ft.coef_[nb:])
avg_st = float(np.column_stack([Dt, Ds]).mean(0) @ fst.coef_[nb:])
print("가상 인물의 3년·5년 변화량(도착값 − 출발값). 시기 효과는 쌍 평균으로 고정")
print(
    "| 나이·단계·출발 LDL-C | 3년 기준 | 도착 회차 보정 | 출발+도착 회차 보정 | 5년 기준 | 도착 회차 보정 | 출발+도착 회차 보정 |\n|---|---|---|---|---|---|---|"
)
rows = {}
for hh in (3, 5):
    d = persona_frame(hh)
    X = design(d)
    rows[hh] = (
        fb.predict(X) - d.ldl,
        ft.intercept_ + X @ ft.coef_[:nb] + avg_t - d.ldl,
        fst.intercept_ + X @ fst.coef_[:nb] + avg_st - d.ldl,
    )
for i, (a, stg, l0) in enumerate(PERSONAS):
    print(
        f"| {a}세·{stg}·{l0} | "
        + " | ".join(
            f"{float(rows[hh][j].iloc[i] if hasattr(rows[hh][j], 'iloc') else rows[hh][j][i]):+.1f}"
            for hh in (3, 5)
            for j in range(3)
        )
        + " |"
    )
# 5년에서 3년을 뺀 기울기(연간 오름세): 시기 효과를 빼면 달라지나
print("연간 오름세((5년 변화 − 3년 변화) ÷ 2):")
for i, (a, stg, l0) in enumerate(PERSONAS):
    g = [(np.asarray(rows[5][j])[i] - np.asarray(rows[3][j])[i]) / 2 for j in range(3)]
    print(f"  {a}세·{stg}·{l0}: 기준 {g[0]:+.2f}/년, 도착 회차 보정 {g[1]:+.2f}/년, 출발+도착 보정 {g[2]:+.2f}/년")
# 교차검증: 시기 효과를 학습에서만 빼고(시험에는 평균값), 변화량 R²·치우침
pr0, pr1 = np.full(len(m), np.nan), np.full(len(m), np.nan)
for tr, te in GroupKFold(5).split(m, groups=m.sid):
    f0 = LinearRegression().fit(Xb[tr], m.ldl_t.iloc[tr])
    f1 = LinearRegression().fit(np.column_stack([Xb[tr], Dt.iloc[tr]]), m.ldl_t.iloc[tr])
    pr0[te] = f0.predict(Xb[te])
    pr1[te] = f1.intercept_ + Xb[te] @ f1.coef_[:nb] + float(Dt.iloc[tr].mean(0).to_numpy() @ f1.coef_[nb:])
k3 = (m.h == 3).to_numpy()
yy, ss, sid3 = m.ldl_t.to_numpy(float)[k3], m.ldl.to_numpy(float)[k3], m.sid.to_numpy()[k3]


def d_r2(q: np.ndarray) -> float:
    return r2_score(yy[q] - ss[q], pr1[k3][q] - ss[q]) - r2_score(yy[q] - ss[q], pr0[k3][q] - ss[q])


lo, hi = boot_ci(sid3, d_r2)
print(
    f"3년 쌍 {int(k3.sum()):,}개: 변화량 R² 기준 {r2_score(yy - ss, pr0[k3] - ss):.3f} → 시기 보정 학습 {r2_score(yy - ss, pr1[k3] - ss):.3f} (차이 95% {lo:+.3f}~{hi:+.3f}), MAE {np.mean(np.abs(yy - pr0[k3])):.2f} → {np.mean(np.abs(yy - pr1[k3])):.2f}"
)
print("출발 회차별 3년 쌍의 평균 오차(실제 − 예측):")
for v, g in m[k3].assign(e0=yy - pr0[k3], e1=yy - pr1[k3]).groupby("visit"):
    print(f"  출발 V{v}: n={len(g):,}, 기준 {g.e0.mean():+.1f}, 시기 보정 학습 {g.e1.mean():+.1f}")

# ======================= E3 =======================
print("\n===== E3. 아직 넣어 보지 않은 검사 항목 =====")
EXTRA = {
    "INSURES": "인슐린",
    "SHBG": "SHBG",
    "T": "테스토스테론",
    "DHAS": "DHEAS",
    "APOARES": "ApoA1",
    "LPARESU": "Lp(a)",
    "PAIRESU": "PAI-1",
    "TPARESU": "tPA",
    "FIBRESU": "피브리노겐",
    "FACRESU": "VII인자",
}
parts = []
for v in [0, *lf.LIPID_VISITS]:
    path = visit_file(v)
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    use = {f"{k_}{v}": n for k_, n in EXTRA.items() if f"{k_}{v}" in meta.column_names}
    extra_cols = ["RACE"] if v == 0 and "RACE" in meta.column_names else []
    raw, _ = pyreadstat.read_sav(path, usecols=["SWANID", *use, *extra_cols])
    d = pd.DataFrame({"sid": raw.SWANID, "visit": v})
    for col, n in use.items():
        x = clean(raw[col]).to_numpy(float)
        d[n] = np.log(np.where(x > 0, x, np.nan))  # 모두 오른쪽으로 치우친 값이라 로그
    if extra_cols:
        race = pd.DataFrame({"sid": raw.SWANID, "race": clean(raw["RACE"]).to_numpy()})
    parts.append(d)
ex = pd.concat(parts, ignore_index=True)
m3 = m.merge(ex, on=["sid", "visit"], how="left").merge(race, on="sid", how="left")
m3["아시아계(중국·일본)"] = m3.race.isin([2, 3]).astype(float).where(m3.race.notna())
print(
    f"인종 코드 분포(쌍 기준, 코드: 1 흑인 2 중국계 3 일본계 4 백인 5 히스패닉): {m3.drop_duplicates('sid').race.value_counts().sort_index().to_dict()}"
)
# 확률 쪽: 탐색용 확대 코호트(12/21 E1과 같은 정의)
clean_p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt]
s_a = clean_p[
    clean_p.age.between(*lf.START_AGE)
    & (clean_p.ldl >= 25)
    & (clean_p.ldl < 160)
    & clean_p.stage.notna()
    & (clean_p.visit <= 4)
][["sid", "visit", "age", "ldl", "stage"]].copy()
f = s_a.merge(
    pa[["sid", "visit", "age", "ldl", "med"]].rename(columns={"visit": "v2", "age": "a2", "ldl": "l2", "med": "m2"}),
    on="sid",
)
f = f[(f.v2 > f.visit) & (f.a2 - f.age <= 3.5)]
f["ev"] = f.m2 | (f.l2 >= 160)
f["late"] = (f.a2 - f.age) >= 2.5
g = f.groupby(["sid", "visit"]).agg(ev=("ev", "any"), seen=("late", "any")).reset_index()
s_a = s_a.merge(g, on=["sid", "visit"])
s_a = s_a[s_a.ev | s_a.seen].copy()
s_a["y"] = s_a.ev.astype(int)
for st in ST:
    s_a[st] = (s_a.stage == st).astype(float)
s_a = s_a.merge(ex, on=["sid", "visit"], how="left").merge(race, on="sid", how="left")
s_a["아시아계(중국·일본)"] = s_a.race.isin([2, 3]).astype(float).where(s_a.race.notna())
print(f"확률 확대 코호트: 출발 방문 {len(s_a):,}개, {s_a.sid.nunique():,}명, 발생 {s_a.y.mean():.1%}")


def auc_gain(d: pd.DataFrame, col: str) -> tuple[float, float, float, float]:
    d = d[d[col].notna()].reset_index(drop=True)
    yv, sid = d.y.to_numpy(), d.sid.to_numpy()
    p0, p1 = np.zeros(len(d)), np.zeros(len(d))
    for seed in range(3):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(d, yv, sid):
            for cols, out_ in ((BASE, p0), ([*BASE, col], p1)):
                mm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(
                    d.iloc[tr][cols].to_numpy(float), yv[tr]
                )
                out_[te] += mm.predict_proba(d.iloc[te][cols].to_numpy(float))[:, 1] / 3
    lo_, hi_ = boot_ci(sid, lambda q: roc_auc_score(yv[q], p1[q]) - roc_auc_score(yv[q], p0[q]), n=300)
    return len(d), roc_auc_score(yv, p0), roc_auc_score(yv, p1) - roc_auc_score(yv, p0), lo_, hi_


print(
    "| 항목 | 값 예측: 3년 쌍 | 변화량 R² 기준 | 차이 (95%) | 확률: 방문 | AUROC 기준 | 차이 (95%) |\n|---|---|---|---|---|---|---|"
)
for col in [*EXTRA.values(), "아시아계(중국·일본)"]:
    d = m3[m3[col].notna()].reset_index(drop=True)
    q0, q1 = cv_pred(d), cv_pred(d, [col])
    kk = (d.h == 3).to_numpy()
    y3, s3, id3 = d.ldl_t.to_numpy(float)[kk], d.ldl.to_numpy(float)[kk], d.sid.to_numpy()[kk]
    a0, a1 = q0[kk], q1[kk]
    lo, hi = boot_ci(
        id3,
        lambda q, y3=y3, s3=s3, a0=a0, a1=a1: r2_score(y3[q] - s3[q], a1[q] - s3[q])
        - r2_score(y3[q] - s3[q], a0[q] - s3[q]),
        n=300,
    )
    base_r2 = r2_score(y3 - s3, a0 - s3)
    gain = r2_score(y3 - s3, a1 - s3) - base_r2
    try:
        n_a, auc0, dg, alo, ahi = auc_gain(s_a, col)
        a_txt = f"{n_a:,} | {auc0:.3f} | {dg:+.3f} ({alo:+.3f}~{ahi:+.3f})"
    except ValueError:
        a_txt = "- | - | -"
    print(f"| {col} | {int(kk.sum()):,} | {base_r2:.3f} | {gain:+.3f} ({lo:+.3f}~{hi:+.3f}) | {a_txt} |")
