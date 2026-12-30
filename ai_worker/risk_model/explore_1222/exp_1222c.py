"""12/22 추가 탐색 3차. 집계만 출력. 홀드아웃 참여자(모델 1·2 합집합) 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222c.py

S1. 확률 모델을 '모든 출발 방문'(확대 코호트)으로 학습하면 서비스 코호트에서 나아지나
S2. 값 예측의 치우침·범위 포함률이 나이대·인종별로 고른가 (아시아계 포함)
S3. 갑상선(TSH·갑상선 약)을 넣으면
S4. 값 예측을 한국 여성 나이·LDL-C 분포로 가중하면 (공변량 분포만 맞춤. 한국인 검증 아님)
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.lag_validation import make_model
from ai_worker.risk_model.model2_cohort import clean, visit_file

warnings.filterwarnings("ignore")
ST = lf.STAGES
COLS = U.SETS[U.REF]
SEED = 20261222


def boot(sid: np.ndarray, fn, n: int = 1000) -> tuple[float, float]:
    ids = np.unique(sid)
    idx = {u_: np.where(sid == u_)[0] for u_ in ids}
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        k = np.concatenate([idx[u_] for u_ in rng.choice(ids, len(ids))])
        with contextlib.suppress(ValueError):
            out.append(fn(k))
    return tuple(np.percentile(out, [2.5, 97.5]))


def panel_all() -> pd.DataFrame:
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


kn = U.load_knhanes()
table = U.pct_table(kn, "fried")
u = U.build_unified(table).reset_index(drop=True)
h1, h2 = U.holdout_ids()
pa = panel_all()
pa = pa[~pa.sid.isin(h1 | h2)].copy()
p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt].copy()

# 확대 코호트 (12/21 E1과 같은 정의)
s_a = p[p.age.between(*lf.START_AGE) & (p.ldl >= 25) & (p.ldl < 160) & p.stage.notna() & (p.visit <= 4)][
    ["sid", "visit", "age", "ldl", "stage"]
].copy()
f = s_a.merge(
    pa[["sid", "visit", "age", "ldl", "med"]].rename(columns={"visit": "v2", "age": "a2", "ldl": "l2", "med": "m2"}),
    on="sid",
)
f = f[(f.v2 > f.visit) & (f.a2 - f.age <= 3.5)]
f["ev"] = f.m2 | (f.l2 >= 160)
f["late"] = (f.a2 - f.age) >= 2.5
g = f.groupby(["sid", "visit"]).agg(ev=("ev", "any"), seen=("late", "any")).reset_index()
s_a = s_a.merge(g, on=["sid", "visit"])
s_a = s_a[s_a.ev | s_a.seen].reset_index(drop=True)
s_a["y"] = s_a.ev.astype(int)
ok_age = s_a.age.between(min(table), max(table))
s_a = s_a[ok_age].reset_index(drop=True)
s_a["z"] = U.to_z(U.to_pct(s_a.ldl.to_numpy(float), s_a.age.to_numpy(float), table))
for st in ST:
    s_a[st] = (s_a.stage == st).astype(float)

# ======================= S1 =======================
print("===== S1. 확률 모델을 확대 코호트로 학습하면 =====")
print(
    f"서비스 통합 코호트 {len(u):,}행·{u.sid.nunique():,}명·발생 {int(u.y.sum())} / 확대 코호트 {len(s_a):,}행·{s_a.sid.nunique():,}명·발생 {int(s_a.y.sum())}"
)
y, sid = u.y.to_numpy(), u.sid.to_numpy()
REP = 10
pred = {k: np.zeros(len(u)) for k in ("서비스 코호트로 학습 (지금)", "확대 코호트로 학습", "둘을 합쳐 학습")}
Xu = u[COLS].to_numpy(float)
for s in range(REP):
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(u, y, sid):
        test_ids = set(sid[te])
        a = s_a[~s_a.sid.isin(test_ids)]
        Xa, ya = a[COLS].to_numpy(float), a.y.to_numpy()
        fits = {
            "서비스 코호트로 학습 (지금)": (Xu[tr], y[tr]),
            "확대 코호트로 학습": (Xa, ya),
            "둘을 합쳐 학습": (np.vstack([Xu[tr], Xa]), np.r_[y[tr], ya]),
        }
        for k, (X_, y_) in fits.items():
            pred[k][te] += make_model().fit(X_, y_).predict_proba(Xu[te])[:, 1] / REP
base = pred["서비스 코호트로 학습 (지금)"]
print("| 학습 자료 | AUROC | 기준과 차이 (95%) | 예측 평균 / 실제 |\n|---|---|---|---|")
for k, q in pred.items():
    if k.endswith("(지금)"):
        diff = "-"
    else:
        lo, hi = boot(sid, lambda i, q=q: roc_auc_score(y[i], q[i]) - roc_auc_score(y[i], base[i]))
        diff = f"{roc_auc_score(y, q) - roc_auc_score(y, base):+.3f} ({lo:+.3f}~{hi:+.3f})"
    print(f"| {k} | {roc_auc_score(y, q):.3f} | {diff} | {q.mean():.1%} / {y.mean():.1%} |")
for src in ("A", "B"):
    k_ = (u.src == src).to_numpy()
    print(
        f"  [{src} 집단, {int(k_.sum())}행·발생 {int(y[k_].sum())}] "
        + ", ".join(
            f"{n.split(' ')[0]} {roc_auc_score(y[k_], q[k_]):.3f}(예측 {q[k_].mean():.1%}/실제 {y[k_].mean():.1%})"
            for n, q in pred.items()
        )
    )

# ======================= 값 예측 공통 =======================
m = lf.build_pairs(p).reset_index(drop=True)


def design(d: pd.DataFrame, cols: tuple[str, ...] | list[str] = ()) -> np.ndarray:
    h = d.h.to_numpy(float)
    base_ = [d[c].to_numpy(float) for c in ["ldl", "age", *ST, *cols]]
    return np.column_stack([*base_, h, *[b_ * h for b_ in base_]])


def cv_pred(d: pd.DataFrame, cols: tuple[str, ...] | list[str] = ()) -> np.ndarray:
    out = np.full(len(d), np.nan)
    for tr, te in GroupKFold(5).split(d, groups=d.sid):
        out[te] = LinearRegression().fit(design(d.iloc[tr], cols), d.ldl_t.iloc[tr]).predict(design(d.iloc[te], cols))
    return out


pr = cv_pred(m)
r = m.ldl_t.to_numpy(float) - pr
hh, s0 = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
inside = np.zeros(len(m), bool)
for tr, te in GroupKFold(5).split(m, groups=m.sid):
    lo_, hi_ = lf._band_plane(hh[tr], s0[tr], r[tr], lf.BAND[0]), lf._band_plane(hh[tr], s0[tr], r[tr], lf.BAND[1])
    inside[te] = (r[te] >= lo_[0] + lo_[1] * hh[te] + lo_[2] * s0[te]) & (
        r[te] <= hi_[0] + hi_[1] * hh[te] + hi_[2] * s0[te]
    )
raw, _ = pyreadstat.read_sav(visit_file(0), usecols=["SWANID", "RACE"])
race = pd.Series(clean(raw["RACE"]).to_numpy(), index=raw.SWANID)
m["race"] = m.sid.map(race)

# ======================= S2 =======================
print("\n===== S2. 값 예측의 치우침·범위 포함률 (3년 쌍, 폴드 밖) =====")
k3 = hh == 3
print("| 집단 | 쌍 | 사람 | 평균 오차(실제−예측) | MAE | 범위 포함률 |\n|---|---|---|---|---|---|")
groups = [("전체", np.ones(len(m), bool))]
groups += [(f"출발 나이 {a}~{b}세", m.age.between(a, b).to_numpy()) for a, b in ((42, 46), (47, 51), (52, 56))]
groups += [
    (n, (m.race == c).to_numpy()) for c, n in ((4, "백인"), (1, "흑인"), (5, "히스패닉"), (2, "중국계"), (3, "일본계"))
]
groups += [("아시아계(중국·일본계)", m.race.isin([2, 3]).to_numpy())]
for name, k in groups:
    k = k & k3
    sid_k = m.sid.to_numpy()[k]
    lo, hi = boot(sid_k, lambda i, k=k: r[k][i].mean(), n=500)
    print(
        f"| {name} | {int(k.sum()):,} | {len(np.unique(sid_k)):,} | {r[k].mean():+.1f} ({lo:+.1f}~{hi:+.1f}) | {np.abs(r[k]).mean():.1f} | {inside[k].mean():.1%} |"
    )

# ======================= S3 =======================
print("\n===== S3. 갑상선 =====")
parts = []
for v in [0, *lf.LIPID_VISITS]:
    path = visit_file(v)
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    names = set(meta.column_names)
    use = [c for c in (f"TSH{v}", "UATHYMD0" if v == 0 else f"THYROI1{v}") if c in names]
    raw, _ = pyreadstat.read_sav(path, usecols=["SWANID", *use])
    d = pd.DataFrame({"sid": raw.SWANID, "visit": v})
    for c in use:
        x = clean(raw[c]).to_numpy(float)
        if c.startswith("TSH"):
            d["TSH(로그)"] = np.log(np.where(x > 0, x, np.nan))
        else:
            d["갑상선 약 복용"] = np.where(np.isnan(x), np.nan, (x == 2).astype(float))
    parts.append(d)
ex = pd.concat(parts, ignore_index=True)
m3 = m.merge(ex, on=["sid", "visit"], how="left")
s_a3 = s_a.merge(ex, on=["sid", "visit"], how="left")
print(
    "| 항목 | 값 예측: 쌍(3년 쌍) | 3년 변화량 R² 기준 | 차이 (95%) | 확률: 방문(해당 비율) | AUROC 기준 | 차이 (95%) |\n|---|---|---|---|---|---|---|"
)
for col in ("TSH(로그)", "갑상선 약 복용"):
    d = m3[m3[col].notna()].reset_index(drop=True)
    q0, q1 = cv_pred(d), cv_pred(d, [col])
    kk = np.round(d.h.to_numpy(float)) == 3
    y3, s3, id3 = d.ldl_t.to_numpy(float)[kk], d.ldl.to_numpy(float)[kk], d.sid.to_numpy()[kk]
    a0, a1 = q0[kk], q1[kk]
    lo, hi = boot(
        id3,
        lambda i, y3=y3, s3=s3, a0=a0, a1=a1: r2_score(y3[i] - s3[i], a1[i] - s3[i])
        - r2_score(y3[i] - s3[i], a0[i] - s3[i]),
        n=300,
    )
    b_r2 = r2_score(y3 - s3, a0 - s3)
    da = s_a3[s_a3[col].notna()].reset_index(drop=True)
    ya, ida = da.y.to_numpy(), da.sid.to_numpy()
    BASE = ["ldl", "age", *ST]
    p0, p1 = np.zeros(len(da)), np.zeros(len(da))
    for seed in range(3):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(da, ya, ida):
            for cols, out_ in ((BASE, p0), ([*BASE, col], p1)):
                mm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(
                    da.iloc[tr][cols].to_numpy(float), ya[tr]
                )
                out_[te] += mm.predict_proba(da.iloc[te][cols].to_numpy(float))[:, 1] / 3
    alo, ahi = boot(
        ida, lambda i, ya=ya, p0=p0, p1=p1: roc_auc_score(ya[i], p1[i]) - roc_auc_score(ya[i], p0[i]), n=300
    )
    share = f", 복용 {da[col].mean():.1%}" if col.startswith("갑상선") else ""
    print(
        f"| {col} | {len(d):,} ({int(kk.sum()):,}) | {b_r2:.3f} | {r2_score(y3 - s3, a1 - s3) - b_r2:+.3f} ({lo:+.3f}~{hi:+.3f}) | {len(da):,}{share} | {roc_auc_score(ya, p0):.3f} | {roc_auc_score(ya, p1) - roc_auc_score(ya, p0):+.3f} ({alo:+.3f}~{ahi:+.3f}) |"
    )

# ======================= S4 =======================
print("\n===== S4. 값 예측을 한국 여성 나이·LDL-C 분포로 가중하면 (3년 쌍) =====")
d3 = m[k3].reset_index(drop=True)
r3, in3 = r[k3], inside[k3]
k = kn[kn.age.between(*lf.START_AGE) & kn.fried.between(25, 159.999)]


def feat(a: np.ndarray, ld: np.ndarray) -> np.ndarray:
    return np.column_stack([a, ld, a * ld / 100, a**2 / 100, ld**2 / 100])


Xs, Xk = feat(d3.age.to_numpy(float), d3.ldl.to_numpy(float)), feat(k.age.to_numpy(float), k.fried.to_numpy(float))
wk = k.wt_itvex.to_numpy() / k.wt_itvex.sum() * len(d3)
dm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)).fit(
    np.vstack([Xs, Xk]),
    np.r_[np.zeros(len(d3)), np.ones(len(k))],
    logisticregression__sample_weight=np.r_[np.ones(len(d3)), wk],
)
pr_ = dm.predict_proba(Xs)[:, 1]
w = np.clip(pr_ / (1 - pr_), None, np.percentile(pr_ / (1 - pr_), 99))
w = w / w.mean()
print(
    f"국건영 대상 {len(k):,}명. 평균 나이 SWAN {d3.age.mean():.1f} → 가중 {np.average(d3.age, weights=w):.1f} (국건영 {np.average(k.age, weights=k.wt_itvex):.1f}), LDL-C {d3.ldl.mean():.1f} → {np.average(d3.ldl, weights=w):.1f} (국건영 {np.average(k.fried, weights=k.wt_itvex):.1f}), 유효 표본 {w.sum() ** 2 / (w**2).sum():.0f}쌍 (원래 {len(d3):,})"
)
sid3 = d3.sid.to_numpy()
yy, ss, pp = d3.ldl_t.to_numpy(float), d3.ldl.to_numpy(float), pr[k3]
print("| 가중 | 평균 오차 | MAE | 변화량 R² | 범위 포함률 |\n|---|---|---|---|---|")
for name, ww in (("없음", np.ones(len(d3))), ("국건영 나이·LDL-C 분포", w)):
    lo, hi = boot(sid3, lambda i, ww=ww: np.average(in3[i], weights=ww[i]), n=500)
    print(
        f"| {name} | {np.average(r3, weights=ww):+.1f} | {np.average(np.abs(r3), weights=ww):.1f} | {r2_score(yy - ss, pp - ss, sample_weight=ww):.3f} | {np.average(in3, weights=ww):.1%} ({lo:.1%}~{hi:.1%}) |"
    )
