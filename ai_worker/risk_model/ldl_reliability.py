"""LDL 한 번 측정의 한계 — 반복 측정으로 변별력이 얼마나 오를 수 있나 (탐색, 모델 불변).

질문
    모델·LDL 단독 AUROC가 0.8 언저리에서 더 오르지 않는다(DR-008, 알고리즘·전처리 비교). 이것이
    "한 번 잰 LDL에는 측정·생물학적 흔들림이 섞여 있어서"라면, 같은 사람을 두 번 재서 평균을 내면 올라야 한다.

방법 (SWAN, 두 홀드아웃 합집합 제외 — 모델 선택에 쓰지 않는 기술 분석)
    1. 실제 비교: 모델 1 코호트(V0 출발)에서 V1(약 1년 뒤)까지 약을 먹지 않고 V1 LDL < 160인 사람.
       V1 이후 V3~V5(약 4년) 안의 결과를 V1 한 번 / V0·V1 평균으로 각각 가려내고 AUROC를 비교한다.
       결과는 복합(LDL 160 이상 또는 지질강하제 시작)과 LDL 160 이상만 두 가지.
    2. 모의실험: 관측 LDL = 참값 + 측정 흔들림. V0·V1 상관으로 흔들림 크기를, V1·V5 상관으로 4년 변화를 정한 뒤
       한 번 / 두 번 평균 / 세 번 평균 / 참값(흔들림 0)으로 4년 뒤 LDL 160 이상을 가려낼 때 AUROC를 계산한다.

가정과 한계
    - V0와 V1 사이 1년 동안 참값이 변하지 않는다고 본다. 실제로는 조금 변하므로 흔들림을 약간 크게 잡는다(상한이 약간 낙관적).
    - 이변량 정규, 흔들림은 사람·회차와 무관하게 같은 크기. 결과 판정에 쓰는 4년 뒤 LDL도 흔들림이 있는 관측값이다.
    - 집계 수치만 출력한다(DR-015·016).

실행
    uv run python -m ai_worker.risk_model.ldl_reliability
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ai_worker.risk_model.eda.swan_eda import build_cohort, judgeable, load_baseline, load_followup
from ai_worker.risk_model.unified_pct_model import holdout_ids

SEED = 20261207
N_BOOT = 2000
N_SIM = 400_000
WINDOW_VISITS = (3, 4, 5)


def cohort() -> tuple[pd.DataFrame, pd.DataFrame]:
    with contextlib.redirect_stdout(io.StringIO()):
        base, fu = load_baseline(), load_followup()
        c = build_cohort(base, fu)
        h1, h2 = holdout_ids()
    c = c[~c.index.isin(h1 | h2)]
    v1 = fu[fu.visit == 1].set_index("SWANID")[["ldl", "med"]].rename(columns={"ldl": "ldl1", "med": "med1"})
    c = c.join(v1, how="inner")
    c = c[c.ldl1.notna() & ~c.med1.astype(bool) & (c.ldl1 < 160)].copy()
    c["ldl0"] = c.LDLRESU0
    c["mean01"] = (c.ldl0 + c.ldl1) / 2

    w = fu[fu.visit.isin(WINDOW_VISITS)]
    last = fu[judgeable(fu)].groupby("SWANID").visit.max()
    ev_c = w.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any() or g.med.any()))
    ev_l = w.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any()))
    obs = last.reindex(c.index) >= max(WINDOW_VISITS)
    c["y_comp"] = np.where(ev_c.reindex(c.index).fillna(False), 1.0, np.where(obs, 0.0, np.nan))
    c["y_ldl"] = np.where(ev_l.reindex(c.index).fillna(False), 1.0, np.where(obs, 0.0, np.nan))
    v5 = fu[fu.visit == 5].set_index("SWANID")[["ldl", "med"]].rename(columns={"ldl": "ldl5", "med": "med5"})
    return c.join(v5, how="left"), fu


def paired_boot(y: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    rng = np.random.default_rng(SEED)
    n, diffs = len(y), []
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        if y[i].min() == y[i].max():
            continue
        diffs.append(roc_auc_score(y[i], a[i]) - roc_auc_score(y[i], b[i]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return roc_auc_score(y, a) - roc_auc_score(y, b), float(lo), float(hi)


def simulate(mu1: float, sd1: float, r01: float, mu5: float, sd5: float, r15: float) -> list[tuple[str, float, float]]:
    """관측 X = T + e. var(T) = r01·var(X1). 4년 뒤 X5 = T + Δ + e5 (Δ는 T와 독립)."""
    rng = np.random.default_rng(SEED)
    var_t = r01 * sd1**2
    var_e = (1 - r01) * sd1**2
    # corr(X1, X5) = var_t / (sd1·sd5) 가 되도록 하면 Δ와 T의 공분산이 필요하다. 관측 r15에 맞춰 공분산을 둔다.
    cov_t_d = r15 * sd1 * sd5 - var_t
    var_d = max(sd5**2 - var_e - var_t - 2 * cov_t_d, 1.0)
    t = rng.normal(0, np.sqrt(var_t), N_SIM)
    d = cov_t_d / var_t * t + rng.normal(0, np.sqrt(max(var_d - cov_t_d**2 / var_t, 1.0)), N_SIM)
    noise = lambda: rng.normal(0, np.sqrt(var_e), N_SIM)  # noqa: E731
    x1 = mu1 + t + noise()
    x2 = mu1 + t + noise()
    x3 = mu1 + t + noise()
    t5 = mu5 + t + d
    x5 = t5 + noise()
    keep = x1 < 160
    out = []
    for target_name, target in [("4년 뒤 관측 LDL ≥160", x5), ("4년 뒤 참값 LDL ≥160", t5)]:
        y = (target[keep] >= 160).astype(int)
        for name, score in [
            ("한 번", x1),
            ("두 번 평균", (x1 + x2) / 2),
            ("세 번 평균", (x1 + x2 + x3) / 3),
            ("참값 (흔들림 0)", mu1 + t),
        ]:
            out.append((f"{target_name} · {name}", float(roc_auc_score(y, score[keep])), float(y.mean())))
    return out


def main() -> None:
    warnings.filterwarnings("ignore")
    c, _ = cohort()
    r01 = c.ldl0.corr(c.ldl1)
    sd_within = (c.ldl1 - c.ldl0).std() / np.sqrt(2)
    print(f"=== 1. 1년 간격 반복 측정 (V0·V1, 약 미복용, V1 LDL < 160, n={len(c)}) ===")
    print(f"  V0 평균 {c.ldl0.mean():.1f} (SD {c.ldl0.std():.1f}), V1 평균 {c.ldl1.mean():.1f} (SD {c.ldl1.std():.1f})")
    print(f"  상관 r = {r01:.2f} → 한 번 잰 값의 분산 중 사람 간 차이 비율(신뢰도) ≈ {r01:.2f}")
    print(f"  같은 사람 1년 차이의 SD/√2 ≈ {sd_within:.1f} mg/dL (측정·생물학적 흔들림 + 1년 실제 변화)")
    print(f"  두 번 평균의 신뢰도(스피어만-브라운) ≈ {2 * r01 / (1 + r01):.2f}, 세 번 ≈ {3 * r01 / (1 + 2 * r01):.2f}")

    print("\n=== 2. 실제 비교: V1 이후 V3~V5 결과를 한 번 vs 두 번 평균으로 가려내기 ===")
    print("| 결과 | 인원 | 발생 | V1 한 번 | V0·V1 평균 | 차이 (95%) | 참고: V0 한 번 |")
    print("|---|---|---|---|---|---|---|")
    for name, col in [("복합 (LDL 160 이상 또는 약 시작)", "y_comp"), ("LDL 160 이상만", "y_ldl")]:
        s = c[c[col].notna()]
        y = s[col].to_numpy().astype(int)
        a, m, z = s.ldl1.to_numpy(), s.mean01.to_numpy(), s.ldl0.to_numpy()
        d, lo, hi = paired_boot(y, m, a)
        print(
            f"| {name} | {len(s)} | {int(y.sum())} | {roc_auc_score(y, a):.3f} | {roc_auc_score(y, m):.3f} | "
            f"{d:+.3f} ({lo:+.3f}~{hi:+.3f}) | {roc_auc_score(y, z):.3f} |"
        )

    v5 = c[c.ldl5.notna() & ~c.med5.astype(bool)]
    r15 = v5.ldl1.corr(v5.ldl5)
    print("\n=== 3. 모의실험: 측정 횟수에 따른 4년 뒤 LDL 160 이상 변별력 ===")
    print(
        f"  입력: V1 평균 {c.ldl1.mean():.1f}·SD {c.ldl1.std():.1f}, V0·V1 상관 {r01:.2f}, "
        f"V5 평균 {v5.ldl5.mean():.1f}·SD {v5.ldl5.std():.1f}, V1·V5 상관 {r15:.2f} (n={len(v5)})"
    )
    print("| 대상 · 측정 | AUROC | 발생률 |")
    print("|---|---|---|")
    for name, auc, rate in simulate(c.ldl1.mean(), c.ldl1.std(), r01, v5.ldl5.mean(), v5.ldl5.std(), r15):
        print(f"| {name} | {auc:.3f} | {rate * 100:.1f}% |")


if __name__ == "__main__":
    main()
