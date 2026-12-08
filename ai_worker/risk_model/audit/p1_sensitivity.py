"""사전 기록 2절 P1a 민감도 분석: 확인 불가 발생을 발생(1)으로 넣는다 (#118 태은님 리뷰).

사전 기록에 적었지만 PHASE 4~8에서 실행하지 않았던 분석이다. 결과를 본 뒤 추가 실행한 것임을 보고서에 함께 적는다.
학습 자료만 쓴다(잠긴 홀드아웃은 쓰지 않음).

    주 분석  : unconfirmable = 결측(제외)
    민감도   : unconfirmable = 1(발생)

보고: 타깃 선택 규칙의 확인 비율, P1a 라벨 규모, S3 로지스틱 사람 단위 교차검증 AUROC(5겹 × 5회, PHASE 4와 같은 분할 방식).

실행
    uv run --no-sync python -m ai_worker.risk_model.audit.p1_sensitivity
"""

from __future__ import annotations

import numpy as np
from sklearn.base import clone
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from ai_worker.risk_model.audit.common import p1_labels, swan_all, train_rows
from ai_worker.risk_model.audit.phase7_thresholds import model

COLS = ["z", "age", "early", "late", "post"]
SEEDS = range(5)


def cv_auc(x: np.ndarray, y: np.ndarray, g: np.ndarray) -> tuple[float, float]:
    aucs = []
    for s in SEEDS:
        p = np.zeros(len(y))
        for fi, ti in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(x, y, g):
            m = clone(model("LR")).fit(x[fi], y[fi])
            p[ti] = m.predict_proba(x[ti])[:, 1]
        aucs.append(roc_auc_score(y, p))
    return float(np.mean(aucs)), float(np.std(aucs))


def main() -> None:
    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    st = tr.p1_status.value_counts()
    conf, disc, unc = int(st.get("confirmed", 0)), int(st.get("disconfirmed", 0)), int(st.get("unconfirmable", 0))
    print("상태별:", st.to_dict())
    print(f"확인 비율 — 주 분석: {conf}/{conf + disc} = {conf / (conf + disc):.1%}")
    print(
        f"확인 비율 — 민감도(확인 불가 = 발생): {conf + unc}/{conf + disc + unc} = {(conf + unc) / (conf + disc + unc):.1%}"
    )
    for name, ymap in [("주 분석", np.nan), ("민감도", 1.0)]:
        y = tr.y_p1a.where(tr.p1_status != "unconfirmable", ymap)
        d = tr[y.notna()]
        yy = y[y.notna()].to_numpy(int)
        mean, sd = cv_auc(d[COLS].to_numpy(float), yy, d.sid.to_numpy())
        print(f"P1a {name}: {len(d):,}행 {yy.sum()}건({yy.mean():.1%}), S3 LR 교차검증 AUROC {mean:.3f} (SD {sd:.3f})")


if __name__ == "__main__":
    main()
