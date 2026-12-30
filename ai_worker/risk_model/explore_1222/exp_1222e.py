"""12/22 추가 탐색 5차: 결과 표를 만드는 방식과 두 모델의 앞뒤 점검. 집계만 출력. 홀드아웃 참여자 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222e.py

W1. 탈락을 버리지 않는 발생률 (통합 코호트 A 집단, 생존분석)
W2. 화면에 나가는 확률 계산식 점검: 나이가 한 살 바뀔 때 확률이 튀나, LDL-C가 오르면 항상 오르나
W3. 백분위 표(국건영)의 표본 오차가 확률에 주는 영향
W4. 두 모델의 앞뒤: 값 예측 범위로 계산한 "3년 뒤 160 이상" 가능성과 3년 확률
W5. 추적 중 호르몬제를 시작한 사람
W6. 3년 확률의 인종별 성능
"""

from __future__ import annotations

import contextlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
from scipy.stats import norm
from sklearn.linear_model import LinearRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.eda.swan_eda import build_cohort, judgeable, load_baseline, load_followup
from ai_worker.risk_model.model2_cohort import clean, visit_file
from app.ai import unified_model as svc

warnings.filterwarnings("ignore")
ST = lf.STAGES
COLS = U.SETS[U.REF]
SEED = 20261222
Z90 = 2 * 1.2815515655446004
FC = json.loads(
    (Path(lf.__file__).parent / "artifacts" / "ldl_forecast_candidate_v0.1.json").read_text(encoding="utf-8")
)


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


kn = U.load_knhanes()
table = U.pct_table(kn, "fried")
u = U.build_unified(table).reset_index(drop=True)
h1, h2 = U.holdout_ids()
EXC = h1 | h2

# ======================= W1 =======================
print("===== W1. 탈락을 버리지 않는 발생률 (A 집단: 기저 출발, 추적 1~3회차) =====")
with contextlib.redirect_stdout(io.StringIO()):
    base, fu = load_baseline(), load_followup()
    co = build_cohort(base, fu)
co = co[~co.index.isin(EXC)]
f3 = fu[fu.visit.between(1, 3) & fu.SWANID.isin(co.index)].copy()
f3["ev"] = (f3.ldl >= 160) | f3.med
t_ev = f3[f3.ev].groupby("SWANID").visit.min().reindex(co.index)
last = fu[judgeable(fu) & fu.SWANID.isin(co.index)].groupby("SWANID").visit.max().reindex(co.index).clip(upper=3)
a_rows = u[u.src == "A"]
kept = co.index.isin(a_rows.sid)


def km(ix: np.ndarray) -> float:
    te, tl = t_ev.to_numpy()[ix], last.to_numpy()[ix]
    s = 1.0
    for v in (1, 2, 3):
        risk = ((np.isnan(te)) | (te >= v)) & ((tl >= v) | (te >= v))
        d = te == v
        if risk.sum():
            s *= 1 - d.sum() / risk.sum()
    return 1 - s


all_ix = np.arange(len(co))
rng = np.random.default_rng(SEED)
bs = [km(rng.choice(all_ix, len(all_ix))) for _ in range(1000)]
print(
    f"출발 조건을 통과한 사람 {len(co):,}명 → 라벨이 붙은 사람 {int(kept.sum()):,}명, 빠진 사람 {int((~kept).sum()):,}명 ({(~kept).mean():.1%})"
)
print(
    f"빠진 사람의 기저 LDL-C 평균 {co.LDLRESU0[~kept].mean():.1f} (남은 사람 {co.LDLRESU0[kept].mean():.1f}), 나이 {co.AGE0[~kept].mean():.1f} (남은 사람 {co.AGE0[kept].mean():.1f})"
)
print("| 방식 | 사람 | 3회차까지 누적 발생률 (95%) |\n|---|---|---|")
print(f"| 지금 라벨 (3회차까지 못 본 미발생자는 제외) | {int(kept.sum()):,} | {a_rows.y.mean():.1%} |")
print(
    f"| 생존분석 (탈락자도 관찰된 기간만큼 반영) | {len(co):,} | {km(all_ix):.1%} ({np.percentile(bs, 2.5):.1%}~{np.percentile(bs, 97.5):.1%}) |"
)

# ======================= W2 =======================
print("\n===== W2. 화면에 나가는 확률 계산식 점검 (서비스 모듈 app/ai/unified_model.py 그대로) =====")
ages, ldls = np.arange(42, 57), np.arange(25, 160)
grid = {
    st: np.array([[svc.predict(float(v), int(a), st).probability for v in ldls] for a in ages])
    for st in ("pre", "early", "late", "post")
}
g = np.stack(list(grid.values()))
dec = (np.diff(g, axis=2) < -1e-9).sum()
print(f"입력 격자: 나이 42~56 × LDL-C 25~159 × 단계 4 = {g.size:,}칸. 확률 범위 {g.min():.1%}~{g.max():.1%}")
print(f"LDL-C가 1 오를 때 확률이 내려가는 칸: {int(dec)}")
da = np.diff(g, axis=1)  # 같은 LDL-C·단계에서 나이 +1
smooth = svc.load_model()
per_year = smooth["coef"][1] / smooth["scaler_scale"][1]
print(f"나이 +1세의 계수 효과(로짓): {per_year:+.3f}. 같은 LDL-C에서 나이가 한 살 바뀔 때 확률 변화:")
print("| LDL-C 구간 | 평균 변화 | 내려가는 칸의 비율 | 가장 큰 상승 | 가장 큰 하락 |\n|---|---|---|---|---|")
for lo_, hi_ in ((25, 99), (100, 129), (130, 144), (145, 159)):
    k = (ldls >= lo_) & (ldls <= hi_)
    d = da[:, :, k]
    print(
        f"| {lo_}~{hi_} | {d.mean() * 100:+.2f}%p | {(d < 0).mean():.0%} | {d.max() * 100:+.1f}%p | {d.min() * 100:+.1f}%p |"
    )
dz = np.array([[norm.ppf(svc.ldl_percentile(float(v), int(a)) / 100) for v in ldls] for a in ages])
print(
    f"같은 LDL-C의 백분위 z가 나이 한 살에 바뀌는 크기: 평균 {np.abs(np.diff(dz, axis=0)).mean():.3f}, 최대 {np.abs(np.diff(dz, axis=0)).max():.3f} (z 1단위 = 로짓 {smooth['coef'][0] / smooth['scaler_scale'][0]:.2f})"
)

# ======================= W3 =======================
print("\n===== W3. 백분위 표(국건영)의 표본 오차가 확률에 주는 영향 (표를 200번 다시 뽑음, 모델 계수는 고정) =====")
n_win = [int((kn.age.between(a - 2, a + 2) & kn.fried.notna()).sum()) for a in (45, 50, 55)]
print(f"표 한 줄(나이 ±2세)에 들어가는 국건영 여성 수: 45세 {n_win[0]:,}, 50세 {n_win[1]:,}, 55세 {n_win[2]:,}")


def prob(z: np.ndarray, age: float, stage: str) -> np.ndarray:
    vals = {"z": z, "age": age, "early": 0.0, "late": 0.0, "post": 0.0}
    vals[stage] = 1.0
    lg = smooth["intercept"] + sum(
        c * (vals[f_] - mu) / sc
        for f_, c, mu, sc in zip(
            smooth["features"], smooth["coef"], smooth["scaler_mean"], smooth["scaler_scale"], strict=True
        )
    )
    return 1 / (1 + np.exp(-lg))


personas = [(a, v) for a in (45, 50, 55) for v in (100, 130, 150)]
rng = np.random.default_rng(SEED)
draws = {pp: [] for pp in personas}
pcts = {pp: [] for pp in personas}
for _ in range(200):
    tb = U.pct_table(kn.iloc[rng.integers(0, len(kn), len(kn))], "fried")
    for a, v in personas:
        pc = U.to_pct(np.array([float(v)]), np.array([float(a)]), tb)
        pcts[(a, v)].append(pc[0])
        draws[(a, v)].append(prob(U.to_z(pc), float(a), "late")[0])
print("| 나이·LDL-C (이행기 후기) | 백분위 (95% 범위) | 확률 (95% 범위) | 확률 반폭 |\n|---|---|---|---|")
for pp in personas:
    pl, ph = np.percentile(pcts[pp], [2.5, 97.5])
    ql, qh = np.percentile(draws[pp], [2.5, 97.5])
    print(
        f"| {pp[0]}세·{pp[1]} | {np.mean(pcts[pp]):.0f} ({pl:.0f}~{ph:.0f}) | {np.mean(draws[pp]):.1%} ({ql:.1%}~{qh:.1%}) | ±{(qh - ql) / 2 * 100:.1f}%p |"
    )

# ======================= W4 =======================
print("\n===== W4. 두 모델의 앞뒤 =====")


def fc_p160(age: float, stage: str, ldl: float, h: int = 3) -> float:
    st = [1.0 if stage == s else 0.0 for s in ST]
    x = [ldl, age, h, *st, ldl * h, age * h, *[s * h for s in st]]
    mid = FC["intercept"] + float(np.dot(FC["coef"], x))
    lo_, hi_ = FC["band_plane"]["lo"], FC["band_plane"]["hi"]
    lo = mid + lo_["intercept"] + lo_["slope_h"] * h + lo_["slope_ldl"] * ldl
    hi = mid + hi_["intercept"] + hi_["slope_h"] * h + hi_["slope_ldl"] * ldl
    return float(1 - norm.cdf((160 - (lo + hi) / 2) / ((hi - lo) / Z90)))


imp = {st: np.array([[fc_p160(float(a), st, float(v)) for v in ldls] for a in ages]) for st in grid}
gi = np.stack(list(imp.values()))
over = gi > g
print(
    "가. 격자 비교: 값 예측 범위로 계산한 '3년 뒤 그 시점에 160 이상' vs 3년 확률('3년 안에 한 번이라도 160 이상 또는 약 시작')"
)
print(
    f"   시점 가능성이 3년 확률보다 큰 칸: {over.mean():.1%} ({int(over.sum()):,} / {over.size:,}), 가장 큰 차이 {((gi - g).max()) * 100:+.1f}%p"
)
print("| LDL-C 구간 | 3년 확률 평균 | 시점 가능성 평균 | 시점 가능성이 더 큰 칸 |\n|---|---|---|---|")
for lo_, hi_ in ((25, 99), (100, 129), (130, 144), (145, 159)):
    k = (ldls >= lo_) & (ldls <= hi_)
    print(f"| {lo_}~{hi_} | {g[:, :, k].mean():.1%} | {gi[:, :, k].mean():.1%} | {over[:, :, k].mean():.0%} |")

# 나. 시점 가능성 계산(정규분포 가정)이 실제와 맞나 — 폴드 밖 예측으로
pa = []
with contextlib.redirect_stdout(io.StringIO()):
    b = lf.load_baseline()
pa.append(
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
)
for v in lf.LIPID_VISITS:
    d = lf.read_visit(v)
    pa.append(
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
pa = pd.concat(pa, ignore_index=True).sort_values(["sid", "visit"])
pa["med"], pa["hrt"] = pa.med.fillna(False).astype(bool), pa.hrt.fillna(False).astype(bool)
pa["med_ever"] = pa.groupby("sid").med.cummax()
pa["stage"] = pa.status.map(lf.STAGE)
pa = pa[pa.age.notna() & ~pa.sid.isin(EXC)]
p = pa[pa.ldl.notna() & ~pa.med_ever & ~pa.hrt].copy()
m = lf.build_pairs(p).reset_index(drop=True)


def design(d: pd.DataFrame) -> np.ndarray:
    h = d.h.to_numpy(float)
    base_ = [d[c].to_numpy(float) for c in ["ldl", "age", *ST]]
    return np.column_stack([*base_, h, *[b_ * h for b_ in base_]])


yt, s0, hh, gid = m.ldl_t.to_numpy(float), m.ldl.to_numpy(float), np.round(m.h.to_numpy(float)), m.sid.to_numpy()
p160 = np.full(len(m), np.nan)
for tr, te in GroupKFold(5).split(m, groups=gid):
    r_in = np.full(len(tr), np.nan)
    for a_, b_ in GroupKFold(5).split(tr, groups=gid[tr]):
        r_in[b_] = yt[tr[b_]] - LinearRegression().fit(design(m.iloc[tr[a_]]), yt[tr[a_]]).predict(
            design(m.iloc[tr[b_]])
        )
    mid = LinearRegression().fit(design(m.iloc[tr]), yt[tr]).predict(design(m.iloc[te]))
    lo_, hi_ = (lf._band_plane(hh[tr], s0[tr], r_in, q_) for q_ in lf.BAND)
    lo = mid + lo_[0] + lo_[1] * hh[te] + lo_[2] * s0[te]
    hi = mid + hi_[0] + hi_[1] * hh[te] + hi_[2] * s0[te]
    p160[te] = 1 - norm.cdf((160 - (lo + hi) / 2) / ((hi - lo) / Z90))
obs = (yt >= 160).astype(float)
k3 = hh == 3
print("\n나. '3년 뒤 160 이상' 시점 가능성의 보정 (3년 쌍, 폴드 밖. 약을 시작한 쌍은 빠져 있음)")
print("| 계산한 가능성 구간 | 쌍 | 계산값 평균 | 실제 비율 |\n|---|---|---|---|")
for lo_, hi_ in ((0, 0.02), (0.02, 0.05), (0.05, 0.15), (0.15, 0.30), (0.30, 1.01)):
    k = k3 & (p160 >= lo_) & (p160 < hi_)
    print(f"| {lo_:.0%}~{min(hi_, 1):.0%} | {int(k.sum()):,} | {p160[k].mean():.1%} | {obs[k].mean():.1%} |")
print(f"| 전체 | {int(k3.sum()):,} | {p160[k3].mean():.1%} | {obs[k3].mean():.1%} |")
print(f"구분 성능(AUROC) {roc_auc_score(obs[k3], p160[k3]):.3f}")

# ======================= W5·W6 =======================
with contextlib.redirect_stdout(io.StringIO()):
    q = U.oof(u, COLS)
y, sid = u.y.to_numpy(), u.sid.to_numpy()
print("\n===== W5. 추적 중 호르몬제를 시작한 사람 (통합 코호트) =====")
hr = pa[pa.hrt][["sid", "age"]].rename(columns={"age": "a2"})
t = u[["sid", "age"]].reset_index().merge(hr, on="sid")
t = t[(t.a2 > t.age) & (t.a2 - t.age <= 3.5)]
hs = np.zeros(len(u), bool)
hs[t["index"].unique()] = True
print(f"3년 안에 호르몬제를 시작한 행: {int(hs.sum()):,} / {len(u):,} ({hs.mean():.1%})")
print("| 집단 | 행 | 발생 | 예측 평균 / 실제 | AUROC (95%) |\n|---|---|---|---|---|")
for name, k in (("전체", np.ones(len(u), bool)), ("호르몬제를 시작하지 않은 행", ~hs), ("호르몬제를 시작한 행", hs)):
    lo, hi = boot(sid[k], lambda i, k=k: roc_auc_score(y[k][i], q[k][i]), n=500)
    print(
        f"| {name} | {int(k.sum()):,} | {int(y[k].sum())} | {q[k].mean():.1%} / {y[k].mean():.1%} | {roc_auc_score(y[k], q[k]):.3f} ({lo:.3f}~{hi:.3f}) |"
    )

print("\n===== W6. 3년 확률의 인종별 성능 (통합 코호트, 폴드 밖) =====")
raw, _ = pyreadstat.read_sav(visit_file(0), usecols=["SWANID", "RACE"])
race = u.sid.map(pd.Series(clean(raw["RACE"]).to_numpy(), index=raw.SWANID)).to_numpy()
print("| 집단 | 행 | 발생 | 예측 평균 / 실제 (실제의 95%) | AUROC (95%) |\n|---|---|---|---|---|")
for name, codes in (
    ("백인", [4]),
    ("흑인", [1]),
    ("히스패닉", [5]),
    ("중국계", [2]),
    ("일본계", [3]),
    ("아시아계(중국·일본계)", [2, 3]),
):
    k = np.isin(race, codes)
    lo, hi = boot(sid[k], lambda i, k=k: roc_auc_score(y[k][i], q[k][i]), n=500)
    ol, oh = boot(sid[k], lambda i, k=k: y[k][i].mean(), n=500)
    print(
        f"| {name} | {int(k.sum()):,} | {int(y[k].sum())} | {q[k].mean():.1%} / {y[k].mean():.1%} ({ol:.1%}~{oh:.1%}) | {roc_auc_score(y[k], q[k]):.3f} ({lo:.3f}~{hi:.3f}) |"
    )

# ======================= W7 =======================
print("\n===== W7. 백분위 표를 나이에 따라 매끄럽게 하면 (W2의 튐을 줄이는 탐색. 표는 계산값 기준) =====")
AG = np.array(list(U.AGES), float)
raw_t = np.array([table[int(a)] for a in AG])  # 나이 × 백분위


def smooth_table(deg: int) -> dict[int, list[float]]:
    out = np.column_stack([np.polyval(np.polyfit(AG, raw_t[:, j], deg), AG) for j in range(raw_t.shape[1])])
    out = np.maximum.accumulate(out, axis=1)  # 백분위 순서 유지
    return {int(a): out[i].tolist() for i, a in enumerate(AG)}


y_u, sid_u = u.y.to_numpy(), u.sid.to_numpy()
base_q = None
print(
    "| 표 | 같은 LDL-C에서 나이 +1세일 때 z 변화 (평균 / 최대) | 확률 변화 최대 상승 / 최대 하락 | 내려가는 칸 | AUROC | 지금 표와 차이 (95%) |\n|---|---|---|---|---|---|"
)
for name, tb in (
    ("지금 방식 (나이 ±2세 창)", table),
    ("나이에 대한 1차식으로 매끄럽게", smooth_table(1)),
    ("나이에 대한 2차식으로 매끄럽게", smooth_table(2)),
):
    d = u.copy()
    d["z"] = U.to_z(U.to_pct(d.ldl.to_numpy(float), d.age.to_numpy(float), tb))
    with contextlib.redirect_stdout(io.StringIO()):
        qq = U.oof(d, COLS)
    fit = U.make_model().fit(d[COLS].to_numpy(float), y_u)
    zg = np.array([U.to_z(U.to_pct(ldls.astype(float), np.full(len(ldls), float(a)), tb)) for a in ages])
    pg = np.stack(
        [
            np.array(
                [
                    fit.predict_proba(
                        np.column_stack(
                            [zg[i], np.full(len(ldls), float(a)), *[np.full(len(ldls), float(st == s)) for s in ST]]
                        )
                    )[:, 1]
                    for i, a in enumerate(ages)
                ]
            )
            for st in ("pre", "early", "late", "post")
        ]
    )
    dzz, dpp = np.abs(np.diff(zg, axis=0)), np.diff(pg, axis=1)
    if base_q is None:
        base_q, diff = qq, "-"
    else:
        lo, hi = boot(sid_u, lambda i, qq=qq, b0=base_q: roc_auc_score(y_u[i], qq[i]) - roc_auc_score(y_u[i], b0[i]))
        diff = f"{roc_auc_score(y_u, qq) - roc_auc_score(y_u, base_q):+.3f} ({lo:+.3f}~{hi:+.3f})"
    print(
        f"| {name} | {dzz.mean():.3f} / {dzz.max():.3f} | {dpp.max() * 100:+.1f}%p / {dpp.min() * 100:+.1f}%p | {(dpp < 0).mean():.0%} | {roc_auc_score(y_u, qq):.3f} | {diff} |"
    )
