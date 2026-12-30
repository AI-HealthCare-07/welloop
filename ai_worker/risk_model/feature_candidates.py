"""후보 변수 추가 탐색 — 학습 세트 반복 교차검증 (탐색, 모델 불변).

목적
    현재 입력 변수에 변수를 하나씩 더했을 때 성능이 달라지는지 본다.
    AI 모델링 설계 v0.4 5장(모델 1 후보 변수)을 스크립트로 다시 계산하고, 모델 2에도 같은 점검을 한다.

후보 구분
    문진·측정   서비스에서 문진이나 측정으로 받을 수 있는 값
    검진 결과지 검진 결과지에 있는 값 (HDL·총콜레스테롤은 현재 수집 제외, 중성지방은 상태만 저장 — DR-021)
    이전 검사   이전 LDL 검사 결과가 있어야 하는 값 (모델 2만)
    참고        서비스에서 받을 수 없는 검사값 (상한 참고용)

주의
    - 홀드아웃은 쓰지 않는다 (DR-019). 채택하려면 새 검증 자료가 필요하다 (DR-026).
    - 후보를 여러 개 비교하므로 우연히 좋아 보이는 후보가 나올 수 있다. 차이의 95% 구간을 함께 본다.
    - 결과 정의에 '지질강하제 복용 시작'이 있어, 의료 이용과 관련된 변수(혈압약 복용 등)는 해석에 주의한다.
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.feature_candidates            # 두 모델 모두
    uv run python -m ai_worker.risk_model.feature_candidates --only m1  # 한 모델만
"""

from __future__ import annotations

import argparse
import contextlib
import io
import warnings

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import clean as clean0
from ai_worker.risk_model.eda.swan_eda import sav_path
from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import ece10, load_train, make_model, paired_bootstrap
from ai_worker.risk_model.model2_cohort import clean, visit_file
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

REPEATS = 10
K = 5

# 이름: (열, 구분)
SINGLE = {
    "체질량지수": ("bmi", "문진·측정"),
    "이완기 혈압": ("dbp", "문진·측정"),
    "맥박": ("pulse", "문진·측정"),
    "혈압약 복용": ("bp_med", "문진·측정"),
    "운동 빈도": ("sports", "문진·측정"),
    "잠들기 어려움": ("sleep", "문진·측정"),
    "공복혈당": ("glucose", "검진 결과지"),
    "HDL": ("hdl", "검진 결과지"),
    "중성지방": ("tg", "검진 결과지"),
    "총콜레스테롤": ("tc", "검진 결과지"),
    "직전 LDL": ("prev_ldl", "이전 검사"),
    "직전 대비 LDL 변화": ("ldl_change", "이전 검사"),
    "ApoB": ("apob", "참고"),
    "Lp(a)": ("lpa", "참고"),
    "CRP": ("crp", "참고"),
    "FSH": ("fsh", "참고"),
    "에스트라디올": ("e2", "참고"),
}
# 원자료 변수 접두사 → 열 이름 (회차 번호가 뒤에 붙는다)
RAW = {
    "BMI": "bmi",
    "PULSE": "pulse",
    "SPORTS": "sports",
    "TRBLSLE": "sleep",
    "GLUCRES": "glucose",
    "HDLRESU": "hdl",
    "TRIGRES": "tg",
    "CHOLRES": "tc",
    "APOBRES": "apob",
    "LPARESU": "lpa",
    "CRPRESU": "crp",
    "FSH": "fsh",
    "E2AVE": "e2",
}


def extra(v: int, path: str, cleaner) -> pd.DataFrame:
    """한 회차의 후보 변수. 그 회차에 없는 변수는 결측으로 둔다."""
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    bp_med = "BP0" if v == 0 else f"BP1{v}"  # 혈압약 복용: 기저는 BP0, 후속 회차는 BP1{v}
    want = [f"{p}{v}" for p in RAW] + [f"DIABP1{v}", f"DIABP2{v}", bp_med]
    cols = [c for c in want if c in meta.column_names]
    raw, _ = pyreadstat.read_sav(path, usecols=["SWANID", *cols])
    raw = raw.set_index("SWANID")
    get = lambda c: cleaner(raw[c]) if c in raw else pd.Series(np.nan, index=raw.index)  # noqa: E731
    out = pd.DataFrame({name: get(f"{p}{v}") for p, name in RAW.items()})
    out["dbp"] = pd.concat([get(f"DIABP1{v}"), get(f"DIABP2{v}")], axis=1).mean(axis=1)
    med = get(bp_med)
    out["bp_med"] = (med == 2).astype(float).where(med.notna())
    return out


def load_m1() -> tuple[pd.DataFrame, list[str]]:
    with contextlib.redirect_stdout(io.StringIO()):
        train = load_train()
    return train.join(extra(0, sav_path(0), clean0), rsuffix="_x"), M1_FEATURES


def load_m2() -> tuple[pd.DataFrame, list[str]]:
    with contextlib.redirect_stdout(io.StringIO()):
        d, visits = build()
    train, _ = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
    add = pd.concat(
        [extra(v, visit_file(v), clean).reindex(train.index[train.visit == v]) for v in train.visit.unique()]
    )
    train = train.join(add)
    # 직전 LDL: 출발 방문보다 앞선 방문 중 가장 최근 측정값 (기저 포함)
    with contextlib.redirect_stdout(io.StringIO()):
        raw0, _ = pyreadstat.read_sav(sav_path(0), usecols=["SWANID", "LDLRESU0"])
    v0 = pd.DataFrame({"SWANID": raw0.SWANID, "visit": 0, "ldl": clean0(raw0.LDLRESU0).to_numpy()})
    hist = pd.concat([v0, pd.concat(visits).reset_index()[["SWANID", "visit", "ldl"]]], ignore_index=True)
    hist = hist[hist.ldl.notna()].join(train.visit.rename("start"), on="SWANID", how="inner")
    prev = hist[hist.visit < hist.start].sort_values("visit").groupby("SWANID").ldl.last()
    train["prev_ldl"] = prev.reindex(train.index)
    train["ldl_change"] = train.LDLRESU0 - train.prev_ldl
    return train, M2_FEATURES


def oof(train: pd.DataFrame, cols: list[str]) -> np.ndarray:
    x, y = train[cols].to_numpy(dtype=float), train.y.to_numpy().astype(int)
    total = np.zeros(len(y))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(x, y):
            total[test_idx] += make_model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    return total / REPEATS


def run(title: str, train: pd.DataFrame, base_cols: list[str]) -> None:
    y = train.y.to_numpy().astype(int)
    print(f"\n=== {title} — 학습 세트 n={len(y)}, 발생 {int(y.sum())}건, {K}겹×{REPEATS}회 ===")
    base = oof(train, base_cols)
    print(f"현재 {len(base_cols)}변수: AUROC {roc_auc_score(y, base):.3f}, ECE {ece10(y, base):.2f}%")
    print("| 추가 변수 | 구분 | 결측 | AUROC | AUROC 차이 (95% 구간) | ECE 차이 (95% 구간) |")
    print("|---|---|---|---|---|---|")
    for name, (col, kind) in SINGLE.items():
        if col not in train or train[col].notna().sum() == 0 or col in base_cols:
            continue
        p = oof(train, [*base_cols, col])
        d_auc, d_ece = paired_bootstrap(y, base, p)
        miss = train[col].isna().mean() * 100
        print(f"| {name} | {kind} | {miss:.1f}% | {roc_auc_score(y, p):.3f} | {d_auc} | {d_ece} |")
    combos = {
        "현재 + HDL + 중성지방": [*base_cols, "hdl", "tg"],
        "현재 + 중성지방 + 공복혈당": [*base_cols, "tg", "glucose"],
        "LDL + 중성지방 (2변수)": ["LDLRESU0", "tg"],
        "LDL 단독 (1변수)": ["LDLRESU0"],
    }
    for name, cols in combos.items():
        p = oof(train, cols)
        d_auc, d_ece = paired_bootstrap(y, base, p)
        print(f"| {name} | 조합 | — | {roc_auc_score(y, p):.3f} | {d_auc} | {d_ece} |")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["m1", "m2"], help="한 모델만 계산")
    only = parser.parse_args().only
    warnings.filterwarnings("ignore")
    if only != "m2":
        run("모델 1 (5년)", *load_m1())
    if only != "m1":
        run("모델 2 (3년)", *load_m2())


if __name__ == "__main__":
    main()
