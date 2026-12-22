"""12/22 추가 탐색 2차: 기존 보고서에 '해 보지 않았다'고 적어 둔 세 가지. 집계만 출력. 홀드아웃 참여자 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/exp_1222b.py

R1. 결과를 'LDL 160 이상만'으로 좁힐 때의 선택 편향 점검 (강건성·대안점검 E의 남은 숙제)
R2. 한국 여성 분포(국건영)로 가중했을 때의 성능 추정 (공변량 분포만 맞춤. 한국인 검증이 아님)
R3. 예측값 안정성 (사람 단위 부트스트랩으로 다시 학습했을 때 개인 예측이 얼마나 달라지나)
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.lag_validation import make_model
from ai_worker.risk_model.unified_robustness import ldl_only_label

warnings.filterwarnings("ignore")
REP = 20
COLS = U.SETS[U.REF]
SEED = 20261222


def oof(d: pd.DataFrame, y: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    out = np.zeros(len(d))
    for s in range(REP):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(d, y, d.sid):
            mdl = make_model()
            kw = {} if w is None else {"logisticregression__sample_weight": w[tr]}
            mdl.fit(d.iloc[tr][COLS].to_numpy(float), y[tr], **kw)
            out[te] += mdl.predict_proba(d.iloc[te][COLS].to_numpy(float))[:, 1]
    return out / REP


def boot(sid: np.ndarray, fn, n: int = 1000) -> tuple[float, float]:
    ids = np.unique(sid)
    idx = {u_: np.where(sid == u_)[0] for u_ in ids}
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        k = np.concatenate([idx[u_] for u_ in rng.choice(ids, len(ids))])
        try:
            out.append(fn(k))
        except ValueError:
            pass
    return tuple(np.percentile(out, [2.5, 97.5]))


kn = U.load_knhanes()
u = U.build_unified(U.pct_table(kn, "fried")).reset_index(drop=True)
sid = u.sid.to_numpy()
y_comp = u.y.to_numpy()
print(f"통합 코호트: {len(u):,}행, {u.sid.nunique():,}명, 복합 결과 발생 {int(y_comp.sum())}")

# ======================= R1 =======================
print("\n===== R1. 'LDL 160 이상만' 결과의 선택 편향 점검 =====")
y_ldl = ldl_only_label(u)
ok = ~np.isnan(y_ldl)
ex = u[~ok]
print(
    f"판정 불가(약 시작했는데 160 기록 없음): {int((~ok).sum())}행. 이들의 출발 LDL-C 평균 {ex.ldl.mean():.0f} (나머지 {u[ok].ldl.mean():.0f}), 130 이상 {np.mean(ex.ldl >= 130):.0%} (나머지 {np.mean(u[ok].ldl >= 130):.0%}), 나이 평균 {ex.age.mean():.1f} (나머지 {u[ok].age.mean():.1f})"
)
p_comp = oof(u, y_comp)
d_ok = u[ok].reset_index(drop=True)
y_ok = y_ldl[ok].astype(int)
p_ok = oof(d_ok, y_ok)
# 판정 불가 30명을 미발생으로 넣은 모델
y_non = np.where(ok, np.nan_to_num(y_ldl), 0).astype(int)
p_non = oof(u, y_non)
# 가중 보정: 판정 가능할 확률의 역수 (입력: 모델 입력과 같음)
pm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(u[COLS].to_numpy(float), ok.astype(int))
w_ok = 1 / pm.predict_proba(d_ok[COLS].to_numpy(float))[:, 1]
p_w = oof(d_ok, y_ok, w_ok)
sid_ok = d_ok.sid.to_numpy()
rows = [
    (
        "복합 (지금: 160 이상 또는 약 시작)",
        len(u),
        int(y_comp.sum()),
        roc_auc_score(y_comp, p_comp),
        boot(sid, lambda k: roc_auc_score(y_comp[k], p_comp[k])),
    ),
    (
        "복합, 판정 가능한 행만",
        int(ok.sum()),
        int(y_comp[ok].sum()),
        roc_auc_score(y_comp[ok], p_comp[ok]),
        boot(sid[ok], lambda k: roc_auc_score(y_comp[ok][k], p_comp[ok][k])),
    ),
    (
        "160 이상만 (판정 불가 제외)",
        len(d_ok),
        int(y_ok.sum()),
        roc_auc_score(y_ok, p_ok),
        boot(sid_ok, lambda k: roc_auc_score(y_ok[k], p_ok[k])),
    ),
    (
        "160 이상만 + 제외 가중 보정",
        len(d_ok),
        int(y_ok.sum()),
        roc_auc_score(y_ok, p_w, sample_weight=w_ok),
        boot(sid_ok, lambda k: roc_auc_score(y_ok[k], p_w[k], sample_weight=w_ok[k])),
    ),
    (
        "160 이상만, 판정 불가를 미발생으로",
        len(u),
        int(y_non.sum()),
        roc_auc_score(y_non, p_non),
        boot(sid, lambda k: roc_auc_score(y_non[k], p_non[k])),
    ),
]
print("| 결과 정의 | 행 | 발생 | AUROC (95%) |\n|---|---|---|---|")
for name, n, ev, a, (lo, hi) in rows:
    print(f"| {name} | {n:,} | {ev} | {a:.3f} ({lo:.3f}~{hi:.3f}) |")
# 경계: '160 이상만' 모델 점수로, 판정 불가 30명이 실제로 전부 발생/전부 미발생이었다면
p_all = np.zeros(len(u))
for s in range(REP):  # 판정 가능한 행으로만 학습, 판정 불가 행에는 그 모델로 점수
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(u, y_comp, sid):
        trk = tr[ok[tr]]
        mdl = make_model().fit(u.iloc[trk][COLS].to_numpy(float), y_ldl[trk].astype(int))
        p_all[te] += mdl.predict_proba(u.iloc[te][COLS].to_numpy(float))[:, 1] / REP
y_hi = np.where(ok, np.nan_to_num(y_ldl), 1).astype(int)
print(
    f"경계: 판정 불가 {int((~ok).sum())}행이 실제로 전부 미발생이었다면 AUROC {roc_auc_score(y_non, p_all):.3f}, 전부 발생이었다면 {roc_auc_score(y_hi, p_all):.3f}"
)
print(
    f"판정 불가 행의 '160 이상만' 모델 예측 평균 {p_all[~ok].mean():.1%} (나머지 {p_all[ok].mean():.1%}) → 이들 중 예상 발생 {p_all[~ok].sum():.1f}명"
)
# 같은 사람 기준 차이: 복합 vs 160만 (판정 가능한 행)
lo, hi = boot(sid_ok, lambda k: roc_auc_score(y_ok[k], p_ok[k]) - roc_auc_score(y_comp[ok][k], p_comp[ok][k]))
print(
    f"같은 행에서 AUROC 차이(160 이상만 − 복합): {roc_auc_score(y_ok, p_ok) - roc_auc_score(y_comp[ok], p_comp[ok]):+.3f} (95% {lo:+.3f}~{hi:+.3f})"
)
# 약만 시작(160 기록 없음)한 사람을 복합 결과가 얼마나 맞히나
med_only = (y_comp == 1) & ~ok
hi_ev = (y_comp == 1) & ok & (np.nan_to_num(y_ldl) == 1)
print(
    f"복합 결과 발생 {int(y_comp.sum())}명 = 160 이상 기록 {int(hi_ev.sum())}명 + 약만 시작 {int(med_only.sum())}명. 복합 모델 예측 평균: 160 기록 {p_comp[hi_ev].mean():.1%}, 약만 시작 {p_comp[med_only].mean():.1%}, 미발생 {p_comp[y_comp == 0].mean():.1%}"
)

# ======================= R2 =======================
print("\n===== R2. 한국 여성 분포(국건영)로 가중했을 때 =====")
k = kn[kn.age.between(np.floor(u.age.min()), np.ceil(u.age.max())) & kn.fried.between(25, 159.999)].copy()
print(
    f"국건영 대상(같은 나이 범위·LDL-C 계산값 25~159·약 매일 복용 제외): {len(k):,}명 / SWAN 통합 코호트 {len(u):,}행"
)
print(
    f"평균 비교 — 나이: SWAN {u.age.mean():.1f} vs 국건영 {np.average(k.age, weights=k.wt_itvex):.1f} / LDL-C: SWAN {u.ldl.mean():.1f} vs 국건영 {np.average(k.fried, weights=k.wt_itvex):.1f}"
)
Xs = np.column_stack([u.age, u.ldl, u.age * u.ldl / 100, u.age**2 / 100, u.ldl**2 / 100])
Xk = np.column_stack([k.age, k.fried, k.age * k.fried / 100, k.age**2 / 100, k.fried**2 / 100])
wk = k.wt_itvex.to_numpy() / k.wt_itvex.sum() * len(u)
dm = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)).fit(
    np.vstack([Xs, Xk]),
    np.r_[np.zeros(len(u)), np.ones(len(k))],
    logisticregression__sample_weight=np.r_[np.ones(len(u)), wk],
)
pr = dm.predict_proba(Xs)[:, 1]
w = np.clip(pr / (1 - pr), None, np.percentile(pr / (1 - pr), 99))
w = w / w.mean()
ess = w.sum() ** 2 / (w**2).sum()
print(
    f"가중치: 유효 표본 {ess:.0f}행 (원래 {len(u):,}), 최대 {w.max():.1f}. 가중 뒤 평균 — 나이 {np.average(u.age, weights=w):.1f}, LDL-C {np.average(u.ldl, weights=w):.1f}"
)


def cal_slope(y: np.ndarray, p: np.ndarray, ww: np.ndarray) -> float:
    lp = np.log(p / (1 - p)).reshape(-1, 1)
    return float(LogisticRegression(C=1e6, max_iter=1000).fit(lp, y, sample_weight=ww).coef_[0, 0])


one = np.ones(len(u))
print("| 가중 | AUROC (95%) | 실제 발생 | 예측 평균 | Brier | 보정 기울기 |\n|---|---|---|---|---|---|")
for name, ww in (("없음 (SWAN 그대로)", one), ("국건영 나이·LDL-C 분포", w)):
    lo, hi = boot(sid, lambda q, ww=ww: roc_auc_score(y_comp[q], p_comp[q], sample_weight=ww[q]))
    print(
        f"| {name} | {roc_auc_score(y_comp, p_comp, sample_weight=ww):.3f} ({lo:.3f}~{hi:.3f}) | {np.average(y_comp, weights=ww):.1%} | {np.average(p_comp, weights=ww):.1%} | {brier_score_loss(y_comp, p_comp, sample_weight=ww):.4f} | {cal_slope(y_comp, p_comp, ww):.2f} |"
    )
for lab, mask in (("LDL-C 130 미만", (u.ldl < 130).to_numpy()), ("LDL-C 130~159", (u.ldl >= 130).to_numpy())):
    print(
        f"  [{lab}] 비중 SWAN {mask.mean():.0%} → 가중 {np.average(mask, weights=w):.0%} / 가중 실제 발생 {np.average(y_comp[mask], weights=w[mask]):.1%}, 가중 예측 {np.average(p_comp[mask], weights=w[mask]):.1%}"
    )

# ======================= R3 =======================
print("\n===== R3. 예측값 안정성 (부트스트랩 200번 재학습) =====")
B = 200
rng = np.random.default_rng(SEED)
groups = u.groupby("sid").indices
keys = np.array(list(groups))
Xu = u[COLS].to_numpy(float)
p_full = make_model().fit(Xu, y_comp).predict_proba(Xu)[:, 1]
pb = np.zeros((B, len(u)))
for b in range(B):
    idx = np.concatenate([groups[g] for g in rng.choice(keys, len(keys))])
    pb[b] = make_model().fit(Xu[idx], y_comp[idx]).predict_proba(Xu)[:, 1]
mape = np.abs(pb - p_full).mean(0)
half = (np.percentile(pb, 97.5, 0) - np.percentile(pb, 2.5, 0)) / 2
print(
    f"확률 모델: 개인 예측의 평균 흔들림 {mape.mean() * 100:.2f}%p (95번째 사람 {np.percentile(mape, 95) * 100:.2f}%p, 최대 {mape.max() * 100:.2f}%p)"
)
print("| 예측 확률 구간 | 행 | 평균 흔들림 | 95% 범위 반폭 |\n|---|---|---|---|")
for lo, hi in ((0, 0.05), (0.05, 0.15), (0.15, 0.30), (0.30, 1.01)):
    q = (p_full >= lo) & (p_full < hi)
    print(
        f"| {lo:.0%}~{min(hi, 1):.0%} | {int(q.sum()):,} | {mape[q].mean() * 100:.2f}%p | ±{half[q].mean() * 100:.1f}%p |"
    )
# 값 예측
p = lf.load_panel()
h1, h2 = U.holdout_ids()
p = p[~p.sid.isin(h1 | h2)]
m = lf.build_pairs(p).reset_index(drop=True)


def design(d: pd.DataFrame) -> np.ndarray:
    h = d.h.to_numpy(float)
    base = [d[c].to_numpy(float) for c in ["ldl", "age", *lf.STAGES]]
    return np.column_stack([*base, h, *[b_ * h for b_ in base]])


start = m.drop_duplicates(["sid", "visit"]).copy()
start["h"] = 3.0
Xm, X3 = design(m), design(start)
f_full = LinearRegression().fit(Xm, m.ldl_t).predict(X3)
gm = m.groupby("sid").indices
km = np.array(list(gm))
vb = np.zeros((B, len(start)))
for b in range(B):
    idx = np.concatenate([gm[g] for g in rng.choice(km, len(km))])
    vb[b] = LinearRegression().fit(Xm[idx], m.ldl_t.to_numpy()[idx]).predict(X3)
dev = np.abs(vb - f_full).mean(0)
halfv = (np.percentile(vb, 97.5, 0) - np.percentile(vb, 2.5, 0)) / 2
print(
    f"값 예측(3년 뒤): 출발 방문 {len(start):,}개. 개인 예측의 평균 흔들림 {dev.mean():.2f} mg/dL (95번째 {np.percentile(dev, 95):.2f}, 최대 {dev.max():.2f}), 95% 범위 반폭 평균 ±{halfv.mean():.1f} (화면의 개인 범위 폭은 약 ±25)"
)
