"""frontend/scripts/demo_predict_expected.json 재생성 — 파이썬 원본(ai_worker/demo/predict.py)의 결과.

TS 이식본(frontend/src/logic/demoPredict.ts)이 같은 결과를 내는지 `npm run check:demo`로 확인할 때 쓴다.
입력: 나이(40~59) × 폐경 단계 × LDL-C 값 조합, 제외 조건 예시, 백분위가 x.5로 떨어지는 반올림 경계.

실행
    uv run python -m ai_worker.demo.make_ts_expected frontend/scripts/demo_predict_expected.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ai_worker.demo.predict import PCT_TABLE, DemoInput, _pct_tables, predict_demo

TS_FLAGS = (
    ("diagnosed", "diagnosed"),
    ("on_lipid_drug", "onLipidDrug"),
    ("menstrual_confounder", "menstrualConfounder"),
)
LDL_VALUES = (None, 20, 24.9, 25, 60, 90, 105.5, 118, 130, 138, 145, 152, 159.9, 160, 175)
HALF_TARGETS = (12.5, 22.5, 37.5, 47.5, 62.5, 72.5, 82.5, 92.5)


def case(inp: DemoInput) -> dict[str, Any]:
    r = predict_demo(inp)
    ts: dict[str, Any] = {"age": inp.age, "stage": inp.stage, "ldl": inp.ldl, "tgStatus": inp.tg_status}
    for py, t in TS_FLAGS:
        if getattr(inp, py):
            ts[t] = True
    pct = r["ldl_percentile"] or {}
    contrib = r["contributions"]
    return {
        "in": ts,
        "branch": r["branch"],
        "codes": [x["code"] for x in r["reasons"]],
        "probability": r["probability"],
        "rank": pct.get("rank"),
        "table": pct.get("table"),
        "contrib": None if contrib is None else [i["value"] for i in contrib["items"]],
    }


def build() -> list[dict[str, Any]]:
    cases = []
    for age in range(40, 60):
        for st in ("pre", "early", "late", "post", "unknown"):
            for ldl in LDL_VALUES:
                cases.append(case(DemoInput(age=age, stage=st, ldl=ldl, tg_status="lt400")))  # type: ignore[arg-type]
    for kw in (
        {"tg_status": "ge400"},
        {"tg_status": "unknown"},
        {"diagnosed": True},
        {"on_lipid_drug": True},
        {"menstrual_confounder": True},
    ):
        for ldl in (None, 130):
            cases.append(case(DemoInput(age=48, stage="early", ldl=ldl, **kw)))  # type: ignore[arg-type]
    t = _pct_tables()
    qs = t["percentiles"]
    for age in (44, 48, 52, 55):
        cuts = t[PCT_TABLE][str(age)]
        for target in HALF_TARGETS:
            i = qs.index(int(target))
            v = cuts[i] + (cuts[i + 1] - cuts[i]) * (target - int(target))
            cases.append(case(DemoInput(age=age, stage="early", ldl=round(v, 6), tg_status="lt400")))
    return cases


def main() -> None:
    out = Path(sys.argv[1])
    cases = build()
    src = "ai_worker/demo/predict.py (unified-pct-v0.2-candidate, 통합 표) + 백분위 x.5 경계 사례"
    out.write_text(json.dumps({"source": src, "cases": cases}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(cases)}개 저장: {out}")


if __name__ == "__main__":
    main()
