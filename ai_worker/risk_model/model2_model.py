"""모델 2(이행기 후기·폐경 후) 학습 세트 분석 — 설계 v0.7.

설계 v0.3의 제안을 따른다.
    - 출발점: 이행기 후기 또는 폐경 후에 처음 들어선 방문(그 시점 LDL 측정, LDL<160, 지질강하제·호르몬제 미사용,
      자궁절제 없음 확인). 두 단계에 모두 해당하면 이른 출발점 하나만 쓴다 (v0.3 3.4절 ①).
    - 출발점 **이전** 방문(V0 포함)에서 LDL 160 이상이었거나 지질강하제 복용이 확인된 사람은 뺀다.
      이행기 후기 진입 때 고LDL로 빠진 사람이 폐경 후에 LDL이 내려가 '신규 발생 위험군'으로 다시 들어오는 것을 막기 위함
      (PR #61 리뷰 4번).
    - 결과: 출발점 이후 실제 경과 3년 안의 LDL 160 이상 또는 지질강하제 시작 (v0.3 2.3절, 모델 2는 3년 창).
      음성은 3년 끝까지 관찰된 사람만 쓴다 (모델 1과 같은 규칙).
    - 변수: **최종 6개(FINAL)** — 나이·허리둘레·안면홍조·야간 발한·수축기 혈압·LDL (흡연 제외 v0.3 3.3절,
      폐경 후 여부는 교차검증에서 기여가 없어 제외 v0.7 3장). 7변수(폐경 후 여부 포함)는 v0.3 설계안으로 비교에만 쓴다.

분석
    1. 코호트 규모·나이 범위·출발점 회차
    2. 모델 2 전용 홀드아웃 분리 (30%, 층화). **홀드아웃은 평가하지 않는다** — 평가 기준을 먼저 정한다
    3. 학습 세트 교차검증: 7변수 / +흡연 8변수 / 단계 변수 제외 6변수 / LDL 단독
    4. 모델 1(C3, V0 학습)을 모델 2 학습 세트에 그대로 적용했을 때 — 모델 2가 따로 필요한지
    5. 단계 진입 '전' LDL을 넣으면 어떻게 되는지 — 적용 조건(진입 후 검사한 LDL만) 근거
    6. 홀드아웃 평가 기준의 근거 — 학습 세트 교차검증 예측으로 152명 규모의 AUROC·ECE 변동을 모의한다
       (홀드아웃은 쓰지 않는다)
    7. 모델 1과의 참여자 중복, 이행기 후기 출발자의 폐경 후 전환

주의
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - V3 이후 흡연은 '지난 방문 이후 규칙적 흡연'(SMOKERE)뿐이라 모델 1의 '현재 흡연'과 정의가 다르다.
    - 모델 1 홀드아웃 참여자도 후속 방문에서 모델 2 코호트에 들어갈 수 있다(같은 사람, 다른 시점·과제).

실행
    uv run python -m ai_worker.risk_model.model2_model
"""

from __future__ import annotations

import contextlib
import io

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import build_cohort, load_baseline, load_followup
from ai_worker.risk_model.eda.swan_eda import label as label_m1
from ai_worker.risk_model.lag_validation import FEATURES as C3
from ai_worker.risk_model.lag_validation import ece10, load_train, make_model, paired_bootstrap
from ai_worker.risk_model.model2_cohort import LATE_PERI, POST, clean, followup, index_cohort, read_visit, visit_file

SPLIT_SEED = 20261201
M1_SPLIT_SEED = 20261125  # 모델 1 홀드아웃 분할 시드
SIM_SEED = 20261201
N_SIM = 5000
WINDOW = 3.0
REPEATS = 20
M2 = ["AGE0", "WAIST0", "post", "HOTFLAS0", "NITESWE0", "sbp", "LDLRESU0"]
FINAL = [c for c in M2 if c != "post"]  # 6변수 (최종 제안)
VARIANTS = {
    "7변수 (v0.3 설계안, 비교 기준)": M2,
    "8변수 (+흡연 SMOKERE)": [*M2, "smoke_re"],
    "6변수 (최종, FINAL)": FINAL,
    "LDL 단독": ["LDLRESU0"],
}


def visit_inputs(v: int) -> pd.DataFrame:
    path = visit_file(v)
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    names = ["WAIST", "HOTFLAS", "NITESWE", "SYSBP1", "SYSBP2", "SMOKERE"]
    cols = [f"{n}{v}" for n in names if f"{n}{v}" in meta.column_names]
    raw, _ = pyreadstat.read_sav(path, usecols=["SWANID", *cols])
    raw = raw.set_index("SWANID")
    get = lambda n: clean(raw[f"{n}{v}"]) if f"{n}{v}" in raw else pd.Series(np.nan, index=raw.index)  # noqa: E731
    return pd.DataFrame(
        {
            "WAIST0": get("WAIST"),
            "HOTFLAS0": get("HOTFLAS"),
            "NITESWE0": get("NITESWE"),
            "sbp": pd.concat([get("SYSBP1"), get("SYSBP2")], axis=1).mean(axis=1),
            "smoke_re": (get("SMOKERE") == 2).astype(float).where(get("SMOKERE").notna()),
        }
    )


def label(cohort: pd.DataFrame, fu: pd.DataFrame) -> pd.Series:
    """3년 창 발생 여부. 판정 근거가 없으면 결측 (model2_cohort.outcome과 같은 규칙, 사람별로)."""
    by_id = {sid: g for sid, g in fu.groupby("SWANID")}
    out = {}
    for sid, row in cohort.iterrows():
        g = by_id.get(sid)
        if g is None:
            continue
        g = g[g.age > row.age0 + 0.25]
        inside = g[(g.age - row.age0) <= WINDOW]
        if g.empty or inside.empty:
            continue
        pos = bool((inside.ldl >= 160).any() or inside.med.any())
        if pos or (g.age.max() - row.age0) >= WINDOW:
            out[sid] = pos
    return pd.Series(out, dtype=bool)


def build() -> tuple[pd.DataFrame, list[pd.DataFrame]]:
    visits = [df for v in range(1, 11) if (df := read_visit(v)) is not None]
    with contextlib.redirect_stdout(io.StringIO()):
        late = index_cohort(visits, LATE_PERI, "이행기 후기").assign(post=0.0)
        post = index_cohort(visits, POST, "폐경 후").assign(post=1.0)
    both = pd.concat([late, post]).reset_index().sort_values(["SWANID", "visit"])
    d = both.drop_duplicates("SWANID", keep="first").set_index("SWANID")
    # 출발점 이전 고LDL·지질강하제 이력 (V0 포함)
    hist = pd.concat(visits).reset_index()[["SWANID", "visit", "ldl", "med"]]
    with contextlib.redirect_stdout(io.StringIO()):
        base = load_baseline()
    v0 = pd.DataFrame({"SWANID": base.index, "visit": 0, "ldl": base.LDLRESU0.to_numpy(), "med": base.med0.to_numpy()})
    hist = pd.concat([v0, hist], ignore_index=True)
    hist = hist.join(d.visit.rename("start"), on="SWANID", how="inner")
    before = hist[hist.visit < hist.start]
    bad = before[(before.ldl >= 160) | (before.med == True)].SWANID.unique()  # noqa: E712
    d["prior_bad"] = d.index.isin(bad)
    inputs = pd.concat([visit_inputs(v).reindex(d.index[d.visit == v]) for v in sorted(d.visit.unique())])
    d = d.join(inputs)
    d["AGE0"], d["LDLRESU0"] = d.age0, d.ldl
    d["y"] = label(d, followup())
    d = d[d.y.notna()].assign(y=lambda x: x.y.astype(bool))
    print(f"출발점 이전 고LDL·지질강하제 이력으로 제외: {int(d.prior_bad.sum())}명 (3년 창 판정 가능자 중)")
    return d[~d.prior_bad], visits


def oof(train: pd.DataFrame, cols: list[str]) -> np.ndarray:
    y = train.y.to_numpy()
    total = np.zeros(len(train))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(train, y):
            m = make_model().fit(train.iloc[fit_idx][cols].to_numpy(), y[fit_idx])
            total[test_idx] += m.predict_proba(train.iloc[test_idx][cols].to_numpy())[:, 1]
    return total / REPEATS


def cohort_report(d: pd.DataFrame, train: pd.DataFrame, hold: pd.DataFrame) -> None:
    print("=== 1. 모델 2 코호트 (3년 창, 이른 출발점 하나) ===")
    for name, m in [("이행기 후기 출발", d.post == 0), ("폐경 후 출발", d.post == 1), ("전체", d.post.notna())]:
        s = d[m]
        print(f"  {name}: n={len(s)}, 발생 {int(s.y.sum())}건 ({s.y.mean() * 100:.1f}%)")
    q = d.AGE0.quantile([0.01, 0.5, 0.99])
    print(
        f"  나이 최소 {d.AGE0.min():.0f}, 1% {q[0.01]:.0f}, 중앙 {q[0.5]:.0f}, 99% {q[0.99]:.0f}, 최대 {d.AGE0.max():.0f}"
    )
    print(f"  출발점 회차 {d.visit.value_counts().sort_index().to_dict()}")
    print(f"  8개 입력 결측이 하나라도 있는 사람 {int(d[[*M2, 'smoke_re']].isna().any(axis=1).sum())}명")
    print("\n=== 2. 모델 2 홀드아웃 분리 (평가하지 않음) ===")
    print(f"  학습 n={len(train)} (발생 {int(train.y.sum())}), 홀드아웃 n={len(hold)} (발생 {int(hold.y.sum())})")
    print("  학습 세트 입력 범위 (최소 / 1% / 중앙 / 99% / 최대)")
    for col, name in [("AGE0", "나이"), ("WAIST0", "허리둘레"), ("sbp", "수축기 혈압"), ("LDLRESU0", "LDL")]:
        v = train[col].dropna()
        q = v.quantile([0.01, 0.5, 0.99])
        print(f"    {name}: n={len(v)}, {v.min():.0f} / {q[0.01]:.0f} / {q[0.5]:.0f} / {q[0.99]:.0f} / {v.max():.0f}")


def cv_report(train: pd.DataFrame) -> np.ndarray:
    y = train.y.to_numpy()
    print("\n=== 3. 학습 세트 교차검증 (5겹 × 20회) ===")
    preds = {name: oof(train, cols) for name, cols in VARIANTS.items()}
    ref = preds["7변수 (v0.3 설계안, 비교 기준)"]
    final = preds["6변수 (최종, FINAL)"]
    for name, p in preds.items():
        line = f"  {name:22s} AUROC {roc_auc_score(y, p):.3f}, AUPRC {average_precision_score(y, p):.3f}, ECE {ece10(y, p):.1f}%"
        if name != "7변수 (v0.3 설계안, 비교 기준)":
            d_auc, d_ece = paired_bootstrap(y, ref, p)
            line += f" | 기준 대비 AUROC {d_auc}, ECE(%p) {d_ece}"
        print(line)
    d_auc, d_ece = paired_bootstrap(y, final, preds["LDL 단독"])
    print(f"  LDL 단독 − 6변수(최종): AUROC {d_auc}, ECE(%p) {d_ece}")
    bands = pd.cut(train.AGE0, [0, 49, 52, 55, 99], labels=["~49", "50-52", "53-55", "56~"])
    for b in bands.cat.categories:
        m = (bands == b).to_numpy()
        if m.sum():
            print(
                f"    {b}세 n={m.sum()}, 발생 {int(y[m].sum())}건, 실제 {y[m].mean() * 100:.1f}%, 6변수 예측 {final[m].mean() * 100:.1f}%"
            )
    return final


def model1_transfer(train: pd.DataFrame) -> None:
    """모델 1(5년)을 모델 2 학습 세트(3년)에 그대로 적용. peri=0, 흡연은 SMOKERE로 대신한다."""
    y = train.y.to_numpy()
    with contextlib.redirect_stdout(io.StringIO()):
        m1_train = load_train()
    c3 = make_model().fit(m1_train[C3], m1_train.y)
    x = train.assign(peri=0.0, smoke_now=train.smoke_re)[C3]
    p = c3.predict_proba(x)[:, 1]
    print("\n=== 4. 모델 1(C3)을 모델 2 학습 세트에 그대로 적용 ===")
    print(
        f"  AUROC {roc_auc_score(y, p):.3f}, 예측 평균(5년 확률) {p.mean() * 100:.1f}% vs 실제(3년) {y.mean() * 100:.1f}%"
    )


def pre_entry_ldl(train: pd.DataFrame, visits: list[pd.DataFrame]) -> None:
    """출발점 LDL 대신 단계 진입 '전' 가장 최근 LDL(2년 이내)을 넣으면."""
    hist = pd.concat(visits).reset_index()[["SWANID", "visit", "age0", "ldl"]].dropna()
    rows = []
    for sid, r in train.iterrows():
        h = hist[(hist.SWANID == sid) & (hist.visit < r.visit) & (r.AGE0 - hist.age0 <= 2.0)]
        if len(h):
            last = h.sort_values("visit").iloc[-1]
            rows.append((sid, last.ldl, r.AGE0 - last.age0))
    pre = pd.Series({sid: ldl for sid, ldl, _ in rows})
    # SWAN 나이는 정수(만 나이)라 나이 차는 0·1·2 중 하나다
    gap = pd.Series({sid: g for sid, _, g in rows})
    sub = train.loc[pre.index]
    y = sub.y.to_numpy()
    model = make_model().fit(train[FINAL], train.y)
    p_idx = model.predict_proba(sub[FINAL])[:, 1]
    p_pre = model.predict_proba(sub[FINAL].assign(LDLRESU0=pre.to_numpy()))[:, 1]
    diff = sub.LDLRESU0.to_numpy() - pre.to_numpy()
    print("\n=== 5. 단계 진입 전 LDL을 넣으면 (학습 세트에 적합한 모델, 진입 전 2년 이내 LDL이 있는 사람) ===")
    print(
        f"  n={len(sub)}, 발생 {int(y.sum())}건, 진입 후 LDL − 진입 전 LDL 평균 {diff.mean():+.1f} (중앙 {np.median(diff):+.1f})"
    )
    print(
        f"  예측 평균 진입 후 LDL {p_idx.mean() * 100:.1f}% → 진입 전 LDL {p_pre.mean() * 100:.1f}% (실제 {y.mean() * 100:.1f}%)"
    )
    print(f"  AUROC {roc_auc_score(y, p_idx):.3f} → {roc_auc_score(y, p_pre):.3f} (적합에 쓴 자료라 낙관적)")
    change = np.abs(p_pre - p_idx) * 100
    for name, m in [("나이 차 0~1세", (gap <= 1).to_numpy()), ("나이 차 2세", (gap >= 2).to_numpy())]:
        if m.sum():
            print(
                f"    {name}: n={m.sum()}, LDL 차이 평균 {diff[m].mean():+.1f}, "
                f"개인별 |예측 변화| 평균 {change[m].mean():.2f}%p, 5%p 이상 {np.mean(change[m] >= 5) * 100:.1f}%"
            )


def criteria_simulation(train: pd.DataFrame, p: np.ndarray, n_hold: int) -> None:
    """홀드아웃 규모(n_hold)에서 AUROC·ECE가 표본 변동만으로 얼마나 흔들리는지 (학습 세트 예측만 사용)."""
    rng = np.random.default_rng(SIM_SEED)
    y = train.y.to_numpy()
    aucs, ece_hold, ece_618 = [], [], []
    for _ in range(N_SIM):
        idx = rng.integers(0, len(y), n_hold)
        if y[idx].min() != y[idx].max():
            aucs.append(roc_auc_score(y[idx], p[idx]))
        yy = (rng.random(n_hold) < p[idx]).astype(float)  # 예측 확률이 참값인 '완벽 보정' 모델
        ece_hold.append(ece10(yy, p[idx]))
        idx = rng.integers(0, len(y), 618)
        yy = (rng.random(618) < p[idx]).astype(float)
        ece_618.append(ece10(yy, p[idx]))
    aucs, ece_hold, ece_618 = map(np.asarray, (aucs, ece_hold, ece_618))
    print(f"\n=== 6. 홀드아웃 기준 근거 모의실험 (학습 세트 6변수 교차검증 예측, {N_SIM}회) ===")
    print(
        f"  n={n_hold} 재표본 AUROC: 중앙 {np.median(aucs):.3f}, 95% 범위 {np.percentile(aucs, 2.5):.3f}~{np.percentile(aucs, 97.5):.3f}, "
        f"0.75 미만 {np.mean(aucs < 0.75) * 100:.1f}%, 0.70 미만 {np.mean(aucs < 0.70) * 100:.1f}%, 0.65 미만 {np.mean(aucs < 0.65) * 100:.1f}%"
    )
    print(
        f"  완벽 보정 모델의 ECE10: n={n_hold} 중앙 {np.median(ece_hold):.1f}%, 5% 초과 {np.mean(ece_hold > 5) * 100:.1f}% "
        f"/ n=618 중앙 {np.median(ece_618):.1f}%, 5% 초과 {np.mean(ece_618 > 5) * 100:.1f}%"
    )
    rate = y.mean()
    half = 1.96 * np.sqrt(rate * (1 - rate) / n_hold) * 100
    print(f"  발생률 {rate * 100:.1f}% 가정 시 n={n_hold}의 실제 발생률 95% 구간 ±{half:.1f}%p")
    # 평균 보정(예측 평균과 실제 발생률의 차이)이 ±half 안에 드는지 — 완벽 보정 모델의 통과율
    gaps = []
    for _ in range(N_SIM):
        idx = rng.integers(0, len(y), n_hold)
        yy = rng.random(n_hold) < p[idx]
        gaps.append(abs(yy.mean() - p[idx].mean()) * 100)
    print(
        f"  완벽 보정 모델이 '평균 차이 ±{half:.1f}%p 이내'를 벗어나는 비율 {np.mean(np.asarray(gaps) > half) * 100:.1f}%"
    )


def overlap_report(d: pd.DataFrame, train: pd.DataFrame, hold: pd.DataFrame, visits: list[pd.DataFrame]) -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        base = load_baseline()
        fu1 = load_followup()
        m1 = label_m1(fu1, build_cohort(base, fu1), window=5, include_med=True)
    m1_train, m1_hold = train_test_split(m1, test_size=0.3, stratify=m1.y, random_state=M1_SPLIT_SEED)
    print("\n=== 7. 모델 1과의 참여자 중복 ===")
    for name, s in [("모델 2 학습", train), ("모델 2 홀드아웃", hold)]:
        print(
            f"  {name} n={len(s)}: 모델 1 학습 세트 {int(s.index.isin(m1_train.index).sum())}명, "
            f"모델 1 홀드아웃 {int(s.index.isin(m1_hold.index).sum())}명, 모델 1 코호트 밖 {int((~s.index.isin(m1.index)).sum())}명"
        )
    status = pd.concat(visits).reset_index()[["SWANID", "age0", "status"]].dropna()
    late = d[d.post == 0]
    moved = 0
    for sid, r in late.iterrows():
        g = status[(status.SWANID == sid) & (status.age0 > r.AGE0) & (status.age0 - r.AGE0 <= WINDOW)]
        moved += bool(g.status.isin([1, 2]).any())
    print(f"  이행기 후기 출발 {len(late)}명 중 3년 안에 폐경 후로 전환이 기록된 사람 {moved}명")


def main() -> None:
    d, visits = build()
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    cohort_report(d, train, hold)
    final = cv_report(train)
    model1_transfer(train)
    pre_entry_ldl(train, visits)
    criteria_simulation(train, final, len(hold))
    overlap_report(d, train, hold, visits)


if __name__ == "__main__":
    main()
