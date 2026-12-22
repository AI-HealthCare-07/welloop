"""12/22 추가 탐색 6차: 계수의 뜻, 학습과 서비스의 차이, 결과 정의의 전제. 집계만 출력. 홀드아웃 참여자 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222f.py

X1. 나이 계수에 시기 효과가 섞였나 (늦은 회차일수록 나이가 많다)
X2. 단계가 이행기 후기 → 폐경 후로 바뀌면 확률이 내려가나
X3. 학습 때 계산과 서비스 모듈 계산이 같은 사람에게 같은 값을 내나
X4. 입력 조합별 학습 자료 수와 나이대별 성능
X5. 백분위가 1·99로 묶이는 구간
X6. "3년 안에 한 번이라도"는 검사 횟수에 얼마나 기대나
X7. 한국 단면 자료(국건영)의 나이별 유병률 차이로 역산한 3년 순증가
X8. 예측 선의 방향과 3년 확률
X9. A·B 집단의 겹침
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
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.eda.swan_eda import build_cohort, judgeable, load_baseline, load_followup
from ai_worker.risk_model.lag_validation import make_model
from app.ai import unified_model as svc

warnings.filterwarnings("ignore")
ST = lf.STAGES
COLS = U.SETS[U.REF]
SEED = 20261222
FC = json.loads(
    (Path(lf.__file__).parent / "artifacts" / "ldl_forecast_candidate_v0.1.json").read_text(encoding="utf-8")
)


def boot(sid: np.ndarray, fn, n: int = 500) -> tuple[float, float]:
    ids = np.unique(sid)
    idx = {u_: np.where(sid == u_)[0] for u_ in ids}
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        k = np.concatenate([idx[u_] for u_ in rng.choice(ids, len(ids))])
        with contextlib.suppress(ValueError, np.linalg.LinAlgError):
            out.append(fn(k))
    return tuple(np.nanpercentile(out, [2.5, 97.5]))


def raw_coef(d: pd.DataFrame, cols: list[str], y: np.ndarray) -> dict[str, float]:
    """표준화를 되돌린 계수 (입력 1단위당 로짓)."""
    f = make_model().fit(d[cols].to_numpy(float), y)
    return dict(zip(cols, f[-1].coef_[0] / f[-2].scale_, strict=True))


kn = U.load_knhanes()
table = U.pct_table(kn, "fried")
u = U.build_unified(table).reset_index(drop=True)
h1, h2 = U.holdout_ids()
EXC = h1 | h2
y, sid = u.y.to_numpy(), u.sid.to_numpy()


def panel() -> pd.DataFrame:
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
    p_ = pd.concat(rows, ignore_index=True).sort_values(["sid", "visit"])
    p_["med"], p_["hrt"] = p_.med.fillna(False).astype(bool), p_.hrt.fillna(False).astype(bool)
    p_["med_ever"] = p_.groupby("sid").med.cummax()
    p_["stage"] = p_.status.map(lf.STAGE)
    return p_[p_.age.notna() & ~p_.sid.isin(EXC)]


pa = panel()
p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt].copy()


def cohort_all() -> pd.DataFrame:
    """조건에 맞는 모든 출발 방문(V0~V4), 3.5년 안 LDL-C 160 이상 또는 약 시작 (12/22 4차와 같은 정의)."""
    s = p[p.age.between(*lf.START_AGE) & (p.ldl >= 25) & (p.ldl < 160) & p.stage.notna() & (p.visit <= 4)][
        ["sid", "visit", "age", "ldl", "stage"]
    ].copy()
    nxt = pa[["sid", "visit", "age", "ldl", "med"]].rename(
        columns={"visit": "v2", "age": "a2", "ldl": "l2", "med": "m2"}
    )
    f = s.merge(nxt, on="sid")
    f = f[(f.v2 > f.visit) & (f.a2 - f.age <= 3.5)]
    f["ev"] = f.m2 | (f.l2 >= 160)
    f["late"] = (f.a2 - f.age) >= 2.5
    g = f.groupby(["sid", "visit"]).agg(ev=("ev", "any"), seen=("late", "any")).reset_index()
    s = s.merge(g, on=["sid", "visit"])
    s = s[s.ev | s.seen]
    s = s[s.age.between(min(table), max(table))].reset_index(drop=True)
    s["y"] = s.ev.astype(int)
    s["z"] = U.to_z(U.to_pct(s.ldl.to_numpy(float), s.age.to_numpy(float), table))
    for st in ST:
        s[st] = (s.stage == st).astype(float)
    return s


s_a = cohort_all()
for v in (1, 3, 4):
    s_a[f"v{v}"] = (s_a.visit == v).astype(float)
ya, sa = s_a.y.to_numpy(), s_a.sid.to_numpy()

# ======================= X1 =======================
print("===== X1. 나이 계수에 시기 효과가 섞였나 =====")
print(
    f"통합 코호트 평균 나이: A(기저 출발) {u.age[u.src == 'A'].mean():.1f}세·발생 {y[u.src == 'A'].mean():.1%}, B(V1~V4 출발) {u.age[u.src == 'B'].mean():.1f}세·발생 {y[u.src == 'B'].mean():.1%}"
)
print(
    "확대 코호트 출발 회차별: "
    + ", ".join(
        f"V{v} {int((s_a.visit == v).sum()):,}행·평균 {s_a.age[s_a.visit == v].mean():.1f}세·발생 {ya[s_a.visit == v].mean():.1%}"
        for v in (0, 1, 3, 4)
    )
)
u["srcB"] = (u.src == "B").astype(float)
ua = u[u.src == "A"].reset_index(drop=True)
specs = [
    ("통합 코호트, 지금 입력 (서비스 모델과 같은 구성)", u, COLS, y, sid),
    ("통합 코호트 + 집단(B) 표시", u, [*COLS, "srcB"], y, sid),
    ("A 집단만 (모두 같은 회차 출발)", ua, ["z", "age", "early", "late"], ua.y.to_numpy(), ua.sid.to_numpy()),
    ("확대 코호트, 지금 입력", s_a, COLS, ya, sa),
    ("확대 코호트 + 출발 회차 표시", s_a, [*COLS, "v1", "v3", "v4"], ya, sa),
]
print("| 학습 자료·입력 | 나이 +1세의 로짓 (95%) | 10년 차이의 승산비 |\n|---|---|---|")
age_coef = {}
for name, d, cols, yy, ss in specs:
    c = raw_coef(d, cols, yy)["age"]
    lo, hi = boot(ss, lambda i, d=d, cols=cols, yy=yy: raw_coef(d.iloc[i], cols, yy[i])["age"], n=300)
    age_coef[name] = c
    print(f"| {name} | {c:+.3f} ({lo:+.3f}~{hi:+.3f}) | {np.exp(10 * c):.1f}배 |")
cv = raw_coef(s_a, [*COLS, "v1", "v3", "v4"], ya)
print("확대 코호트의 출발 회차 계수(로짓, V0 기준): " + ", ".join(f"V{v} {cv[f'v{v}']:+.2f}" for v in (1, 3, 4)))

# ======================= X2 =======================
print("\n===== X2. 단계가 이행기 후기 → 폐경 후로 바뀌면 =====")
print("| 학습 자료 | 폐경 전 대비 로짓: 초기 / 후기 / 폐경 후 | 폐경 후 − 후기 (95%) |\n|---|---|---|")
for name, d, cols, yy, ss in (specs[0], specs[3], specs[4]):
    c = raw_coef(d, cols, yy)
    lo, hi = boot(
        ss,
        lambda i, d=d, cols=cols, yy=yy: (lambda c_: c_["post"] - c_["late"])(raw_coef(d.iloc[i], cols, yy[i])),
        n=300,
    )
    print(
        f"| {name} | {c['early']:+.2f} / {c['late']:+.2f} / {c['post']:+.2f} | {c['post'] - c['late']:+.2f} ({lo:+.2f}~{hi:+.2f}) |"
    )
print(
    "단계별 행 수(통합 코호트): "
    + ", ".join(
        f"{st} {int((u.stage == st).sum())}행·발생 {int(y[(u.stage == st).to_numpy()].sum())}"
        for st in ("pre", "early", "late", "post")
    )
)
ages, ldls = np.arange(42, 57), np.arange(25, 160)
gs = {
    st: np.array([[svc.predict(float(v), int(a), st).probability for v in ldls] for a in ages])
    for st in ("pre", "early", "late", "post")
}
dlp = gs["post"] - gs["late"]
print("서비스 화면에서 단계만 후기 → 폐경 후로 바꿀 때 확률 변화 (같은 나이·LDL-C):")
print("| LDL-C 구간 | 평균 | 가장 큰 하락 |\n|---|---|---|")
for lo_, hi_ in ((25, 99), (100, 129), (130, 144), (145, 159)):
    k = (ldls >= lo_) & (ldls <= hi_)
    print(f"| {lo_}~{hi_} | {dlp[:, k].mean() * 100:+.1f}%p | {dlp[:, k].min() * 100:+.1f}%p |")
u["late_post"] = ((u.stage == "late") | (u.stage == "post")).astype(float)
alts = {
    "지금 (초기·후기·폐경 후 따로)": COLS,
    "후기와 폐경 후를 하나로": ["z", "age", "early", "late_post"],
    "단계 없이 (백분위 + 나이)": ["z", "age"],
}
q = {}
for k_, cols in alts.items():
    q[k_] = np.zeros(len(u))
    for seed in range(10):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(u, y, sid):
            q[k_][te] += (
                make_model()
                .fit(u.iloc[tr][cols].to_numpy(float), y[tr])
                .predict_proba(u.iloc[te][cols].to_numpy(float))[:, 1]
                / 10
            )
b0 = q["지금 (초기·후기·폐경 후 따로)"]
print("| 단계 입력 | AUROC | 지금과 차이 (95%) |\n|---|---|---|")
for k_, qq in q.items():
    if qq is b0:
        print(f"| {k_} | {roc_auc_score(y, qq):.3f} | - |")
        continue
    lo, hi = boot(sid, lambda i, qq=qq: roc_auc_score(y[i], qq[i]) - roc_auc_score(y[i], b0[i]), n=1000)
    print(
        f"| {k_} | {roc_auc_score(y, qq):.3f} | {roc_auc_score(y, qq) - roc_auc_score(y, b0):+.3f} ({lo:+.3f}~{hi:+.3f}) |"
    )

# ======================= X3 =======================
print("\n===== X3. 학습 때 계산과 서비스 모듈 계산의 차이 (통합 코호트 행에 서비스 모듈을 그대로 적용) =====")
ps = np.array([svc.predict(float(r.ldl), int(r.age), r.stage).probability for r in u.itertuples()])
fit = make_model().fit(u[COLS].to_numpy(float), y)
pt = fit.predict_proba(u[COLS].to_numpy(float))[:, 1]
zs = np.array([svc.predict(float(r.ldl), int(r.age), r.stage).ldl_percentile_z for r in u.itertuples()])
print(
    f"학습 스크립트 표(계산값)로 다시 맞춘 예측 평균 {pt.mean():.1%}, 서비스 모듈 예측 평균 {ps.mean():.1%}, 실제 {y.mean():.1%}"
)
print(
    f"같은 행에서 두 예측의 차이: 평균 {np.mean(ps - pt) * 100:+.2f}%p, 절대값 평균 {np.abs(ps - pt).mean() * 100:.2f}%p, 최대 {np.abs(ps - pt).max() * 100:.1f}%p. AUROC 서비스 {roc_auc_score(y, ps):.3f} / 학습 {roc_auc_score(y, pt):.3f}"
)
print(
    f"백분위 z: 학습 스크립트 표 평균 {u.z.mean():+.3f}, 서비스 표 평균 {zs.mean():+.3f} (서비스 모델에 저장된 학습 평균 {svc.load_model()['scaler_mean'][0]:+.3f})"
)
print("| 집단 | 행 | 서비스 예측 평균 | 실제 |\n|---|---|---|---|")
for name, k in (
    ("A", (u.src == "A").to_numpy()),
    ("B", (u.src == "B").to_numpy()),
    ("42~46세", u.age.between(42, 46).to_numpy()),
    ("47~51세", u.age.between(47, 51).to_numpy()),
    ("52~56세", u.age.between(52, 56).to_numpy()),
):
    print(f"| {name} | {int(k.sum()):,} | {ps[k].mean():.1%} | {y[k].mean():.1%} |")

# ======================= X4 =======================
print("\n===== X4. 입력 조합별 학습 자료 수 (통합 코호트: 행 / 발생) =====")
u["ab"] = pd.cut(u.age, [41, 44, 47, 50, 53, 56], labels=["42~44", "45~47", "48~50", "51~53", "54~56"])
ct = u.groupby(["ab", "stage"], observed=False).y.agg(["size", "sum"]).unstack("stage")
print("| 나이 | 폐경 전 | 이행기 초기 | 이행기 후기 | 폐경 후 |\n|---|---|---|---|---|")
for ab in ct.index:
    print(
        f"| {ab} | "
        + " | ".join(
            f"{int(ct.loc[ab, ('size', st)])} / {int(ct.loc[ab, ('sum', st)])}"
            for st in ("pre", "early", "late", "post")
        )
        + " |"
    )
q0 = b0
print("나이대별 성능 (폴드 밖):")
print("| 나이 | 행 | 발생 | 예측 평균 / 실제 | AUROC (95%) |\n|---|---|---|---|---|")
for ab in ct.index:
    k = (u.ab == ab).to_numpy()
    lo, hi = boot(sid[k], lambda i, k=k: roc_auc_score(y[k][i], q0[k][i]))
    print(
        f"| {ab} | {int(k.sum()):,} | {int(y[k].sum())} | {q0[k].mean():.1%} / {y[k].mean():.1%} | {roc_auc_score(y[k], q0[k]):.3f} ({lo:.3f}~{hi:.3f}) |"
    )

# ======================= X5 =======================
print("\n===== X5. 백분위가 1·99로 묶이는 구간 (서비스 표) =====")
pg = np.array([[svc.ldl_percentile(float(v), int(a)) for v in ldls] for a in ages])
top = [int(ldls[np.argmax(pg[i] >= 99)]) if (pg[i] >= 99).any() else None for i in range(len(ages))]
bot = [int(ldls[(pg[i] <= 1).sum() - 1]) if (pg[i] <= 1).any() else None for i in range(len(ages))]
print(
    "나이별로 99로 묶이기 시작하는 LDL-C: "
    + ", ".join(f"{a}세 {t if t else '없음'}" for a, t in zip(ages, top, strict=True))
)
print(
    "나이별로 1로 묶이는 마지막 LDL-C: "
    + ", ".join(f"{a}세 {t if t else '없음'}" for a, t in zip(ages, bot, strict=True))
)
pu = np.array([svc.ldl_percentile(float(r.ldl), int(r.age)) for r in u.itertuples()])
kk = kn[kn.age.between(42, 56) & kn.fried.between(25, 159.999)]
pk = np.array([svc.ldl_percentile(float(v), int(a)) for v, a in zip(kk.fried, kk.age, strict=True)])
print(
    f"묶인 행의 비율: SWAN 통합 코호트 99에 {np.mean(pu >= 99):.1%}·1에 {np.mean(pu <= 1):.1%} / 국건영 여성(42~56세, 160 미만) 99에 {np.average(pk >= 99, weights=kk.wt_itvex):.1%}·1에 {np.average(pk <= 1, weights=kk.wt_itvex):.1%}"
)

# ======================= X6 =======================
print("\n===== X6. '3년 안에 한 번이라도'는 검사 횟수에 얼마나 기대나 (A 집단) =====")
with contextlib.redirect_stdout(io.StringIO()):
    base, fu = load_baseline(), load_followup()
    co = build_cohort(base, fu)
a_ids = u.sid[u.src == "A"]
f3 = fu[fu.visit.between(1, 3) & fu.SWANID.isin(a_ids)].copy()
f3["j"] = judgeable(f3)
wide_l = f3.pivot(index="SWANID", columns="visit", values="ldl")
wide_m = f3.pivot(index="SWANID", columns="visit", values="med").fillna(False).astype(bool)
wide_j = f3.pivot(index="SWANID", columns="visit", values="j").fillna(False).astype(bool)
vs = [v for v in (1, 2, 3) if v in wide_j.columns]
full = wide_j[vs].all(axis=1)
el = (lf.read_visit(3).age0.reindex(a_ids) - base.AGE0.reindex(a_ids)).dropna()
print(
    f"1~3회차 가운데 지질 검사가 있는 회차: {vs} (2회차에는 지질 검사가 없다). 그래서 '3년 안'의 검사는 최대 {len(vs)}번이다"
)
print(
    f"A 집단 {len(a_ids):,}명 중 그 회차 모두 판정 가능한 사람 {int(full.sum()):,}명. 기저에서 3회차까지 지난 나이 차: 중앙값 {el.median():.0f}년 (25~75번째 {el.quantile(0.25):.0f}~{el.quantile(0.75):.0f})"
)
L, M = wide_l.loc[full, vs], wide_m.loc[full, vs]
hi = L >= 160
print("| 세는 방식 (같은 사람들) | 발생률 |\n|---|---|")
for name, ev in (
    ("1·3회차 두 번: 한 번이라도 160 이상 또는 약 (지금 정의)", hi.any(axis=1) | M.any(axis=1)),
    ("3회차 한 번만: 그때 160 이상 또는 약", hi[3] | M.any(axis=1)),
    ("1회차 한 번만: 그때 160 이상 또는 약", hi[1] | M[1]),
    ("1·3회차 두 번, LDL-C만", hi.any(axis=1)),
    ("3회차 한 번만, LDL-C만", hi[3]),
    ("두 번 모두 160 이상, 또는 약", hi.all(axis=1) | M.any(axis=1)),
):
    print(f"| {name} | {ev.mean():.1%} ({int(ev.sum())}명) |")
once = hi.any(axis=1) & ~M.any(axis=1)
h1_only = once & hi[1] & ~hi[3]
print(
    f"약 없이 160 이상이 있던 {int(once.sum())}명: 1회차에만 넘고 3회차에는 160 미만 {int(h1_only.sum())}명 ({h1_only.sum() / once.sum():.0%}), 3회차에만 {int((once & ~hi[1] & hi[3]).sum())}명, 두 번 모두 {int((once & hi[1] & hi[3]).sum())}명"
)
print(
    f"1회차에만 넘은 {int(h1_only.sum())}명의 3회차 LDL-C 평균 {L[3][h1_only].mean():.0f}, 기저 LDL-C 평균 {base.LDLRESU0.reindex(L.index)[h1_only].mean():.0f}, 1회차 평균 {L[1][h1_only].mean():.0f}"
)

# ======================= X7 =======================
print("\n===== X7. 국건영 단면 자료의 나이별 유병률 차이로 역산한 3년 순증가 (추적 자료 아님) =====")
frames = []
for yr in U.KN_YEARS:
    path = [f_ for f_ in glob.glob(f"{U.KNHANES_DIR}/HN{yr}_*.sav") if f_.lower().endswith("_all.sav")][0]
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    names = {c.lower(): c for c in meta.column_names}
    df, _ = pyreadstat.read_sav(path, usecols=[names[c.lower()] for c in U.KN_COLS])
    df.columns = [c.lower() for c in df.columns]
    frames.append(df)
kw = pd.concat(frames, ignore_index=True)
kw = kw[(kw.sex == 2) & kw.age.between(40, 61) & kw.wt_itvex.notna()].copy()
tg_ok = kw.he_chol.notna() & kw.he_hdl_st2.notna() & kw.he_tg.notna() & (kw.he_tg < 400)
kw["ldl"] = (kw.he_chol - kw.he_hdl_st2 - kw.he_tg / 5).where(tg_ok).fillna(kw.he_ldl_drct)
print(
    "약복용 문항(DI2_2) 코드별 가중 비율: "
    + ", ".join(f"{int(c)}: {w / kw.wt_itvex.sum():.1%}" for c, w in kw.groupby("di2_2").wt_itvex.sum().items())
)
kw = kw[kw.ldl.notna() & kw.di2_2.notna() & (kw.di2_2 != 9)].copy()
kw["med"] = kw.di2_2.isin([1, 2, 3, 4])  # 1~4 = 복용(매일~월 15일 미만), 5 = 미복용, 8 = 비해당으로 읽음
kw["state"] = kw.med | (kw.ldl >= 160)
kw["hi_only"] = (kw.ldl >= 160) & ~kw.med
bands = [(42, 44), (45, 47), (48, 50), (51, 53), (54, 56), (57, 59)]


def prev(d: pd.DataFrame, col: str) -> list[float]:
    return [float(np.average(d[col][d.age.between(a, b)], weights=d.wt_itvex[d.age.between(a, b)])) for a, b in bands]


pv, pm, ph = prev(kw, "state"), prev(kw, "med"), prev(kw, "hi_only")
rng = np.random.default_rng(SEED)
bs = np.array([prev(kw.iloc[rng.integers(0, len(kw), len(kw))], "state") for _ in range(500)])
print(
    "| 나이 | 여성 수 | 약 복용 | 약 없이 160 이상 | 둘 중 하나 (유병률) | 다음 나이대까지 3년 순증가 (95%) | 3년 확률 모델의 예측 평균 (단계를 폐경 전~폐경 후로 가정) |\n|---|---|---|---|---|---|---|"
)
at = kw[~kw.state & kw.ldl.between(25, 159.999)]
for i, (a, b) in enumerate(bands):
    n = int(kw.age.between(a, b).sum())
    if i < len(bands) - 1:
        net = (pv[i + 1] - pv[i]) / (1 - pv[i])
        nb = (bs[:, i + 1] - bs[:, i]) / (1 - bs[:, i])
        nets = f"{net:.1%} ({np.percentile(nb, 2.5):.1%}~{np.percentile(nb, 97.5):.1%})"
    else:
        nets = "-"
    g = at[at.age.between(a, b)]
    if b <= 56:
        pr_ = {
            st: float(
                np.average(
                    [svc.predict(float(v), int(x), st).probability for v, x in zip(g.ldl, g.age, strict=True)],
                    weights=g.wt_itvex,
                )
            )
            for st in ("pre", "post")
        }
        mods = f"{pr_['pre']:.1%}~{pr_['post']:.1%}"
    else:
        mods = "-"
    print(f"| {a}~{b} | {n:,} | {pm[i]:.1%} | {ph[i]:.1%} | {pv[i]:.1%} | {nets} | {mods} |")
tot = (pv[4] - pv[0]) / (1 - pv[0])
tb = (bs[:, 4] - bs[:, 0]) / (1 - bs[:, 0])
print(
    f"42~44세 → 54~56세(12년) 순증가 {tot:.1%} ({np.percentile(tb, 2.5):.1%}~{np.percentile(tb, 97.5):.1%}) → 3년으로 환산 {1 - (1 - tot) ** (3 / 12):.1%} ({1 - (1 - np.percentile(tb, 2.5)) ** 0.25:.1%}~{1 - (1 - np.percentile(tb, 97.5)) ** 0.25:.1%})"
)

# ======================= X8 =======================
print("\n===== X8. 예측 선의 방향과 3년 확률 (서비스 계수 그대로) =====")


def fc_mid(age: float, stage: str, ldl: float, h: int) -> float:
    st = [1.0 if stage == s else 0.0 for s in ST]
    return FC["intercept"] + float(np.dot(FC["coef"], [ldl, age, h, *st, ldl * h, age * h, *[s * h for s in st]]))


m = lf.build_pairs(p).reset_index(drop=True)
hh = np.round(m.h.to_numpy(float))
print(
    "| 출발 LDL-C | 3년 뒤 예측값이 출발값보다 낮은 칸 | 1년 뒤 예측 − 출발 (평균) | 3년 뒤 예측 − 출발 (평균) | 3년 확률 평균 | 실제 3년 변화 평균 (SWAN 3년 쌍) |\n|---|---|---|---|---|---|"
)
for lo_, hi_ in ((25, 99), (100, 129), (130, 144), (145, 159)):
    k = (ldls >= lo_) & (ldls <= hi_)
    d1 = np.array(
        [
            [[fc_mid(float(a), st, float(v), 1) - v for v in ldls[k]] for a in ages]
            for st in ("pre", "early", "late", "post")
        ]
    )
    d3 = np.array(
        [
            [[fc_mid(float(a), st, float(v), 3) - v for v in ldls[k]] for a in ages]
            for st in ("pre", "early", "late", "post")
        ]
    )
    pp = np.stack([gs[st][:, k] for st in ("pre", "early", "late", "post")])
    mk = (hh == 3) & m.ldl.between(lo_, hi_).to_numpy()
    print(
        f"| {lo_}~{hi_} | {(d3 < 0).mean():.0%} | {d1.mean():+.1f} | {d3.mean():+.1f} | {pp.mean():.1%} | {(m.ldl_t - m.ldl)[mk].mean():+.1f} ({int(mk.sum()):,}쌍) |"
    )

# ======================= X9 =======================
print("\n===== X9. A·B 집단의 겹침 (통합 코호트) =====")
ia, ib = set(u.sid[u.src == "A"]), u[u.src == "B"]
both = ib[ib.sid.isin(ia)]
ov = both[both.start <= 3]
ya_by = u[u.src == "A"].set_index("sid").y
print(
    f"B 집단 {len(ib)}행 중 A에도 있는 사람의 행: {len(both)} ({len(both) / len(ib):.0%}). 그중 출발 회차가 A의 결과 기간(1~3회차) 안인 행: {len(ov)}"
)
print(
    f"그 {len(ov)}행 가운데 A에서도 발생·B에서도 발생으로 두 번 세어진 행: {int(((ov.y == 1) & (ov.sid.map(ya_by) == 1)).sum())}"
)

# ======================= X10 =======================
print("\n===== X10. 나이 효과가 높은 나이에서 꺾이나 (확대 코호트, 사람 단위 5겹 × 5회) =====")
s_a["age2"] = (s_a.age - 48) ** 2
qa = {"나이 1차 (지금 형태)": np.zeros(len(s_a)), "나이 2차 추가": np.zeros(len(s_a))}
for seed in range(5):
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(s_a, ya, sa):
        for k_, cols in (("나이 1차 (지금 형태)", COLS), ("나이 2차 추가", [*COLS, "age2"])):
            qa[k_][te] += (
                make_model()
                .fit(s_a.iloc[tr][cols].to_numpy(float), ya[tr])
                .predict_proba(s_a.iloc[te][cols].to_numpy(float))[:, 1]
                / 5
            )
c2 = raw_coef(s_a, [*COLS, "age2"], ya)["age2"]
c2l, c2h = boot(sa, lambda i: raw_coef(s_a.iloc[i], [*COLS, "age2"], ya[i])["age2"], n=300)
print(f"나이 2차항 계수(로짓, 48세 중심): {c2:+.4f} ({c2l:+.4f}~{c2h:+.4f})")
print("| 나이 | 행 | 발생 | 실제 | 예측 평균: 나이 1차 | 예측 평균: 2차 추가 |\n|---|---|---|---|---|---|")
for a, b in ((42, 44), (45, 47), (48, 50), (51, 53), (54, 56)):
    k = s_a.age.between(a, b).to_numpy()
    print(
        f"| {a}~{b} | {int(k.sum()):,} | {int(ya[k].sum())} | {ya[k].mean():.1%} | {qa['나이 1차 (지금 형태)'][k].mean():.1%} | {qa['나이 2차 추가'][k].mean():.1%} |"
    )
d_ = roc_auc_score(ya, qa["나이 2차 추가"]) - roc_auc_score(ya, qa["나이 1차 (지금 형태)"])
print(
    f"AUROC: 1차 {roc_auc_score(ya, qa['나이 1차 (지금 형태)']):.3f}, 2차 추가 {roc_auc_score(ya, qa['나이 2차 추가']):.3f} (차이 {d_:+.3f})"
)

# ======================= X11 =======================
print(
    "\n===== X11. 화면 확률은 '계속 높은 경우'를 얼마나 가려내나 (A 집단, 1·3회차 모두 판정 가능한 사람, 폴드 밖 예측) ====="
)
qs = pd.Series(b0, index=u.index)[u.src == "A"]
qs.index = u.sid[u.src == "A"].to_numpy()
qf = qs.reindex(L.index).to_numpy()
print("| 결과를 세는 방식 | 발생 | AUROC | 예측 평균 / 실제 |\n|---|---|---|---|")
for name, ev in (
    ("한 번이라도 160 이상 또는 약 (지금 정의)", hi.any(axis=1) | M.any(axis=1)),
    ("3회차 한 번만: 그때 160 이상 또는 약", hi[3] | M.any(axis=1)),
    ("두 번 모두 160 이상, 또는 약", hi.all(axis=1) | M.any(axis=1)),
    ("1회차에만 넘고 3회차에는 160 미만 (약 없음)", h1_only),
    ("약만 시작 (160 기록 없음)", M.any(axis=1) & ~hi.any(axis=1)),
):
    e = ev.to_numpy().astype(int)
    print(
        f"| {name} | {int(e.sum())} ({e.mean():.1%}) | {roc_auc_score(e, qf):.3f} | {qf.mean():.1%} / {e.mean():.1%} |"
    )

# ======================= X12 =======================
print("\n===== X12. 약 복용 비율: SWAN(1996~2005년 무렵)과 국건영(2022~2024) =====")
pm_ = panel()
pm_ = pm_[pm_.visit.isin([0, *lf.LIPID_VISITS])]
print("| 나이 | SWAN 방문 수 | SWAN 약 복용 | 국건영 약 복용 |\n|---|---|---|---|")
for i, (a, b) in enumerate(bands[:5]):
    k = pm_.age.between(a, b)
    print(f"| {a}~{b} | {int(k.sum()):,} | {pm_.med[k].mean():.1%} | {pm[i]:.1%} |")
ev_all = u[y == 1]
print(
    f"통합 코호트 발생 {int(y.sum())}건 중 약만 시작(160 기록 없음)은 30건(4절). 국건영 54~56세 유병(약 또는 160 이상) 가운데 약 복용의 몫: {pm[4] / pv[4]:.0%}"
)
