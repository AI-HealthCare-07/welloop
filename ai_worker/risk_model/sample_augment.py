"""모델 2 학습 표본 늘리기 탐색 — 학습 세트 반복 교차검증 (탐색, 모델 불변).

목적
    모델 2는 학습 세트가 318명으로 작다. 학습 자료를 늘리면 성능이 좋아지는지 본다.

방법 (평가는 항상 같은 대상: 현재 학습 세트 318명의 출발 방문)
    curve     학습 인원을 40~100%로 줄였을 때 성능 — 자료가 늘면 좋아질 여지가 있는지 본다
    new       현재 코호트 밖 여성 추가 — 이행기 후기·폐경 후에 처음 들어선 방문은 조건을 통과하지 못했지만
              그 뒤 방문에서 통과한 여성 (첫 통과 방문 1개씩)
    visits    new + 같은 여성의 반복 방문(출발 방문 이후에도 조건을 통과한 방문)
    visits_w  visits와 같되 한 사람의 가중치 합이 1이 되게 한다
    pool      모델 1 학습 세트(폐경 전·이행기 초기 기저 방문)를 3년 기준 라벨로 합친다
    pool_ind  pool + 단계 표시 변수(모델 2 대상 = 1)

정보 누출 방지
    - 모델 2 홀드아웃 137명의 자료는 어떤 방법에도 넣지 않는다 (DR-019).
    - 검증 폴드에 든 여성의 다른 방문·기저 방문은 그 폴드의 학습에서 뺀다.
    - 모델 1은 학습 세트 여성만 쓴다 (모델 1 홀드아웃 미사용).

주의
    - 채택하려면 코호트 정의가 바뀌므로 새 검증 자료가 필요하다 (DR-026).
    - 집계 수치만 출력한다 (DR-015·DR-016).

실행
    uv run python -m ai_worker.risk_model.sample_augment
"""

from __future__ import annotations

import contextlib
import io
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ai_worker.risk_model.eda.swan_eda import build_cohort, load_baseline, load_followup
from ai_worker.risk_model.eda.swan_eda import label as label_m1
from ai_worker.risk_model.lag_validation import SPLIT_SEED as M1_SPLIT_SEED
from ai_worker.risk_model.lag_validation import ece10, make_model, paired_bootstrap
from ai_worker.risk_model.model2_cohort import followup
from ai_worker.risk_model.model2_model import FINAL, SPLIT_SEED, build, label, visit_inputs

REPEATS = 10
K = 5
STAGES = (1, 2, 3)  # 양측 난소 절제 후 폐경, 자연 폐경, 이행기 후기
NAMES = {
    "base": "현재 (318명 출발 방문)",
    "new": "+ 코호트 밖 여성 (첫 통과 방문)",
    "visits": "+ 코호트 밖 여성 + 반복 방문",
    "visits_w": "+ 위와 같음, 사람별 가중치",
    "pool": "+ 모델 1 학습 세트 (3년 라벨)",
    "pool_ind": "+ 모델 1 학습 세트 + 단계 표시",
}


def person_visits(visits: list[pd.DataFrame], base: pd.DataFrame, fu: pd.DataFrame) -> pd.DataFrame:
    """이행기 후기·폐경 후의 모든 방문 중 모델 2 코호트 조건을 통과하고 3년 라벨이 정해지는 방문."""
    allv = pd.concat(visits).reset_index()
    # 그 방문 이전의 고LDL·지질강하제 이력 (기저 포함) — build()와 같은 규칙
    v0 = pd.DataFrame({"SWANID": base.index, "visit": 0, "ldl": base.LDLRESU0.to_numpy(), "med": base.med0.to_numpy()})
    hist = pd.concat([v0, allv[["SWANID", "visit", "ldl", "med"]]], ignore_index=True)
    first_bad = hist[(hist.ldl >= 160) | (hist.med == True)].groupby("SWANID").visit.min()  # noqa: E712
    ok = (
        allv.status.isin(STAGES)
        & allv.ldl.notna()
        & (allv.med == False)  # noqa: E712 — 미확인(결측)은 제외
        & (allv.hrt == False)  # noqa: E712
        & (allv.hyst == False)  # noqa: E712
        & (allv.ldl < 160)
        & allv.age0.notna()
    )
    rows = allv[ok].copy()
    bad_at = rows.SWANID.map(first_bad)
    rows = rows[~(bad_at < rows.visit)]
    parts = []
    for v, g in rows.groupby("visit"):
        g = g.set_index("SWANID").join(visit_inputs(int(v)))
        g["y"] = label(g, fu)
        parts.append(g[g.y.notna()].reset_index())
    out = pd.concat(parts, ignore_index=True)
    out["AGE0"], out["LDLRESU0"], out["y"] = out.age0, out.ldl, out.y.astype(bool)
    return out


def model1_rows(base: pd.DataFrame, fu: pd.DataFrame) -> pd.DataFrame:
    """모델 1 학습 세트 여성의 기저 방문을 3년 기준(실제 경과 연수)으로 다시 라벨링한다."""
    with contextlib.redirect_stdout(io.StringIO()):
        fu1 = load_followup()
        cohort = build_cohort(base, fu1)
        lab = label_m1(fu1, cohort, window=5, include_med=True)
    train, _ = train_test_split(lab, test_size=0.3, stratify=lab.y, random_state=M1_SPLIT_SEED)
    rows = cohort.loc[train.index].assign(age0=lambda d: d.AGE0)
    rows["y"] = label(rows, fu)
    rows = rows[rows.y.notna()].assign(y=lambda d: d.y.astype(bool))
    return rows.reset_index()[["SWANID", *FINAL, "y"]]


def fit_predict(fit: pd.DataFrame, test: pd.DataFrame, cols: list[str], weighted: bool = False) -> np.ndarray:
    kw = {}
    if weighted:
        kw["logisticregression__sample_weight"] = (1 / fit.groupby("SWANID").SWANID.transform("size")).to_numpy()
    m = make_model().fit(fit[cols].to_numpy(dtype=float), fit.y.to_numpy().astype(int), **kw)
    return m.predict_proba(test[cols].to_numpy(dtype=float))[:, 1]


def main() -> None:
    warnings.filterwarnings("ignore")
    with contextlib.redirect_stdout(io.StringIO()):
        d, visits = build()
        base = load_baseline()
    fu = followup()
    train, hold = train_test_split(d, test_size=0.3, stratify=d.y, random_state=SPLIT_SEED)
    tr = train.reset_index()[["SWANID", "visit", *FINAL, "y"]].assign(ind=1.0)
    y = tr.y.to_numpy().astype(int)

    pv = person_visits(visits, base, fu)
    # 점검: 현재 코호트 455명의 출발 방문이 같은 규칙으로 다시 뽑히고 라벨이 같은지
    key = pv.set_index(["SWANID", "visit"]).y
    idx = pd.MultiIndex.from_arrays([d.index, d.visit])
    same = int((key.reindex(idx).to_numpy() == d.y.to_numpy()).sum())
    print(f"점검: 현재 코호트 {len(d)}명의 출발 방문 중 {same}명이 같은 규칙·같은 라벨로 재현됨")

    pv = pv[~pv.SWANID.isin(hold.index)]  # 홀드아웃 여성 제외
    in_cohort = pv.set_index(["SWANID", "visit"]).index.isin(idx)
    extra = pv[~in_cohort].assign(ind=1.0)[["SWANID", "visit", *FINAL, "y", "ind"]]
    is_new = ~extra.SWANID.isin(d.index)
    new_first = extra[is_new].sort_values("visit").drop_duplicates("SWANID", keep="first")
    m1 = model1_rows(base, fu)
    m1 = m1[~m1.SWANID.isin(hold.index)].assign(ind=0.0, visit=0)

    print(f"\n=== 모델 2 (3년) — 평가 대상: 학습 세트 n={len(tr)}, 발생 {int(y.sum())}건, {K}겹×{REPEATS}회 ===")
    rep = extra[~is_new]
    print("추가할 수 있는 자료 (홀드아웃 여성 제외)")
    print(f"  코호트 밖 여성 첫 통과 방문: {len(new_first)}명, 발생 {int(new_first.y.sum())}건")
    print(f"  코호트 밖 여성 전체 방문: {int(is_new.sum())}건 ({extra[is_new].SWANID.nunique()}명)")
    print(f"  학습 세트 여성의 반복 방문: {len(rep)}건 ({rep.SWANID.nunique()}명), 발생 {int(rep.y.sum())}건")
    overlap = int(m1.SWANID.isin(tr.SWANID).sum())
    print(
        f"  모델 1 학습 세트 기저 방문(3년 라벨): {len(m1)}명, 발생 {int(m1.y.sum())}건 (모델 2 학습 세트와 겹침 {overlap}명)"
    )

    # 늦은 방문일수록 발생률이 높게 잡히는지 (지질 검사가 V7에서 끝나 음성은 3년 추적을 채우기 어렵다)
    print("\n출발 회차별 발생률")
    print("| 회차 | 현재 학습 세트 | 추가 자료 (코호트 밖 여성 + 반복 방문) |")
    print("|---|---|---|")
    for lo, hi in ((1, 3), (4, 5), (6, 7)):
        cells = []
        for g in (tr, extra):
            sel = g[g.visit.between(lo, hi)]
            cells.append(f"{len(sel)}건 중 {int(sel.y.sum())}건 ({sel.y.mean() * 100:.0f}%)" if len(sel) else "0건")
        print(f"| V{lo}~V{hi} | {cells[0]} | {cells[1]} |")

    fracs = (0.4, 0.6, 0.8)
    pred = {k: np.zeros(len(tr)) for k in NAMES}
    curve = {f: np.zeros(len(tr)) for f in fracs}
    for seed in range(REPEATS):
        rng = np.random.default_rng(seed)
        for fit_idx, test_idx in StratifiedKFold(K, shuffle=True, random_state=seed).split(tr, y):
            fit, test = tr.iloc[fit_idx], tr.iloc[test_idx]
            out = ~extra.SWANID.isin(test.SWANID)  # 검증 폴드 여성의 다른 방문은 뺀다
            sets = {
                "base": (fit, FINAL, False),
                "new": (pd.concat([fit, new_first]), FINAL, False),
                "visits": (pd.concat([fit, extra[out]]), FINAL, False),
                "visits_w": (pd.concat([fit, extra[out]]), FINAL, True),
                "pool": (pd.concat([fit, m1[~m1.SWANID.isin(test.SWANID)]]), FINAL, False),
                "pool_ind": (pd.concat([fit, m1[~m1.SWANID.isin(test.SWANID)]]), [*FINAL, "ind"], False),
            }
            for k, (f, cols, w) in sets.items():
                pred[k][test_idx] += fit_predict(f, test, cols, w)
            for fr in fracs:
                sub = fit.groupby("y", group_keys=False).sample(frac=fr, random_state=int(rng.integers(1 << 31)))
                curve[fr][test_idx] += fit_predict(sub, test, FINAL)
    pred = {k: p / REPEATS for k, p in pred.items()}

    print("\n학습 인원을 줄였을 때 (자료가 늘면 좋아질 여지가 있는지)")
    print("| 학습에 쓴 비율 | 폴드당 학습 인원(약) | AUROC | ECE(%) |")
    print("|---|---|---|---|")
    for fr in fracs:
        p = curve[fr] / REPEATS
        print(f"| {int(fr * 100)}% | {int(len(tr) * 0.8 * fr)} | {roc_auc_score(y, p):.3f} | {ece10(y, p):.2f} |")
    b = pred["base"]
    print(f"| 100% | {int(len(tr) * 0.8)} | {roc_auc_score(y, b):.3f} | {ece10(y, b):.2f} |")

    print("\n학습 자료를 늘렸을 때")
    print("| 방법 | AUROC | Brier | ECE(%) | 평균 차이(%p) | AUROC 차이 (95% 구간) | ECE 차이 (95% 구간) |")
    print("|---|---|---|---|---|---|---|")
    for k, name in NAMES.items():
        p = pred[k]
        d_auc, d_ece = ("—", "—") if k == "base" else paired_bootstrap(y, b, p)
        print(
            f"| {name} | {roc_auc_score(y, p):.3f} | {brier_score_loss(y, p):.4f} | {ece10(y, p):.2f} | "
            f"{(p.mean() - y.mean()) * 100:+.1f} | {d_auc} | {d_ece} |"
        )


if __name__ == "__main__":
    main()
