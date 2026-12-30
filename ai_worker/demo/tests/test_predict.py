"""교육용 시연 추론 테스트 — 원자료 없이 저장된 집계표·계수만으로 돈다."""

import math

import pytest

from ai_worker.demo.personas import LDL_COMPARISON_BASE, LDL_COMPARISON_VALUES, PERSONAS
from ai_worker.demo.predict import FIXED_LABELS, DemoInput, compare_ldl, predict_demo


def test_personas_cover_all_branches() -> None:
    branches = {p.key: predict_demo(p.data)["branch"] for p in PERSONAS}
    assert set(branches.values()) == {"A", "B", "C"}
    assert branches["p47_early_noldl"] == "A"
    assert branches["p50_late_ge160"] == "C"
    assert branches["p58_post_age"] == "C"


def test_fixed_labels_and_version_always_present() -> None:
    for p in PERSONAS:
        r = predict_demo(p.data)
        assert r["labels"] == list(FIXED_LABELS)
        assert r["model_version"] == "unified-pct-v0.2-candidate"


def test_only_b_gets_probability_and_contributions() -> None:
    for p in PERSONAS:
        r = predict_demo(p.data)
        if r["branch"] == "B":
            assert 0 < r["probability"] < 1
            assert len(r["contributions"]["items"]) == 3
        else:
            assert r["probability"] is None
            assert r["contributions"] is None


def test_contributions_add_up_to_logit() -> None:
    r = predict_demo(PERSONAS[1].data)
    p, base = r["probability"], r["contributions"]["baseline_probability"]
    logit = math.log(p / (1 - p)) - math.log(base / (1 - base))
    assert sum(i["value"] for i in r["contributions"]["items"]) == pytest.approx(logit, abs=2e-3)


def test_probability_rises_with_starting_ldl() -> None:
    rows = compare_ldl(LDL_COMPARISON_BASE, LDL_COMPARISON_VALUES)
    probs = [r["probability"] for r in rows]
    assert probs == sorted(probs)
    assert LDL_COMPARISON_BASE.ldl is None  # 기준 입력을 바꾸지 않는다


def test_measurement_method_is_ignored_and_pooled_table_used() -> None:
    """측정 방법을 받지 않고 모든 입력에 통합 표를 쓴다 (2026-12-08 팀 결정, #116)."""
    base = predict_demo(DemoInput(age=48, stage="early", ldl=130, tg_status="lt400"))
    for method in ("direct", "friedewald"):
        r = predict_demo(DemoInput(age=48, stage="early", ldl=130, ldl_method=method, tg_status="lt400"))
        assert r["probability"] == base["probability"]
    assert base["ldl_percentile"]["table"] == "pooled"
    assert base["notes"] == []


def test_pooled_table_sits_between_direct_and_calculated() -> None:
    """통합 표의 같은 백분위 경계는 직접값 표와 계산값 표 사이에 있다 (직접값이 평균 9~10 높음)."""
    import json

    from ai_worker.demo.predict import ARTIFACTS

    v1 = json.loads((ARTIFACTS / "ldl_pct_by_age_v1.json").read_text(encoding="utf-8"))
    v2 = json.loads((ARTIFACTS / "ldl_pct_by_age_v2.json").read_text(encoding="utf-8"))
    for age in map(str, range(42, 57)):
        for d, f, p in zip(v1["direct"][age], v1["friedewald"][age], v2["pooled"][age], strict=True):
            assert min(d, f) - 1 <= p <= max(d, f) + 1


def test_v02_keeps_v01_coefficients() -> None:
    import json

    from ai_worker.demo.predict import ARTIFACTS

    a = json.loads((ARTIFACTS / "unified_pct_candidate_v0.1.json").read_text(encoding="utf-8"))
    b = json.loads((ARTIFACTS / "unified_pct_candidate_v0.2.json").read_text(encoding="utf-8"))
    for k in ("features", "imputer_median", "scaler_mean", "scaler_scale", "coef", "intercept", "train"):
        assert a[k] == b[k]


def test_exclusions_take_precedence_over_missing_ldl() -> None:
    r = predict_demo(DemoInput(age=48, stage="early", ldl=None, on_lipid_drug=True))
    assert r["branch"] == "C"
    assert [x["code"] for x in r["reasons"]] == ["diagnosed_or_medicated"]


@pytest.mark.parametrize(
    ("inp", "code"),
    [
        (DemoInput(age=41, stage="pre", ldl=120), "age_out_of_range"),
        (DemoInput(age=48, stage="unknown", ldl=120), "stage_unknown"),
        (DemoInput(age=48, stage="early", ldl=120, menstrual_confounder=True), "menstrual_confounder"),
        (DemoInput(age=48, stage="early", ldl=120, tg_status="ge400"), "tg_ge_400"),
        (DemoInput(age=48, stage="early", ldl=120, tg_status="unknown"), "tg_unknown"),
        (DemoInput(age=48, stage="early", ldl=20), "ldl_out_of_range"),
        (DemoInput(age=48, stage="early", ldl=160), "ldl_ge_160"),
    ],
)
def test_c_branch_reasons(inp: DemoInput, code: str) -> None:
    r = predict_demo(inp)
    assert r["branch"] == "C"
    assert code in [x["code"] for x in r["reasons"]]


def test_tg_unknown_without_ldl_stays_a() -> None:
    # TG 미확인 C는 LDL-C가 있을 때만 (#128 합의). LDL-C가 없으면 검사 등록 안내(A)
    r = predict_demo(DemoInput(age=48, stage="early", ldl=None, tg_status="unknown"))
    assert r["branch"] == "A"
    assert [x["code"] for x in r["reasons"]] == ["ldl_missing"]


def test_other_c_reasons_still_win_without_ldl_when_tg_unknown() -> None:
    # C 우선 판정 유지: 다른 C 사유가 있으면 LDL-C·TG를 몰라도 C
    r = predict_demo(DemoInput(age=48, stage="early", ldl=None, tg_status="unknown", on_lipid_drug=True))
    assert r["branch"] == "C"
    assert [x["code"] for x in r["reasons"]] == ["diagnosed_or_medicated"]


def test_percentile_shown_outside_model_age_but_inside_table() -> None:
    r = predict_demo(DemoInput(age=58, stage="post", ldl=122))
    assert r["branch"] == "C"
    assert r["ldl_percentile"] is not None
    assert predict_demo(DemoInput(age=62, stage="post", ldl=122))["ldl_percentile"] is None


def test_percentile_rounds_half_up_like_typescript() -> None:
    """백분위가 정확히 12.5·22.5처럼 떨어질 때 TS Math.round와 같이 올려야 한다 (#98 리뷰)."""
    from ai_worker.demo.predict import percentile_display

    assert percentile_display(12.5)["rank"] == 15
    assert percentile_display(22.5)["rank"] == 25
    assert percentile_display(12.4)["rank"] == 10
