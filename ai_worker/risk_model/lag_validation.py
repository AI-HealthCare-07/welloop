"""서비스 환경 시차 검증 — 과거 검진 LDL과 현재 문진을 조합해도 모델 1 성능이 유지되는지 확인한다.

배경
    SWAN은 지질 검사와 문진을 같은 방문에서 수집했다. 서비스는 과거 검진의 LDL·나이에
    현재 시점의 문진(폐경 단계·증상·흡연, 결과지에 없으면 허리둘레·혈압도)을 조합하므로 최대 2년의 시차가 생긴다.

방법
    - LDL·나이는 기저(V0), 문진은 1년 뒤(V1) 또는 2년 뒤(V2) 방문 값으로 바꿔 넣는다.
    - 입력 조건 두 가지: 문진 4개만 현재(기본), 허리둘레·혈압까지 6개 현재(결과지에 없을 때의 대체).
    - 결과(5년 내 LDL 160 이상 또는 지질강하제 시작)는 V0부터 센다.
    - 모델은 매번 V0 자료로만 학습한다. 학습 세트 5겹 교차검증을 반복해 예측을 평균한다.
    - 차이는 같은 사람끼리 짝지은 부트스트랩으로 구한다.

주의
    - 홀드아웃을 쓰지 않는다 (DR-019). 학습 세트만 쓴다.
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - V2에는 지질 검사가 없어 '이미 발생'을 약 시작으로만 확인한다.
    - 흡연: V1은 '현재 흡연'(SMOKER1, 0/1 코딩), V2는 '지난 방문 이후 흡연'(SMOKERE2)이라 V2만 정의가 다르다.
    - 지질강하제 복용 정보가 없는 사람은 '미복용'으로 보지 않는다 (swan_eda와 같은 규칙).
    - 뒤 방문 값이 없는 문진은 각 교차검증 학습 폴드의 기저(V0) 중앙값으로 대치된다.

실행
    uv run python -m ai_worker.risk_model.lag_validation
"""

from __future__ import annotations

import contextlib
import glob
import io

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai_worker.risk_model.eda.swan_eda import (
    DATA_DIR,
    build_cohort,
    clean,
    label,
    load_baseline,
    load_followup,
    sav_path,
)

SPLIT_SEED = 20261125  # 홀드아웃 분할과 같은 시드 — 학습 세트만 쓰기 위함
BOOT_SEED = 20261130
FEATURES = ["AGE0", "WAIST0", "peri", "HOTFLAS0", "NITESWE0", "smoke_now", "sbp", "LDLRESU0"]
# 서비스 입력 조건 — 어떤 변수를 현재 시점 값으로 받는가
CONDITIONS = {
    "문진 4개 시차 (기본: 허리둘레·혈압은 검진 당시)": ["peri", "HOTFLAS0", "NITESWE0", "smoke_now"],
    "문진 6개 시차 (대체: 결과지에 허리둘레·혈압 없음)": ["WAIST0", "peri", "HOTFLAS0", "NITESWE0", "smoke_now", "sbp"],
}
LATER = {1: "ICPSR_29221", 2: "ICPSR_29401"}
ALIGNED = "시점 일치"
REPEATS = 20
N_BOOT = 2000


def make_model():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


def ece10(y: np.ndarray, p: np.ndarray) -> float:
    """10분위 등빈도 ECE(%) — 구간 인원 가중 평균 (DR-010 산출 방식)."""
    q = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False).to_numpy()
    return float(sum((q == i).mean() * abs(p[q == i].mean() - y[q == i].mean()) for i in range(10)) * 100)


def load_train() -> pd.DataFrame:
    with contextlib.redirect_stdout(io.StringIO()):
        base = load_baseline()
        fu = load_followup()
        cohort = label(fu, build_cohort(base, fu), window=5, include_med=True)
    train, _ = train_test_split(cohort, test_size=0.3, stratify=cohort.y, random_state=SPLIT_SEED)
    return train


def later_path(visit: int) -> str:
    """V1은 swan_eda의 경로를 쓰고, 지질 검사가 없어 거기 등록되지 않은 V2는 여기서 찾는다."""
    if visit == 1:
        return sav_path(1)
    hits = glob.glob(str(DATA_DIR / LATER[visit] / "DS0001" / "*-Data.sav"))
    if not hits:
        raise FileNotFoundError(f"V{visit} 자료가 없습니다: {DATA_DIR / LATER[visit]}")
    return hits[0]


def yes(series: pd.Series) -> pd.Series:
    """SWAN 예/아니오 문항(2=예, 1=아니오)을 True/False로 바꾼다. 결측은 결측으로 남긴다."""
    return (series == 2).where(series.notna())


def load_later(visit: int) -> pd.DataFrame:
    """1년 뒤(V1)·2년 뒤(V2) 방문의 문진 값을 기저 변수 이름에 맞춰 돌려준다."""
    raw, _ = pyreadstat.read_sav(later_path(visit))
    raw = raw.set_index("SWANID")
    out = pd.DataFrame(
        {
            "WAIST0": clean(raw[f"WAIST{visit}"]),
            "HOTFLAS0": clean(raw[f"HOTFLAS{visit}"]),
            "NITESWE0": clean(raw[f"NITESWE{visit}"]),
            "sbp": pd.concat([clean(raw[f"SYSBP1{visit}"]), clean(raw[f"SYSBP2{visit}"])], axis=1).mean(axis=1),
            "status": clean(raw[f"STATUS{visit}"]),
            "age": clean(raw[f"AGE{visit}"]),
        }
    )
    out["peri"] = (out.status == 4).astype(float).where(out.status.notna())
    if visit == 1:
        # SMOKER1('Current smoker')은 원자료가 이미 0=아니오, 1=예로 코딩돼 있다 (1/2 코딩이 아님).
        # 실행 시 값이 0·1뿐인지 확인한다.
        smoker = clean(raw["SMOKER1"])
        if not set(smoker.dropna().unique()) <= {0.0, 1.0}:
            raise ValueError("SMOKER1 코딩이 0/1이 아닙니다. 코드북을 다시 확인하세요.")
        out["smoke_now"] = smoker
    else:  # V2에는 '현재 흡연' 문항이 없어 '지난 방문 이후 흡연'(SMOKERE2, 2=예)을 쓴다
        out["smoke_now"] = yes(clean(raw["SMOKERE2"])).astype(float)
    out["med"] = yes(clean(raw[f"CHOLST1{visit}"]))  # 결측은 '정보 없음'으로 남긴다
    return out


def med_status(later: pd.DataFrame, index: pd.Index) -> tuple[np.ndarray, np.ndarray]:
    """해당 방문의 지질강하제 복용 (확인된 복용, 확인된 미복용). 결측·미방문은 둘 다 False다."""
    med = later.med.reindex(index)
    return (med == True).to_numpy(), (med == False).to_numpy()  # noqa: E712


def mixed_inputs(train: pd.DataFrame, later: pd.DataFrame, current_cols: list[str]) -> pd.DataFrame:
    mixed = train[FEATURES].copy()
    aligned = later.reindex(train.index)
    for col in current_cols:
        mixed[col] = aligned[col]
    return mixed


def oof_predictions(train: pd.DataFrame, inputs: dict[str, pd.DataFrame]) -> dict[str, np.ndarray]:
    """V0 자료로 학습한 모델에 각 입력 조건을 넣은 교차검증 예측의 반복 평균."""
    y = train.y.to_numpy()
    total = {name: np.zeros(len(train)) for name in inputs}
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(train, y):
            model = make_model().fit(train.iloc[fit_idx][FEATURES].to_numpy(), y[fit_idx])
            for name, frame in inputs.items():
                total[name][test_idx] += model.predict_proba(frame.iloc[test_idx].to_numpy())[:, 1]
    return {name: values / REPEATS for name, values in total.items()}


def paired_bootstrap(y: np.ndarray, p_ref: np.ndarray, p_new: np.ndarray) -> tuple[str, str]:
    rng = np.random.default_rng(BOOT_SEED)
    d_auc, d_ece = [], []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        d_auc.append(roc_auc_score(y[idx], p_new[idx]) - roc_auc_score(y[idx], p_ref[idx]))
        d_ece.append(ece10(y[idx], p_new[idx]) - ece10(y[idx], p_ref[idx]))
    auc = f"{np.mean(d_auc):+.3f} ({np.percentile(d_auc, 2.5):+.3f}~{np.percentile(d_auc, 97.5):+.3f})"
    ece = f"{np.mean(d_ece):+.2f} ({np.percentile(d_ece, 2.5):+.2f}~{np.percentile(d_ece, 97.5):+.2f})"
    return auc, ece


def report_group(title: str, mask: np.ndarray, y: np.ndarray, p_ref: np.ndarray, p_new: np.ndarray) -> None:
    yy, ref, new = y[mask], p_ref[mask], p_new[mask]
    d_auc, d_ece = paired_bootstrap(yy, ref, new)
    print(f"  {title}")
    print(f"    n={mask.sum()}, 발생 {int(yy.sum())}건 ({yy.mean() * 100:.1f}%), 예측 평균 {new.mean() * 100:.1f}%")
    print(f"    AUROC {roc_auc_score(yy, ref):.3f} → {roc_auc_score(yy, new):.3f}, 차이 {d_auc}")
    print(f"    ECE   {ece10(yy, ref):.1f}% → {ece10(yy, new):.1f}%, 차이(%p) {d_ece}")


def individual_change(mask: np.ndarray, p_ref: np.ndarray, p_new: np.ndarray) -> None:
    diff = (p_new - p_ref)[mask] * 100
    cuts = np.quantile(p_ref, [1 / 3, 2 / 3])  # 등급 기준값 미정 — 3분위를 임시로 쓴다
    moved = np.mean(np.digitize(p_new[mask], cuts) != np.digitize(p_ref[mask], cuts)) * 100
    print(
        f"  개인별 예측 변화(%p): 평균 {diff.mean():+.2f}, 절대 평균 {np.abs(diff).mean():.2f}, "
        f"95% 분위 {np.percentile(np.abs(diff), 95):.2f}, 3등급 변경 {moved:.1f}%"
    )


def lag_report(train: pd.DataFrame) -> None:
    y = train.y.to_numpy()
    later = {v: load_later(v) for v in LATER}
    inputs = {ALIGNED: train[FEATURES]}
    for name, cols in CONDITIONS.items():
        for v in LATER:
            inputs[f"{name} {v}년"] = mixed_inputs(train, later[v], cols)
    pred = oof_predictions(train, inputs)

    ldl1 = clean(pyreadstat.read_sav(sav_path(1), usecols=["SWANID", "LDLRESU1"])[0].set_index("SWANID").LDLRESU1)
    ldl1 = ldl1.reindex(train.index)
    on = {v: med_status(later[v], train.index) for v in LATER}  # (복용 확인, 미복용 확인)
    event_by = {1: (ldl1 >= 160).to_numpy() | on[1][0]}
    event_by[2] = event_by[1] | on[2][0]

    for v in LATER:
        now = later[v].reindex(train.index)
        # 현재도 모델 1 대상: 폐경 전·이행기 초기이고 지질강하제 '미복용이 확인된' 사람 (정보 없음은 제외)
        eligible = now.status.isin([4, 5]).to_numpy() & on[v][1]
        early = event_by[v]
        switched = ((train.STATUS0 == 5) & (now.status == 4)).to_numpy()  # 기저 폐경 전 → 현재 이행기 초기
        unknown_med = int((now.status.isin([4, 5]).to_numpy() & ~on[v][0] & ~on[v][1]).sum())
        print(f"\n=== 시차 {v}년 (평균 경과 {(now.age - train.AGE0).mean():.1f}년) ===")
        print(f"  검진 후 {v}년 시점까지 확인된 발생 {int(early.sum())}건 / 5년 전체 {int(y.sum())}건")
        print(f"  단계는 대상이지만 약 복용 정보가 없어 B에서 뺀 사람 {unknown_med}명")
        print(
            f"  B 중 V1 LDL 미측정(검진 후 1년 내 LDL 기준 발생을 확인할 수 없음) {int((eligible & ldl1.isna().to_numpy()).sum())}명"
        )
        for name in CONDITIONS:
            new = pred[f"{name} {v}년"]
            print(f"\n [{name}]")
            report_group("A. 전체 학습 세트", np.ones(len(y), bool), y, pred[ALIGNED], new)
            report_group("B. 현재도 모델 1 대상 (서비스 환경)", eligible, y, pred[ALIGNED], new)
            report_group("C. B에서 확인된 기존 발생자 제외 (민감도 분석)", eligible & ~early, y, pred[ALIGNED], new)
            report_group("D. 검진 때 폐경 전 → 현재 이행기 초기", switched, y, pred[ALIGNED], new)
            shift = (new - pred[ALIGNED]) * 100
            print(
                f"  누수 점검(전체) — 예측 변화: 이미 발생자 {shift[early].mean():+.2f}%p, 그 외 {shift[~early].mean():+.2f}%p"
            )
            in_scope = now.status.isin([4, 5]).to_numpy()  # 약 시작자를 포함해야 이미 발생자가 남는다
            print(
                f"  누수 점검(현재 단계가 대상인 사람) — 이미 발생자 {shift[in_scope & early].mean():+.2f}%p "
                f"(n={int((in_scope & early).sum())}), 그 외 {shift[in_scope & ~early].mean():+.2f}%p"
            )
            individual_change(eligible, pred[ALIGNED], new)


def sensitivity_report(train: pd.DataFrame) -> None:
    """한 변수만 어긋났을 때의 예측 변화. 학습 세트에 적합한 모델을 같은 세트에 적용한다."""
    model = make_model().fit(train[FEATURES], train.y)
    base = model.predict_proba(train[FEATURES])[:, 1]
    cuts = np.quantile(base, [1 / 3, 2 / 3])
    shifts = [("나이 +2세", "AGE0", 2), ("허리둘레 +3cm", "WAIST0", 3), ("수축기 혈압 +10", "sbp", 10)]
    shifts += [(f"LDL +{k} mg/dL", "LDLRESU0", k) for k in (5, 10, 15)]
    print("\n=== 한 변수만 어긋났을 때의 예측 변화 ===")
    for name, col, step in shifts:
        moved_x = train[FEATURES].copy()
        moved_x[col] = moved_x[col] + step
        p = model.predict_proba(moved_x)[:, 1]
        moved = np.mean(np.digitize(p, cuts) != np.digitize(base, cuts)) * 100
        print(f"  {name:18s} 평균 {(p - base).mean() * 100:+.2f}%p, 3등급 변경 {moved:.1f}%")


def ldl_drift_report(train: pd.DataFrame) -> None:
    """같은 사람의 LDL이 1·3·5년 뒤 얼마나 달라지는지 (지질강하제 미복용 방문만)."""
    print("\n=== 같은 사람의 LDL 변화 (학습 세트, 지질강하제 미복용 방문) ===")
    for v in (1, 3, 5):
        raw, _ = pyreadstat.read_sav(sav_path(v), usecols=["SWANID", f"LDLRESU{v}", f"AGE{v}", f"CHOLST1{v}"])
        raw = raw.set_index("SWANID")
        ldl = clean(raw[f"LDLRESU{v}"]).where(yes(clean(raw[f"CHOLST1{v}"])) == False)  # noqa: E712 — 미복용 확인 방문만
        joined = train[["LDLRESU0", "AGE0"]].join(pd.DataFrame({"ldl": ldl, "age": clean(raw[f"AGE{v}"])})).dropna()
        change = joined.ldl - joined.LDLRESU0
        print(
            f"  약 {(joined.age - joined.AGE0).mean():.1f}년 뒤 (n={len(joined)}): 평균 {change.mean():+.1f}, "
            f"절대 변화 중앙값 {change.abs().median():.0f}, 15 이상 변한 비율 {np.mean(change.abs() >= 15) * 100:.0f}%"
        )


def main() -> None:
    train = load_train()
    print(f"학습 세트 {len(train)}명, 5년 발생 {int(train.y.sum())}건 ({train.y.mean() * 100:.1f}%) — 홀드아웃 미사용")
    lag_report(train)
    sensitivity_report(train)
    ldl_drift_report(train)


if __name__ == "__main__":
    main()
