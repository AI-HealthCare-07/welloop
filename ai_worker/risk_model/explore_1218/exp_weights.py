"""12/18 가중치·입력 탐색: 이전 LDL-C를 어떻게 가중할지, 학습 표본 가중, R² 상한. 집계만 출력.

DR-015·016: 개인 행은 출력·저장하지 않는다. DR-019: 모델 1·2 홀드아웃 합집합 제외. CHARLS 안 씀.
실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1218/exp_weights.py

쌍·이전 검사·평소값 정의는 ldl_forecast_usual(v0.3 후보)과 같다. BMI는 뺐다(효과 +0.01 이하).
탐색이다. 여러 방법을 한꺼번에 비교하므로 우연히 좋아 보이는 결과가 섞일 수 있다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import HuberRegressor, LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import ldl_forecast_usual as usual_mod
from ai_worker.risk_model.unified_pct_model import holdout_ids

SEED, N_BOOT, K = 20261218, 300, 3


def pr(*a):
    print(*a, flush=True)


# ---------- 자료 ----------
def build() -> pd.DataFrame:
    p = lf.load_panel()
    h1, h2 = holdout_ids()
    p = p[~p.sid.isin(h1 | h2)]
    m = lf.build_pairs(p)
    s = m[["sid", "visit", "age"]].drop_duplicates()
    q = s.merge(p[["sid", "age", "ldl"]].rename(columns={"age": "age_p", "ldl": "ldl_p"}), on="sid")
    q["gap"] = q.age - q.age_p
    q = q[q.gap.between(*usual_mod.PRIOR_GAP)].sort_values("gap")
    q["lag"] = q.groupby(["sid", "visit"]).cumcount() + 1
    q = q[q.lag <= K]
    w = q.pivot_table(index=["sid", "visit"], columns="lag", values=["ldl_p", "gap"])
    w.columns = [f"{'p' if a == 'ldl_p' else 'g'}{b}" for a, b in w.columns]
    m = m.merge(w.reset_index(), on=["sid", "visit"], how="left")
    m["n"] = m[[f"p{i}" for i in range(1, K + 1)]].notna().sum(axis=1)
    m = usual_mod.add_usual(p, m)
    m = m[(m.n >= 1) & (m.usual_n >= usual_mod.USUAL_MIN)].reset_index(drop=True)
    prior_mat = m[[f"p{i}" for i in range(1, K + 1)]].to_numpy(float)
    gap_mat = m[[f"g{i}" for i in range(1, K + 1)]].to_numpy(float)
    m["mean3"] = np.nanmean(prior_mat, axis=1)
    for tau in (1, 2, 4):
        wt = np.where(np.isnan(prior_mat), 0.0, np.exp(-np.nan_to_num(gap_mat) / tau))
        m[f"rec{tau}"] = (np.nan_to_num(prior_mat) * wt).sum(1) / wt.sum(1)
    m["usual0"] = (m.mean3 * m.n + m.ldl) / (m.n + 1)
    # 기울기(연간): 이전 값들과 이번 값의 나이에 대한 1차 기울기. 이전 1개면 (이번−이전)/간격
    x = np.column_stack([np.zeros(len(m)), -gap_mat])
    y = np.column_stack([m.ldl.to_numpy(float), prior_mat])
    ok = ~np.isnan(y)
    xm = np.where(ok, x, 0).sum(1) / ok.sum(1)
    ym = np.where(ok, y, 0).sum(1) / ok.sum(1)
    sxx = np.where(ok, (x - xm[:, None]) ** 2, 0).sum(1)
    sxy = np.where(ok, (x - xm[:, None]) * (y - ym[:, None]), 0).sum(1)
    m["slope"] = np.clip(sxy / sxx, -30, 30)
    m["psd"] = np.where(m.n >= 2, np.nanstd(np.where(m.n.to_numpy()[:, None] >= 2, prior_mat, 0.0), axis=1), 0.0)
    m["has2"] = (m.n >= 2).astype(float)
    return m


# ---------- 모델 ----------
def design_x(d: pd.DataFrame, cols: list[str], x0: str = "ldl") -> np.ndarray:
    b = lf.design(d, d[x0].to_numpy(float))
    if not cols:
        return b
    h = d.h.to_numpy(float)
    e = [d[c].to_numpy(float) for c in cols]
    return np.column_stack([b, *e, *[v * h for v in e]])


def oof(m, cols, x0="ldl", target="ldl_t", weight=None, est="ols", mask=None):
    pred = np.full(len(m), np.nan)
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        if mask is not None:
            tr = tr[mask[tr]]
        a, b = m.iloc[tr], m.iloc[te]
        sw = None if weight is None else weight[tr]
        if est == "ols":
            f = LinearRegression().fit(design_x(a, cols, x0), a[target], sample_weight=sw)
        elif est == "huber":
            f = HuberRegressor(epsilon=1.35, max_iter=500).fit(design_x(a, cols, x0), a[target])
        else:
            f = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200, random_state=0).fit(
                design_x(a, cols, x0), a[target]
            )
        pred[te] = f.predict(design_x(b, cols, x0))
    return pred


def chg(d, p, tgt="ldl_t"):
    s = d.ldl.to_numpy(float)
    return float(r2_score(d[tgt].to_numpy(float) - s, p - s))


def boot(d, p0, p1, tgt="ldl_t"):
    s, y, sid = d.ldl.to_numpy(float), d[tgt].to_numpy(float), d.sid.to_numpy()
    idx = pd.Series(np.arange(len(d))).groupby(sid).apply(np.array).to_list()
    rng = np.random.default_rng(SEED)
    o = []
    for _ in range(N_BOOT):
        ii = np.concatenate([idx[i] for i in rng.integers(0, len(idx), len(idx))])
        o.append(r2_score(y[ii] - s[ii], p1[ii] - s[ii]) - r2_score(y[ii] - s[ii], p0[ii] - s[ii]))
    return np.percentile(o, 2.5), np.percentile(o, 97.5)


def row(name, m, k3, p, ref=None):
    d3 = m[k3]
    line = f"| {name} | {chg(d3, p[k3]):.3f} | {chg(d3, p[k3], 'usual_t'):.3f} | {chg(m, p):.3f} | {np.mean(np.abs(d3.ldl_t - p[k3])):.2f} |"
    if ref is not None:
        lo, hi = boot(d3, ref[k3], p[k3])
        line += f" {lo:+.3f} ~ {hi:+.3f} |"
    else:
        line += " 기준 |"
    pr(line)


HEAD = "| 방법 | 3년 변화량 R² (한 번 측정) | 3년 변화량 R² (평소값) | 전체 경과 변화량 R² (한 번) | 3년 MAE | 기준 대비 3년 R² 차이 95% |\n|---|---|---|---|---|---|"


def main() -> None:
    m = build()
    k3 = (np.round(m.h) == 3).to_numpy()
    pr(
        f"대상: {len(m):,}쌍, {m.sid.nunique():,}명. 이전 검사 개수별 쌍 {m.n.value_counts().sort_index().to_dict()}. 3년 쌍 {int(k3.sum()):,}"
    )
    g = m[["g1", "g2", "g3"]].describe().loc[["mean", "50%"]].round(2)
    pr(
        f"이전 검사까지 간격(년) 평균/중앙값: 1번째 {g.g1['mean']}/{g.g1['50%']}, 2번째 {g.g2['mean']}/{g.g2['50%']}, 3번째 {g.g3['mean']}/{g.g3['50%']}"
    )

    pr("\n=== E1. 이전 LDL-C 가중 방식 (같은 쌍·같은 폴드, 목표 = 한 번 측정) ===")
    pr(HEAD)
    ref = oof(m, ["mean3"])
    row("이전 값 안 씀 (v0.1 입력)", m, k3, oof(m, []), ref)
    row("똑같이 평균 (최근 3개까지) = v0.3 방식", m, k3, ref)
    row("가장 최근 1개만", m, k3, oof(m, ["p1"]), ref)
    for tau in (1, 2, 4):
        row(f"최근일수록 크게 (반감 척도 {tau}년)", m, k3, oof(m, [f"rec{tau}"]), ref)
    row("이번 값까지 합쳐 평균 하나로 (이번 = 이전 같은 가중)", m, k3, oof(m, [], x0="usual0"), ref)
    for c in (2, 3):
        m[f"n{c}"] = (m.n == c).astype(float)
        m[f"mean3_n{c}"] = m.mean3 * m[f"n{c}"]
        m[f"ldl_n{c}"] = m.ldl * m[f"n{c}"]
    bycount = ["mean3", "n2", "n3", "mean3_n2", "mean3_n3", "ldl_n2", "ldl_n3"]
    row("개수별로 가중 다르게 (1·2·3개 각각)", m, k3, oof(m, bycount), ref)
    row("평균 + 기울기(연간 변화)", m, k3, oof(m, ["mean3", "slope"]), ref)
    row("평균 + 이전 값들의 들쭉날쭉(SD)", m, k3, oof(m, ["mean3", "psd", "has2"]), ref)
    row("평균 + 가장 최근 간격", m, k3, oof(m, ["mean3", "g1"]), ref)
    row("부스팅 (평균·기울기·개수·간격)", m, k3, oof(m, ["mean3", "slope", "n", "g1"], est="gbm"), ref)
    for v in sorted(m.visit.unique())[1:]:
        m[f"v{int(v)}"] = (m.visit == v).astype(float)
    vcols = [c for c in m.columns if c.startswith("v") and c[1:].isdigit()]
    row("[진단용, 앱에서 못 씀] 평균 + 출발 회차(검사 시기)", m, k3, oof(m, ["mean3", *vcols]), ref)

    pr("\n=== E2. 이전 검사 3개 있는 쌍만: 개수를 늘리면 (같은 쌍) ===")
    d = m[m.n == 3].reset_index(drop=True)
    d3 = (np.round(d.h) == 3).to_numpy()
    d["m2"] = d[["p1", "p2"]].mean(axis=1)
    pr(f"쌍 {len(d):,}, 사람 {d.sid.nunique():,}, 3년 쌍 {int(d3.sum()):,}")
    pr(HEAD)
    r3 = oof(d, ["mean3"])
    row("0개", d, d3, oof(d, []), r3)
    row("최근 1개", d, d3, oof(d, ["p1"]), r3)
    row("최근 2개 평균", d, d3, oof(d, ["m2"]), r3)
    row("3개 평균", d, d3, r3)
    row("3개 각각 따로 (학습된 가중)", d, d3, oof(d, ["p1", "p2", "p3"]), r3)
    f = LinearRegression().fit(design_x(d, ["p1", "p2", "p3"]), d.ldl_t)
    c = f.coef_
    nb = len(lf.FEATURES)
    w_now = c[0] + 3 * c[lf.FEATURES.index("ldl_x_h")]
    w_p = [c[nb + i] + 3 * c[nb + 3 + i] for i in range(3)]
    pr(
        f"[3년 뒤 예측에서 학습된 가중] 이번 값 {w_now:.2f}, 최근 1번째 {w_p[0]:.2f}, 2번째 {w_p[1]:.2f}, 3번째 {w_p[2]:.2f}, "
        f"합 {w_now + sum(w_p):.2f} → 나머지 {1 - w_now - sum(w_p):.2f}는 또래 평균 쪽(절편·나이·단계)"
    )
    for name, cols, sub in (("이전 1개", ["p1"], m[m.n == 1]), ("이전 2개", ["p1", "p2"], m[m.n == 2])):
        f = LinearRegression().fit(design_x(sub, cols), sub.ldl_t)
        c = f.coef_
        wn = c[0] + 3 * c[lf.FEATURES.index("ldl_x_h")]
        wp = [c[nb + i] + 3 * c[nb + len(cols) + i] for i in range(len(cols))]
        pr(
            f"[{name}인 쌍 {len(sub):,}] 이번 값 {wn:.2f}, 이전 {', '.join(f'{v:.2f}' for v in wp)}, 또래 평균 쪽 {1 - wn - sum(wp):.2f}"
        )
    f = LinearRegression().fit(design_x(m, []), m.ldl_t)
    pr(
        f"[이전 값 없이, 같은 쌍] 이번 값 {f.coef_[0] + 3 * f.coef_[lf.FEATURES.index('ldl_x_h')]:.2f}, 또래 평균 쪽 {1 - f.coef_[0] - 3 * f.coef_[lf.FEATURES.index('ldl_x_h')]:.2f}"
    )

    pr("\n=== E3. 학습 표본 가중 (입력 = 똑같이 평균) ===")
    pr(HEAD)
    cnt = m.groupby("sid").sid.transform("size").to_numpy(float)
    hh = m.h.to_numpy(float)
    row("가중 없음 (쌍마다 1) = 기준", m, k3, ref)
    row("사람마다 같은 무게 (1/쌍 수)", m, k3, oof(m, ["mean3"], weight=1 / cnt), ref)
    row("3년 근처 쌍을 크게 (가우스, 폭 1년)", m, k3, oof(m, ["mean3"], weight=np.exp(-((hh - 3) ** 2) / 2)), ref)
    row("3년 쌍(2.5~3.5년)만으로 학습", m, k3, oof(m, ["mean3"], mask=np.abs(hh - 3) <= 0.5), ref)
    hi = (m.ldl >= 130).to_numpy()
    pw = oof(m, ["mean3"], weight=np.where(hi, 2.0, 1.0))
    row("출발 130 이상을 2배", m, k3, pw, ref)
    row("강건 회귀 (Huber, 튀는 값 덜 반영)", m, k3, oof(m, ["mean3"], est="huber"), ref)
    row("목표를 평소값으로 학습", m, k3, oof(m, ["mean3"], target="usual_t"), ref)
    k = k3 & hi
    pr(
        f"[출발 130 이상 3년 쌍 {int(k.sum()):,}] 치우침(예측−실제): 기준 {np.mean(ref[k] - m.ldl_t[k]):+.2f}, 2배 가중 {np.mean(pw[k] - m.ldl_t[k]):+.2f} / MAE 기준 {np.mean(np.abs(ref[k] - m.ldl_t[k])):.2f}, 2배 {np.mean(np.abs(pw[k] - m.ldl_t[k])):.2f}"
    )

    pr("\n=== E4. 이전 검사가 얼마나 최근인지에 따라 (가장 최근 1개만 쓰는 모델, 3년 쌍) ===")
    p1 = oof(m, ["p1"])
    p0 = oof(m, [])
    for a, b in ((0.5, 1.5), (1.5, 2.5), (2.5, 6.01)):
        k = k3 & m.g1.between(a, b, inclusive="left").to_numpy()
        if k.sum() >= lf.MIN_WINDOW_N:
            pr(
                f"  간격 {a}~{b}년: 쌍 {int(k.sum()):,}, 변화량 R² 이전 안 씀 {chg(m[k], p0[k]):.3f} → 1개 씀 {chg(m[k], p1[k]):.3f} (평소값 채점 {chg(m[k], p1[k], 'usual_t'):.3f})"
            )

    pr("\n=== E5. 상한 가늠 (분산 성분, 3년 쌍) ===")
    d3m = m[k3]
    v_single = float(np.var(d3m.ldl_t - d3m.ldl))
    v_usual = float(np.var(d3m.usual_t - d3m.ldl))
    # 1년 간격 같은 사람 차이의 절반 분산 → 흔들림 σ² + 1년 드리프트/2 (근사)
    one = m[(m.g1.between(0.5, 1.5))].drop_duplicates(["sid", "visit"])
    semi1 = float(np.var(one.ldl - one.p1) / 2)
    two = m[m.g1.between(1.5, 2.5)].drop_duplicates(["sid", "visit"])
    semi2 = float(np.var(two.ldl - two.p1) / 2)
    q2 = max(2 * (semi2 - semi1), 0.0)  # 연간 드리프트 분산
    sig2 = semi1 - q2 / 2
    tau2 = float(np.var(m.drop_duplicates(["sid", "visit"]).ldl)) - sig2
    pr(
        f"3년 변화 분산: 한 번 측정 {v_single:.0f} (SD {v_single**0.5:.1f}), 평소값 {v_usual:.0f} (SD {v_usual**0.5:.1f})"
    )
    pr(
        f"반분산 1년 {semi1:.0f}, 2년 {semi2:.0f} → 흔들림 σ² ≈ {sig2:.0f} (SD {sig2**0.5:.1f}), 평소 수준 연간 드리프트 분산 q² ≈ {q2:.0f} (SD {q2**0.5:.1f}/√년), 사람 간 분산 τ² ≈ {tau2:.0f}"
    )
    pr("이론 상한 (평소 수준의 앞으로 변화는 하나도 못 맞힌다고 가정, 출발 흔들림 보정만):")
    for label, obs in (
        ("이전 0개", []),
        ("이전 1개(1년 전)", [1]),
        ("이전 2개(1·2년 전)", [1, 2]),
        ("이전 3개(1·2·3년 전)", [1, 2, 3]),
        ("같은 시기 재검 1번(간격 0)", [0]),
        ("같은 시기 재검 2번", [0, 0]),
        ("재검 1번 + 이전 2개", [0, 1, 2]),
        ("출발 평소 수준을 완벽히 앎", None),
    ):
        if obs is None:
            v = 0.0
        else:
            prec = 1 / tau2 + 1 / sig2 + sum(1 / (sig2 + q2 * g) for g in obs)
            v = 1 / prec
        ex = sig2 - v
        pr(f"  {label}: 한 번 측정 채점 {ex / v_single:.3f}, 평소값 채점 {ex / v_usual:.3f}")


if __name__ == "__main__":
    main()
