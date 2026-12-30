"""12/18 세 조건 조합: 이전 검사 개수 × 경과 연수 × 채점 기준. 집계만 출력. 홀드아웃 제외.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1218/exp_combo.py

모델은 하나(이번 LDL-C + 이전 평균, 전체 쌍으로 학습, 사람 단위 5겹)로 고정하고, 채점만 조건별로 나눈다.
조건별 표본이 작아지므로 사람 단위 부트스트랩 95% 구간을 함께 낸다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import r2_score

sys.path.insert(0, str(Path(__file__).parent))
from exp_r2_more import build  # noqa: E402
from exp_weights import oof, pr  # noqa: E402

SEED, N_BOOT = 20261218, 500


def ci(d, p, col):
    s, y, sid = d.ldl.to_numpy(float), d[col].to_numpy(float), d.sid.to_numpy()
    idx = pd.Series(np.arange(len(d))).groupby(sid).apply(np.array).to_list()
    rng = np.random.default_rng(SEED)
    o = []
    for _ in range(N_BOOT):
        ii = np.concatenate([idx[i] for i in rng.integers(0, len(idx), len(idx))])
        o.append(r2_score(y[ii] - s[ii], p[ii] - s[ii]))
    return np.percentile(o, 2.5), np.percentile(o, 97.5)


def main():
    _, m = build()
    p = oof(m, ["mean3"])
    n = m.n_3.to_numpy()
    yr = np.round(m.h).to_numpy()
    targets = (
        ("한 번 측정", "ldl_t"),
        ("평소값 ±1.5년 2개+", "usual_t"),
        ("평소값 ±2.5년 2개+", "usualw_t"),
        ("평소값 ±1.5년 3개+", "usual3_t"),
    )
    pr("변화량 R² [95% 구간], 쌍 수 / 사람 수. 모델: 이번 LDL-C + 이전 평균 (전체 쌍 학습)\n")
    pr("| 이전 검사 | 경과 | " + " | ".join(t for t, _ in targets) + " |")
    pr("|---|---|" + "---|" * len(targets))
    for cnt_name, cm in (("1개", n == 1), ("2개", n == 2), ("3개", n == 3), ("2개 이상", n >= 2)):
        for y in (1, 2, 3):
            cells = []
            for _, col in targets:
                k = cm & (yr == y) & m[col].notna().to_numpy()
                d = m[k]
                if len(d) < 80:
                    cells.append(f"— ({len(d)}쌍)")
                    continue
                pp = p[k]
                s = d.ldl.to_numpy(float)
                r = r2_score(d[col].to_numpy(float) - s, pp - s)
                lo, hi = ci(d, pp, col)
                cells.append(f"{r:.3f} [{lo:.2f}~{hi:.2f}] {len(d)}/{d.sid.nunique()}")
            pr(f"| {cnt_name} | {y}년 | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
