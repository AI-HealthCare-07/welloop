"""LDL-C 값 예측에 "직전 검사 LDL-C 1개"를 더한 후보 (ldl-forecast-v0.2-candidate) — 탐색.

실행: PYTHONPATH=. uv run --group analysis python -m ai_worker.risk_model.ldl_forecast_prev

왜: 2026-12-11 모델 개선 탐색에서 입력을 더해 효과가 있던 것은 직전 검사 LDL-C뿐이었다(중성지방·HDL·체형·혈압·
호르몬·부스팅은 효과 없음). 한 번 잰 LDL-C에는 측정·일상 변동이 섞여 있어(단기 변동 표준편차 약 13.5 mg/dL),
직전 값이 있으면 "평소 수준"을 더 잘 알 수 있다.

무엇을 하나
    1. ldl_forecast와 같은 패널·같은 쌍 규칙. 출발 방문 바로 앞의 지질 검사(약·호르몬제 사용 전)를 "직전 검사"로 붙인다.
       직전 검사가 출발 0.5~3년 전에 있는 쌍만 쓴다.
    2. 같은 쌍·같은 폴드(사람 단위 5겹)에서 기본(v0.1 입력)과 직전 LDL-C 추가를 비교한다.
    3. 개인 범위: 폴드 밖 오차 10·90번째를 경과 연수 + 출발 LDL-C의 1차식으로(v0.1.1과 같은 방식).
    4. 후보 파일 저장. 화면에는 연결하지 않았다.

한계: 사람 단위 교차검증만 했다. 홀드아웃 참여자(모델 1·2 합집합)는 빼고 열어 보지 않았다. 독립 검증 없음.
SWAN 방문 간격(1~2년)의 직전 값이다. 건강검진 간격(2~4년)에서 같은 효과가 나는지는 확인하지 않았다.
"""

import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model.unified_pct_model import holdout_ids

MODEL_OUT = lf.ARTIFACTS / "ldl_forecast_prev_candidate_v0.2.json"
CANDIDATE_VERSION = "ldl-forecast-v0.2-candidate"
PREV_GAP = (0.5, 3)  # 직전 검사는 출발 0.5~3년 전
FEATURES = [*lf.FEATURES, "prev", "prev_x_h"]
YEARS = range(1, 6)
SEED = 20261211
N_BOOT = 1000
RISE = 10
CUT = 160


def add_prev(p: pd.DataFrame) -> pd.DataFrame:
    """방문마다 바로 앞 지질 검사 값과 간격을 붙인다. p는 약·호르몬제 사용 방문을 이미 뺀 패널."""
    p = p.sort_values(["sid", "visit"]).copy()
    g = p.groupby("sid")
    p["prev"], p["prev_gap"] = g.ldl.shift(1), p.age - g.age.shift(1)
    return p


def build(p: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """직전 검사가 있는 쌍. 몇 쌍이 빠지는지도 돌려준다."""
    q = add_prev(p)
    m = lf.build_pairs(q)
    has = m.prev.notna()
    ok = has & m.prev_gap.between(*PREV_GAP)
    n = {"all": len(m), "no_prev": int((~has).sum()), "gap_out": int((has & ~ok).sum()), "used": int(ok.sum())}
    return m[ok].reset_index(drop=True), n


def design(d: pd.DataFrame, prev: bool) -> np.ndarray:
    x = lf.design(d, d.ldl.to_numpy(float))
    if not prev:
        return x
    pv, h = d.prev.to_numpy(float), d.h.to_numpy(float)
    return np.column_stack([x, pv, pv * h])


def cross_validate(m: pd.DataFrame) -> dict[str, np.ndarray]:
    pred = {"base": np.full(len(m), np.nan), "prev": np.full(len(m), np.nan)}
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        a, b = m.iloc[tr], m.iloc[te]
        for name, use in (("base", False), ("prev", True)):
            pred[name][te] = LinearRegression().fit(design(a, use), a.ldl_t).predict(design(b, use))
    return pred


def _auc(flag: np.ndarray, s: np.ndarray) -> float:
    return float(roc_auc_score(flag, s)) if 0 < flag.sum() < len(flag) else float("nan")


def metrics(d: pd.DataFrame, p: np.ndarray) -> dict[str, float]:
    y, s = d.ldl_t.to_numpy(float), d.ldl.to_numpy(float)
    return {
        "r2": float(r2_score(y, p)),
        "change_r2": float(r2_score(y - s, p - s)),
        "mae": float(np.mean(np.abs(y - p))),
        "auc_rise": _auc((y - s) >= RISE, p - s),
        "auc_160": _auc(y >= CUT, p),
    }


def boot_gain(d: pd.DataFrame, p0: np.ndarray, p1: np.ndarray) -> tuple[float, float, float]:
    """MAE 개선(기본 − 직전 추가)과 95% 구간. 사람 단위 부트스트랩."""
    y = d.ldl_t.to_numpy(float)
    e = np.abs(y - p0) - np.abs(y - p1)
    grp = pd.Series(e).groupby(d.sid.to_numpy())
    tot, cnt = grp.sum().to_numpy(), grp.count().to_numpy()
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, len(tot), (N_BOOT, len(tot)))
    bs = tot[pick].sum(axis=1) / cnt[pick].sum(axis=1)
    return float(e.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def report(m: pd.DataFrame, pred: dict[str, np.ndarray], n: dict[str, int]) -> None:
    hr = np.round(m.h.to_numpy(float))
    print("=== 1. 대상 ===")
    print(
        f"전체 쌍 {n['all']:,} → 직전 검사 없음 {n['no_prev']:,}, 간격 {PREV_GAP[0]}~{PREV_GAP[1]}년 밖 {n['gap_out']:,} 제외 → {n['used']:,}쌍, {m.sid.nunique():,}명"
    )
    g = m.drop_duplicates(["sid", "visit"]).prev_gap
    print(f"직전 검사 간격(출발 방문 기준): 중앙 {g.median():.1f}년, 1.5년 이하 {np.mean(g <= 1.5):.0%}")
    print(
        f"출발 값과 직전 값의 상관 {np.corrcoef(m.ldl, m.prev)[0, 1]:.2f}, 차이 표준편차 {np.std(m.ldl - m.prev):.1f} mg/dL"
    )

    print("\n=== 2. 같은 쌍·같은 폴드 비교 (기본 → 직전 LDL-C 추가) ===")
    for yr in YEARS:
        k = hr == yr
        a, b = metrics(m[k], pred["base"][k]), metrics(m[k], pred["prev"][k])
        gain, lo, hi = boot_gain(m[k], pred["base"][k], pred["prev"][k])
        print(
            f"{yr}년 (쌍 {int(k.sum()):,}): R² {a['r2']:.3f} → {b['r2']:.3f}, 변화량 R² {a['change_r2']:.3f} → {b['change_r2']:.3f}, "
            f"MAE {a['mae']:.1f} → {b['mae']:.1f} (개선 {gain:+.2f}, 95% {lo:+.2f} ~ {hi:+.2f}), "
            f"{RISE}↑ AUROC {a['auc_rise']:.3f} → {b['auc_rise']:.3f}, {CUT}↑ AUROC {a['auc_160']:.3f} → {b['auc_160']:.3f}"
        )
    k3 = hr == 3
    print("[3년, 폐경 단계별 MAE]")
    for st in ["pre", *lf.STAGES]:
        k = k3 & (m.stage == st).to_numpy()
        if k.sum() >= lf.MIN_WINDOW_N:
            y = m.ldl_t.to_numpy(float)[k]
            print(
                f"  {st}: 쌍 {int(k.sum()):,}, {np.mean(np.abs(y - pred['base'][k])):.1f} → {np.mean(np.abs(y - pred['prev'][k])):.1f}"
            )
    print("[3년, 출발 값과 직전 값의 차이별 MAE — 직전 값이 언제 도움이 되나]")
    d = np.abs(m.ldl - m.prev).to_numpy()
    y = m.ldl_t.to_numpy(float)
    for a_, b_ in ((0, 10), (10, 20), (20, 400)):
        k = k3 & (d >= a_) & (d < b_)
        print(
            f"  차이 {a_}~{b_ if b_ < 400 else ''}: 쌍 {int(k.sum()):,}, {np.mean(np.abs(y[k] - pred['base'][k])):.1f} → {np.mean(np.abs(y[k] - pred['prev'][k])):.1f}"
        )


def report_band(m: pd.DataFrame, r: np.ndarray) -> None:
    """개인 범위 포함률(폴드 밖)과 폭. v0.1.1과 같은 식(경과 연수 + 출발 LDL-C)."""
    h, s = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
    inside = np.zeros(len(m), bool)
    for tr, te in GroupKFold(n_splits=lf.N_SPLITS).split(m, groups=m.sid):
        lo, hi = (lf._band_plane(h[tr], s[tr], r[tr], q) for q in lf.BAND)
        inside[te] = (r[te] >= lo[0] + lo[1] * h[te] + lo[2] * s[te]) & (r[te] <= hi[0] + hi[1] * h[te] + hi[2] * s[te])
    lo, hi = (lf._band_plane(h, s, r, q) for q in lf.BAND)
    print("\n=== 3. 개인 범위 (직전 LDL-C 추가 모델, 폴드 밖 포함률) ===")
    print(
        f"아래 {lo[0]:+.2f} {lo[1]:+.3f}×h {lo[2]:+.4f}×LDL, 위 {hi[0]:+.2f} {hi[1]:+.3f}×h {hi[2]:+.4f}×LDL. 전체 포함률 {inside.mean():.1%}"
    )
    for a, b in lf.LDL_BINS:
        k = (h == 3) & (s >= a) & (s < b)
        mid = (a + b) / 2
        w = (hi[0] + hi[1] * 3 + hi[2] * mid) - (lo[0] + lo[1] * 3 + lo[2] * mid)
        print(f"  3년, 출발 LDL-C {a}~{b}: 쌍 {int(k.sum()):,}, 포함률 {inside[k].mean():.1%}, 범위 폭 {w:.1f}")


def export_candidate(m: pd.DataFrame, cv_resid: np.ndarray) -> dict:
    """전체 쌍으로 적합한 계수와 개인 범위를 저장한다. 집계 수치만 들어간다."""
    fit = LinearRegression().fit(design(m, True), m.ldl_t)
    h, s = np.round(m.h.to_numpy(float)), m.ldl.to_numpy(float)
    lo, hi = (lf._band_plane(h, s, cv_resid, q) for q in lf.BAND)
    model = {
        "version": CANDIDATE_VERSION,
        "status": "탐색 후보. 서비스·화면에 쓰지 않는다. 사람 단위 교차검증만 했고 독립 검증이 없다",
        "formula": "예측 LDL-C = intercept + Σ coef[i] × features[i]. 범위 = 예측 + band_plane.lo ~ 예측 + band_plane.hi",
        "features": FEATURES,
        "coef": [round(float(c), 6) for c in fit.coef_],
        "intercept": round(float(fit.intercept_), 4),
        "band_percentiles": list(lf.BAND),
        "band_plane": {
            "lo": {"intercept": round(lo[0], 3), "slope_h": round(lo[1], 4), "slope_ldl": round(lo[2], 5)},
            "hi": {"intercept": round(hi[0], 3), "slope_h": round(hi[1], 4), "slope_ldl": round(hi[2], 5)},
        },
        "applicability": {
            "start_age": list(lf.START_AGE),
            "start_ldl": list(lf.START_LDL),
            "end_age_max": lf.END_AGE_MAX,
            "years": [1, 7],
            "prev": f"출발 검사 {PREV_GAP[0]}~{PREV_GAP[1]}년 전의 LDL-C (약·호르몬제 사용 전). 없으면 v0.1.1을 쓴다",
        },
        "train": {"pairs": len(m), "people": int(m.sid.nunique()), "excluded_holdout_ids": "모델 1·2 홀드아웃 합집합"},
    }
    MODEL_OUT.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    return model


def forecast(model: dict, age: int, stage: str, ldl: float, prev: float) -> list[dict[str, float]]:
    """1~7년 뒤 예측과 범위. ldl_forecast.forecast와 같은 모양."""
    st = [1.0 if stage == s else 0.0 for s in lf.STAGES]
    out = []
    for yr in range(model["applicability"]["years"][0], model["applicability"]["years"][1] + 1):
        if age + yr > model["applicability"]["end_age_max"]:
            break
        x = [ldl, age, yr, *st, ldl * yr, age * yr, *[v * yr for v in st], prev, prev * yr]
        mid = model["intercept"] + sum(c * v for c, v in zip(model["coef"], x, strict=True))
        lo, hi = (
            b["intercept"] + b["slope_h"] * yr + b["slope_ldl"] * ldl
            for b in (model["band_plane"]["lo"], model["band_plane"]["hi"])
        )
        out.append({"age": age + yr, "ldl": round(mid), "lo": round(mid + lo), "hi": round(mid + hi)})
    return out


def main() -> None:
    p = lf.load_panel()
    h1, h2 = holdout_ids()
    m, n = build(p[~p.sid.isin(h1 | h2)])
    pred = cross_validate(m)
    report(m, pred, n)
    report_band(m, m.ldl_t.to_numpy(float) - pred["prev"])
    model = export_candidate(m, m.ldl_t.to_numpy(float) - pred["prev"])
    c = dict(zip(FEATURES, model["coef"], strict=True))
    print(f"\n=== 4. 후보 저장 ({CANDIDATE_VERSION}) ===")
    print(
        f"3년 뒤 예측에서 출발 값의 무게 {c['ldl'] + 3 * c['ldl_x_h']:.2f}, 직전 값의 무게 {c['prev'] + 3 * c['prev_x_h']:.2f}"
    )
    v01 = json.loads(lf.MODEL_OUT.read_text(encoding="utf-8"))
    print("가상 인물 (만 47세, 이행기 초기, 이번 LDL-C 137) — 3년 뒤 예측과 범위")
    print(f"  직전 값 없음(v0.1.1): {lf.forecast(v01, 47, 'early', 137)[2]}")
    for pv in (117, 137, 157):
        print(f"  직전 값 {pv}: {forecast(model, 47, 'early', 137, pv)[2]}")


if __name__ == "__main__":
    main()
