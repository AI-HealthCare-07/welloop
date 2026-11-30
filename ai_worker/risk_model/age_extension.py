"""모델 1 적용 연령 확대 대안 검토 (설계 v0.6 4.4절).

검토하는 대안
    1. 나이 변수를 뺀 7변수 모델 — C3 대비 성능·보정 (학습 세트 교차검증)
    2. SWAN 후속 방문(V1)을 새 기준 시점으로 쓴 코호트 — 53세 이상 인원·발생 건수와,
       기존 C3(V0 학습)를 그 코호트에 적용했을 때 나이 처리 방식별(그대로 / 52세로 상한 / 나이 제외) 보정

주의
    - 홀드아웃을 쓰지 않는다 (DR-019). V1 코호트도 학습 세트 참여자만 쓴다.
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - V1 코호트의 결과는 V1 이후 5년(V3~V6) 안의 LDL 160 이상 또는 지질강하제 시작이다.
      V2에는 지질 검사가 없어 swan_eda와 같이 판정 방문에서 빠진다.
    - V1의 흡연은 '현재 흡연'(SMOKER1, 0/1)이라 기저 정의와 같다.
    - V1에는 기저와 같은 호르몬제 문항이 없다. SWAN은 호르몬제 사용자를 별도 폐경 단계 코드로 분류하므로
      폐경 전·이행기 초기 코드(5·4)만 남겨 갈음한다.
    - V3 이후를 기준 시점으로 쓰려면 5년 뒤(V8) 자료가 필요한데 받지 않았다.

실행
    uv run python -m ai_worker.risk_model.age_extension
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from ai_worker.risk_model.eda.swan_eda import clean, judgeable, load_followup, sav_path
from ai_worker.risk_model.lag_validation import FEATURES, ece10, load_train, make_model, paired_bootstrap, yes

REPEATS = 20
NO_AGE = [c for c in FEATURES if c != "AGE0"]
AGE_CAP = 52


def oof(train: pd.DataFrame, features: list[str]) -> np.ndarray:
    y = train.y.to_numpy()
    total = np.zeros(len(train))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(train, y):
            model = make_model().fit(train.iloc[fit_idx][features].to_numpy(), y[fit_idx])
            total[test_idx] += model.predict_proba(train.iloc[test_idx][features].to_numpy())[:, 1]
    return total / REPEATS


def no_age_report(train: pd.DataFrame) -> None:
    y = train.y.to_numpy()
    p_c3, p_7 = oof(train, FEATURES), oof(train, NO_AGE)
    d_auc, d_ece = paired_bootstrap(y, p_c3, p_7)
    print("=== 1. 나이 변수를 뺀 7변수 모델 (학습 세트 교차검증) ===")
    print(f"  C3 AUROC {roc_auc_score(y, p_c3):.3f}, ECE {ece10(y, p_c3):.1f}%")
    print(f"  7변수 AUROC {roc_auc_score(y, p_7):.3f}, ECE {ece10(y, p_7):.1f}%  차이 AUROC {d_auc}, ECE(%p) {d_ece}")
    bands = pd.cut(train.AGE0, [41, 44, 47, 50, 52], labels=["42-44", "45-47", "48-50", "51-52"])
    for band in bands.cat.categories:
        m = (bands == band).to_numpy()
        print(
            f"    {band}세 n={m.sum()}, 실제 {y[m].mean() * 100:.1f}%, "
            f"C3 예측 {p_c3[m].mean() * 100:.1f}%, 7변수 예측 {p_7[m].mean() * 100:.1f}%"
        )


def v1_cohort(train: pd.DataFrame) -> pd.DataFrame:
    """학습 세트 참여자의 V1 방문을 기준 시점으로 한 코호트. 열 이름은 기저 변수 이름에 맞춘다."""
    raw, _ = pyreadstat.read_sav(sav_path(1))
    raw = raw.set_index("SWANID").reindex(train.index)
    smoker = clean(raw["SMOKER1"])
    if not set(smoker.dropna().unique()) <= {0.0, 1.0}:
        raise ValueError("SMOKER1 코딩이 0/1이 아닙니다.")
    d = pd.DataFrame(
        {
            "AGE0": clean(raw["AGE1"]),
            "WAIST0": clean(raw["WAIST1"]),
            "status": clean(raw["STATUS1"]),
            "HOTFLAS0": clean(raw["HOTFLAS1"]),
            "NITESWE0": clean(raw["NITESWE1"]),
            "smoke_now": smoker,
            "sbp": pd.concat([clean(raw["SYSBP11"]), clean(raw["SYSBP21"])], axis=1).mean(axis=1),
            "LDLRESU0": clean(raw["LDLRESU1"]),
            "off": yes(clean(raw["CHOLST11"])) == False,  # noqa: E712 — 미복용 확인만
        },
        index=train.index,
    )
    d["peri"] = (d.status == 4).astype(float)
    d = d[d.status.isin([4, 5]) & d.off & (d.LDLRESU0 < 160)]
    # 결과: V1 이후 5년(방문 2~6) 안의 발생. 판정 가능한 방문이 없거나 기간 끝까지 관찰되지 않은 음성은 뺀다
    fu = load_followup()
    f = fu[fu.visit.between(2, 6) & fu.SWANID.isin(d.index)]
    event = f.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any() or g.med.any()))
    last_obs = fu[judgeable(fu)].groupby("SWANID").visit.max()
    in_window = f[judgeable(f)].SWANID.unique()
    d["y"] = event.reindex(d.index).fillna(False).astype(bool)
    keep = d.y | (last_obs.reindex(d.index) >= 6)
    return d[keep & d.index.isin(in_window)]


def v1_report(train: pd.DataFrame) -> None:
    d = v1_cohort(train).dropna(subset=FEATURES)
    y = d.y.to_numpy()
    print("\n=== 2. V1을 기준 시점으로 한 코호트 (학습 세트 참여자, 8개 입력이 모두 있는 사람) ===")
    print(f"  n={len(d)}, 발생 {int(y.sum())}건 ({y.mean() * 100:.1f}%), 나이 {d.AGE0.min():.0f}~{d.AGE0.max():.0f}세")
    old = (d.AGE0 >= 53).to_numpy()
    print(f"  53세 이상 n={old.sum()}, 발생 {int(y[old].sum())}건")

    c3 = make_model().fit(train[FEATURES], train.y)
    seven = make_model().fit(train[NO_AGE], train.y)
    capped = d[FEATURES].copy()
    capped["AGE0"] = capped["AGE0"].clip(upper=AGE_CAP)
    preds = {
        "C3 나이 그대로": c3.predict_proba(d[FEATURES])[:, 1],
        f"C3 나이 {AGE_CAP}세 상한": c3.predict_proba(capped)[:, 1],
        "7변수(나이 제외)": seven.predict_proba(d[NO_AGE])[:, 1],
    }
    for name, p in preds.items():
        line = (
            f"  [{name}] 전체 AUROC {roc_auc_score(y, p):.3f}, ECE {ece10(y, p):.1f}%, 예측 평균 {p.mean() * 100:.1f}%"
        )
        line += f" / 53세 이상 예측 평균 {p[old].mean() * 100:.1f}% (실제 {y[old].mean() * 100:.1f}%)"
        print(line)


def main() -> None:
    train = load_train()
    print(f"학습 세트 {len(train)}명 — 홀드아웃 미사용")
    no_age_report(train)
    v1_report(train)


if __name__ == "__main__":
    main()
