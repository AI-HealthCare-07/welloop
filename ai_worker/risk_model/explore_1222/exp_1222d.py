"""12/22 추가 탐색 4차. 집계만 출력. 홀드아웃 참여자(모델 1·2 합집합) 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222d.py

T1. 시기를 나눈 검증: 이른 회차로 학습하고 늦은 회차(다른 사람)로 채점
T2. 기준을 130으로 바꾼 3년 확률 (결과 정의를 바꾸는 탐색. 제안 아님)
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.lag_validation import make_model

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


def slope(y: np.ndarray, q: np.ndarray) -> float:
    lg = np.log(np.clip(q, 1e-6, 1 - 1e-6) / (1 - np.clip(q, 1e-6, 1 - 1e-6)))
    return float(LogisticRegression(C=1e6, max_iter=1000).fit(lg.reshape(-1, 1), y).coef_[0, 0])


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
h1, h2 = U.holdout_ids()
pa = panel_all()
pa = pa[~pa.sid.isin(h1 | h2)].copy()
p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt].copy()


def cohort(thr: float, with_med: bool = True) -> pd.DataFrame:
    """조건에 맞는 모든 출발 방문(V0~V4). 결과 = 3.5년 안에 LDL-C thr 이상 (with_med면 약 시작도 포함)."""
    s = p[p.age.between(*lf.START_AGE) & (p.ldl >= 25) & (p.ldl < thr) & p.stage.notna() & (p.visit <= 4)]
    s = s[["sid", "visit", "age", "ldl", "stage"]].copy()
    nxt = pa[["sid", "visit", "age", "ldl", "med"]].rename(
        columns={"visit": "v2", "age": "a2", "ldl": "l2", "med": "m2"}
    )
    f = s.merge(nxt, on="sid")
    f = f[(f.v2 > f.visit) & (f.a2 - f.age <= 3.5)]
    f["hi"] = f.l2 >= thr
    f["late"] = (f.a2 - f.age) >= 2.5
    g = f.groupby(["sid", "visit"]).agg(hi=("hi", "any"), med=("m2", "any"), seen=("late", "any")).reset_index()
    s = s.merge(g, on=["sid", "visit"])
    if with_med:
        s["ev"] = s.hi | s.med
    else:
        s = s[s.hi | ~s.med].copy()  # 약만 시작하고 기준 이상 기록이 없으면 판정 불가
        s["ev"] = s.hi
    s = s[s.ev | s.seen]
    s = s[s.age.between(min(table), max(table))].reset_index(drop=True)
    s["y"] = s.ev.astype(int)
    s["z"] = U.to_z(U.to_pct(s.ldl.to_numpy(float), s.age.to_numpy(float), table))
    for st in ST:
        s[st] = (s.stage == st).astype(float)
    return s


# ======================= T1-가. 확률 =======================
print("===== T1-가. 시기를 나눈 검증: 3년 확률 (확대 코호트, 사람도 겹치지 않게) =====")
s_a = cohort(160)
early, late = (s_a.visit <= 1).to_numpy(), (s_a.visit >= 3).to_numpy()
y, sid = s_a.y.to_numpy(), s_a.sid.to_numpy()
X = s_a[COLS].to_numpy(float)
print(
    f"이른 출발(V0·V1) {int(early.sum()):,}행·발생 {y[early].mean():.1%} / 늦은 출발(V3·V4) {int(late.sum()):,}행·발생 {y[late].mean():.1%}"
)
REP = 10
arms = {
    "늦은 회차로 학습 (같은 시기)": late,
    "이른 회차로 학습 (과거 → 미래)": early,
    "모든 회차로 학습": np.ones(len(s_a), bool),
}
pred = {k: np.zeros(len(s_a)) for k in arms}
for seed in range(REP):
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(s_a, y, sid):
        te_l = te[late[te]]
        for k, mask in arms.items():
            tr_k = tr[mask[tr]]
            pred[k][te_l] += make_model().fit(X[tr_k], y[tr_k]).predict_proba(X[te_l])[:, 1] / REP
yl, sl = y[late], sid[late]
ref = pred["늦은 회차로 학습 (같은 시기)"][late]
print(
    "| 학습 자료 | 채점 | AUROC (95%) | 같은 시기 학습과 차이 (95%) | 예측 평균 / 실제 | 보정 기울기 |\n|---|---|---|---|---|---|"
)
for k in arms:
    q = pred[k][late]
    lo, hi = boot(sl, lambda i, q=q: roc_auc_score(yl[i], q[i]))
    if k.startswith("늦은"):
        diff = "-"
    else:
        dl, dh = boot(sl, lambda i, q=q: roc_auc_score(yl[i], q[i]) - roc_auc_score(yl[i], ref[i]))
        diff = f"{roc_auc_score(yl, q) - roc_auc_score(yl, ref):+.3f} ({dl:+.3f}~{dh:+.3f})"
    print(
        f"| {k} | 늦은 출발 {len(yl):,}행 | {roc_auc_score(yl, q):.3f} ({lo:.3f}~{hi:.3f}) | {diff} | {q.mean():.1%} / {yl.mean():.1%} | {slope(yl, q):.2f} |"
    )

# ======================= T1-나. 값 예측 =======================
print("\n===== T1-나. 시기를 나눈 검증: 값 예측 (도착 V4 이하로 학습 → 출발 V4 이상 3년 쌍, 다른 사람) =====")
m = lf.build_pairs(p).reset_index(drop=True)


def design(d: pd.DataFrame) -> np.ndarray:
    h = d.h.to_numpy(float)
    base_ = [d[c].to_numpy(float) for c in ["ldl", "age", *ST]]
    return np.column_stack([*base_, h, *[b_ * h for b_ in base_]])


e_pair, l_pair = (m.visit_t <= 4).to_numpy(), (m.visit >= 4).to_numpy()
h3 = (np.round(m.h.to_numpy(float)) == 3) & l_pair
print(
    f"이른 쌍(도착 V4 이하) {int(e_pair.sum()):,} / 늦은 쌍(출발 V4 이상) {int(l_pair.sum()):,}, 그중 3년 쌍 {int(h3.sum()):,}"
)
arms_v = {
    "늦은 쌍으로 학습 (같은 시기)": l_pair,
    "이른 쌍으로 학습 (과거 → 미래)": e_pair,
    "모든 쌍으로 학습 (지금 방식)": np.ones(len(m), bool),
}
yt, s0, hh = m.ldl_t.to_numpy(float), m.ldl.to_numpy(float), np.round(m.h.to_numpy(float))
pv = {k: np.full(len(m), np.nan) for k in arms_v}
inside = {k: np.zeros(len(m), bool) for k in arms_v}
for tr, te in GroupKFold(5).split(m, groups=m.sid):
    te3 = te[h3[te]]
    for k, mask in arms_v.items():
        tr_k = tr[mask[tr]]
        fit = LinearRegression().fit(design(m.iloc[tr_k]), yt[tr_k])
        r_tr = yt[tr_k] - fit.predict(design(m.iloc[tr_k]))
        pv[k][te3] = fit.predict(design(m.iloc[te3]))
        r_te = yt[te3] - pv[k][te3]
        lo_, hi_ = (lf._band_plane(hh[tr_k], s0[tr_k], r_tr, q_) for q_ in lf.BAND)
        inside[k][te3] = (r_te >= lo_[0] + lo_[1] * hh[te3] + lo_[2] * s0[te3]) & (
            r_te <= hi_[0] + hi_[1] * hh[te3] + hi_[2] * s0[te3]
        )
sid3 = m.sid.to_numpy()[h3]
print("| 학습 자료 | 평균 오차 (실제−예측, 95%) | MAE | 변화량 R² | 범위 포함률 |\n|---|---|---|---|---|")
for k in arms_v:
    r3 = (yt - pv[k])[h3]
    lo, hi = boot(sid3, lambda i, r3=r3: r3[i].mean(), n=500)
    print(
        f"| {k} | {r3.mean():+.1f} ({lo:+.1f}~{hi:+.1f}) | {np.abs(r3).mean():.1f} | {r2_score((yt - s0)[h3], (pv[k] - s0)[h3]):.3f} | {inside[k][h3].mean():.1%} |"
    )

# ======================= T2. 기준 130 =======================
print("\n===== T2. 기준을 130으로 바꾼 3년 확률 (모든 출발 방문, 사람 단위 5겹 × 5회) =====")
print(
    "| 결과 정의 | 행 | 사람 | 발생 | AUROC (95%) | LDL-C만 넣었을 때 | 보정 기울기 | 발생자 중 출발값이 기준 아래 15 안 | 넘은 뒤 다음 검사도 기준 이상 |\n|---|---|---|---|---|---|---|---|---|"
)
for thr, with_med, name in (
    (160, True, "160 이상 또는 약 시작 (지금 정의)"),
    (160, False, "160 이상만"),
    (130, True, "130 이상 또는 약 시작"),
    (130, False, "130 이상만"),
):
    c = cohort(thr, with_med)
    yc, sc = c.y.to_numpy(), c.sid.to_numpy()
    q, q1 = np.zeros(len(c)), np.zeros(len(c))
    for seed in range(5):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(c, yc, sc):
            for cols, out_ in ((COLS, q), (["ldl"], q1)):
                out_[te] += (
                    make_model()
                    .fit(c.iloc[tr][cols].to_numpy(float), yc[tr])
                    .predict_proba(c.iloc[te][cols].to_numpy(float))[:, 1]
                    / 5
                )
    lo, hi = boot(sc, lambda i, yc=yc, q=q: roc_auc_score(yc[i], q[i]), n=500)
    near = (c.ldl[c.y == 1] >= thr - 15).mean()
    # 처음 기준을 넘은 방문 다음의 지질 검사(약 복용 전)도 기준 이상인 비율: 한 번 측정의 흔들림을 가늠
    f = c[["sid", "visit", "age"]].merge(
        p[["sid", "visit", "age", "ldl"]].rename(columns={"visit": "v2", "age": "a2", "ldl": "l2"}), on="sid"
    )
    f = f[f.v2 > f.visit].sort_values(["sid", "visit", "v2"])
    f["hi"] = f.l2 >= thr
    first = f[f.hi & (f.a2 - f.age <= 3.5)].groupby(["sid", "visit"]).v2.min().rename("vx").reset_index()
    g = f.merge(first, on=["sid", "visit"])
    nx = g[g.v2 > g.vx].groupby(["sid", "visit"]).hi.first()
    print(
        f"| {name} | {len(c):,} | {c.sid.nunique():,} | {int(yc.sum()):,} ({yc.mean():.1%}) | {roc_auc_score(yc, q):.3f} ({lo:.3f}~{hi:.3f}) | {roc_auc_score(yc, q1):.3f} | {slope(yc, q):.2f} | {near:.0%} | {nx.mean():.0%} ({len(nx):,}건) |"
    )

# ======================= T3. 범위 포함률 점검 (#273 리뷰) =======================
# 8절(exp_1222c S2)은 폴드 밖 오차로 띠를 만들었지만, 학습 폴드 행의 오차는 시험 폴드를 본 모델에서 나왔다.
# 여기서는 시험 폴드를 전혀 쓰지 않는다: 학습 폴드 안에서 다시 5겹으로 오차를 만들고 그 오차로 띠를 만든다.
print("\n===== T3. 범위 포함률: 시험 폴드를 전혀 쓰지 않고 다시 (#273 리뷰) =====")
r_oof = np.full(len(m), np.nan)
for tr, te in GroupKFold(5).split(m, groups=m.sid):
    r_oof[te] = yt[te] - LinearRegression().fit(design(m.iloc[tr]), yt[tr]).predict(design(m.iloc[te]))
in_old, in_new = np.zeros(len(m), bool), np.zeros(len(m), bool)
gid = m.sid.to_numpy()
for tr, te in GroupKFold(5).split(m, groups=gid):
    r_in = np.full(len(tr), np.nan)
    for a, b in GroupKFold(5).split(tr, groups=gid[tr]):
        r_in[b] = yt[tr[b]] - LinearRegression().fit(design(m.iloc[tr[a]]), yt[tr[a]]).predict(design(m.iloc[tr[b]]))
    r_te = yt[te] - LinearRegression().fit(design(m.iloc[tr]), yt[tr]).predict(design(m.iloc[te]))
    for res_tr, res_te, out_ in ((r_oof[tr], r_oof[te], in_old), (r_in, r_te, in_new)):
        lo_, hi_ = (lf._band_plane(hh[tr], s0[tr], res_tr, q_) for q_ in lf.BAND)
        out_[te] = (res_te >= lo_[0] + lo_[1] * hh[te] + lo_[2] * s0[te]) & (
            res_te <= hi_[0] + hi_[1] * hh[te] + hi_[2] * s0[te]
        )
k3 = hh == 3
print("| 띠를 만든 오차 | 3년 쌍 포함률 (95%) | 모든 쌍 포함률 |\n|---|---|---|")
for name, ins in (
    ("8절 방식 (학습 폴드 오차가 시험 폴드를 본 모델에서 나옴)", in_old),
    ("완전 분리 (학습 폴드 안에서만 만든 오차)", in_new),
):
    lo, hi = boot(gid[k3], lambda i, ins=ins: ins[k3][i].mean(), n=500)
    print(f"| {name} | {ins[k3].mean():.1%} ({lo:.1%}~{hi:.1%}) | {ins.mean():.1%} |")
print(f"두 방식의 판정이 다른 3년 쌍: {int((in_old != in_new)[k3].sum())} / {int(k3.sum()):,}")
