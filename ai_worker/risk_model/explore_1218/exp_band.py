"""12/18 범위 띠: 이전 검사 개수가 늘면 80% 띠가 얼마나 좁아지나. 집계만 출력. 홀드아웃 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1218/exp_band.py

A. 같은 쌍 비교: 이전 검사 3개가 있는 쌍에서 0·1·2·3개만 쓴 모델을 각각 학습 (사람이 같으므로 공정한 비교)
B. 실제 개수별: 전체 쌍에서 v0.3 방식 모델 하나, 이전 검사 개수 1·2·3인 쌍별로
띠 = 학습 폴드 잔차의 10·90 분위수를 시험 폴드 예측에 더한 것 (사람 단위 5겹). 포함률은 시험 폴드에서 잰다.
목표 두 가지: 한 번 측정값, 평소값(도착 ±1.5년 2개 이상 평균). 평소값 띠는 평소값 잔차로 만든다.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model import ldl_forecast as lf

sys.path.insert(0, str(Path(__file__).parent))
from exp_weights import build, design_x, pr  # noqa: E402

OUT = Path(__file__).parent / "exp_band_summary.json"


def band(m, cols, target):
    """OOF 예측과 띠(lo, hi). 띠 오프셋은 학습 폴드 잔차 분위수."""
    n = len(m)
    pred, lo, hi = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        a, b = m.iloc[tr], m.iloc[te]
        f = LinearRegression().fit(design_x(a, cols), a[target])
        r = a[target].to_numpy(float) - f.predict(design_x(a, cols))
        yr_a, yr_b = np.round(a.h).to_numpy(), np.round(b.h).to_numpy()
        p = f.predict(design_x(b, cols))
        pred[te] = p
        for y in np.unique(yr_b):
            ka, kb = yr_a == y, yr_b == y
            src = r[ka] if ka.sum() >= 100 else r
            q10, q90 = np.percentile(src, [10, 90])
            lo[te[kb]], hi[te[kb]] = p[kb] + q10, p[kb] + q90
    return pred, lo, hi


def stat(m, k, target, pred, lo, hi):
    y = m[target].to_numpy(float)[k]
    return {
        "n": int(k.sum()),
        "width": float(np.mean(hi[k] - lo[k])),
        "cover": float(np.mean((y >= lo[k]) & (y <= hi[k]))),
        "mae": float(np.mean(np.abs(y - pred[k]))),
    }


def main():
    m = build()
    out = {"A": {}, "B": {}}

    pr("=== A. 같은 쌍 (이전 검사 3개 있는 쌍), 쓰는 개수만 바꿈 ===")
    d = m[m.n == 3].reset_index(drop=True)
    d["m2"] = d[["p1", "p2"]].mean(axis=1)
    yr = np.round(d.h).to_numpy()
    pr(f"쌍 {len(d):,}, 사람 {d.sid.nunique():,}")
    for tname, target in (("한 번 측정", "ldl_t"), ("평소값", "usual_t")):
        pr(f"\n[{tname}] 80% 띠 폭 mg/dL (포함률, MAE)")
        pr("| 쓰는 이전 검사 | 1년 뒤 | 2년 뒤 | 3년 뒤 | 전체 경과 |\n|---|---|---|---|---|")
        for label, cols in (("0개", []), ("1개", ["p1"]), ("2개", ["m2"]), ("3개", ["mean3"])):
            pred, lo, hi = band(d, cols, target)
            cells = []
            for y in (1, 2, 3, None):
                k = (yr == y) if y else np.ones(len(d), bool)
                s = stat(d, k, target, pred, lo, hi)
                out["A"][f"{tname}|{label}|{y or 'all'}"] = s
                cells.append(f"{s['width']:.1f} ({s['cover']:.0%}, {s['mae']:.1f})")
            pr(f"| {label} | " + " | ".join(cells) + " |")

    pr("\n=== B. 전체 쌍, 실제 가진 개수별 (v0.3 방식 모델 하나 vs 이전 값 안 쓰는 모델) ===")
    yr = np.round(m.h).to_numpy()
    for tname, target in (("한 번 측정", "ldl_t"), ("평소값", "usual_t")):
        p0 = band(m, [], target)
        p1 = band(m, ["mean3"], target)
        pr(f"\n[{tname}] 3년 뒤 80% 띠 폭 (포함률)")
        pr("| 가진 이전 검사 | 쌍 | 이전 값 안 씀 | 이전 평균 씀 | 좁아진 폭 |\n|---|---|---|---|---|")
        for c in (1, 2, 3):
            k = (m.n.to_numpy() == c) & (yr == 3)
            a, b = stat(m, k, target, *p0), stat(m, k, target, *p1)
            out["B"][f"{tname}|{c}"] = {"none": a, "prior": b}
            pr(
                f"| {c}개 | {a['n']:,} | {a['width']:.1f} ({a['cover']:.0%}) | {b['width']:.1f} ({b['cover']:.0%}) | {a['width'] - b['width']:+.1f} |"
            )

    pr("\n=== C. 출발 LDL-C 구간별 (A의 같은 쌍, 3개 사용, 전체 경과) ===")
    for tname, target in (("한 번 측정", "ldl_t"), ("평소값", "usual_t")):
        z0, z3 = band(d, [], target), band(d, ["mean3"], target)
        for name, k in (("130 미만", (d.ldl < 130).to_numpy()), ("130 이상", (d.ldl >= 130).to_numpy())):
            a, b = stat(d, k, target, *z0), stat(d, k, target, *z3)
            pr(
                f"  [{tname}] 출발 {name} ({a['n']:,}쌍): 0개 폭 {a['width']:.1f} 포함률 {a['cover']:.0%} MAE {a['mae']:.1f} → 3개 폭 {b['width']:.1f} 포함률 {b['cover']:.0%} MAE {b['mae']:.1f}"
            )

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
