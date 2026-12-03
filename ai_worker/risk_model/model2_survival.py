"""모델 2 선택 편향 완화 — 탈락을 버리지 않고 발생률을 다시 추정한다 (탐색, 모델 불변).

배경
    모델 2 코호트는 '발생 없음'을 3년 뒤까지 관찰된 사람에게만 인정한다. 지질 검사가 V7에서 끝나므로
    늦게 출발한 미발생자는 빠지고 발생자만 남는다(모델 고도화 탐색 결과 5절).

방법
    1. 생존분석(Kaplan-Meier): 3년을 못 채운 사람을 버리지 않고 "관찰된 기간까지는 발생하지 않았다"는
       정보로 쓴다. 조건을 통과한 출발자 전원으로 3년 누적 발생률을 추정한다.
    2. 절편 보정: 현재 모델의 순서(계수)는 그대로 두고 예측 수준만 1의 발생률에 맞춘다.
       V4 이하 출발자(편중이 작은 집단)에서 예측 평균과 실제 발생률이 맞는지 본다.
    3. 발생 정의 변경의 영향 (PR #87 리뷰): 마지막 지질 검사 뒤의 약 복용 시작을 발생으로 셀 때와 안 셀 때를
       같은 사람들에서 비교하고, 현재 라벨과 몇 명이 달라지는지 센다.
    4. 중도절단 가정 점검 (PR #87 리뷰): 3년 전에 관찰이 끝난 미발생자와 3년 이상 관찰된 사람의 출발 시점 특성 비교.
    5. 절편 보정의 독립성 (PR #87 리뷰): 2는 목표 발생률을 정할 때 쓴 사람과 평가한 사람이 겹친다.
       교차 적합으로 평가 대상 폴드를 목표 발생률·절편 계산에서 빼고 다시 본다.

가정
    탈락(검사 종료로 관찰이 끊김)이 그 사람의 발생 위험과 무관하다. 여기서 탈락의 대부분은
    조사 일정(V7에서 지질 검사 종료) 때문이라 이 가정은 무리가 작다. 다만 중도 이탈자에게는 성립하지 않을 수 있다.

주의
    - 모델 2 홀드아웃 137명은 어떤 계산에도 넣지 않는다 (DR-019).
    - 발생 시점은 발생이 확인된 방문 시점으로 본다(방문 사이 언제 발생했는지는 알 수 없다).
    - 관찰은 마지막 지질 검사 방문에서 끝낸다. 그 뒤 방문의 약 복용 시작은 세지 않는다(현재 라벨 규칙은 센다).
    - 모델은 바꾸지 않는다. 채택하려면 새 검증 자료가 필요하다 (DR-026).
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.model2_survival
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import load_baseline
from ai_worker.risk_model.lag_validation import make_model
from ai_worker.risk_model.model2_cohort import LATE_PERI, POST, followup, index_cohort
from ai_worker.risk_model.model2_model import FINAL, SPLIT_SEED, WINDOW, build

N_BOOT = 2000
BOOT_SEED = 20261203
EARLY = 4


def starters() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """조건을 통과한 출발자 전원(라벨 부여 전)과 학습 세트·홀드아웃."""
    with contextlib.redirect_stdout(io.StringIO()):
        d, visits = build()
        late = index_cohort(visits, LATE_PERI, "이행기 후기")
        post = index_cohort(visits, POST, "폐경 후")
        base = load_baseline()
    both = pd.concat([late, post]).reset_index().sort_values(["SWANID", "visit"])
    s = both.drop_duplicates("SWANID", keep="first").set_index("SWANID")
    hist = pd.concat(visits).reset_index()[["SWANID", "visit", "ldl", "med"]]
    v0 = pd.DataFrame({"SWANID": base.index, "visit": 0, "ldl": base.LDLRESU0.to_numpy(), "med": base.med0.to_numpy()})
    hist = pd.concat([v0, hist], ignore_index=True).join(s.visit.rename("start"), on="SWANID", how="inner")
    before = hist[hist.visit < hist.start]
    bad = before[(before.ldl >= 160) | (before.med == True)].SWANID.unique()  # noqa: E712
    s = s[~s.index.isin(bad)]
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    return s[~s.index.isin(hold.index)], train, hold


def times(s: pd.DataFrame, fu: pd.DataFrame, after_lipid: bool = False) -> pd.DataFrame:
    """사람마다 (관찰 기간, 발생 여부). 출발 뒤 지질 검사 방문이 없으면 뺀다."""
    by_id = {sid: g for sid, g in fu.groupby("SWANID")}
    rows = {}
    for sid, row in s.iterrows():
        g = by_id.get(sid)
        if g is None:
            continue
        g = g[g.age > row.age0 + 0.25].sort_values("age")
        lipid = g[g.ldl.notna()]
        if lipid.empty:
            continue
        # 관찰 종료 = 마지막 지질 검사 방문. 그 뒤(V8 이후)에는 약 복용 '예'만 기록에 남고
        # '발생 없음'은 확인할 수 없으므로, 그 뒤의 약 복용 시작은 발생으로 세지 않는다.
        # (세면 발생만 보이고 미발생은 안 보여 발생률이 부풀려진다)
        end = lipid.age.iloc[-1]
        if after_lipid:  # 비교용: 마지막 지질 검사 뒤 약 복용 시작도 발생으로 세고, 미발생은 마지막 판정 방문까지 관찰
            end = g.age.iloc[-1]
        pos = g[((g.ldl >= 160) | g.med) & (g.age <= end)]
        if len(pos):
            rows[sid] = (pos.age.iloc[0] - row.age0, True)
        else:
            rows[sid] = (end - row.age0, False)
    return pd.DataFrame.from_dict(rows, orient="index", columns=["t", "event"]).join(s.visit)


def km(t: np.ndarray, e: np.ndarray, at: float) -> float:
    """Kaplan-Meier 누적 발생률 (at 시점까지)."""
    surv = 1.0
    for u in np.unique(t[e & (t <= at)]):
        surv *= 1 - (e & (t == u)).sum() / (t >= u).sum()
    return 1 - surv


def km_ci(d: pd.DataFrame, at: float) -> str:
    t, e = d.t.to_numpy(), d.event.to_numpy()
    rng = np.random.default_rng(BOOT_SEED)
    boots = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(t), len(t))
        boots.append(km(t[idx], e[idx], at))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return f"{km(t, e, at) * 100:.1f}% ({lo * 100:.1f}~{hi * 100:.1f})"


def definition_effect(s: pd.DataFrame, fu: pd.DataFrame, d: pd.DataFrame, train: pd.DataFrame) -> None:
    """3. 마지막 지질 검사 뒤의 약 복용 시작을 발생으로 셀 때와 안 셀 때."""
    d_all = times(s, fu, after_lipid=True).reindex(d.index)
    within = lambda x: x.event & (x.t <= WINDOW)  # noqa: E731
    changed = within(d_all) & ~within(d)
    print(f"\n3. 발생 정의 변경의 영향 (같은 {len(d)}명)")
    print("| 규칙 | 3년 안 발생 | 3년 누적 발생률 (95% 구간) |")
    print("|---|---|---|")
    print(f"| 마지막 지질 검사까지만 관찰 (분석 규칙) | {int(within(d).sum())}건 | {km_ci(d, WINDOW)} |")
    print(
        f"| 그 뒤 약 복용 시작도 발생으로 셈 (현재 라벨 규칙에 가까움) | {int(within(d_all).sum())}건 | {km_ci(d_all, WINDOW)} |"
    )
    print(f"  분석 규칙에서 발생이 아니게 된 사람: {int(changed.sum())}명 (모두 마지막 지질 검사 뒤 약 복용 시작)")
    tr = d.index.isin(train.index)
    lab = train.y.reindex(d.index[tr]).astype(bool).to_numpy()
    new = within(d)[tr].to_numpy()
    print(
        f"  학습 세트 {int(tr.sum())}명 중 현재 라벨과 3년 발생 여부가 다른 사람: {int((lab != new).sum())}명 "
        f"(현재 발생 → 분석 규칙 미발생 {int((lab & ~new).sum())}명, 반대 {int((~lab & new).sum())}명)"
    )


def censoring_check(s: pd.DataFrame, d: pd.DataFrame) -> None:
    """4. 3년 전에 관찰이 끝난 미발생자와 3년 이상 관찰된 사람의 출발 시점 특성."""
    base_ldl = s.ldl.reindex(d.index)
    cens = ~d.event & (d.t < WINDOW)
    full = d.t >= WINDOW
    print("\n4. 중도절단 가정 점검 — 3년 전에 관찰이 끝난 미발생자 vs 3년 이상 관찰된 사람")
    print("| 집단 | 인원 | 출발 나이 | 출발 LDL | V5 이상 출발 |")
    print("|---|---|---|---|---|")
    for name, m in (("3년 전 관찰 종료 (미발생)", cens), ("3년 이상 관찰", full)):
        print(
            f"| {name} | {int(m.sum())} | {s.age0.reindex(d.index)[m].mean():.1f}세 | {base_ldl[m].mean():.0f} | {(d.visit[m] > EARLY).mean() * 100:.0f}% |"
        )


def crossfit(d, train, x, y, logit, p, q, e, act) -> None:  # noqa: PLR0913
    """5. 평가 폴드를 목표 발생률·절편 계산에서 빼고 절편 보정을 다시 본다."""
    cf = np.zeros(len(y))
    ids = train.index.to_numpy()
    for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=2026).split(x, y):
        rest = d[~d.index.isin(ids[test_idx])]
        tgt = km(rest.t.to_numpy(), rest.event.to_numpy(), WINDOW)
        lo2, hi2 = -5.0, 5.0
        for _ in range(60):
            mid = (lo2 + hi2) / 2
            if (1 / (1 + np.exp(-(logit[fit_idx] + mid)))).mean() > tgt:
                hi2 = mid
            else:
                lo2 = mid
        cf[test_idx] = 1 / (1 + np.exp(-(logit[test_idx] + (lo2 + hi2) / 2)))
    print("\n5. 절편 보정의 독립성 — 교차 적합 (평가 폴드를 목표 발생률·절편 계산에서 뺌)")
    print("| 예측 | V4 이하 출발자 예측 평균 | 실제 발생률 | 차이 |")
    print("|---|---|---|---|")
    for name, v in (("현재 모델", p), ("절편 보정 (같은 자료로 정하고 평가)", q), ("절편 보정 (교차 적합)", cf)):
        print(f"| {name} | {v[e].mean() * 100:.1f}% | {act:.1f}% | {v[e].mean() * 100 - act:+.1f}%p |")
    print("  주의: 교차 적합도 같은 SWAN 코호트 안의 다른 사람이다. 새 자료로 확인한 것이 아니다.")


def main() -> None:
    warnings.filterwarnings("ignore")
    s, train, hold = starters()
    fu = followup()
    d = times(s, fu)
    y = train.y.to_numpy().astype(int)
    print(
        f"=== 모델 2 — 조건을 통과한 출발자 {len(s)}명 (홀드아웃 {len(hold)}명 제외), 출발 뒤 지질 검사가 있는 사람 {len(d)}명 ==="
    )
    in_train = d.index.isin(train.index)
    print(
        f"  이 중 현재 학습 세트 {int(in_train.sum())}명, 3년 판정 근거가 없어 빠졌던 사람 {int((~in_train).sum())}명"
    )
    out = d[~in_train]
    print(
        f"  빠졌던 사람: 관찰 기간 중앙값 {out.t.median():.1f}년, 관찰 중 발생 {int(out.event.sum())}건, 출발 회차 V{EARLY + 1} 이상 {int((out.visit > EARLY).sum())}명"
    )

    print(f"\n1. {int(WINDOW)}년 누적 발생률")
    print("| 방법 | 대상 | 인원 | 발생률 (95% 구간) |")
    print("|---|---|---|---|")
    print(f"| 현재 방식 (3년 관찰된 사람만) | 학습 세트 | {len(train)} | {y.mean() * 100:.1f}% |")
    early = train[train.visit <= EARLY]
    print(f"| 현재 방식, V{EARLY} 이하 출발자만 | 학습 세트 | {len(early)} | {early.y.mean() * 100:.1f}% |")
    print(f"| 생존분석 (탈락 포함) | 출발자 전원 | {len(d)} | {km_ci(d, WINDOW)} |")
    for name, m in ((f"V{EARLY} 이하 출발", d.visit <= EARLY), (f"V{EARLY + 1} 이상 출발", d.visit > EARLY)):
        print(f"| 생존분석 (탈락 포함) | {name} | {int(m.sum())} | {km_ci(d[m], WINDOW)} |")

    target = km(d.t.to_numpy(), d.event.to_numpy(), WINDOW)
    x = train[FINAL].to_numpy(dtype=float)
    p = np.zeros(len(y))
    for seed in range(10):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y):
            p[test_idx] += make_model().fit(x[fit_idx], y[fit_idx]).predict_proba(x[test_idx])[:, 1]
    p /= 10
    logit = np.log(p / (1 - p))
    lo, hi = -5.0, 5.0
    for _ in range(60):  # 예측 평균이 목표 발생률이 되도록 절편 이동량을 찾는다
        mid = (lo + hi) / 2
        if (1 / (1 + np.exp(-(logit + mid)))).mean() > target:
            hi = mid
        else:
            lo = mid
    q = 1 / (1 + np.exp(-(logit + (lo + hi) / 2)))
    e = (train.visit <= EARLY).to_numpy()
    print(
        f"\n2. 절편 보정 (순서는 그대로, 예측 수준만 생존분석 발생률 {target * 100:.1f}%에 맞춤) — 학습 세트 교차검증 예측"
    )
    print("| 예측 | 전체 예측 평균 | V4 이하 출발자 예측 평균 | V4 이하 실제 발생률 | 차이 |")
    print("|---|---|---|---|---|")
    act = y[e].mean() * 100
    for name, v in (("현재 모델", p), ("절편 보정 후", q)):
        print(
            f"| {name} | {v.mean() * 100:.1f}% | {v[e].mean() * 100:.1f}% | {act:.1f}% | {v[e].mean() * 100 - act:+.1f}%p |"
        )

    definition_effect(s, fu, d, train)
    censoring_check(s, d)
    crossfit(d, train, x, y, logit, p, q, e, act)


if __name__ == "__main__":
    main()
