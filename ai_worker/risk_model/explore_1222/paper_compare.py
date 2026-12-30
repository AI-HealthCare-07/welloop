"""논문에 실린 한국 여성 LDL-C 연간 변화와 값 예측 모델의 평균 흐름을 나란히 놓는다.

자료를 읽지 않는다. 값 예측 산출물의 계수와 논문 표의 숫자만 쓴다.
논문: Park J 등 2023, J Korean Med Sci (doi:10.3346/jkms.2023.38.e238) 표 2, 다변량 보정.
"""

import json
from pathlib import Path

import numpy as np

from ai_worker.risk_model import ldl_forecast as lf

ARTIFACT = Path(lf.__file__).parent / "artifacts" / "ldl_forecast_candidate_v0.1.json"
FC = json.loads(ARTIFACT.read_text())
STAGES = lf.STAGES

# 논문 표 2: 폐경 시점 기준 구간별 LDL-C 연간 변화 (mg/dL/년, 95% 구간)
PAPER = [
    ("폐경 5년 전보다 앞", 0.98, 0.47, 1.50),
    ("폐경 5년 전 ~ 1년 후", 2.95, 2.64, 3.25),
    ("폐경 1~3년 후", 0.77, -0.01, 1.55),
    ("폐경 3년 후 이후", 0.26, -0.01, 0.53),
]
PAPER_BASELINE_LDL = 108.3  # 논문 표 1 기저 평균

# 모델 쪽 대응 칸: (단계, 나이들). 구간이 정확히 대응하지 않는다(논문은 폐경 시점, 모델은 단계와 나이).
MODEL_CELLS = [
    ("pre", (44, 46)),
    ("early", (46, 48)),
    ("late", (48, 50)),
    ("post", (51, 53, 55)),
]


def mid(ldl: float, age: float, stage: str, h: float) -> float:
    st = [1.0 if stage == s else 0.0 for s in STAGES]
    x = [ldl, age, h, *st, ldl * h, age * h, *[v * h for v in st]]
    return FC["intercept"] + float(np.dot(FC["coef"], x))


def main() -> None:
    print("== 논문 (한국 KoGES 안산·안성, 폐경 전 여성 1,436명, 2년 간격) ==")
    for name, est, lo, hi in PAPER:
        print(f"  {name}: {est:+.2f} ({lo:+.2f} ~ {hi:+.2f}) mg/dL/년")

    print(f"\n== 값 예측 모델 {FC['version']} ==")
    for ldl in (108, 130):
        print(f"  출발 LDL-C {ldl}")
        for stage, ages in MODEL_CELLS:
            for age in ages:
                d3 = mid(ldl, age, stage, 3) - ldl
                slope = (mid(ldl, age, stage, 3) - mid(ldl, age, stage, 1)) / 2
                print(f"    {stage:5s} {age}세: 3년 뒤 {d3:+5.1f} (연 {d3 / 3:+.1f}), 1→3년 기울기 연 {slope:+.1f}")
    print(f"\n  논문 기저 평균 LDL-C {PAPER_BASELINE_LDL}.")
    print("  '3년 뒤'에는 낮은 출발값이 평균 쪽으로 돌아가는 효과가 섞인다. 변화 속도는 기울기로 본다.")


if __name__ == "__main__":
    main()
