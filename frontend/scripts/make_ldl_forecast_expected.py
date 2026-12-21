"""check_ldl_forecast.mjs의 기대값(ldl_forecast_expected.json)을 파이썬 원본 forecast()로 만든다. 집계·가상 입력만 쓴다.

실행: PYTHONPATH=. uv run --group analysis python frontend/scripts/make_ldl_forecast_expected.py
"""

import itertools
import json
from pathlib import Path

from scipy.stats import norm

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import ldl_forecast_usual as lu

OUT = Path(__file__).with_name("ldl_forecast_expected.json")
OUT_PRIOR = Path(__file__).with_name("ldl_forecast_prior_expected.json")
YEARS = 3  # src/logic/ldlForecast.ts FORECAST_YEARS와 같게 (검사일부터 3년, #178)
Z90 = norm.ppf(0.9) - norm.ppf(0.1)


def main() -> None:
    m = json.loads(lf.MODEL_OUT.read_text(encoding="utf-8"))
    lo_p, hi_p = m["band_plane"]["lo"], m["band_plane"]["hi"]
    cases = []
    for age, st, ldl in itertools.product(range(42, 57), ["pre", *lf.STAGES], [25, 60, 99, 118, 137, 148, 159]):
        rows = lf.forecast(m, age, st, ldl)[:YEARS]
        flags = [1.0 if st == s else 0.0 for s in lf.STAGES]
        p = []
        for h in range(1, len(rows) + 1):
            x = [ldl, age, h, *flags, ldl * h, age * h, *[f * h for f in flags]]
            mid = m["intercept"] + sum(c * v for c, v in zip(m["coef"], x, strict=True))
            lo, hi = (mid + b["intercept"] + b["slope_h"] * h + b["slope_ldl"] * ldl for b in (lo_p, hi_p))
            p.append(round(float(1 - norm.cdf((160 - (lo + hi) / 2) / ((hi - lo) / Z90))), 6))
        cases.append({"in": {"age": age, "stage": st, "ldl": ldl}, "rows": rows, "p160": p})
    src = f"ai_worker/risk_model/ldl_forecast.py forecast() ({m['version']}), {YEARS}년까지"
    OUT.write_text(json.dumps({"source": src, "cases": cases}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(cases)}개 저장: {OUT.name}")

    # 이전 검사 평균을 더한 화면 후보 (ldl-forecast-v0.3.1-candidate, 한 번 측정 기준 범위)
    pm = json.loads(lu.SCREEN_OUT.read_text(encoding="utf-8"))
    pc = []
    grid = itertools.product(
        range(42, 57, 2), ["pre", *lf.STAGES], [25, 60, 99, 118, 137, 159], [-40, -17.5, 0, 8.3, 44]
    )
    for age, st, ldl, d in grid:
        rows = lu.forecast(pm, age, st, ldl, ldl + d, band="band_single")[:YEARS]
        pc.append({"in": {"age": age, "stage": st, "ldl": ldl, "prior": ldl + d}, "rows": rows})
    src = f"ai_worker/risk_model/ldl_forecast_usual.py forecast(band='band_single') ({pm['version']}), {YEARS}년까지"
    OUT_PRIOR.write_text(json.dumps({"source": src, "cases": pc}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(pc)}개 저장: {OUT_PRIOR.name}")


if __name__ == "__main__":
    main()
