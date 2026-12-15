"""최종 설계서 v1.0의 요약 그림을 만든다. 이미 문서에 있는 집계 수치만 옮겨 그린다(원자료 안 씀).

왼쪽: 3년 확률 모델 보정 — 10구간 예측 평균 vs 실제 발생률
    SWAN 교차검증: model_audit/phase7_calibration_curve.csv (P0, S3, LR, calibration=none)
    CHARLS 외부 점검: WELLOOP_CHARLS_외부검증_결과.md 2.1절
오른쪽: LDL-C 평균 흐름 모델 — 3년 범위 포함률 (관측 쌍 기준)
    전체 79.2%: 사전 판정 기준 75~85% (WELLOOP_LDL값예측_홀드아웃검증_결과.md 1절)
    출발 LDL-C 구간별: 참고선 70~90% (같은 문서 3.2절, v0.1.1)
왼쪽 두 점검은 3년 확률 모델 v0.1 기준이다(v0.2는 계수가 같고 백분위 표만 다름). 오른쪽은 ldl-forecast-v0.1.1.

실행: uv run --with matplotlib python -m ai_worker.risk_model.final_summary_figure
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CAL_CSV = ROOT / "docs/planning/model_audit/phase7_calibration_curve.csv"
OUT = ROOT / "docs/planning/figures/ai_final_summary.png"

CHARLS_PRED = [0.4, 1.1, 2.1, 3.5, 5.2, 7.5, 11.4, 17.2, 26.0, 42.7]
CHARLS_OBS = [2.1, 5.7, 10.0, 2.1, 5.7, 6.5, 7.9, 5.0, 9.3, 15.0]
BANDS = ["25~100", "100~130", "130~145", "145~160"]
COVER = [79.1, 80.8, 77.5, 75.2]
PAIRS = [583, 677, 258, 125]
ALL_COVER, ALL_PAIRS = 79.2, 1643

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e5e5e5"


def swan_cv() -> tuple[list[float], list[float]]:
    pred, obs = [], []
    with CAL_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (r["task"], r["inputs"], r["model"], r["calibration"]) == ("P0", "S3", "LR", "none"):
                pred.append(float(r["mean_pred"]) * 100)
                obs.append(float(r["obs_rate"]) * 100)
    return pred, obs


def main() -> None:
    plt.rcParams.update({"font.family": "AppleGothic", "axes.unicode_minus": False, "font.size": 10})
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"width_ratios": [1.1, 1]})

    sp, so = swan_cv()
    a.plot([0, 45], [0, 45], color=MUTED, lw=1, ls="--")
    a.text(33, 36.5, "예측 = 실제", color=MUTED, fontsize=9, rotation=38)
    a.plot(sp, so, color=BLUE, lw=2, marker="o", ms=6, mec="white", mew=1.5)
    a.plot(CHARLS_PRED, CHARLS_OBS, color=ORANGE, lw=2, marker="o", ms=6, mec="white", mew=1.5)
    a.annotate(
        "SWAN 교차검증 (미국)\n예측과 실제가 거의 같음",
        (sp[-1], so[-1]),
        xytext=(17, 31),
        color=INK,
        fontsize=9,
        arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.8},
    )
    a.annotate(
        "CHARLS 외부 점검 (중국)\n상위 10%: 예측 42.7% vs 실제 15.0%",
        (CHARLS_PRED[-1], CHARLS_OBS[-1]),
        xytext=(25, 1.5),
        color=INK,
        fontsize=9,
        ha="left",
        arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.8},
    )
    a.set(xlim=(0, 45), ylim=(0, 45), xlabel="예측 평균 (%)", ylabel="실제 발생률 (%)")
    a.set_title(
        "3년 확률 모델 (v0.1 기준): 같은 연구 안에서는 맞고, 다른 나라에서는 과대예측",
        loc="left",
        fontsize=10.5,
        color=INK,
    )

    xs = [0, 1.4, 2.4, 3.4, 4.4]
    b.axhspan(70, 90, xmin=0.22, xmax=1, color=GRID, zorder=0)
    b.text(4.85, 89.4, "구간별 참고선 70~90%", color=MUTED, fontsize=8.5, va="top", ha="right")
    b.plot([-0.28, 0.28], [75, 75], color=MUTED, lw=1.2)
    b.plot([-0.28, 0.28], [85, 85], color=MUTED, lw=1.2)
    b.text(0, 86, "사전 기준\n75~85%", color=MUTED, fontsize=8.5, ha="center", va="bottom")
    b.axvline(0.7, color=GRID, lw=1)
    b.plot(xs, [ALL_COVER, *COVER], ls="none", marker="o", ms=9, color=BLUE, mec="white", mew=2, zorder=3)
    for xi, c in zip(xs, [ALL_COVER, *COVER], strict=True):
        b.text(xi, c - 2.4, f"{c:.1f}%", ha="center", color=INK, fontsize=9)
    labels = [f"전체\n({ALL_PAIRS}쌍)"] + [f"{band}\n({n}쌍)" for band, n in zip(BANDS, PAIRS, strict=True)]
    b.set_xticks(xs, labels)
    b.set(
        xlim=(-0.6, 4.9), ylim=(60, 92), xlabel="출발 LDL-C (mg/dL)", ylabel="3년 뒤 실제 값이 범위 띠 안에 든 쌍 (%)"
    )
    b.set_title("LDL-C 평균 흐름: 범위 띠 포함률 (SWAN 홀드아웃, 관측 쌍 기준)", loc="left", fontsize=10.5, color=INK)

    for ax in (a, b):
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(MUTED)
        ax.tick_params(colors=MUTED)
        ax.grid(axis="y", color=GRID, lw=0.8, zorder=0)
        ax.set_axisbelow(True)

    fig.text(
        0.01,
        0.01,
        "같은 코호트(SWAN) 안의 점검과 중국 자료 점검이다. 한국 여성으로 검증한 결과는 없다. "
        "출처: 최종 설계서 v1.0 5장",
        color=MUTED,
        fontsize=8.5,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=160, facecolor="white")
    print(OUT)


if __name__ == "__main__":
    main()
