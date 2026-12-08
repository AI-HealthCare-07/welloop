"""v0.2 최종 정책(통합 표 + 유효기간 2년) 기준 모델 재검증.

사전 기록: docs/planning/model_audit/v02_재검증_00_사전기록.md (실행 전 커밋 64852d4)
R1 변별력 · R2 확률 보정 · R3 측정 방법별 편향 · R4 검사 경과 기간별 성능 · R5 SHAP 정합성.
기존 코드는 수정하지 않고 함수만 불러 쓴다. 홀드아웃은 이미 사용된 자료라 보조로만 보고한다.

실행
    uv run --no-sync python -m ai_worker.risk_model.audit.v02_revalidation
"""

from __future__ import annotations

import contextlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from ai_worker.demo import predict as D  # noqa: N812
from ai_worker.risk_model import unified_pct_model as U  # noqa: N812
from ai_worker.risk_model.audit.common import swan_all
from ai_worker.risk_model.eda.swan_eda import judgeable, load_baseline, load_followup
from ai_worker.risk_model.lag_validation import ece10
from ai_worker.risk_model.ldl_default_table import STAGES as KN_STAGES
from ai_worker.risk_model.ldl_default_table import pooled_table, summary
from ai_worker.risk_model.model2_cohort import read_visit
from ai_worker.risk_model.unified_robustness import CODE, predict

SEED = 20261208
N_BOOT = 1000
ROOT = Path(__file__).resolve().parents[3]
ART = ROOT / "ai_worker" / "risk_model" / "artifacts"
OUT_CSV = ROOT / "docs" / "planning" / "model_audit" / "v02_revalidation.csv"
FEATS = ["z", "age", "early", "late", "post"]
rows: list[dict] = []


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


def load(name: str) -> dict:
    return json.loads((ART / name).read_text(encoding="utf-8"))


def zf(ldl: np.ndarray, age: np.ndarray, table: dict) -> np.ndarray:
    return U.to_z(U.to_pct(np.asarray(ldl, float), np.asarray(age, float), table))


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def cal_intercept(y: np.ndarray, p: np.ndarray) -> float:
    """logit p를 오프셋으로 둔 로지스틱의 절편 (뉴턴법)."""
    off, a = logit(p), 0.0
    for _ in range(50):
        q = 1 / (1 + np.exp(-(off + a)))
        step = (y - q).sum() / (q * (1 - q)).sum()
        a += step
        if abs(step) < 1e-10:
            break
    return float(a)


def cal_slope(y: np.ndarray, p: np.ndarray) -> float:
    lr = LogisticRegression(penalty=None, max_iter=1000).fit(logit(p).reshape(-1, 1), y)
    return float(lr.coef_[0, 0])


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    return {
        "n": len(y), "events": int(y.sum()), "auroc": roc_auc_score(y, p), "auprc": average_precision_score(y, p),
        "pred_mean": p.mean() * 100, "obs": y.mean() * 100, "oe": y.mean() / p.mean(),
        "cal_int": cal_intercept(y, p), "cal_slope": cal_slope(y, p), "ece": ece10(y, p), "brier": brier_score_loss(y, p),
    }  # fmt: skip


def boot_delta(y: np.ndarray, p: np.ndarray, q: np.ndarray, sid: np.ndarray) -> tuple[float, float, float]:
    """사람 단위 부트스트랩: AUROC(p) − AUROC(q)."""
    rng = np.random.default_rng(SEED)
    groups = pd.Series(np.arange(len(y))).groupby(sid).indices
    keys = np.array(list(groups))
    diffs = []
    for _ in range(N_BOOT):
        idx = np.concatenate([groups[k] for k in rng.choice(keys, len(keys))])
        if y[idx].min() == y[idx].max():
            continue
        diffs.append(roc_auc_score(y[idx], p[idx]) - roc_auc_score(y[idx], q[idx]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return roc_auc_score(y, p) - roc_auc_score(y, q), float(lo), float(hi)


def add(section: str, cond: str, version: str, met: dict, **extra) -> None:
    rows.append({"section": section, "condition": cond, "version": version, **met, **extra})


def fmt_row(cond: str, version: str, m: dict) -> str:
    return (
        f"| {cond} | {version} | {m['n']:,} | {m['events']} | {m['auroc']:.3f} | {m['auprc']:.3f} | "
        f"{m['pred_mean']:.1f}% / {m['obs']:.1f}% | {m['oe']:.2f} | {m['cal_int']:+.2f} | {m['cal_slope']:.2f} | "
        f"{m['ece']:.1f}% | {m['brier']:.4f} |"
    )


HEAD = (
    "| 조건 | 버전 | n | 발생 | AUROC | AUPRC | 예측 평균 / 실제 | O/E | 보정 절편 | 보정 기울기 | ECE | Brier |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|"
)


# ---------- R1·R2·R3b ----------
def direct_equivalent(ldl: np.ndarray, age: np.ndarray, fried: dict, direct: dict) -> np.ndarray:
    """분위 대응: 계산 표 백분위를 같은 나이 직접 표의 같은 백분위 값으로 옮긴다."""
    pct = U.to_pct(ldl, age, fried)
    ages = np.clip(np.round(age), U.AGES[0], U.AGES[-1]).astype(int)
    return np.array([np.interp(pc, U.QS, direct[a]) for pc, a in zip(pct, ages, strict=True)])


def r1_r2_r3b(u: pd.DataFrame, m1: dict, m2: dict, tables: dict) -> None:
    print("\n=== R1·R2. 변별력·확률 보정 (SWAN 계산값 LDL 그대로) ===")
    print(HEAD)
    for part, d in [("학습 자료", u[~u.hold]), ("홀드아웃(이미 사용·보조)", u[u.hold])]:
        d = d.reset_index(drop=True)
        y, age, ldl = d.y.to_numpy(), d.age.to_numpy(float), d.ldl.to_numpy(float)
        p1 = predict(zf(ldl, age, tables["fried"]), age, d.stage, m1)
        p2 = predict(zf(ldl, age, tables["pooled"]), age, d.stage, m2)
        for ver, p in [("v0.1 계산 표", p1), ("v0.2 통합 표", p2)]:
            met = metrics(y, p)
            add("R1R2", part, ver, met)
            print(fmt_row(part, ver, met))
        dd, lo, hi = boot_delta(y, p2, p1, d.sid.to_numpy())
        dp = (p2 - p1) * 100
        add("R1R2", part, "Δ v0.2−v0.1", {"d_auroc": dd, "d_lo": lo, "d_hi": hi, "d_pred_median": np.median(dp),
            "share_abs_ge5": (np.abs(dp) >= 5).mean() * 100})  # fmt: skip
        print(f"| {part} Δ AUROC (v0.2 − v0.1) | {dd:+.4f} [{lo:+.4f}, {hi:+.4f}] | 개인 예측 변화 중앙값 "
              f"{np.median(dp):+.2f}%p, |변화| ≥ 5%p {(np.abs(dp) >= 5).mean() * 100:.1f}% |")  # fmt: skip

    print("\n=== R3b. 측정 방법별 보정 (SWAN, 학습 자료) ===")
    d = u[~u.hold].reset_index(drop=True)
    y, age, ldl = d.y.to_numpy(), d.age.to_numpy(float), d.ldl.to_numpy(float)
    ldl_dir = direct_equivalent(ldl, age, tables["fried"], tables["direct"])
    gate = (ldl_dir >= 25) & (ldl_dir < 160)
    print(
        f"모의 직접값: 계산값 대비 평균 {np.mean(ldl_dir - ldl):+.1f} mg/dL, 160 이상·25 미만으로 제외 {int((~gate).sum())}행"
    )
    p1_f = predict(zf(ldl, age, tables["fried"]), age, d.stage, m1)
    p2_f = predict(zf(ldl, age, tables["pooled"]), age, d.stage, m2)
    p1_d = predict(zf(ldl_dir, age, tables["direct"]), age, d.stage, m1)  # = p1_f (분위 대응 확인용)
    p2_d = predict(zf(ldl_dir, age, tables["pooled"]), age, d.stage, m2)
    print(
        f"분위 대응 확인: v0.1 직접값(직접 표) 예측과 계산값(계산 표) 예측 최대 차이 {np.max(np.abs(p1_d - p1_f)):.2e}"
    )
    print(HEAD)
    g = gate
    scen = [
        ("계산값 사용자", "v0.1 계산 표", y, p1_f), ("계산값 사용자", "v0.2 통합 표", y, p2_f),
        ("직접값 사용자(모의)", "v0.1 직접 표", y[g], p1_d[g]), ("직접값 사용자(모의)", "v0.2 통합 표", y[g], p2_d[g]),
        ("섞인 집단(반반)", "v0.1 방법별 표", np.r_[y, y[g]], np.r_[p1_f, p1_d[g]]),
        ("섞인 집단(반반)", "v0.2 통합 표", np.r_[y, y[g]], np.r_[p2_f, p2_d[g]]),
    ]  # fmt: skip
    for cond, ver, yy, pp in scen:
        met = metrics(yy, pp)
        add("R3b", cond, ver, met)
        print(fmt_row(cond, ver, met))
    for st in ["pre", "early", "late", "post"]:
        s = (d.stage == st).to_numpy()
        e_f = (p2_f[s] - p1_f[s]) * 100
        e_d = (p2_d[s & g] - p1_d[s & g]) * 100
        add("R3b_stage", st, "v0.2−v0.1", {"n": int(s.sum()), "obs": y[s].mean() * 100,
            "fried_pred_v01": p1_f[s].mean() * 100, "fried_pred_v02": p2_f[s].mean() * 100,
            "direct_pred_v02": p2_d[s & g].mean() * 100, "err_fried": e_f.mean(), "err_direct": e_d.mean()})  # fmt: skip
        print(f"  단계 {st}: n {int(s.sum())}, 실제 {y[s].mean() * 100:.1f}% | v0.1 {p1_f[s].mean() * 100:.1f}% | "
              f"v0.2 계산값 {p2_f[s].mean() * 100:.1f}% ({e_f.mean():+.1f}%p) | v0.2 직접값 {p2_d[s & g].mean() * 100:.1f}% ({e_d.mean():+.1f}%p)")  # fmt: skip


# ---------- R3a ----------
def r3a(kn: pd.DataFrame, m2: dict, tables: dict) -> None:
    print("\n=== R3a. 측정 방법별 편향 (국건영 두 값 보유자, 결과 없음) ===")
    k = kn[kn.age.between(42, 56) & kn.direct.between(25, 159.99) & kn.fried.between(25, 159.99)].copy()
    w = k.wt_itvex.to_numpy(float)
    age = k.age.to_numpy(float)
    truth = {"direct": tables["direct"], "fried": tables["fried"]}
    print(f"n = {len(k):,} (가중). 오차 = v0.2 통합 표 예측 − 실제 방법 표 예측 (%p)")
    print(
        "| 단계 | 직접값 평균 오차 | 직접값 |오차|≥5%p | 계산값 평균 오차 | 계산값 |오차|≥5%p | 섞인 집단(r=0.5) 평균 | 섞인 |오차|≥5%p |"
    )
    print("|---|---|---|---|---|---|---|")
    allerr: dict = {"direct": [], "fried": []}
    for st in KN_STAGES + ["전체(네 단계 평균)"]:
        if st in KN_STAGES:
            stage = np.full(len(k), st)
            e = {}
            for actual in ("direct", "fried"):
                v = k[actual].to_numpy(float)
                e[actual] = (predict(zf(v, age, tables["pooled"]), age, stage, m2)
                             - predict(zf(v, age, truth[actual]), age, stage, m2)) * 100  # fmt: skip
                allerr[actual].append(e[actual])
        else:
            e = {a: np.concatenate(allerr[a]) for a in allerr}
        ww = w if st in KN_STAGES else np.tile(w, 4)
        (md, sd), (mf, sf) = summary(e["direct"], ww), summary(e["fried"], ww)
        mx, sx = summary(np.r_[e["direct"], e["fried"]], np.r_[ww, ww])
        add("R3a", st, "v0.2", {"err_direct": md, "ge5_direct": sd, "err_fried": mf, "ge5_fried": sf,
            "err_mixed": mx, "ge5_mixed": sx})  # fmt: skip
        print(f"| {st} | {md:+.1f}%p | {sd:.0f}% | {mf:+.1f}%p | {sf:.0f}% | {mx:+.1f}%p | {sx:.0f}% |")


# ---------- R4 ----------
def r4(m1: dict, m2: dict, tables: dict) -> None:
    print("\n=== R4. 검사 경과 기간별 성능 (폐경 전·초기 출발, 학습 자료) ===")
    base0, fu = quiet(load_baseline), quiet(load_followup)
    h1, h2 = quiet(U.holdout_ids)
    last = fu[judgeable(fu)].groupby("SWANID").visit.max()
    ldl_at = {0: base0.LDLRESU0, **{v: g.set_index("SWANID").ldl for v, g in fu.groupby("visit")}}
    med_at = {0: base0.med0, **{v: g.set_index("SWANID").med for v, g in fu.groupby("visit")}}
    status = {0: base0.STATUS0, **{v: read_visit(v).status for v in (1, 3)}}
    age_at = {0: base0.AGE0, 1: read_visit(1).age0, 3: read_visit(3).age0}
    print(
        "| 경과 | 출발 | n | 발생 | 버전 | AUROC (출발 값 → 지난 값) | 예측 평균 (출발 → 지난) | 실제 | O/E (지난 값) | 개인 |Δ|≥5%p |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|")
    for start, old, note in [(1, 0, "1년"), (3, 1, "2년"), (3, 0, "3년(유효기간 밖, 참고)")]:
        ids = base0.index[base0.STATUS0.isin([4, 5]) & (base0.med0 == False) & (base0.hrt0 == False)]  # noqa: E712
        ids = ids[~ids.isin(h1 | h2)]
        d = pd.DataFrame(index=ids)
        d["ldl_new"], d["ldl_old"] = ldl_at[start].reindex(ids), ldl_at[old].reindex(ids)
        d["age_new"], d["age_old"] = age_at[start].reindex(ids), age_at[old].reindex(ids)
        d["stage"] = status[start].reindex(ids).map(CODE)
        d["med_start"] = med_at[start].reindex(ids)
        for c in ["ldl_new", "ldl_old", "age_new", "age_old"]:
            d[c] = pd.to_numeric(d[c], errors="coerce")
        d = d[d.ldl_new.between(25, 159.99) & d.ldl_old.between(25, 159.99) & (d.med_start == False) & d.stage.notna()]  # noqa: E712
        d = d[d.age_new.notna() & d.age_old.notna()]
        w = fu[fu.visit.between(start + 1, start + 3)]
        ev = w.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any() or g.med.any()))
        y = pd.Series(np.nan, index=d.index)
        y[ev.reindex(d.index).fillna(False).astype(bool)] = 1.0
        y[(y != 1) & (last.reindex(d.index) >= start + 3)] = 0.0
        d = d[y.notna()]
        yy = y[d.index].to_numpy().astype(int)
        for ver, m, t in [("v0.1", m1, tables["fried"]), ("v0.2", m2, tables["pooled"])]:
            pn = predict(zf(d.ldl_new, d.age_new, t), d.age_new.to_numpy(float), d.stage, m)
            po = predict(zf(d.ldl_old, d.age_old, t), d.age_old.to_numpy(float), d.stage, m)
            dp = (po - pn) * 100
            a_n, a_o = roc_auc_score(yy, pn), roc_auc_score(yy, po)
            add("R4", note, ver, {"n": len(d), "events": int(yy.sum()), "auroc_new": a_n, "auroc_old": a_o,
                "d_auroc": a_o - a_n, "pred_new": pn.mean() * 100, "pred_old": po.mean() * 100, "obs": yy.mean() * 100,
                "oe_old": yy.mean() / po.mean(), "share_abs_ge5": (np.abs(dp) >= 5).mean() * 100})  # fmt: skip
            print(f"| {note} | V{start} (V{old} 값) | {len(d):,} | {int(yy.sum())} | {ver} | {a_n:.3f} → {a_o:.3f} ({a_o - a_n:+.3f}) | "
                  f"{pn.mean() * 100:.1f}% → {po.mean() * 100:.1f}% | {yy.mean() * 100:.1f}% | {yy.mean() / po.mean():.2f} | "
                  f"{(np.abs(dp) >= 5).mean() * 100:.0f}% |")  # fmt: skip


# ---------- R5 ----------
def phi(z: np.ndarray, age: np.ndarray, stage, m: dict) -> np.ndarray:
    st = np.asarray(stage)
    x = np.column_stack([z, age, st == "early", st == "late", st == "post"]).astype(float)
    return ((x - np.array(m["scaler_mean"])) / np.array(m["scaler_scale"])) * np.array(m["coef"])


def r5(u: pd.DataFrame, m1: dict, m2: dict, tables: dict) -> None:
    print("\n=== R5. SHAP 정합성 ===")
    d = u[~u.hold].reset_index(drop=True)
    age, ldl = d.age.to_numpy(float), d.ldl.to_numpy(float)
    # S1 가법성 (SWAN 학습 자료)
    imp = {}
    for ver, m, t in [("v0.1", m1, tables["fried"]), ("v0.2", m2, tables["pooled"])]:
        z = zf(ldl, age, t)
        ph = phi(z, age, d.stage, m)
        err = np.max(np.abs(m["intercept"] + ph.sum(1) - logit(predict(z, age, d.stage, m))))
        imp[ver] = {
            "LDL": np.abs(ph[:, 0]).mean(),
            "나이": np.abs(ph[:, 1]).mean(),
            "폐경 단계": np.abs(ph[:, 2:].sum(1)).mean(),
        }
        add("R5", "S1 가법성 SWAN", ver, {"max_abs_err": err})
        print(f"S1 SWAN {ver}: 기준 로그 오즈 + 기여도 합 − 모델 로그 오즈 최대 오차 {err:.2e}")
    # S1·구현 일치: 시연 모듈(predict.py, JSON 표) vs 연구 코드(재계산 통합 표)
    cases = json.loads((ROOT / "frontend" / "scripts" / "demo_predict_expected.json").read_text(encoding="utf-8"))[
        "cases"
    ]
    worst_add, worst_impl, nb = 0.0, 0.0, 0
    for c in cases:
        i = c["in"]
        inp = D.DemoInput(age=i["age"], stage=i["stage"], ldl=i["ldl"], tg_status=i["tgStatus"])
        if D.judge(inp)[0] != "B":
            continue
        nb += 1
        x, _, _ = D._features(inp)
        ph_demo = [
            (v - mu) / sc * cf
            for v, mu, sc, cf in zip(x, m2["scaler_mean"], m2["scaler_scale"], m2["coef"], strict=True)
        ]
        lp_demo = m2["intercept"] + sum(ph_demo)
        z_res = zf([i["ldl"]], [i["age"]], tables["pooled_recomputed"])
        ph_res = phi(z_res, np.array([float(i["age"])]), [i["stage"]], m2)[0]
        worst_add = max(
            worst_add, abs(lp_demo - logit(predict(np.array(x[:1]), np.array([float(i["age"])]), [i["stage"]], m2))[0])
        )
        worst_impl = max(worst_impl, float(np.max(np.abs(np.array(ph_demo) - ph_res))))
    add("R5", "S1 가법성 시연 격자", "v0.2", {"n": nb, "max_abs_err": worst_add})
    add("R5", "시연 모듈 vs 연구 코드(재계산 통합 표) 기여도", "v0.2", {"n": nb, "max_abs_err": worst_impl})
    print(
        f"S1 시연 격자 B 분기 {nb}건: 가법성 최대 오차 {worst_add:.2e}, 시연 모듈 vs 연구 코드 기여도 최대 차이 {worst_impl:.2e}"
    )
    # S3 중요도 순서
    print("S3 평균 |기여도| (로그 오즈): | 버전 | LDL | 나이 | 폐경 단계 |")
    for ver, v in imp.items():
        add("R5", "S3 평균 |기여도|", ver, v)
        print(
            f"   | {ver} | {v['LDL']:.3f} | {v['나이']:.3f} | {v['폐경 단계']:.3f} | 순위 {' > '.join(sorted(v, key=v.get, reverse=True))}"
        )
    # S4 단조성
    bad = 0
    grid = np.arange(25, 160, dtype=float)
    for a in range(42, 57):
        zz = zf(grid, np.full(len(grid), a), tables["pooled"])
        bad += int((np.diff(zz) < -1e-12).sum())
    add("R5", "S4 LDL 기여도 단조 위반 수 (42~56세 × 25~159)", "v0.2", {"violations": bad})
    print(f"S4 나이 42~56 × LDL 25~159: LDL 기여도가 줄어드는 곳 {bad}개")
    # S5 기준점
    pc = float(norm.cdf(m2["scaler_mean"][0]) * 100)
    ref = {t: float(np.interp(pc, U.QS, tables[t][48])) for t in ("fried", "pooled", "direct")}
    add(
        "R5", "S5 기준점(학습 평균 z) 백분위·48세 LDL", "v0.2", {"pct": pc, **{f"ldl48_{k}": v for k, v in ref.items()}}
    )
    print(f"S5 기여도 기준 z = {m2['scaler_mean'][0]:.3f} → {pc:.1f}번째 백분위. 48세 LDL: 계산 표 {ref['fried']:.1f}, "
          f"통합 표 {ref['pooled']:.1f}, 직접 표 {ref['direct']:.1f} mg/dL")  # fmt: skip


def main() -> None:
    warnings.filterwarnings("ignore")
    m1, m2 = load("unified_pct_candidate_v0.1.json"), load("unified_pct_candidate_v0.2.json")
    assert m1["coef"] == m2["coef"] and m1["intercept"] == m2["intercept"] and m1["scaler_mean"] == m2["scaler_mean"]
    kn = quiet(U.load_knhanes)
    v2 = load("ldl_pct_by_age_v2.json")
    tables = {
        "fried": U.pct_table(kn, "fried"),
        "direct": U.pct_table(kn, "direct"),
        "pooled": {int(a): v for a, v in v2["pooled"].items()},
        "pooled_recomputed": pooled_table(kn, 0.5),
    }
    diff = max(np.max(np.abs(np.array(tables["pooled"][a]) - np.array(tables["pooled_recomputed"][a]))) for a in U.AGES)
    print(f"통합 표 JSON vs 재계산 최대 차이 {diff:.3f} mg/dL")
    u, _ = swan_all()
    print(f"SWAN 통합 코호트: 학습 {int((~u.hold).sum()):,}행, 홀드아웃 {int(u.hold.sum()):,}행(이미 사용, 보조)")
    r1_r2_r3b(u, m1, m2, tables)
    r3a(kn, m2, tables)
    r4(m1, m2, tables)
    r5(u, m1, m2, tables)
    pd.DataFrame(rows).to_csv(OUT_CSV, index=False, float_format="%.6g")
    print(f"\n저장: {OUT_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
