# ruff: noqa: B023  (반복문 안의 함수는 같은 회차에서 바로 호출한다)
"""KoGES-ARIRANG 논문 첨부 자료(PLOS ONE, CC BY)에 서비스 모델을 그대로 대 본 참고 대조. 집계만 출력.

한국인 검증이 아니다. 지질약 복용과 폐경 정보가 없다.
자료: doi:10.1371/journal.pone.0161304 의 S1 Dataset(2,276명)을 data/raw/plos_supp/arirang_0161304/data.xlsx 로,
doi:10.1371/journal.pone.0143560 의 S1 Dataset(1,521명)을 data/raw/plos_supp/arirang_0143560/data.xlsx 로 둔다 (git 제외).

실행 (저장소 루트):
PYTHONPATH=. uv run --group analysis --with openpyxl python ai_worker/risk_model/explore_1222/arirang_check.py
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

B = Path("data/raw/plos_supp")
SEED = 20261222
FC = json.loads(
    (Path(lf.__file__).parent / "artifacts" / "ldl_forecast_candidate_v0.1.json").read_text(encoding="utf-8")
)
ST = lf.STAGES


def boot(n_rows: int, fn, n: int = 1000):
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        j = rng.integers(0, n_rows, n_rows)
        with contextlib.suppress(ValueError):
            out.append(fn(j))
    return tuple(np.percentile(out, [2.5, 97.5]))


def mid(ldl, age, stage, h):
    st = [1.0 if stage == s else 0.0 for s in ST]
    return FC["intercept"] + float(np.dot(FC["coef"], [ldl, age, h, *st, ldl * h, age * h, *[x * h for x in st]]))


def age_stage(a):
    return "pre" if a < 47 else "early" if a < 50 else "late" if a < 52 else "post"


def prob(d, rule):
    st = [age_stage(a) if rule == "age" else rule for a in d.age]
    return np.array([svc.predict(float(v), int(a), s).probability for v, a, s in zip(d.ldl, d.age, st, strict=True)])


def load(name):
    d = pd.read_excel(B / name / "data.xlsx")
    d.columns = [c.lower() for c in d.columns]
    return d


big, small = load("arirang_0161304"), load("arirang_0143560")
print("===== 1. 자료 모양 =====")
for nm, d in (("0161304 (2,276명)", big), ("0143560 (1,521명)", small)):
    print(f"{nm}: 행 {len(d):,}, 성별 코드별 수 {d.w00_sex.value_counts().to_dict()}")
    print(
        f"  기저 나이 {d.w00_age.min():.0f}~{d.w00_age.max():.0f} (평균 {d.w00_age.mean():.1f}), 추적 나이 − 기저 나이: 평균 {(d.w01_age - d.w00_age).mean():.2f}, 분포 {(d.w01_age - d.w00_age).round().value_counts().sort_index().to_dict()}"
    )
    print(
        f"  결측: 기저 LDL {d.w00_ldl.isna().sum()}, 추적 LDL {d.w01_ldl.isna().sum()}, 추적 나이 {d.w01_age.isna().sum()}"
    )
    for w in ("w00", "w01"):
        fr = d[f"{w}_tchl"] - d[f"{w}_hdl"] - d[f"{w}_tg"] / 5
        ok = d[f"{w}_tg"] < 400
        diff = (d[f"{w}_ldl"] - fr)[ok]
        print(
            f"  {w} LDL − Friedewald 계산값: 평균 {diff.mean():+.1f}, 절대값 중앙 {diff.abs().median():.1f}, 완전히 같은 비율 {(diff.abs() < 0.6).mean():.1%}"
        )
key = ["w00_sex", "w00_age", "w00_tchl", "w00_hdl", "w00_tg", "w00_waist", "w00_glu_fbs"]
ov = small.merge(big[key].drop_duplicates(), on=key, how="inner")
print(f"두 파일에 같이 있는 사람(기저 7개 값이 모두 같음): {len(ov):,}명 / 작은 파일 {len(small):,}명")

# 여성 코드 정하기: 논문은 큰 파일이 남 903·여 1,373
cnt = big.w00_sex.value_counts()
female = cnt.idxmax()
print(f"여성 코드로 읽은 값: {female} ({cnt.max():,}명, 논문의 여성 수 1,373과 비교)")
allw = pd.concat([big, small[~small.set_index(key).index.isin(big.set_index(key).index)]], ignore_index=True)
print(f"두 파일을 합쳐 겹치는 사람을 뺀 수: {len(allw):,}명")


def friedewald(d):
    d = d.copy()
    for w in ("w00", "w01"):
        d[f"{w}_ldl"] = (d[f"{w}_tchl"] - d[f"{w}_hdl"] - d[f"{w}_tg"] / 5).where(d[f"{w}_tg"] < 400)
    return d


for label, src in (
    ("큰 파일만, 자료에 든 LDL-C", big),
    ("두 파일 합침(겹침 제거), 자료에 든 LDL-C", allw),
    ("큰 파일만, Friedewald 계산값으로 바꿈", friedewald(big)),
    # 서비스는 같은 검사의 중성지방이 400 미만일 때만 계산한다. 주 분석에는 이 조건이 없어 따로 본다 (#287 리뷰).
    ("큰 파일만, 자료에 든 LDL-C, 기저 중성지방 400 미만만(서비스 조건)", big[big.w00_tg < 400]),
):
    f = src[src.w00_sex == female].copy()
    f = f.rename(columns={"w00_age": "age", "w00_ldl": "ldl", "w01_ldl": "ldl2", "w01_age": "age2"})
    f["h"] = f.age2 - f.age
    print(f"\n########## {label}: 여성 {len(f):,}명 ##########")
    print(
        f"여성 기저 LDL-C 평균 {f.ldl.mean():.1f}±{f.ldl.std():.1f}, 추적 {f.ldl2.mean():.1f}±{f.ldl2.std():.1f}, 간격 평균 {f.h.mean():.2f}년"
    )
    print(
        f"42~56세 여성의 기저 LDL-C 160 이상 비율: {(f[f.age.between(42, 56)].ldl >= 160).mean():.1%} ({int(f.age.between(42, 56).sum())}명)"
    )
    s = f[f.age.between(42, 56) & f.ldl.between(25, 159.999) & f.ldl2.notna() & f.h.between(1.5, 4.5)].reset_index(
        drop=True
    )
    print(
        f"출발 조건(42~56세, LDL-C 25~160 미만, 추적 LDL-C 있음, 간격 1.5~4.5년): {len(s)}명, 간격 분포 {s.h.round().value_counts().sort_index().to_dict()}"
    )

    print("\n===== 2. 3년 확률 (결과: 추적 검사 한 번에서 LDL-C 160 이상. 약 시작은 알 수 없음) =====")
    y = (s.ldl2 >= 160).astype(int).to_numpy()
    for rule, nm in (("age", "나이로 단계 가정"), ("pre", "모두 폐경 전"), ("post", "모두 폐경 후")):
        pr = prob(s, rule)
        lo, hi = boot(len(s), lambda j: roc_auc_score(y[j], pr[j]))
        print(f"{nm}: 화면 확률 평균 {pr.mean():.1%}, AUROC {roc_auc_score(y, pr):.3f} ({lo:.3f}~{hi:.3f})")
    lo, hi = boot(len(s), lambda j: y[j].mean())
    lo3, hi3 = boot(len(s), lambda j: roc_auc_score(y[j], s.ldl.to_numpy()[j]))
    print(
        f"실제 160 이상: {int(y.sum())}명 ({y.mean():.1%}, {lo:.1%}~{hi:.1%}). LDL-C 값만으로 AUROC {roc_auc_score(y, s.ldl):.3f} ({lo3:.3f}~{hi3:.3f})"
    )
    pr = prob(s, "age")
    print("| 화면 확률 4분위 | 예측 평균 | 실제 |\n|---|---|---|")
    qt = pd.qcut(pr, 4, labels=False, duplicates="drop")
    for i in sorted(set(qt)):
        print(
            f"| {i + 1} | {pr[qt == i].mean():.1%} | {y[qt == i].mean():.1%} ({int(y[qt == i].sum())}/{int((qt == i).sum())}) |"
        )
    print("| 간격 | 사람 | 160 이상 | 화면 확률 평균 |\n|---|---|---|---|")
    for hh, x in s.groupby(s.h.round()):
        print(f"| {hh:.0f}년 | {len(x)} | {(x.ldl2 >= 160).mean():.1%} | {pr[x.index].mean():.1%} |")
    print("| 기저 LDL-C | 사람 | 160 이상 | 화면 확률 평균 |\n|---|---|---|---|")
    for a, b in ((25, 99), (100, 129), (130, 144), (145, 159)):
        k = s.ldl.between(a, b + 0.999).to_numpy()
        print(f"| {a}~{b} | {int(k.sum())} | {y[k].mean():.1%} | {pr[k].mean():.1%} |")

    print("\n===== 3. 값 예측 =====")
    v = s.copy()
    v["hh"] = np.clip(np.round(v.h), 1, 5)
    v["stage"] = [age_stage(a) for a in v.age]
    v["pred"] = [mid(r.ldl, r.age, r.stage, r.hh) for r in v.itertuples()]
    bp = FC["band_plane"]
    v["lo"] = v.pred + bp["lo"]["intercept"] + bp["lo"]["slope_h"] * v.hh + bp["lo"]["slope_ldl"] * v.ldl
    v["hi"] = v.pred + bp["hi"]["intercept"] + bp["hi"]["slope_h"] * v.hh + bp["hi"]["slope_ldl"] * v.ldl
    err = (v.ldl2 - v.pred).to_numpy()
    chg = (v.ldl2 - v.ldl).to_numpy()
    cov = ((v.ldl2 >= v.lo) & (v.ldl2 <= v.hi)).to_numpy()
    lo, hi = boot(len(v), lambda j: err[j].mean())
    lo2, hi2 = boot(len(v), lambda j: cov[j].mean())
    r2 = lambda j: 1 - (err[j] ** 2).sum() / ((chg[j] - chg[j].mean()) ** 2).sum()  # noqa: E731
    lo4, hi4 = boot(len(v), r2)
    print(f"실제 변화 평균 {chg.mean():+.1f} (표준편차 {chg.std():.1f}), 예측 변화 평균 {(v.pred - v.ldl).mean():+.1f}")
    print(
        f"평균 오차(실제−예측) {err.mean():+.1f} ({lo:+.1f}~{hi:+.1f}), MAE {np.abs(err).mean():.1f} (변화 없음 가정 {np.abs(chg).mean():.1f})"
    )
    print(
        f"범위 포함률 {cov.mean():.1%} ({lo2:.1%}~{hi2:.1%}), 목표 80%. 변화량 R² {r2(np.arange(len(v))):.3f} ({lo4:.3f}~{hi4:.3f}). 출발값과 도착값의 상관 {np.corrcoef(v.ldl, v.ldl2)[0, 1]:.2f}"
    )
    print("| 기저 LDL-C | 사람 | 평균 오차 | 범위 포함률 |\n|---|---|---|---|")
    for a, b in ((25, 99), (100, 129), (130, 159)):
        k = v.ldl.between(a, b + 0.999).to_numpy()
        print(f"| {a}~{b} | {int(k.sum())} | {err[k].mean():+.1f} | {cov[k].mean():.1%} |")
    print("| 기저 나이 | 사람 | 실제 변화 평균 | 예측 변화 평균 | 평균 오차 |\n|---|---|---|---|---|")
    for a, b in ((42, 46), (47, 51), (52, 56)):
        k = v.age.between(a, b).to_numpy()
        print(
            f"| {a}~{b} | {int(k.sum())} | {chg[k].mean():+.1f} | {(v.pred - v.ldl)[k].mean():+.1f} | {err[k].mean():+.1f} |"
        )
