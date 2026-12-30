"""app/ai/unified_model.py 이식본이 ai_worker/demo/predict.py(원본)와 같은 결과를 내는지 확인한다.

unified_model_expected.json은 runner 컨테이너에서 ai_worker.demo.predict.predict_demo로 만든 값이다
(나이 42~56 × 폐경 단계 4종 × LDL-C 15개 값, 모두 B 분기). 계수·표를 바꾸면 새 model_version과 함께 다시 만든다.
"""

import json
from pathlib import Path

from app.ai import unified_model

EXPECTED = json.loads((Path(__file__).parent / "unified_model_expected.json").read_text(encoding="utf-8"))
FEATURE_ORDER = ("LDL_PERCENTILE", "AGE_AT_CHECKUP", "MENOPAUSE_STATUS")


def test_port_matches_ai_worker_predict_demo() -> None:
    assert len(EXPECTED) == 15 * 4 * 15
    for case in EXPECTED:
        pred = unified_model.predict(float(case["ldl"]), case["age"], case["stage"])
        assert pred.probability == case["probability"], case
        assert [round(pred.contributions[f], 4) for f in FEATURE_ORDER] == case["contrib"], case


def test_model_metadata() -> None:
    assert unified_model.model_version() == "unified-pct-v0.2-candidate"
    assert unified_model.age_range() == (42, 56)
    assert unified_model.ldl_percentile(130, 39) is None
