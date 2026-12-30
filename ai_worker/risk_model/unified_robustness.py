"""통합 후보 강건성·대안 점검 (탐색, 모델 불변).

대상 모델: unified-pct-v0.1-candidate (커밋 7f34ad8 계수, DR-030). 자료: 통합 코호트 학습 자료(두 홀드아웃 합집합 제외).
모든 비교는 같은 SWAN 학습 자료 안이라 외부 검증이 아니다(DR-019).

A. 폐경 단계 응답 시점: 검사 당시 단계 대신 검사 1·2년 뒤 단계를 넣으면
B. 입력 오류: ① 나이를 현재 나이(+1·+2세)로 ② LDL 측정 방법을 반대로 ③ 폐경 단계를 한 칸 틀리게 ④ 1·2년 지난 LDL 검사값
C. 백분위 표 선택: 국건영 연도별(2022·2023·2024)·가중치 없음·나이 창 ±1·±3세로 바꾸면
D. 예측 불확실성: 사람 단위 부트스트랩 재적합으로 가상 인물별 3년 확률의 95% 범위
E. 다음 모델 후보: 결과 "LDL 160 이상만" 모델과 의사결정곡선(순이익) 비교 — 사람 단위 교차검증

실행
    uv run python -m ai_worker.risk_model.unified_robustness
"""

from __future__ import annotations

import contextlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.eda.swan_eda import judgeable, load_baseline, load_followup
from ai_worker.risk_model.lag_validation import make_model
from ai_worker.risk_model.model2_cohort import followup as followup_age
from ai_worker.risk_model.model2_cohort import read_visit

SEED = 20261207
N_BOOT = 500
REPEATS = 5
ART = Path(__file__).parent / "artifacts"
CODE = {5: "pre", 4: "early", 3: "late", 2: "post", 1: "post"}  # 6·7·8은 판정 불가
ORDER = ["pre", "early", "late", "post"]


def load_model() -> dict:
    return json.loads((ART / "unified_pct_candidate_v0.1.json").read_text(encoding="utf-8"))


def predict(z: np.ndarray, age: np.ndarray, stage: pd.Series | np.ndarray, m: dict) -> np.ndarray:
    st = np.asarray(stage)
    x = {"z": z, "age": age, "early": (st == "early").astype(float), "late": (st == "late").astype(float),
         "post": (st == "post").astype(float)}  # fmt: skip
    mat = np.column_stack([x[f] for f in m["features"]])
    lp = m["intercept"] + ((mat - np.array(m["scaler_mean"])) / np.array(m["scaler_scale"])) @ np.array(m["coef"])
    return 1 / (1 + np.exp(-lp))


def zfrom(ldl: np.ndarray, age: np.ndarray, table: dict) -> np.ndarray:
    return U.to_z(U.to_pct(ldl, age, table))


def shift_row(name: str, y: np.ndarray, p0: np.ndarray, p1: np.ndarray) -> str:
    d = (p1 - p0) * 100
    return (
        f"| {name} | {len(y):,} | {roc_auc_score(y, p0):.3f} → {roc_auc_score(y, p1):.3f} | "
        f"{p0.mean() * 100:.1f}% → {p1.mean() * 100:.1f}% (실제 {y.mean() * 100:.1f}%) | {np.median(d):+.1f}%p | "
        f"{np.percentile(np.abs(d), 90):.1f}%p | {(np.abs(d) >= 5).mean() * 100:.0f}% |"
    )


HEAD = "| 조건 | n | AUROC (기준 → 조건) | 예측 평균 | 개인 변화 중앙값 | 개인 |변화| 90번째 | |변화| ≥ 5%p |\n|---|---|---|---|---|---|---|"


def stage_at(u: pd.DataFrame, lag: int, status: dict) -> pd.Series:
    return pd.Series(
        [CODE.get(status.get(int(s) + lag, pd.Series(dtype=float)).get(sid, np.nan)) for sid, s in zip(u.sid, u.start, strict=True)],
        index=u.index,
    )  # fmt: skip


def section_a_b(u: pd.DataFrame, m: dict, tables: dict, status: dict) -> None:
    y = u.y.to_numpy()
    base = predict(u.z.to_numpy(), u.age.to_numpy(float), u.stage, m)
    print(
        f"기준(검사 당시 나이·단계, 계산값 표): AUROC {roc_auc_score(y, base):.3f} (같은 자료 적용값), 예측 {base.mean() * 100:.1f}% / 실제 {y.mean() * 100:.1f}%"
    )

    print("\n=== A. 폐경 단계 응답 시점 (검사 당시 → 검사 1·2년 뒤 단계) ===")
    print(HEAD)
    for lag in (1, 2):
        later = stage_at(u, lag, status)
        ok = later.notna().to_numpy()
        p1 = predict(u.z.to_numpy()[ok], u.age.to_numpy(float)[ok], later[ok], m)
        changed = (later[ok] != u.stage[ok]).mean() * 100
        print(shift_row(f"검사 {lag}년 뒤 단계 (단계 바뀐 사람 {changed:.0f}%)", y[ok], base[ok], p1))

    print("\n=== B. 입력 오류 ===")
    print(HEAD)
    for k in (1, 2):
        # 나이를 현재 나이로: 백분위도 그 나이 표로 바뀐다
        age2 = u.age.to_numpy(float) + k
        p1 = predict(zfrom(u.ldl.to_numpy(float), age2, tables["fried"]), age2, u.stage, m)
        print(shift_row(f"① 나이를 검사 {k}년 뒤 현재 나이로 입력", y, base, p1))
    # 측정 방법을 반대로: 계산값(학습과 같은 방식)을 직접값 표로 읽음
    p1 = predict(
        zfrom(u.ldl.to_numpy(float), u.age.to_numpy(float), tables["direct"]), u.age.to_numpy(float), u.stage, m
    )
    print(shift_row("② 계산값인데 '직접 측정'으로 선택", y, base, p1))
    # 폐경 단계 한 칸 틀림 (위·아래 각각)
    idx = u.stage.map({s: i for i, s in enumerate(ORDER)}).to_numpy()
    for step, label in [(1, "한 칸 늦게(예: 초기 → 후기)"), (-1, "한 칸 이르게(예: 후기 → 초기)")]:
        j = np.clip(idx + step, 0, 3)
        moved = j != idx
        st2 = np.array(ORDER)[j]
        p1 = predict(u.z.to_numpy(), u.age.to_numpy(float), st2, m)
        print(shift_row(f"③ 폐경 단계를 {label} 응답 (바뀐 사람만)", y[moved], base[moved], p1[moved]))
    stale_ldl(m, tables)


def stale_ldl(m: dict, tables: dict) -> None:
    """④ 오래된 LDL: 폐경 전·초기 집단에서 V1(1년 뒤) 또는 V3(3년 뒤)을 출발점으로 두고,
    출발 회차 LDL 대신 그보다 1·2년 앞선 회차 LDL(V0·V1)과 그때 나이를 넣는다. 결과는 출발점부터 3년."""
    with contextlib.redirect_stdout(io.StringIO()):
        base0, fu = load_baseline(), load_followup()
        h1, h2 = U.holdout_ids()
    last = fu[judgeable(fu)].groupby("SWANID").visit.max()
    ldl_at = {0: base0.LDLRESU0, **{v: g.set_index("SWANID").ldl for v, g in fu.groupby("visit")}}
    med_at = {0: base0.med0, **{v: g.set_index("SWANID").med for v, g in fu.groupby("visit")}}
    status = {0: base0.STATUS0, **{v: read_visit(v).status for v in (1, 3) if read_visit(v) is not None}}
    age_at = {0: base0.AGE0, 1: read_visit(1).age0, 3: read_visit(3).age0}
    print("| 조건 | n | 발생 | AUROC (출발 회차 LDL → 오래된 LDL) | 예측 평균 (출발 → 오래된) | 실제 |")
    print("|---|---|---|---|---|---|")
    for start, old in [(1, 0), (3, 1)]:
        ids = base0.index[base0.STATUS0.isin([4, 5]) & (base0.med0 == False) & (base0.hrt0 == False)]  # noqa: E712
        ids = ids[~ids.isin(h1 | h2)]
        d = pd.DataFrame(index=ids)
        d["ldl_new"], d["ldl_old"] = ldl_at[start].reindex(ids), ldl_at[old].reindex(ids)
        d["age_new"], d["age_old"] = age_at[start].reindex(ids), age_at[old].reindex(ids)
        d["stage"] = status[start].reindex(ids).map(CODE)
        d["med_start"] = med_at[start].reindex(ids)
        d = d[d.ldl_new.between(25, 159.99) & d.ldl_old.between(25, 159.99) & (d.med_start == False) & d.stage.notna()]  # noqa: E712
        d = d[d.age_new.notna() & d.age_old.notna()]
        w = fu[fu.visit.between(start + 1, start + 3)]
        ev = w.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any() or g.med.any()))
        y = pd.Series(np.nan, index=d.index)
        y[ev.reindex(d.index).fillna(False).astype(bool)] = 1.0
        y[(y != 1) & (last.reindex(d.index) >= start + 3)] = 0.0
        d = d[y.notna()]
        yy = y[d.index].to_numpy().astype(int)
        pn = predict(
            zfrom(d.ldl_new.to_numpy(float), d.age_new.to_numpy(float), tables["fried"]),
            d.age_new.to_numpy(float),
            d.stage,
            m,
        )
        po = predict(
            zfrom(d.ldl_old.to_numpy(float), d.age_old.to_numpy(float), tables["fried"]),
            d.age_old.to_numpy(float),
            d.stage,
            m,
        )
        print(
            f"| ④ {start - old}년 지난 LDL (V{old} 값으로 V{start}부터 3년 예측) | {len(d):,} | {int(yy.sum())} | "
            f"{roc_auc_score(yy, pn):.3f} → {roc_auc_score(yy, po):.3f} | {pn.mean() * 100:.1f}% → {po.mean() * 100:.1f}% | {yy.mean() * 100:.1f}% |"
        )


def section_c(u: pd.DataFrame, m: dict, kn: pd.DataFrame, base_table: dict) -> None:
    print("\n=== C. 백분위 표 선택 (계산값 표를 바꿔서 같은 사람에 적용) ===")
    print(HEAD)
    y = u.y.to_numpy()
    base = predict(u.z.to_numpy(), u.age.to_numpy(float), u.stage, m)
    variants = {}
    raw = {}
    for yr in (22, 23, 24):
        with contextlib.redirect_stdout(io.StringIO()):
            raw[yr] = load_year(yr)
    for yr in (22, 23, 24):
        variants[f"국건영 20{yr}년만"] = U.pct_table(raw[yr], "fried")
    kn_u = kn.assign(wt_itvex=1.0)
    variants["가중치 없음"] = U.pct_table(kn_u, "fried")
    for half in (1, 3):
        old = U.AGE_HALF
        U.AGE_HALF = half
        variants[f"나이 창 ±{half}세"] = U.pct_table(kn, "fried")
        U.AGE_HALF = old
    for name, t in variants.items():
        p1 = predict(zfrom(u.ldl.to_numpy(float), u.age.to_numpy(float), t), u.age.to_numpy(float), u.stage, m)
        print(shift_row(name, y, base, p1))
    del base_table


def load_year(yr: int) -> pd.DataFrame:
    old = U.KN_YEARS
    U.KN_YEARS = [yr]
    try:
        return U.load_knhanes()
    finally:
        U.KN_YEARS = old


def section_d(u: pd.DataFrame, m: dict) -> None:
    print(f"\n=== D. 예측 불확실성 (사람 단위 부트스트랩 재적합 {N_BOOT}회) ===")
    from ai_worker.demo.personas import PERSONAS
    from ai_worker.demo.predict import predict_demo

    cols = U.SETS[U.REF]
    rng = np.random.default_rng(SEED)
    groups = u.groupby("sid").indices
    keys = np.array(list(groups))
    pct = json.loads((ART / "ldl_pct_by_age_v1.json").read_text(encoding="utf-8"))
    rows = []
    for p in PERSONAS:
        r = predict_demo(p.data)
        if r["branch"] != "B":
            continue
        dd = p.data
        table = pct["friedewald" if dd.ldl_method == "friedewald" else "direct"]
        z = U.to_z(
            U.to_pct(np.array([float(dd.ldl)]), np.array([float(dd.age)]), {int(k): v for k, v in table.items()})
        )
        x = {"z": z[0], "age": float(dd.age), "early": float(dd.stage == "early"), "late": float(dd.stage == "late"), "post": float(dd.stage == "post")}  # fmt: skip
        rows.append((p.title, r["probability"], np.array([[x[c] for c in cols]])))
    boots = {t: [] for t, *_ in rows}
    for _ in range(N_BOOT):
        idx = np.concatenate([groups[k] for k in rng.choice(keys, len(keys))])
        mdl = make_model().fit(u.iloc[idx][cols].to_numpy(float), u.y.to_numpy()[idx])
        for t, _, xr in rows:
            boots[t].append(mdl.predict_proba(xr)[0, 1])
    print("| 가상 인물 | 3년 확률 (고정 계수) | 95% 범위 | 범위 폭 |")
    print("|---|---|---|---|")
    for t, p0, _ in rows:
        lo, hi = np.percentile(boots[t], [2.5, 97.5])
        print(f"| {t} | {p0 * 100:.1f}% | {lo * 100:.1f}~{hi * 100:.1f}% | {(hi - lo) * 100:.1f}%p |")
    print("  (표본 변동만 반영한 범위다. 미국 자료로 배운 위험을 한국 여성에게 옮기는 불확실성은 들어 있지 않다)")


def ldl_only_label(u: pd.DataFrame) -> np.ndarray:
    """3년 안에 LDL-C 160 이상이면 1, 3년 끝까지 관찰됐고 160 미만이며 약 시작이 없으면 0,
    그 사이 약을 시작했는데 160 이상 기록이 없으면 판정 불가(약이 LDL을 낮춰 알 수 없음)."""
    with contextlib.redirect_stdout(io.StringIO()):
        fu_v = load_followup()
        fu_a = followup_age()
    last = fu_v[judgeable(fu_v)].groupby("SWANID").visit.max()
    wa = fu_v[fu_v.visit.between(1, 3)].groupby("SWANID")
    hi_a, med_a = wa.apply(lambda g: bool((g.ldl >= 160).any())), wa.med.any()
    by = {sid: g for sid, g in fu_a.groupby("SWANID")}
    out = np.full(len(u), np.nan)
    for i, r in enumerate(u.itertuples()):
        if r.src == "A":
            hi, med = bool(hi_a.get(r.sid, False)), bool(med_a.get(r.sid, False))
            obs = last.get(r.sid, 0) >= 3
        else:
            g = by.get(r.sid)
            if g is None:
                continue
            g = g[(g.age > r.age) & (g.age - r.age <= 3)]
            hi, med = bool((g.ldl >= 160).any()), bool(g.med.any())
            obs = bool(len(by[r.sid]) and (by[r.sid].age.max() - r.age) >= 3)
        if hi:
            out[i] = 1.0
        elif med:
            out[i] = np.nan
        elif obs:
            out[i] = 0.0
    return out


def oof(d: pd.DataFrame, cols: list[str], y: np.ndarray) -> np.ndarray:
    out = np.zeros(len(d))
    for s in range(REPEATS):
        for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=s).split(d, y, d.sid):
            mdl = make_model().fit(d.iloc[tr][cols].to_numpy(float), y[tr])
            out[te] += mdl.predict_proba(d.iloc[te][cols].to_numpy(float))[:, 1]
    return out / REPEATS


def net_benefit(y: np.ndarray, p: np.ndarray, t: float) -> float:
    n = len(y)
    tp = ((p >= t) & (y == 1)).sum()
    fp = ((p >= t) & (y == 0)).sum()
    return tp / n - fp / n * t / (1 - t)


def section_e(u: pd.DataFrame) -> None:
    print(f"\n=== E. 다음 모델 후보 (사람 단위 교차검증 5겹 × {REPEATS}회) ===")
    cols = U.SETS[U.REF]
    y_comp = u.y.to_numpy()
    y_ldl = ldl_only_label(u)
    ok = ~np.isnan(y_ldl)
    print("| 결과 정의 | n | 발생 | 통합 후보 입력 AUROC | LDL 원값만 AUROC | 예측 평균 / 실제 |")
    print("|---|---|---|---|---|---|")
    preds = {}
    for name, d, y in [
        ("복합 (현재: LDL 160 이상 또는 약 시작)", u, y_comp),
        ("LDL 160 이상만 (약 시작자 중 160 기록 없으면 제외)", u[ok], y_ldl[ok].astype(int)),
    ]:
        p = oof(d, cols, y)
        q = oof(d, ["ldl"], y)
        preds[name] = (y, p, q)
        print(
            f"| {name} | {len(d):,} | {int(y.sum())} | {roc_auc_score(y, p):.3f} | {roc_auc_score(y, q):.3f} | {p.mean() * 100:.1f}% / {y.mean() * 100:.1f}% |"
        )
    print("\n의사결정곡선: 순이익(100명당 참양성 환산) — 통합 후보 / LDL 원값만 / 모두 안내 / 아무도 안내 안 함(0)")
    for name, (y, p, q) in preds.items():
        print(f"  [{name}]")
        print("  | 기준 확률 | 통합 후보 | LDL만 | 모두 안내 |")
        print("  |---|---|---|---|")
        prev = y.mean()
        for t in (0.05, 0.10, 0.15, 0.20, 0.30):
            all_ = prev - (1 - prev) * t / (1 - t)
            print(
                f"  | {t:.0%} | {net_benefit(y, p, t) * 100:+.2f} | {net_benefit(y, q, t) * 100:+.2f} | {all_ * 100:+.2f} |"
            )


def main() -> None:
    warnings.filterwarnings("ignore")
    m = load_model()
    with contextlib.redirect_stdout(io.StringIO()):
        kn = U.load_knhanes()
        tables = {"direct": U.pct_table(kn, "direct"), "fried": U.pct_table(kn, "fried")}
        u = U.build_unified(tables["fried"])
    status = {v: r.status for v in range(1, 9) if (r := read_visit(v)) is not None}
    print(f"통합 코호트 {len(u):,}건 (고유 {u.sid.nunique():,}명), 발생 {int(u.y.sum())}")
    section_a_b(u, m, tables, status)
    section_c(u, m, kn, tables["fried"])
    section_d(u, m)
    section_e(u)


if __name__ == "__main__":
    main()
