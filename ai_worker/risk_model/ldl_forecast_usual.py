"""LDL-C 값 예측 — 이전 검사 LDL-C 평균 + 검진 결과지 값으로 "몇 년 뒤 평소 LDL-C"를 맞히는 후보 (ldl-forecast-v0.3-candidate) — 탐색.

실행: PYTHONPATH=. uv run --group analysis python -m ai_worker.risk_model.ldl_forecast_usual

왜
    2026-12-17 멘토링: 3년 뒤 수준 R²(0.51)는 괜찮지만 변화량 R²(0.07)가 낮다. 목표 0.3.
    2026-12-18 탐색(개인 스크립트)에서 확인한 것:
    - 결과지 값(HDL·중성지방·공복혈당·BMI)이나 "최근 체중 변화" 질문, 생활 문진은 단독으로 변화량 R²를 거의 못 올린다(+0.01 이하).
    - 이전 검사 LDL-C가 있으면 크게 오른다. 한 번 잰 LDL-C에 섞인 측정·일상 변동을 이전 값으로 걸러 "평소 수준"을 알 수 있기 때문이다.
    - 맞히는 대상을 "도착 시점 한 번 측정값"에서 "도착 무렵 평소 LDL-C(가까운 측정 2회 이상 평균)"로 바꾸면 더 오른다.
      도착 쪽의 측정 흔들림은 어떤 입력으로도 맞힐 수 없는 부분이라서다.

무엇을 하나
    1. 쌍: ldl_forecast.build_pairs와 같은 규칙(출발 42~56세, LDL-C 25~159, 도착 59세 이하, 약·호르몬제 사용 전).
    2. 이전 검사: 출발 0.5~6년 전 지질 검사(약·호르몬제 사용 전) 중 가장 최근 3개까지의 LDL-C 평균. 1개 이상 있는 쌍만.
       건강검진 간격(1~2년)으로 2~3장의 결과지를 올린 사용자를 흉내 낸다.
    3. 목표: 도착 방문 나이 ±1.5년 안(출발 뒤)의 LDL-C 측정 2개 이상 평균 = "평소 LDL-C". 2개 미만인 쌍은 학습·평가에서 뺀다.
    4. 모델(선형 회귀, 모든 입력에 경과 연수 곱을 함께 넣음). 같은 쌍·같은 폴드에서 비교한다:
       - v0.1 입력만 (목표가 한 번 측정값 / 평소값 두 가지)
       - lite 입력·한 번 측정 목표: 목표 변경 효과와 입력 추가 효과를 나눠 보기 위한 비교 (2026-12-18 #237 리뷰)
       - prior: v0.1 입력 + 이전 LDL-C 평균
       - lite: prior + BMI (키·체중으로 계산, 앱이 이미 받는 값) ← 저장하는 후보
       - full: lite + HDL + 중성지방(로그) + 공복혈당(로그) (결과지 값을 더 받으면 나아지는지 확인용)
    5. 지표(사람 단위 5겹, 폴드 밖): 변화량 R²(목표 − 출발 값), 수준 R², MAE. 한 번 측정값 기준 점수도 함께 낸다.
       "평소 LDL-C 추정값 간 변화량"(출발도 평소값 = 이전 + 이번 평균으로 놓은 변화) R²도 낸다. 오른 몫이 측정 흔들림 보정인지 보려는 것이다.
    6. 개인 범위: 폴드 밖 오차 10·90번째를 경과 연수 + 출발 LDL-C의 1차식으로(v0.1.1과 같은 방식).
       평소값 기준 범위와 한 번 측정값 기준 범위를 따로 저장한다(화면에 검사 점을 찍으면 점은 한 번 측정값이라 더 넓은 범위가 맞다).
    7. 후보 파일 저장(v0.3). 화면·서버에는 연결하지 않았다.
    8. v0.3.1(2026-12-21): prior 입력만 쓴 판(BMI 제외)을 따로 저장한다. 앱에 쌓인 이전 검사 기록으로 그래프를 그리는 방식을
       검토하려고 만들었고, 팀 논의(#262)로 화면·서버에는 연결하지 않고 연구 기록으로만 둔다. 결과 문서 7절.

한계
    - 사람 단위 교차검증만 했다. 홀드아웃 참여자(모델 1·2 합집합)는 빼고 열어 보지 않았다. 홀드아웃은 이미 한 번 써서(DR-019) 독립 검증이 없다(DR-026).
    - 평소값 목표는 도착 무렵 측정이 2개 이상인 사람만 쓸 수 있어, 방문을 꾸준히 한 사람 쪽으로 치우칠 수 있다.
    - 목표를 바꾼 것이라 "3년 뒤 검사에서 나올 값"을 맞히는 점수가 아니다. 한 번 측정값 기준 점수를 함께 보고해야 한다.
    - SWAN(미국 여성)의 방문 간격이다. 한국 건강검진 간격(1~2년, 지질은 4년마다인 경우도 있음)에서 같은 효과가 나는지 확인하지 않았다.
    - 생활 기록(운동·식단·체중)은 입력이 아니다(DR-031).
    - 집계 수치만 출력·저장한다(DR-015·016).
"""

from __future__ import annotations

import contextlib
import io
import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model.eda.swan_eda import clean as clean0
from ai_worker.risk_model.eda.swan_eda import sav_path
from ai_worker.risk_model.feature_candidates import extra
from ai_worker.risk_model.model2_cohort import clean, visit_file
from ai_worker.risk_model.unified_pct_model import holdout_ids

MODEL_OUT = lf.ARTIFACTS / "ldl_forecast_usual_candidate_v0.3.json"
CANDIDATE_VERSION = "ldl-forecast-v0.3-candidate"
PRIOR_GAP = (0.5, 6)  # 이전 검사는 출발 0.5~6년 전
PRIOR_MAX = 3  # 가장 최근 3개까지
USUAL_WINDOW = 1.5  # 도착 나이 ±1.5년
USUAL_MIN = 2  # 평소값은 측정 2개 이상
CHECKUP = ["bmi", "hdl", "tg", "glucose"]  # tg·glucose는 로그
VARIANTS = {"prior": ["prior"], "lite": ["prior", "bmi"], "full": ["prior", *CHECKUP]}
EXPORT = "lite"  # full은 lite보다 나아지지 않아(3년 변화량 R² 차이 95% -0.004~+0.004) 저장하지 않는다
# BMI를 뺀 판(2026-12-21, 화면에 쓰려고 검토했으나 #262 논의로 연구 기록만): 이전 LDL-C 평균만 더한 판. BMI는 뺀다. 체중은 사용자가 바꿀 수 있는 값이라 선이 움직이면
# 생활습관 효과처럼 읽힐 수 있고(DR-031·SR-028~029), 더해도 거의 나아지지 않는다(lite − prior 3년 변화량 R² 95% -0.001~+0.024).
SCREEN = "prior"
SCREEN_OUT = lf.ARTIFACTS / "ldl_forecast_prior_candidate_v0.3.1.json"
SCREEN_VERSION = "ldl-forecast-v0.3.1-candidate"
YEARS = range(1, 6)
SEED = 20261218
N_BOOT = 500


# ---------- 1. 자료 ----------
def add_prior(p: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """출발 방문마다 이전 검사 LDL-C 평균·개수. p는 약·호르몬제 사용 방문을 이미 뺀 패널."""
    s = m[["sid", "visit", "age"]].drop_duplicates()
    q = s.merge(p[["sid", "age", "ldl"]].rename(columns={"age": "age_p", "ldl": "ldl_p"}), on="sid")
    q = q[(q.age - q.age_p).between(*PRIOR_GAP)].sort_values("age_p")
    q = q.groupby(["sid", "visit"]).tail(PRIOR_MAX)
    g = q.groupby(["sid", "visit"]).ldl_p.agg(prior="mean", prior_n="size").reset_index()
    return m.merge(g, on=["sid", "visit"], how="left")


def add_usual(p: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """도착 나이 ±1.5년 안(출발 뒤) 측정 평균 = 평소 LDL-C."""
    t = m[["sid", "visit", "visit_t", "age_t"]].merge(
        p[["sid", "visit", "age", "ldl"]].rename(columns={"visit": "v2", "age": "a2", "ldl": "l2"}), on="sid"
    )
    t = t[(t.v2 > t.visit) & ((t.a2 - t.age_t).abs() <= USUAL_WINDOW)]
    u = t.groupby(["sid", "visit", "visit_t"]).l2.agg(usual_t="mean", usual_n="size").reset_index()
    return m.merge(u, on=["sid", "visit", "visit_t"], how="left")


def add_checkup(m: pd.DataFrame) -> pd.DataFrame:
    """출발 방문의 결과지 값(BMI·HDL·중성지방·공복혈당)."""
    parts = []
    with contextlib.redirect_stdout(io.StringIO()):
        for v in sorted(m.visit.unique()):
            path = sav_path(0) if v == 0 else visit_file(int(v))
            d = extra(int(v), path, clean0 if v == 0 else clean)[CHECKUP].copy()
            d["sid"], d["visit"] = d.index, v
            parts.append(d.reset_index(drop=True))
    x = m.merge(pd.concat(parts, ignore_index=True), on=["sid", "visit"], how="left")
    x["tg"] = np.log(x.tg.clip(lower=20))
    x["glucose"] = np.log(x.glucose.clip(lower=40))
    return x


def build(p: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    m = lf.build_pairs(p)
    n = {"all": len(m)}
    m = add_prior(p, m)
    n["no_prior"] = int(m.prior.isna().sum())
    m = add_usual(p, m)
    n["no_usual"] = int((m.prior.notna() & (m.usual_n.fillna(0) < USUAL_MIN)).sum())
    m = m[m.prior.notna() & (m.usual_n >= USUAL_MIN)]
    m = add_checkup(m)
    n["no_checkup"] = int(m[CHECKUP].isna().any(axis=1).sum())
    m = m.dropna(subset=CHECKUP).reset_index(drop=True)
    n["used"] = len(m)
    # "평소 LDL-C 추정값 간 변화량"의 출발점: 이전 평균과 이번 값을 개수로 가중한 평균
    m["usual0"] = (m.prior * m.prior_n + m.ldl) / (m.prior_n + 1)
    return m, n


# ---------- 2. 모델 ----------
def design(d: pd.DataFrame, extra_cols: list[str]) -> np.ndarray:
    x = lf.design(d, d.ldl.to_numpy(float))
    if not extra_cols:
        return x
    h = d.h.to_numpy(float)
    e = [d[c].to_numpy(float) for c in extra_cols]
    return np.column_stack([x, *e, *[v * h for v in e]])


def features(extra_cols: list[str]) -> list[str]:
    return [*lf.FEATURES, *extra_cols, *[f"{c}_x_h" for c in extra_cols]]


RUNS = {  # 이름: (추가 입력, 목표)
    "v0.1 입력·한 번 측정 목표": ([], "ldl_t"),
    "v0.1 입력·평소값 목표": ([], "usual_t"),
    "lite 입력·한 번 측정 목표": (VARIANTS["lite"], "ldl_t"),
    "prior": (VARIANTS["prior"], "usual_t"),
    "lite": (VARIANTS["lite"], "usual_t"),
    "full": (VARIANTS["full"], "usual_t"),
}


def cross_validate(m: pd.DataFrame) -> dict[str, np.ndarray]:
    pred = {k: np.full(len(m), np.nan) for k in RUNS}
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        a, b = m.iloc[tr], m.iloc[te]
        for k, (cols, tgt) in RUNS.items():
            pred[k][te] = LinearRegression().fit(design(a, cols), a[tgt]).predict(design(b, cols))
    return pred


# ---------- 3. 보고 ----------
def scores(d: pd.DataFrame, p: np.ndarray) -> dict[str, float]:
    s, u, y, u0 = (d[c].to_numpy(float) for c in ("ldl", "usual_t", "ldl_t", "usual0"))
    return {
        "chg_usual": float(r2_score(u - s, p - s)),
        "chg_single": float(r2_score(y - s, p - s)),
        "true_chg": float(r2_score(u - u0, p - u0)),
        "r2_usual": float(r2_score(u, p)),
        "mae_usual": float(np.mean(np.abs(u - p))),
        "mae_single": float(np.mean(np.abs(y - p))),
    }


def boot_gain(d: pd.DataFrame, p0: np.ndarray, p1: np.ndarray, target: str) -> tuple[float, float]:
    """변화량 R² 차이(p1 − p0)의 95% 구간. 사람 단위 부트스트랩."""
    s, y = d.ldl.to_numpy(float), d[target].to_numpy(float)
    sid = d.sid.to_numpy()
    idx = pd.Series(np.arange(len(d))).groupby(sid).apply(np.array).to_list()
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(N_BOOT):
        ii = np.concatenate([idx[i] for i in rng.integers(0, len(idx), len(idx))])
        out.append(r2_score(y[ii] - s[ii], p1[ii] - s[ii]) - r2_score(y[ii] - s[ii], p0[ii] - s[ii]))
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))


def report(m: pd.DataFrame, pred: dict[str, np.ndarray], n: dict[str, int]) -> dict:
    hr = np.round(m.h.to_numpy(float))
    print("=== 1. 대상 ===")
    print(
        f"전체 쌍 {n['all']:,} → 이전 검사 없음 {n['no_prior']:,}, 도착 무렵 측정 {USUAL_MIN}개 미만 {n['no_usual']:,}, "
        f"결과지 값 결측 {n['no_checkup']:,} 제외 → {n['used']:,}쌍, {m.sid.nunique():,}명"
    )
    print("이전 검사 개수별 쌍:", m.prior_n.value_counts().sort_index().to_dict())
    k3 = hr == 3
    print(
        f"3년 쌍 {int(k3.sum()):,}: 한 번 측정 변화 SD {np.std((m.ldl_t - m.ldl)[k3]):.1f}, 평소값 변화 SD {np.std((m.usual_t - m.ldl)[k3]):.1f}, "
        f"평소 추정값 간 변화 SD {np.std((m.usual_t - m.usual0)[k3]):.1f}"
    )

    print("\n=== 2. 같은 쌍·같은 폴드 비교 (폴드 밖) ===")
    head = "| 모델 | 구간 | 변화량 R² (평소값) | 변화량 R² (한 번 측정) | 평소 추정값 간 변화량 R² | 수준 R² (평소값) | MAE 평소값 | MAE 한 번 측정 |"
    print(head + "\n|---|---|---|---|---|---|---|---|")
    summary = {}
    for k in RUNS:
        for lab, mask in (("전체", np.ones(len(m), bool)), ("3년", k3)):
            s = scores(m[mask], pred[k][mask])
            summary[(k, lab)] = s
            print(
                f"| {k} | {lab} | {s['chg_usual']:.3f} | {s['chg_single']:.3f} | {s['true_chg']:.3f} | {s['r2_usual']:.3f} | {s['mae_usual']:.1f} | {s['mae_single']:.1f} |"
            )
    base, full = pred["v0.1 입력·한 번 측정 목표"], pred[EXPORT]
    for tgt, nm in (("usual_t", "평소값"), ("ldl_t", "한 번 측정")):
        lo, hi = boot_gain(m[k3], base[k3], full[k3], tgt)
        print(f"3년 변화량 R² 차이 {EXPORT} − v0.1 ({nm} 기준) 95%: {lo:+.3f} ~ {hi:+.3f}")
    for a, b in (("prior", "lite"), ("lite", "full")):
        lo, hi = boot_gain(m[k3], pred[a][k3], pred[b][k3], "usual_t")
        print(f"3년 변화량 R² 차이 {b} − {a} (평소값 기준) 95%: {lo:+.3f} ~ {hi:+.3f}")

    print(f"\n[경과 연수별, {EXPORT}: 변화량 R² 평소값 / 한 번 측정, 쌍 수]")
    for yr in YEARS:
        k = hr == yr
        s = scores(m[k], full[k])
        print(f"  {yr}년: {s['chg_usual']:.3f} / {s['chg_single']:.3f} (쌍 {int(k.sum()):,})")
    print(f"[3년, 이전 검사 개수별, {EXPORT}: 변화량 R² 평소값 / 한 번 측정]")
    for c in range(1, PRIOR_MAX + 1):
        k = k3 & (m.prior_n == c).to_numpy()
        if k.sum() >= lf.MIN_WINDOW_N:
            s = scores(m[k], full[k])
            print(f"  {c}개: {s['chg_usual']:.3f} / {s['chg_single']:.3f} (쌍 {int(k.sum()):,})")
    return summary


def band_cv(m: pd.DataFrame, r: np.ndarray) -> tuple[np.ndarray, tuple, tuple]:
    """폴드 밖 포함 여부와 전체로 적합한 범위 평면."""
    h, s = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
    inside = np.zeros(len(m), bool)
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        lo, hi = (lf._band_plane(h[tr], s[tr], r[tr], q) for q in lf.BAND)
        inside[te] = (r[te] >= lo[0] + lo[1] * h[te] + lo[2] * s[te]) & (r[te] <= hi[0] + hi[1] * h[te] + hi[2] * s[te])
    lo, hi = (lf._band_plane(h, s, r, q) for q in lf.BAND)
    return inside, lo, hi


def report_band(m: pd.DataFrame, p: np.ndarray, name: str) -> dict[str, tuple]:
    print(f"\n=== 3. 개인 범위 ({name}, 오차 {lf.BAND[0]}~{lf.BAND[1]}번째, 폴드 밖 포함률) ===")
    h, s = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
    out = {}
    for tgt, nm in (("usual_t", "평소값"), ("ldl_t", "한 번 측정")):
        inside, lo, hi = band_cv(m, m[tgt].to_numpy(float) - p)
        out[tgt] = (lo, hi)
        w3 = (hi[0] + hi[1] * 3 + hi[2] * 130) - (lo[0] + lo[1] * 3 + lo[2] * 130)
        print(f"[{nm} 기준] 전체 포함률 {inside.mean():.1%}, 3년·출발 130일 때 폭 {w3:.1f}")
        for a, b in lf.LDL_BINS:
            k = (h == 3) & (s >= a) & (s < b)
            ka = (s >= a) & (s < b)
            print(
                f"  출발 {a}~{b}: 3년 쌍 {int(k.sum()):,} 포함률 {inside[k].mean():.1%}, 모든 경과 쌍 {int(ka.sum()):,} 포함률 {inside[ka].mean():.1%}"
            )
    return out


# ---------- 4. 저장 ----------
def _plane(b: tuple) -> dict[str, float]:
    return {"intercept": round(b[0], 3), "slope_h": round(b[1], 4), "slope_ldl": round(b[2], 5)}


def export_candidate(
    m: pd.DataFrame, band: dict[str, tuple], summary: dict, variant: str = EXPORT, version: str = CANDIDATE_VERSION
) -> dict:
    """전체 쌍으로 적합한 계수와 개인 범위를 저장한다. 집계 수치만 들어간다."""
    cols = VARIANTS[variant]
    screen = variant == SCREEN
    fit = LinearRegression().fit(design(m, cols), m.usual_t)
    s3, b3 = summary[(variant, "3년")], summary[("v0.1 입력·한 번 측정 목표", "3년")]
    keys = ("chg_usual", "chg_single", "true_chg", "r2_usual", "mae_usual", "mae_single")
    model = {
        "version": version,
        "status": "탐색 후보(BMI를 뺀 판). 서비스·화면에 쓰지 않는다(#262 팀 논의). 사람 단위 교차검증만 했고 독립 검증이 없다"
        if screen
        else "탐색 후보. 서비스·화면에 쓰지 않는다. 사람 단위 교차검증만 했고 독립 검증이 없다",
        "target": f"도착 나이 ±{USUAL_WINDOW}년 안 LDL-C 측정 {USUAL_MIN}개 이상의 평균(평소 LDL-C). 한 번 측정값이 아니다",
        "formula": "예측 평소 LDL-C = intercept + Σ coef[i] × features[i]. 범위 = 예측 + band.lo ~ 예측 + band.hi "
        "(band = intercept + slope_h × 경과 연수 + slope_ldl × 이번 LDL-C)",
        "inputs": cols,
        "inputs_note": "prior = 이전 검사 LDL-C 평균(가장 최근 3개까지)"
        + (", bmi = 이번 검사 때 체중(kg) ÷ 키(m)²" if "bmi" in cols else ""),
        "features": features(cols),
        "coef": [round(float(c), 6) for c in fit.coef_],
        "intercept": round(float(fit.intercept_), 4),
        "band_percentiles": list(lf.BAND),
        "band_usual": {"lo": _plane(band["usual_t"][0]), "hi": _plane(band["usual_t"][1])},
        "band_single": {"lo": _plane(band["ldl_t"][0]), "hi": _plane(band["ldl_t"][1])},
        "band_note": "band_usual은 평소값 기준, band_single은 한 번 측정값 기준(화면에 검사 점을 찍을 때)",
        "cv_3y": {"candidate": {k: round(s3[k], 3) for k in keys}, "v0.1_inputs": {k: round(b3[k], 3) for k in keys}},
        "fallback": "이전 검사가 없으면 ldl-forecast-v0.1.1-candidate를 쓴다",
        "applicability": {
            "start_age": list(lf.START_AGE),
            "start_ldl": list(lf.START_LDL),
            "end_age_max": lf.END_AGE_MAX,
            "years": [1, 7],
            "prior": f"출발 검사 {PRIOR_GAP[0]}~{PRIOR_GAP[1]}년 전 LDL-C (약·호르몬제 사용 전), 가장 최근 {PRIOR_MAX}개까지 평균",
            **(
                {"bmi_range_p1_p99": [round(float(v), 1) for v in np.percentile(m.bmi, [1, 99])]}
                if "bmi" in cols
                else {}
            ),
            # 이전 평균이 이번 값과 너무 다르면(학습 자료의 1~99번째 밖) 이 모델을 쓰지 않는 규칙을 검토할 때 쓴 범위
            **(
                {"prior_minus_ldl_p1_p99": [round(float(v)) for v in np.percentile(m.prior - m.ldl, [1, 99])]}
                if screen
                else {}
            ),
        },
        "train": {
            "pairs": len(m),
            "people": int(m.sid.nunique()),
            "excluded_holdout_ids": "모델 1·2 홀드아웃 합집합",
        },
    }
    out = SCREEN_OUT if screen else MODEL_OUT
    out.write_text(json.dumps(model, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return model


def forecast(
    model: dict, age: int, stage: str, ldl: float, prior: float, bmi: float | None = None, band: str = "band_usual"
) -> list[dict[str, float]]:
    """1~7년 뒤 평소 LDL-C 예측과 범위. ldl_forecast.forecast와 같은 모양. bmi는 모델 입력에 있을 때만 쓴다."""
    v = model
    st = [1.0 if stage == s else 0.0 for s in lf.STAGES]
    e = [float(prior), *([float(bmi)] if "bmi" in model["inputs"] else [])]  # type: ignore[arg-type]
    out = []
    for yr in range(model["applicability"]["years"][0], model["applicability"]["years"][1] + 1):
        if age + yr > model["applicability"]["end_age_max"]:
            break
        x = [ldl, age, yr, *st, ldl * yr, age * yr, *[s * yr for s in st], *e, *[c * yr for c in e]]
        mid = v["intercept"] + sum(c * xv for c, xv in zip(v["coef"], x, strict=True))
        lo, hi = (b["intercept"] + b["slope_h"] * yr + b["slope_ldl"] * ldl for b in (v[band]["lo"], v[band]["hi"]))
        out.append({"age": age + yr, "ldl": round(mid), "lo": round(mid + lo), "hi": round(mid + hi)})
    return out


def main() -> None:
    p = lf.load_panel()
    h1, h2 = holdout_ids()
    m, n = build(p[~p.sid.isin(h1 | h2)])
    pred = cross_validate(m)
    summary = report(m, pred, n)
    band = report_band(m, pred[EXPORT], EXPORT)
    model = export_candidate(m, band, summary)
    print(f"\n=== 4. 후보 저장 ({CANDIDATE_VERSION}) → {MODEL_OUT.name} ===")
    v01 = json.loads(lf.MODEL_OUT.read_text(encoding="utf-8"))
    print("가상 인물 (만 47세, 이행기 초기, 이번 LDL-C 137, BMI 23) — 3년 뒤")
    print(f"  이전 검사 없음(v0.1.1, 한 번 측정 기준): {lf.forecast(v01, 47, 'early', 137)[2]}")
    for pv in (117, 137, 157):
        print(
            f"  이전 평균 {pv}: 평소값 {forecast(model, 47, 'early', 137, pv, 23)[2]}, "
            f"한 번 측정 범위 {forecast(model, 47, 'early', 137, pv, 23, 'band_single')[2]}"
        )

    band_s = report_band(m, pred[SCREEN], SCREEN)
    screen = export_candidate(m, band_s, summary, SCREEN, SCREEN_VERSION)
    print(f"\n=== 5. BMI를 뺀 판 저장 ({SCREEN_VERSION}, BMI 제외) → {SCREEN_OUT.name} ===")
    for pv in (117, 137, 157):
        print(f"  이전 평균 {pv}: 한 번 측정 범위 {forecast(screen, 47, 'early', 137, pv, band='band_single')[2]}")
    k3 = np.round(m.h.to_numpy(float)) == 3
    for c in range(1, PRIOR_MAX + 1):
        k = k3 & (m.prior_n == c).to_numpy()
        s = scores(m[k], pred[SCREEN][k])
        print(
            f"  [3년, 이전 검사 {c}개] 변화량 R² 평소값 {s['chg_usual']:.3f} / 한 번 측정 {s['chg_single']:.3f} (쌍 {int(k.sum()):,})"
        )


if __name__ == "__main__":
    main()
