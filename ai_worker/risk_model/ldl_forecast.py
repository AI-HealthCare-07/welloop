"""LDL-C 값 예측(회귀) 탐색 — "지금 LDL-C → 몇 년 뒤 LDL-C 값"을 맞히는 후보 모델 (2026-12-10 멘토링 방향, 탐색).

배경
    12/10 멘토링: 결과를 확률 숫자 하나보다 **예측 그래프**로 보여 주고(지금 LDL-C → 앞으로의 LDL-C와 위험도),
    실제값·예측값 R²로 점검하자. 미국 백분위와 한국 백분위를 대응시키는 방식도 살펴보자.
    서비스 모델(unified-pct-v0.2-candidate)은 "3년 안 160 이상 또는 약 시작" 확률만 내고 LDL-C 값은 내지 않는다.
    이 스크립트는 값을 내는 모델이 가능한지 탐색한다. **서비스 모델은 바꾸지 않는다.**

설계
    1. 자료: SWAN V0~V7(지질 검사가 있는 회차). 통합 모델과 같은 홀드아웃 참여자(모델 1·2 합집합)는 뺀다(DR-019).
    2. 쌍: 같은 사람의 출발 방문 s → 이후 방문 t.
       - 출발: 만 42~56세, LDL-C 25 이상 160 미만, 폐경 단계 확인, 지질강하제·호르몬제 미사용 (나이·LDL-C 범위는 v0.2 학습 범위와 같음)
       - 도착: 만 59세 이하(국건영 백분위 표 범위), 지질강하제 시작 전, 호르몬제 미사용. 경과 연수는 회차 번호가 아니라 나이 차이(1~8년)로 잰다.
       - 지질강하제를 시작한 방문부터는 그 사람의 값을 쓰지 않는다(약 효과가 섞임).
    3. 입력: 출발 LDL-C, 검사 당시 나이, 폐경 단계(기준 = 폐경 전), 경과 연수, 그리고 각 입력과 경과 연수의 곱.
    4. 비교 (사람 단위 5겹 교차검증, 한 사람의 쌍은 같은 겹에만):
       - A 지금 값 그대로 / B 한국 백분위 유지 / C SWAN 자기 백분위 유지 (가정만으로 그린 선)
       - D 회귀(LDL-C 원값) / E 회귀(한국 백분위 z, 같은 값 기준 대응) / F 회귀(SWAN 자기 백분위 z, 같은 순위 기준 대응)
       - G 부스팅(원값, 더 유연한 알고리즘의 상한 확인용)
    5. 지표: R², MAE, RMSE, 평균 오차(치우침), 경과 구간별 R², 변화량(도착-출발) R², 오차 분위(개인 범위).
    6. 점검(#172 리뷰): 사람별 가중치(1/쌍 수)를 줘도 결과가 같은지, 개인 범위 폭을 해마다 따로 구할지 1차식으로 구할지.
    7. 점검(2026-12-11): 개인 범위가 출발 LDL-C 구간마다 10명 중 8명을 담는지. 경과 연수만의 1차식은 출발 LDL-C가
       높은 구간에서 좁았다(130 이상 약 70%). 그래서 범위를 **경과 연수와 출발 LDL-C의 1차식**으로 바꿨다(v0.1.1).

주의
    - **교차검증 결과만 있고 독립 검증이 없다.** 채택하면 새 모델이므로 DR-026에 따라 검증 범위를 따로 정해야 한다.
    - 약을 시작한 사람은 그 뒤 값이 빠진다. LDL-C가 많이 오른 사람이 줄어든 자료로 배우므로 예측이 낮게 치우칠 수 있다.
    - 위험이 얼마나 오르는지는 SWAN(미국 여성)에서 배운 것이고, 한국인 추적 자료로 확인하지 못했다.
    - CHARLS는 쓰지 않는다(2026-12-10 멘토링 뒤 결정).
    - 개인 범위는 교차검증 오차로 구한 것이고, 독립 자료로 검증한 개인 예측구간이 아니다.
    - 집계 수치만 출력·저장한다(DR-015·016). 저장 파일에는 계수와 오차 분위만 있다.

실행
    uv run python -m ai_worker.risk_model.ldl_forecast
"""

from __future__ import annotations

import contextlib
import io
import json
import warnings
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression, QuantileRegressor
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model.eda.swan_eda import load_baseline
from ai_worker.risk_model.model2_cohort import read_visit
from ai_worker.risk_model.unified_pct_model import holdout_ids

warnings.filterwarnings("ignore")

ARTIFACTS = Path(__file__).parent / "artifacts"
PCT_FILE = ARTIFACTS / "ldl_pct_by_age_v2.json"
MODEL_OUT = ARTIFACTS / "ldl_forecast_candidate_v0.1.json"
CANDIDATE_VERSION = "ldl-forecast-v0.1.1-candidate"  # v0.1.1: 계수는 v0.1과 같고 개인 범위만 출발 LDL-C에 따라 달라짐

LIPID_VISITS = [1, 3, 4, 5, 6, 7]  # V2는 지질 검사 없음
STAGE = {5: "pre", 4: "early", 3: "late", 1: "post", 2: "post"}
STAGES = ["early", "late", "post"]  # 기준 = 폐경 전
START_AGE = (42, 56)
START_LDL = (25, 160)  # 25 이상 160 미만
END_AGE_MAX = 59
HORIZON = (0.5, 8)
H_BINS = [0, 1.5, 3.5, 5.5, 8]
H_LABELS = ["1년", "2~3년", "4~5년", "6~8년"]
EXPORT_YEARS = range(1, 8)
BAND = (10, 90)  # 개인 범위: 오차의 10~90번째 (10명 중 8명)
N_SPLITS = 5
MIN_WINDOW_N = 100
LDL_BINS = [(25, 100), (100, 130), (130, 145), (145, 160)]  # 범위 포함률을 나눠 보는 출발 LDL-C 구간

FEATURES = ["ldl", "age", "h", *STAGES, "ldl_x_h", "age_x_h", *[f"{s}_x_h" for s in STAGES]]
MODELS = [
    "A 지금 값 그대로",
    "B 한국 백분위 유지",
    "C SWAN 백분위 유지",
    "D 회귀(원값)",
    "E 회귀(한국 백분위 z)",
    "F 회귀(SWAN 백분위 z)",
    "G 부스팅(원값)",
]
BEST = "D 회귀(원값)"

_TAB = json.loads(PCT_FILE.read_text(encoding="utf-8"))
QS = np.array(_TAB["percentiles"], float)  # 2~98

CutsFn = Callable[[float], np.ndarray]


# ---------- 1. 자료 ----------
def load_panel() -> pd.DataFrame:
    """회차별 나이·단계·LDL-C를 긴 형식으로. 약 시작 이후와 호르몬제 사용 방문은 뺀다."""
    with contextlib.redirect_stdout(io.StringIO()):
        b = load_baseline()
    rows = [
        pd.DataFrame(
            {
                "sid": b.index,
                "visit": 0,
                "age": b.AGE0.to_numpy(),
                "status": b.STATUS0.to_numpy(),
                "ldl": b.LDLRESU0.to_numpy(),
                "med": b.med0.to_numpy(),
                "hrt": b.hrt0.to_numpy(),
            }
        )
    ]
    for v in LIPID_VISITS:
        d = read_visit(v)
        rows.append(
            pd.DataFrame(
                {
                    "sid": d.index,
                    "visit": v,
                    "age": d.age0.to_numpy(),
                    "status": d.status.to_numpy(),
                    "ldl": d.ldl.to_numpy(),
                    "med": d.med.to_numpy(),
                    "hrt": d.hrt.to_numpy(),
                }
            )
        )
    p = pd.concat(rows, ignore_index=True).sort_values(["sid", "visit"])
    # 복약·호르몬제 미확인(결측)은 여기서 '아님'으로 둔다. 출발 조건의 엄격한 확인은 하지 않은 탐색이다(한계).
    p["med"] = p.med.fillna(False).astype(bool)
    p["hrt"] = p.hrt.fillna(False).astype(bool)
    p["med_ever"] = p.groupby("sid").med.cummax()
    p["stage"] = p.status.map(STAGE)
    return p[p.ldl.notna() & p.age.notna() & ~p.med_ever & ~p.hrt]


def build_pairs(p: pd.DataFrame) -> pd.DataFrame:
    """출발 방문 → 이후 방문 쌍."""
    s = p[p.age.between(*START_AGE) & (p.ldl >= START_LDL[0]) & (p.ldl < START_LDL[1]) & p.stage.notna()]
    m = s.merge(p[["sid", "visit", "age", "ldl"]], on="sid", suffixes=("", "_t"))
    m = m[(m.visit_t > m.visit) & (m.age_t <= END_AGE_MAX)]
    m["h"] = m.age_t - m.age
    m = m[m.h.between(*HORIZON)]
    for st in STAGES:
        m[st] = (m.stage == st).astype(float)
    return m.reset_index(drop=True)


# ---------- 2. 백분위 표 ----------
def kr_cuts(age: float) -> np.ndarray:
    """국건영 통합 표(v0.2와 같은 표)의 2~98 백분위 경계값."""
    return np.array(_TAB["pooled"][str(int(np.clip(round(age), 40, 59)))], float)


def swan_table(obs: pd.DataFrame) -> dict[int, np.ndarray]:
    """SWAN 자기 분포: 나이 ±2세 창의 2~98 백분위. 창의 표본이 적은 나이는 가까운 나이 표를 쓴다."""
    t: dict[int, np.ndarray | None] = {}
    for a in range(40, 60):
        v = obs.ldl[obs.age.between(a - 2, a + 2)].to_numpy()
        t[a] = np.percentile(v, QS) if len(v) >= MIN_WINDOW_N else None
    for order in (range(40, 60), range(59, 39, -1)):
        last = None
        for a in order:
            if t[a] is None:
                t[a] = last
            last = t[a]
    return {a: v for a, v in t.items() if v is not None}


def to_z(ldl: np.ndarray, age: np.ndarray, cuts: CutsFn) -> np.ndarray:
    pct = [np.interp(v, cuts(a), QS, left=1, right=99) for v, a in zip(ldl, age, strict=True)]
    return norm.ppf(np.clip(pct, 1, 99) / 100)


def from_z(z: np.ndarray, age: np.ndarray, cuts: CutsFn) -> np.ndarray:
    """z를 그 나이의 LDL-C 값으로. 2 미만·98 초과는 끝 구간 기울기로 연장한다."""
    out = np.empty(len(z))
    for i, (v, a) in enumerate(zip(z, age, strict=True)):
        c = cuts(a)
        pct = float(np.clip(norm.cdf(v) * 100, 1, 99))
        if pct < QS[0]:
            out[i] = c[0] - (QS[0] - pct) * (c[1] - c[0])
        elif pct > QS[-1]:
            out[i] = c[-1] + (pct - QS[-1]) * (c[-1] - c[-2])
        else:
            out[i] = np.interp(pct, QS, c)
    return out


# ---------- 3. 모델 ----------
def design(d: pd.DataFrame, x: np.ndarray) -> np.ndarray:
    """x = 출발 LDL-C(원값 또는 z). 열 순서는 FEATURES와 같다."""
    age, h = d.age.to_numpy(float), d.h.to_numpy(float)
    st = [d[s].to_numpy(float) for s in STAGES]
    return np.column_stack([x, age, h, *st, x * h, age * h, *[s * h for s in st]])


def cross_validate(m: pd.DataFrame, obs: pd.DataFrame) -> dict[str, np.ndarray]:
    pred = {n: np.full(len(m), np.nan) for n in MODELS}
    raw = ["ldl", "age", "h", *STAGES]
    for tr, te in GroupKFold(n_splits=N_SPLITS).split(m, groups=m.sid):
        a, b = m.iloc[tr], m.iloc[te]
        sw = swan_table(obs[obs.sid.isin(set(a.sid))])

        def sw_cuts(age: float, table: dict[int, np.ndarray] = sw) -> np.ndarray:
            return table[int(np.clip(round(age), 40, 59))]

        a_ldl, b_ldl = a.ldl.to_numpy(float), b.ldl.to_numpy(float)
        pred["A 지금 값 그대로"][te] = b_ldl
        pred["B 한국 백분위 유지"][te] = from_z(to_z(b_ldl, b.age, kr_cuts), b.age_t, kr_cuts)
        pred["C SWAN 백분위 유지"][te] = from_z(to_z(b_ldl, b.age, sw_cuts), b.age_t, sw_cuts)
        pred["D 회귀(원값)"][te] = LinearRegression().fit(design(a, a_ldl), a.ldl_t).predict(design(b, b_ldl))
        for name, fn in (("E 회귀(한국 백분위 z)", kr_cuts), ("F 회귀(SWAN 백분위 z)", sw_cuts)):
            za, zb = to_z(a_ldl, a.age, fn), to_z(b_ldl, b.age, fn)
            zt = to_z(a.ldl_t.to_numpy(float), a.age_t, fn)
            pred[name][te] = from_z(LinearRegression().fit(design(a, za), zt).predict(design(b, zb)), b.age_t, fn)
        gb = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200, random_state=0)
        pred["G 부스팅(원값)"][te] = gb.fit(a[raw], a.ldl_t).predict(b[raw])
    return pred


# ---------- 4. 보고 ----------
def report(m: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    y, start = m.ldl_t.to_numpy(float), m.ldl.to_numpy(float)
    hb = pd.cut(m.h, H_BINS, labels=H_LABELS)
    print(
        f"=== 1. 쌍 {len(m):,}개, 사람 {m.sid.nunique():,}명, 도착 LDL-C 평균 {y.mean():.1f} (표준편차 {y.std():.1f}) ==="
    )
    print("경과별 쌍 수:", hb.value_counts().sort_index().to_dict())

    print(f"\n=== 2. 사람 단위 {N_SPLITS}겹 교차검증: 실제 LDL-C vs 예측 LDL-C ===")
    print(f"{'모델':<22}{'R²':>7}{'MAE':>7}{'RMSE':>7}{'치우침':>7} | " + "  ".join(f"R² {k}" for k in H_LABELS))
    for n in MODELS:
        p = pred[n]
        by = "  ".join(f"{r2_score(y[hb == k], p[hb == k]):9.3f}" for k in H_LABELS)
        rmse = float(np.sqrt(np.mean((y - p) ** 2)))
        print(f"{n:<22}{r2_score(y, p):7.3f}{np.mean(np.abs(y - p)):7.1f}{rmse:7.1f}{np.mean(p - y):7.1f} | {by}")

    change = {n: round(float(r2_score(y - start, pred[n] - start)), 3) for n in MODELS[3:]}
    print(f"\n=== 3. 변화량(도착-출발) 기준 R² ===\n{change}")

    r = y - pred[BEST]
    lo, hi = np.percentile(r, BAND)
    print(f"\n=== 4. [{BEST}] 개인 오차 ===")
    print("경과별 오차 표준편차:", {k: round(float(r[hb == k].std()), 1) for k in H_LABELS})
    print(f"오차 {BAND[0]}~{BAND[1]}번째: {lo:+.1f} ~ {hi:+.1f}, 실제 포함률 {np.mean((r >= lo) & (r <= hi)):.1%}")

    sd = pd.Series(r).groupby(hb.to_numpy(), observed=True).transform("std").to_numpy()
    p160 = 1 - norm.cdf((START_LDL[1] - pred[BEST]) / sd)
    q = pd.qcut(p160, 5, labels=False, duplicates="drop")
    rows = [
        (round(float(p160[q == k].mean()) * 100, 1), round(float((y[q == k] >= 160).mean()) * 100, 1))
        for k in sorted(set(q))
    ]
    print(f"\n=== 5. 회귀에서 계산한 '160 이상' 확률 5묶음 (예측 %, 실제 %) ===\n{rows}")


def report_by_year(m: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    """경과 연수 하나씩(1~7년) R²·MAE·쌍 수. 예측 기간을 정할 근거 (#178 태은님 리뷰: 해마다 값의 출처)."""
    y = m.ldl_t.to_numpy(float)
    print(f"\n=== 2-1. 경과 연수별 [{BEST}] (교차검증 예측, 그 해 쌍만) ===")
    for yr in range(1, 8):
        k = m.h.to_numpy() == yr
        p = pred[BEST][k]
        print(f"{yr}년: 쌍 {int(k.sum()):,}, R² {r2_score(y[k], p):.3f}, MAE {np.mean(np.abs(y[k] - p)):.1f}")


def report_person_weighted(m: pd.DataFrame, pred: dict[str, np.ndarray]) -> None:
    """방문이 많은 사람이 쌍을 더 많이 낸다(#172 리뷰). 사람마다 가중치 1/쌍 수를 줘도 결과가 같은지 본다."""
    y, start = m.ldl_t.to_numpy(float), m.ldl.to_numpy(float)
    per = m.groupby("sid").size()
    w = 1 / m.groupby("sid").sid.transform("size").to_numpy(float)
    fit_w = np.full(len(m), np.nan)
    for tr, te in GroupKFold(n_splits=N_SPLITS).split(m, groups=m.sid):
        a, b = m.iloc[tr], m.iloc[te]
        lr = LinearRegression().fit(design(a, start[tr]), y[tr], sample_weight=w[tr])
        fit_w[te] = lr.predict(design(b, start[te]))
    print(f"\n=== 5-1. 사람별 가중치(1/쌍 수) 점검 — 사람당 쌍 수 중앙 {per.median():.0f}, 최대 {per.max()} ===")
    for name, p in (("A 지금 값 그대로", pred["A 지금 값 그대로"]), (BEST, pred[BEST]), ("D 가중 적합", fit_w)):
        mae = float(np.average(np.abs(y - p), weights=w))
        print(
            f"{name:<14} R² {r2_score(y, p):.3f} → 사람 가중 R² {r2_score(y, p, sample_weight=w):.3f}, 가중 MAE {mae:.1f}"
        )
    print(f"변화량 R²(가중 적합·가중 평가): {r2_score(y - start, fit_w - start, sample_weight=w):.3f}")


def _band_line(h: np.ndarray, r: np.ndarray, q: int) -> tuple[float, float]:
    """오차의 q번째 분위를 경과 연수의 1차식으로 (분위 회귀). (절편, 기울기)"""
    qr = QuantileRegressor(quantile=q / 100, alpha=0, solver="highs").fit(h.reshape(-1, 1), r)
    return float(qr.intercept_), float(qr.coef_[0])


def _band_plane(h: np.ndarray, ldl: np.ndarray, r: np.ndarray, q: int) -> tuple[float, float, float]:
    """오차의 q번째 분위를 경과 연수와 출발 LDL-C의 1차식으로 (분위 회귀). (절편, 경과 기울기, LDL 기울기)"""
    qr = QuantileRegressor(quantile=q / 100, alpha=0, solver="highs").fit(np.column_stack([h, ldl]), r)
    return float(qr.intercept_), float(qr.coef_[0]), float(qr.coef_[1])


def report_band_by_ldl(m: pd.DataFrame, r: np.ndarray) -> None:
    """개인 범위가 출발 LDL-C 구간마다 10명 중 8명을 담는지 (2026-12-11 점검).

    경과 연수만의 1차식(v0.1)과 경과 연수 + 출발 LDL-C의 1차식(v0.1.1)을 폴드 밖 포함률로 비교한다.
    r은 교차검증(폴드 밖) 오차이고, 폭을 정한 폴드와 포함률을 재는 폴드를 나눈다.
    """
    h, s = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
    in_line, in_plane = np.zeros(len(m), bool), np.zeros(len(m), bool)
    for tr, te in GroupKFold(n_splits=N_SPLITS).split(m, groups=m.sid):
        (a0, a1), (b0, b1) = _band_line(h[tr], r[tr], BAND[0]), _band_line(h[tr], r[tr], BAND[1])
        in_line[te] = (r[te] >= a0 + a1 * h[te]) & (r[te] <= b0 + b1 * h[te])
        lo, hi = _band_plane(h[tr], s[tr], r[tr], BAND[0]), _band_plane(h[tr], s[tr], r[tr], BAND[1])
        in_plane[te] = (r[te] >= lo[0] + lo[1] * h[te] + lo[2] * s[te]) & (
            r[te] <= hi[0] + hi[1] * h[te] + hi[2] * s[te]
        )
    lo, hi = _band_plane(h, s, r, BAND[0]), _band_plane(h, s, r, BAND[1])
    print("\n=== 5-3. 개인 범위: 경과 연수만(v0.1) vs 경과 연수 + 출발 LDL-C(v0.1.1) — 폴드 밖 포함률 ===")
    print(f"아래 {lo[0]:+.2f} {lo[1]:+.3f}×h {lo[2]:+.4f}×LDL, 위 {hi[0]:+.2f} {hi[1]:+.3f}×h {hi[2]:+.4f}×LDL")
    print(f"전체 포함률: 경과만 {in_line.mean():.1%}, 경과+LDL {in_plane.mean():.1%}")
    for yr in (None, 3, 5):
        ky = np.ones(len(m), bool) if yr is None else h == yr
        print(f"[{'전체 경과' if yr is None else f'{yr}년'}]")
        for a, b in LDL_BINS:
            k = ky & (s >= a) & (s < b)
            print(
                f"  출발 LDL-C {a}~{b}: 쌍 {int(k.sum()):,}, 경과만 {in_line[k].mean():.1%}, 경과+LDL {in_plane[k].mean():.1%}"
            )
        for st in ["pre", *STAGES]:
            k = ky & (m.stage == st).to_numpy()
            if k.sum() >= MIN_WINDOW_N:
                print(f"  {st}: 쌍 {int(k.sum()):,}, 경과만 {in_line[k].mean():.1%}, 경과+LDL {in_plane[k].mean():.1%}")


def report_band(m: pd.DataFrame, r: np.ndarray) -> None:
    """범위 폭을 해마다 따로 구할지, 경과 연수의 1차식으로 구할지 (#172 리뷰).

    r은 교차검증(폴드 밖) 오차다. 폭을 정한 폴드와 포함률을 재는 폴드를 나눠 두 방법의 포함률을 비교한다.
    """
    h = np.round(m.h.to_numpy(float))
    in_year, in_line = np.zeros(len(m), bool), np.zeros(len(m), bool)
    for tr, te in GroupKFold(n_splits=N_SPLITS).split(m, groups=m.sid):
        (a0, a1), (b0, b1) = _band_line(h[tr], r[tr], BAND[0]), _band_line(h[tr], r[tr], BAND[1])
        in_line[te] = (r[te] >= a0 + a1 * h[te]) & (r[te] <= b0 + b1 * h[te])
        for yr in np.unique(h):
            lo, hi = np.percentile(r[tr][h[tr] == yr], BAND)
            idx = te[h[te] == yr]
            in_year[idx] = (r[idx] >= lo) & (r[idx] <= hi)
    (a0, a1), (b0, b1) = _band_line(h, r, BAND[0]), _band_line(h, r, BAND[1])
    print("\n=== 5-2. 개인 범위 폭: 해마다 따로 vs 경과 연수 1차식 (교차검증 오차, 폴드 밖 포함률) ===")
    print(f"1차식: 아래 {a0:+.2f} {a1:+.3f}×h, 위 {b0:+.2f} {b1:+.3f}×h")
    print(f"전체 포함률: 해마다 따로 {in_year.mean():.1%}, 1차식 {in_line.mean():.1%}")
    print(f"{'경과':>4}{'쌍':>6}{'따로 아래':>9}{'위':>7}{'1차식 아래':>10}{'위':>7}{'포함률 따로':>10}{'1차식':>8}")
    for yr in EXPORT_YEARS:
        k = h == yr
        lo, hi = np.percentile(r[k], BAND)
        print(
            f"{yr:>4}{int(k.sum()):>6}{lo:>10.1f}{hi:>8.1f}{a0 + a1 * yr:>11.1f}{b0 + b1 * yr:>8.1f}"
            f"{in_year[k].mean():>11.1%}{in_line[k].mean():>9.1%}"
        )


def report_mapping(obs: pd.DataFrame) -> None:
    sw = swan_table(obs)
    print("\n=== 6. 같은 LDL-C 값의 한국·SWAN 백분위 대응 ===")
    for age in (48, 52):
        cells = []
        for v in (120, 140, 160):
            kr = float(np.interp(v, kr_cuts(age), QS, left=1, right=99))
            us = float(np.interp(v, sw[age], QS, left=1, right=99))
            cells.append(f"LDL-C {v}: 한국 {kr:.0f}번째 / SWAN {us:.0f}번째")
        print(f"만 {age}세 — " + " · ".join(cells))


# ---------- 5. 후보 저장 ----------
def export_candidate(m: pd.DataFrame, cv_resid: np.ndarray) -> dict:
    """D 회귀를 학습 쌍 전체(홀드아웃 제외)로 적합해 계수를 저장한다.

    개인 범위는 교차검증(폴드 밖) 오차의 10·90번째를 **경과 연수와 출발 LDL-C의 1차식**(band_plane)으로 구한다(5-3 참고).
    경과 연수만의 1차식(band_line, v0.1)과 해마다 따로 구한 값(empirical_*)은 비교용으로 같이 싣는다.
    독립 자료로 검증한 예측구간이 아니다.
    """
    start = m.ldl.to_numpy(float)
    lr = LinearRegression().fit(design(m, start), m.ldl_t)
    h = np.round(m.h.to_numpy(float))  # SWAN 나이는 정수라 경과도 정수
    (a0, a1), (b0, b1) = _band_line(h, cv_resid, BAND[0]), _band_line(h, cv_resid, BAND[1])
    p_lo, p_hi = _band_plane(h, start, cv_resid, BAND[0]), _band_plane(h, start, cv_resid, BAND[1])
    band = {}
    for yr in EXPORT_YEARS:
        r = cv_resid[h == yr]
        lo, hi = np.percentile(r, BAND)
        band[str(yr)] = {
            "lo": round(a0 + a1 * yr, 1),
            "hi": round(b0 + b1 * yr, 1),
            "empirical_lo": round(float(lo), 1),
            "empirical_hi": round(float(hi), 1),
            "n": int(len(r)),
        }
    out = {
        "version": CANDIDATE_VERSION,
        "status": "탐색 후보 (팀 채택 전, 교차검증만, 독립 검증 없음 — DR-019·026). 서비스 모델 아님",
        "outcome": "출발 검사 후 h년 뒤의 LDL-C 값 (mg/dL, 지질강하제 시작 전)",
        "formula": "예측 LDL-C = intercept + Σ coef[i] × features[i]. 범위 = 예측 + band_plane.lo ~ 예측 + band_plane.hi (각각 intercept + slope_h × 경과 연수 + slope_ldl × 출발 LDL-C)",
        "features": FEATURES,
        "feature_notes": {
            "ldl": "출발 LDL-C (mg/dL, 원값)",
            "age": "LDL-C 검사 당시 만 나이",
            "h": "경과 연수 (학습 1~8, 내보내는 범위 1~7)",
            "early/late/post": "폐경 단계 (기준 = 폐경 전)",
            "*_x_h": "각 입력 × 경과 연수",
        },
        "coef": [round(float(v), 6) for v in lr.coef_],
        "intercept": round(float(lr.intercept_), 6),
        "band_percentiles": list(BAND),
        "band_source": "사람 단위 교차검증(폴드 밖) 오차. 독립 자료로 검증한 개인 예측구간이 아님",
        "band_plane": {
            "note": "화면에 쓰는 범위(v0.1.1). 오차 분위 = intercept + slope_h × 경과 연수 + slope_ldl × 출발 LDL-C (분위 회귀). 출발 LDL-C가 높을수록 넓다",
            "lo": {"intercept": round(p_lo[0], 3), "slope_h": round(p_lo[1], 4), "slope_ldl": round(p_lo[2], 5)},
            "hi": {"intercept": round(p_hi[0], 3), "slope_h": round(p_hi[1], 4), "slope_ldl": round(p_hi[2], 5)},
        },
        "band_line": {
            "note": "비교용(v0.1 범위). 오차 분위 = intercept + slope × 경과 연수 (분위 회귀). band_by_year의 lo·hi는 이 식의 값. 출발 LDL-C 130 이상에서 좁다(포함률 약 70%)",
            "lo": {"intercept": round(a0, 3), "slope": round(a1, 4)},
            "hi": {"intercept": round(b0, 3), "slope": round(b1, 4)},
        },
        "band_by_year": band,
        "applicability": {
            "start_age": list(START_AGE),
            "start_ldl": f"{START_LDL[0]} 이상 {START_LDL[1]} 미만",
            "end_age_max": END_AGE_MAX,
            "years": [min(EXPORT_YEARS), max(EXPORT_YEARS)],
            "excluded": "지질강하제·호르몬제 사용",
        },
        "train": {
            "pairs": len(m),
            "people": int(m.sid.nunique()),
            "source": "SWAN V0~V7",
            "excluded_holdout_ids": "모델 1·2 홀드아웃 합집합",
        },
    }
    MODEL_OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n=== 7. 후보 저장 ({CANDIDATE_VERSION}) ===\n저장: {MODEL_OUT}")
    return out


def forecast(model: dict, age: int, stage: str, ldl: float) -> list[dict[str, float]]:
    """저장한 후보로 한 사람의 예측 곡선. 화면의 예측 선 자리(age, ldl, lo, hi)와 같은 모양."""
    coef, b0 = np.array(model["coef"]), model["intercept"]
    st = [1.0 if stage == s else 0.0 for s in STAGES]
    out = []
    for yr in range(model["applicability"]["years"][0], model["applicability"]["years"][1] + 1):
        if age + yr > model["applicability"]["end_age_max"]:
            break
        x = np.array([ldl, age, yr, *st, ldl * yr, age * yr, *[s * yr for s in st]])
        mid = float(b0 + coef @ x)
        lo, hi = (
            bp["intercept"] + bp["slope_h"] * yr + bp["slope_ldl"] * ldl
            for bp in (model["band_plane"]["lo"], model["band_plane"]["hi"])
        )
        out.append({"age": age + yr, "ldl": round(mid), "lo": round(mid + lo), "hi": round(mid + hi)})
    return out


def main() -> None:
    p = load_panel()
    h1, h2 = holdout_ids()
    p = p[~p.sid.isin(h1 | h2)]
    m = build_pairs(p)
    pred = cross_validate(m, p)
    cv_resid = m.ldl_t.to_numpy(float) - pred[BEST]
    report(m, pred)
    report_by_year(m, pred)
    report_person_weighted(m, pred)
    report_band(m, cv_resid)
    report_band_by_ldl(m, cv_resid)
    report_mapping(p)
    model = export_candidate(m, cv_resid)
    print("\n=== 8. 가상 인물 예시 (만 47세, 이행기 초기, LDL-C 137) ===")
    for row in forecast(model, 47, "early", 137):
        print(row)


if __name__ == "__main__":
    main()
