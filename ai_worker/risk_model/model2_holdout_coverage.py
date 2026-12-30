"""모델 2 홀드아웃 대상자의 결측·적용 조건 충족 여부 집계 (PR #65 리뷰 요청).

목적
    - 서비스에서는 결측값 대치를 허용하지 않으므로(v0.7 6장, DR-029), 홀드아웃 137명 중
      6개 입력에 결측이 있는 사람과 적용 조건(입력 완비 + 학습 범위 안)을 충족하는 사람을 센다.
    - 성능(AUROC·보정)은 다시 계산하지 않는다. 예측값도 만들지 않는다.

적용 조건 (v0.7 2장·6장)
    - 6개 입력(FINAL) 모두 있음
    - 나이·허리둘레·수축기 혈압·LDL이 학습 세트 최소~최대 안 (v0.7 표기: 44~56세, 61~138cm, 84~192mmHg, 42~159mg/dL)
    - 출발점 이전 고LDL·지질강하제 이력 제외, LDL 160 미만은 코호트 구성 단계에서 이미 반영됨(build)

주의
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.model2_holdout_coverage
"""

from __future__ import annotations

import contextlib
import io

import pandas as pd
from sklearn.model_selection import train_test_split

from ai_worker.risk_model.model2_model import FINAL, SPLIT_SEED, build

NAMES = {
    "AGE0": "나이",
    "WAIST0": "허리둘레",
    "HOTFLAS0": "안면홍조",
    "NITESWE0": "야간발한",
    "sbp": "수축기 혈압",
    "LDLRESU0": "LDL",
}
RANGE_COLS = ["AGE0", "WAIST0", "sbp", "LDLRESU0"]


def n_ev(df: pd.DataFrame) -> str:
    return f"{len(df)}명 (발생 {int(df.y.sum())}건)"


def main() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        d, _ = build()
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    print(f"학습 {n_ev(train)}, 홀드아웃 {n_ev(hold)}")
    print(f"코호트 LDL 최대 {d.LDLRESU0.max():.0f} (160 미만 확인)")

    for label, s in [("학습 세트", train), ("홀드아웃", hold)]:
        print(f"\n=== {label}: 변수별 결측 ===")
        for c in FINAL:
            print(f"  {NAMES[c]}: {int(s[c].isna().sum())}명")
        miss = s[FINAL].isna().any(axis=1)
        print(f"  하나라도 결측: {n_ev(s[miss])}")
        print(f"  6개 모두 있음: {n_ev(s[~miss])}")

    lo, hi = train[RANGE_COLS].min(), train[RANGE_COLS].max()
    print("\n=== 학습 범위 (학습 세트 최소~최대) ===")
    for c in RANGE_COLS:
        print(f"  {NAMES[c]}: {lo[c]:g} ~ {hi[c]:g}")

    complete = hold[~hold[FINAL].isna().any(axis=1)]
    print("\n=== 홀드아웃 중 입력 완비자의 학습 범위 밖 ===")
    out_any = pd.Series(False, index=complete.index)
    for c in RANGE_COLS:
        out = (complete[c] < lo[c]) | (complete[c] > hi[c])
        out_any |= out
        print(f"  {NAMES[c]}: {int(out.sum())}명")
    print(f"  하나라도 범위 밖: {n_ev(complete[out_any])}")
    elig = complete[~out_any]
    print(
        f"\n=== 홀드아웃 적용 조건 충족 (입력 완비 + 학습 범위 안) ===\n  {n_ev(elig)}, 발생률 {elig.y.mean() * 100:.1f}%"
    )
    print(f"  미충족 {n_ev(hold.drop(elig.index))}")


if __name__ == "__main__":
    main()
