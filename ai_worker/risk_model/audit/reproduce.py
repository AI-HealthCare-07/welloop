"""PHASE 3 — 기존 통합 후보 모델 수치 재현 (새 모델 학습 없음, 기존 파이프라인 그대로).

재현 대상: 교차검증 AUROC 0.811(5겹×20회, 사람 단위), 고정 계수 같은 자료 AUROC 0.817, LDL 원값 단독 교차검증,
학습 1,679행·고유 1,517명·발생 163건, 홀드아웃 합집합 712명 분리.

실행: uv run python -m ai_worker.risk_model.audit.reproduce
"""

from __future__ import annotations

import json
import warnings

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.audit.common import _quiet, swan_all, train_rows


def main() -> None:
    warnings.filterwarnings("ignore")
    ref = _quiet(U.build_unified, U.pct_table(_quiet(U.load_knhanes), "fried"))
    print(
        f"기존 build_unified: {len(ref):,}행, 고유 {ref.sid.nunique():,}, 발생 {int(ref.y.sum())}, ldl dtype={ref.ldl.dtype}"
    )
    u, _ = swan_all()
    tr = train_rows(u)
    ho = u[u.hold]
    same = (tr.sort_values(["sid", "start"]).y.to_numpy() == ref.sort_values(["sid", "start"]).y.to_numpy()).all()
    print(f"재검증 학습 행: {len(tr):,}행 (기존과 행·라벨 동일: {same}), 잠긴 홀드아웃: {len(ho):,}행 고유 {ho.sid.nunique():,}명 "
          f"(결과 비율은 보지 않음)")  # fmt: skip
    m = json.load(open(U.MODEL_OUT, encoding="utf-8"))
    x = tr[m["features"]].to_numpy(float)
    lp = m["intercept"] + ((x - np.array(m["scaler_mean"])) / np.array(m["scaler_scale"])) @ np.array(m["coef"])
    p_fixed = 1 / (1 + np.exp(-lp))
    print(f"고정 계수(7f34ad8) 같은 자료 AUROC {roc_auc_score(tr.y, p_fixed):.3f} (기록 0.817)")
    for name, cols in [("기준 z+나이+단계", U.SETS[U.REF]), ("LDL 원값", ["ldl"]), ("LDL 원값+나이", ["ldl", "age"])]:
        p = U.oof(tr, cols)
        print(f"교차검증 {name}: AUROC {roc_auc_score(tr.y, p):.3f}, AUPRC {average_precision_score(tr.y, p):.3f}, "
              f"예측 평균 {p.mean() * 100:.1f}% / 실제 {tr.y.mean() * 100:.1f}%")  # fmt: skip
    fit = U.make_model().fit(tr[U.SETS[U.REF]].to_numpy(float), tr.y)
    print(f"학습 자료 전체 적합 후 같은 자료 AUROC {roc_auc_score(tr.y, fit.predict_proba(tr[U.SETS[U.REF]].to_numpy(float))[:, 1]):.3f} "
          "(교차검증과 차이 = 과적합 정도)")  # fmt: skip


if __name__ == "__main__":
    main()
