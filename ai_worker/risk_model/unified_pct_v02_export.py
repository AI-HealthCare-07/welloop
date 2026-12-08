"""통합 모델 v0.2 산출물 — 백분위 표를 직접·계산 통합 표 하나로 바꾼다 (계수는 v0.1 그대로).

팀 결정 (2026-12-08, 시윤님 정리, #116 비교 근거)
    - LDL-C 측정 방법은 수집하지 않는다(IN-036 폐기).
    - 모든 사용자에게 같은 백분위 표를 쓴다: 국건영 같은 사람의 직접값(가중치 × 0.5)과 계산값(가중치 × 0.5)을
      한 분포로 합친 표(`ldl_default_table.pooled_table`, s = 0.5).
    - DR-030 규칙상 국건영 백분위 표는 모델 버전에 묶이므로 표를 바꾸면 버전을 올린다(#102 C).

만드는 것 (기존 v1 표·v0.1 모델 파일은 그대로 둔다)
    artifacts/ldl_pct_by_age_v2.json        통합 표 (집계값만)
    artifacts/unified_pct_candidate_v0.2.json  v0.1 계수 + 버전·표 정보만 바꾼 파일
    frontend/src/data/ 에 같은 두 파일 복사 (브라우저 시연 계산용)

#116 결과(같은 기준): 측정 방법이 직접값인 사람은 평균 +2.1%p, 계산값인 사람은 −2.1%p 달라지고,
직접·계산 반반인 사용자 집단에서는 평균 오차 0, 5%p 이상 차이 8%다. 순위(AUROC)는 같은 나이 안에서 그대로다.

실행
    uv run python -m ai_worker.risk_model.unified_pct_v02_export
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
from pathlib import Path

from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.ldl_default_table import pooled_table

ART = Path(__file__).parent / "artifacts"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "data"
MODEL_V01 = ART / "unified_pct_candidate_v0.1.json"
MODEL_V02 = ART / "unified_pct_candidate_v0.2.json"
PCT_V2 = ART / "ldl_pct_by_age_v2.json"
SHARE = 0.5
VERSION = "unified-pct-v0.2-candidate"


def main() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        kn = U.load_knhanes()
    table = pooled_table(kn, SHARE)
    PCT_V2.write_text(
        json.dumps(
            {
                "version": "ldl-pct-age-v2",
                "citation": "국민건강영양조사, 2022-2024. 질병관리청",
                "citation_en": "The Korea National Health and Nutrition Examination Survey (KNHANES), 2022-2024. Korea Disease Control and Prevention Agency",
                "purpose": "통합 모델 v0.2 LDL-C 나이별 백분위 경계값 (집계값만, 측정 방법 구분 없이 모든 사용자에게 적용)",
                "source": (
                    "국건영 2022~2024 여성, 이상지질혈증 약 매일 복용 제외, 가중치 wt_itvex, 나이 ±2세 창. "
                    "직접값과 Friedewald 계산값이 모두 있는 사람(TG 400 미만)의 두 값을 가중치 0.5씩 합친 분포"
                ),
                "share_direct": SHARE,
                "percentiles": U.QS,
                "pooled": {str(a): v for a, v in table.items()},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    m = json.loads(MODEL_V01.read_text(encoding="utf-8"))
    m["version"] = VERSION
    m["status"] = "후보 (교차검증만, 독립 검증 없음 — DR-019·026). 계수는 v0.1과 같고 백분위 표만 바꿈"
    m["feature_notes"]["z"] = (
        "LDL-C 나이별 백분위의 표준정규 점수. 측정 방법과 관계없이 직접·계산 통합 표 (ldl_pct_by_age_v2.json의 pooled)"
    )
    m["pct_table"] = {"file": PCT_V2.name, "key": "pooled"}
    m["derived_from"] = {
        "version": "unified-pct-v0.1-candidate",
        "commit": "7f34ad8",
        "change": "백분위 표를 측정 방법별 표(직접·계산)에서 통합 표 하나로 교체 (2026-12-08 팀 결정, #116). 계수 동일",
    }
    MODEL_V02.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for f in (PCT_V2, MODEL_V02):
        shutil.copyfile(f, FRONT / f.name)
    print(f"저장: {PCT_V2.name}, {MODEL_V02.name} (+ frontend/src/data 복사)")


if __name__ == "__main__":
    main()
