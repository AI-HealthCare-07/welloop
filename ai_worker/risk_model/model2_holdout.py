"""모델 2 홀드아웃 평가 — 설계 v0.7 7장 사전 기록을 그대로 실행한다 (1회만).

고정 내용 (v0.7 7.3절, PR #61 승인)
    - 모델: 모델 2 학습 세트 318명 전체로 적합한 6변수(FINAL) 로지스틱 회귀
      (중위수 대치 → 표준화 → 로지스틱, 모델 1과 같은 파이프라인)
    - 대상: 모델 2 홀드아웃 137명 (분할 시드 20261201)
    - 주 지표·기준: AUROC ≥ 0.70 (점추정). 95% 신뢰구간(부트스트랩 2,000회) 함께 보고
    - 보정 지표·기준: |예측 평균 − 실제 발생률| ≤ 7.5%p. 3분위 보정표와 10분위 ECE는 판정 없이 기록
    - LDL 단독 비교: LDL 단독 모델(학습 세트 적합)의 홀드아웃 AUROC와 차이(모델 2 − LDL 단독, 같은 137명
      대응 부트스트랩 2,000회 95% CI). 0 포함 → "통계적으로 유의한 성능 차이가 확인되지 않음",
      하한 > 0 → "통계적으로 유의하게 높음", 상한 < 0 → "통계적으로 유의하게 낮음". 통과 판정에 쓰지 않음
    - 규칙 불변: 결과와 관계없이 변수 구성·적용 조건을 바꾸지 않는다

주의
    - 이 스크립트는 **커밋된 상태에서만** 실행된다(사전 기록 고정 확인). 실행 커밋 해시를 출력한다.
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - AUPRC는 사전 기록에 없던 지표라 '추가 기록'으로만 낸다.

실행
    uv run python -m ai_worker.risk_model.model2_holdout
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.lag_validation import ece10, make_model
from ai_worker.risk_model.model2_model import FINAL, SPLIT_SEED, build

BOOT_SEED = 20261201
N_BOOT = 2000
AUROC_MIN = 0.70
CALIB_MAX = 7.5  # %p
THIS_FILE = "ai_worker/risk_model/model2_holdout.py"


def committed_hash() -> str:
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", THIS_FILE, "ai_worker/risk_model/model2_model.py"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if dirty:
        sys.exit("평가 스크립트에 커밋되지 않은 변경이 있습니다. 사전 기록을 커밋한 뒤 실행하세요.")
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()


def boot_ci(y: np.ndarray, p: np.ndarray, q: np.ndarray | None = None) -> tuple[float, float]:
    rng = np.random.default_rng(BOOT_SEED)
    vals = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        a = roc_auc_score(y[idx], p[idx])
        vals.append(a if q is None else a - roc_auc_score(y[idx], q[idx]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def main() -> None:
    commit = committed_hash()
    print(f"실행 {datetime.now().strftime('%Y-%m-%d %H:%M')} / 커밋 {commit}")
    with contextlib.redirect_stdout(io.StringIO()):
        d, _ = build()
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    y = hold.y.to_numpy()
    print(f"학습 n={len(train)} (발생 {int(train.y.sum())}), 홀드아웃 n={len(hold)} (발생 {int(y.sum())})")

    m2 = make_model().fit(train[FINAL], train.y)
    ldl = make_model().fit(train[["LDLRESU0"]], train.y)
    p = m2.predict_proba(hold[FINAL])[:, 1]
    q = ldl.predict_proba(hold[["LDLRESU0"]])[:, 1]

    auc = roc_auc_score(y, p)
    lo, hi = boot_ci(y, p)
    gap = (p.mean() - y.mean()) * 100
    print("\n=== 주 지표 ===")
    print(f"  AUROC {auc:.3f} (95% CI {lo:.3f}~{hi:.3f}) → 기준 ≥{AUROC_MIN}: {'통과' if auc >= AUROC_MIN else '미달'}")
    print(
        f"  예측 평균 {p.mean() * 100:.1f}% vs 실제 {y.mean() * 100:.1f}%, 차이 {gap:+.1f}%p "
        f"→ 기준 ±{CALIB_MAX}%p: {'통과' if abs(gap) <= CALIB_MAX else '미달'}"
    )

    print("\n=== 판정 없이 기록 ===")
    print(f"  10분위 ECE {ece10(y, p):.1f}%")
    terc = pd.qcut(pd.Series(p).rank(method="first"), 3, labels=False).to_numpy()
    for t in range(3):
        m = terc == t
        print(
            f"  3분위 {t + 1}: n={m.sum()}, 발생 {int(y[m].sum())}, 예측 {p[m].mean() * 100:.1f}%, 실제 {y[m].mean() * 100:.1f}%"
        )
    print(f"  (추가 기록) AUPRC {average_precision_score(y, p):.3f}, 발생률 기준선 {y.mean():.3f}")

    print("\n=== LDL 단독 비교 ===")
    d_lo, d_hi = boot_ci(y, p, q)
    diff = auc - roc_auc_score(y, q)
    if d_lo > 0:
        verdict = "LDL 단독보다 통계적으로 유의하게 높음"
    elif d_hi < 0:
        verdict = "LDL 단독보다 통계적으로 유의하게 낮음"
    else:
        verdict = "LDL 단독과 통계적으로 유의한 성능 차이가 확인되지 않음"
    print(f"  LDL 단독 AUROC {roc_auc_score(y, q):.3f}")
    print(f"  모델 2 − LDL 단독: {diff:+.3f} (95% CI {d_lo:+.3f}~{d_hi:+.3f}) → {verdict}")


if __name__ == "__main__":
    main()
