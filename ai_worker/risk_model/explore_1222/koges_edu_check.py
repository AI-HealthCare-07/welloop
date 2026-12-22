"""KoGES 교육용 추적 자료(1,000명, 변형 자료)에 서비스 모델을 그대로 대 본 참고 대조. 집계만 출력.

한국인 검증이 아니다. 자료는 국립보건연구원이 교육 목적으로 공개한 것으로 "일부 자료를 변형"했다고 적혀 있다.
자료 위치: https://www.nih.go.kr/ko/main/contents.do?menuNo=300567 의 follow_01~05 CSV를 data/raw/koges_edu/ 에 둔다 (git 제외).

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1222/koges_edu_check.py
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ai_worker.risk_model import ldl_forecast as lf
from app.ai import unified_model as svc

D = Path("data/raw/koges_edu")
MISS = [66666, 77777, 99999]
SEED = 20261222
FC = json.loads(
    (Path(lf.__file__).parent / "artifacts" / "ldl_forecast_candidate_v0.1.json").read_text(encoding="utf-8")
)
ST = lf.STAGES


def boot(ids: np.ndarray, fn, n: int = 500) -> tuple[float, float]:
    uniq = np.unique(ids)
    ix = {x: np.where(ids == x)[0] for x in uniq}
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        j = np.concatenate([ix[x] for x in rng.choice(uniq, len(uniq))])
        with contextlib.suppress(ValueError):
            out.append(fn(j))
    return tuple(np.percentile(out, [2.5, 97.5]))


def prob(d: pd.DataFrame, stage: pd.Series | None = None) -> np.ndarray:
    st = d.stage if stage is None else stage
    return np.array([svc.predict(float(v), int(a), s).probability for v, a, s in zip(d.ldl, d.age, st, strict=True)])


def mid(ldl: float, age: float, stage: str, h: float) -> float:
    st = [1.0 if stage == s else 0.0 for s in ST]
    return FC["intercept"] + float(np.dot(FC["coef"], [ldl, age, h, *st, ldl * h, age * h, *[x * h for x in st]]))


rows = []
for i in range(1, 6):
    d = pd.read_csv(D / f"follow_0{i}_data.csv").replace(MISS, np.nan)
    p = f"T0{i}_"
    rows.append(
        pd.DataFrame(
            {
                "id": d.T00_ID,
                "w": i,
                "ym": d[p + "EDATE"],
                "age": d[p + "AGE"],
                "tc": d[p + "TCHL"],
                "hdl": d[p + "HDL"],
                "tg": d[p + "TG"],
                "lip": d[p + "LIP"],
                "pm": d[p + "PMYN_C"],
            }
        )
    )
a = pd.concat(rows, ignore_index=True)
a["sex"] = a.id.map(pd.read_csv(D / "follow_01_data.csv").set_index("T00_ID").T00_SEX)
a["t"] = a.ym // 100 + (a.ym % 100 - 0.5) / 12
a["ldl"] = (a.tc - a.hdl - a.tg / 5).where(a.tg < 400)
f = a[a.sex == 2].sort_values(["id", "w"]).copy()
f["dt"] = f.groupby("id").t.diff()
f["dage"] = f.groupby("id").age.diff()

print("===== 1. 자료 모양 (여성) =====")
print(f"전체 {a.id.nunique():,}명 중 여성 {f.id.nunique()}명")
print(
    "| 회차 | 여성 수 | LDL-C 계산 가능 | 조사 연월 | 앞 회차와 간격(중앙값) | LDL-C 평균±표준편차 | 고지혈증 진단 '예' |\n|---|---|---|---|---|---|---|"
)
for w, x in f.groupby("w"):
    gap = "-" if w == 1 else f"{x.dt.median():.1f}년"
    print(
        f"| {w} | {len(x)} | {int(x.ldl.notna().sum())} | {int(x.ym.min())}~{int(x.ym.max())} | {gap} | {x.ldl.mean():.0f}±{x.ldl.std():.0f} | {(x.lip == 2).mean():.1%} |"
    )
print(f"나이 증가와 날짜 간격이 1.5년 넘게 어긋나는 비율: {(np.abs(f.dage - f.dt) > 1.5).mean():.1%}")

s0 = f[f.age.between(42, 56) & f.ldl.between(25, 159.999) & (f.lip != 2)].copy()
s0["stage"] = np.where(s0.pm == 2, "post", "pre")
print(
    f"\n출발 조건(42~56세, LDL-C 25~160 미만, 고지혈증 진단 없음)에 맞는 여성 방문: {len(s0)}건·{s0.id.nunique()}명. 폐경 '예' {(s0.pm == 2).mean():.1%}, 폐경 정보 결측 {s0.pm.isna().mean():.1%}"
)
m = s0.merge(
    f[["id", "w", "t", "ldl", "lip"]].rename(columns={"w": "w2", "t": "t2", "ldl": "ldl2", "lip": "lip2"}), on="id"
)
m = m[m.w2 > m.w]
m["h"] = m.t2 - m.t

print("\n===== 2. 3년 확률: 발생·비발생 모두 같은 조건(2.5~4.5년 뒤 검사 한 번)으로 판정 =====")
o = m[m.h.between(2.5, 4.5) & m.ldl2.notna()].sort_values("h").drop_duplicates(["id", "w"]).reset_index(drop=True)
y = (o.ldl2 >= 160).astype(int).to_numpy()
pr = prob(o)
ids = o.id.to_numpy()
lo, hi = boot(ids, lambda j: roc_auc_score(y[j], pr[j]))
lo2, hi2 = boot(ids, lambda j: y[j].mean())
print(f"방문 {len(o)}건·{o.id.nunique()}명, 간격 중앙값 {o.h.median():.1f}년")
print(
    f"그 검사에서 LDL-C 160 이상: {int(y.sum())}건 ({y.mean():.1%}, {lo2:.1%}~{hi2:.1%}). 화면 확률 평균 {pr.mean():.1%}. AUROC {roc_auc_score(y, pr):.3f} ({lo:.3f}~{hi:.3f})"
)
for name, st in (("모두 폐경 전으로 넣으면", "pre"), ("모두 폐경 후로 넣으면", "post")):
    q = prob(o, pd.Series(st, index=o.index))
    print(f"{name}: 화면 확률 평균 {q.mean():.1%}, AUROC {roc_auc_score(y, q):.3f}")
print("| 화면 확률 4분위 | 예측 평균 | 실제 |\n|---|---|---|")
qt = pd.qcut(pr, 4, labels=False, duplicates="drop")
for i in sorted(set(qt)):
    print(
        f"| {i + 1} | {pr[qt == i].mean():.1%} | {y[qt == i].mean():.1%} ({int(y[qt == i].sum())}/{int((qt == i).sum())}) |"
    )
print("| 출발 회차 | 방문 | 160 이상 |\n|---|---|---|")
for w, x in o.groupby("w"):
    print(f"| {w} | {len(x)} | {(x.ldl2 >= 160).mean():.1%} |")

print("\n===== 3. 값 예측: 2.5~4.5년 뒤 LDL-C (도착 시 고지혈증 진단 '예' 제외) =====")
v = m[m.h.between(2.5, 4.5) & m.ldl2.notna() & (m.lip2 != 2)].copy()
v["hh"] = np.clip(np.round(v.h), 1, 5)
v["pred"] = [mid(r.ldl, r.age, r.stage, r.hh) for r in v.itertuples()]
bp = FC["band_plane"]
v["lo"] = v.pred + bp["lo"]["intercept"] + bp["lo"]["slope_h"] * v.hh + bp["lo"]["slope_ldl"] * v.ldl
v["hi"] = v.pred + bp["hi"]["intercept"] + bp["hi"]["slope_h"] * v.hh + bp["hi"]["slope_ldl"] * v.ldl
err = (v.ldl2 - v.pred).to_numpy()
chg = (v.ldl2 - v.ldl).to_numpy()
cov = ((v.ldl2 >= v.lo) & (v.ldl2 <= v.hi)).to_numpy()
vi = v.id.to_numpy()
lo, hi = boot(vi, lambda j: err[j].mean())
lo2, hi2 = boot(vi, lambda j: cov[j].mean())
print(f"쌍 {len(v)}개·{v.id.nunique()}명, 간격 중앙값 {v.h.median():.1f}년")
print(f"실제 변화 평균 {chg.mean():+.1f} (표준편차 {chg.std():.1f}), 예측 변화 평균 {(v.pred - v.ldl).mean():+.1f}")
print(
    f"평균 오차(실제−예측) {err.mean():+.1f} ({lo:+.1f}~{hi:+.1f}), MAE {np.abs(err).mean():.1f} (변화 없음 가정 {np.abs(chg).mean():.1f})"
)
print(
    f"범위 포함률 {cov.mean():.1%} ({lo2:.1%}~{hi2:.1%}), 목표 80%. 변화량 R² {1 - (err**2).sum() / ((chg - chg.mean()) ** 2).sum():.3f}. 출발값과 도착값의 상관 {np.corrcoef(v.ldl, v.ldl2)[0, 1]:.2f}"
)
print("| 출발 LDL-C | 쌍 | 평균 오차 | 범위 포함률 |\n|---|---|---|---|")
for lo_, hi_ in ((25, 99), (100, 129), (130, 159)):
    k = v.ldl.between(lo_, hi_).to_numpy()
    print(f"| {lo_}~{hi_} | {int(k.sum())} | {err[k].mean():+.1f} | {cov[k].mean():.1%} |")

print("\n===== 4. 주의: SWAN과 같은 라벨 규칙을 그대로 쓰면 =====")
w_ = m[m.h <= 4.5].copy()
w_["ev"] = w_.ldl2 >= 160
w_["far"] = (w_.h >= 2.5) & w_.ldl2.notna()
k = w_.groupby(["id", "w"]).agg(ev=("ev", "any"), seen=("far", "any")).reset_index()
k = k[k.ev | k.seen]
print(f"발생은 언제든 세고 비발생은 2.5년 이상 본 경우만 남기면: {len(k)}건, 발생 {k.ev.mean():.1%}")
print("출발 회차별: " + ", ".join(f"{w}차 {x.ev.mean():.1%} ({len(x)}건)" for w, x in k.groupby("w")))
print("1→2차 간격이 1.8년이라 1차 출발에서는 발생한 사람만 남는다. 그래서 2절처럼 같은 조건의 검사 한 번으로 판정했다")
