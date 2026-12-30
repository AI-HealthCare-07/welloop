"""PHASE 8-1 — 모델 해석·하위 집단 (사전 기록 변경 기록 2026-12-08 PHASE 8). 학습 자료만 쓴다.

세 모델(P0 S3 LR, P1a S5 LR_스플라인, P2 K2 EBM)은 모두 가법 모델이라 변수별 기여도(로그 오즈)를 정확히
분해할 수 있다. 이 값이 곧 SHAP 값(가법 모델에서 정확)이므로 shap 라이브러리 없이 요약·의존도 그림을 그린다.
개별 사례는 실제 사람 대신 가상 인물로만 보인다(개인 단위 값 비공개).

실행:
    uv run --no-sync --with interpret --with matplotlib python -m ai_worker.risk_model.audit.phase8_interpret
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.inspection import partial_dependence, permutation_importance  # noqa: E402

from ai_worker.risk_model.audit.common import (  # noqa: E402
    P2_SETS,
    knhanes_p2,
    p1_labels,
    p2_features,
    swan_all,
    train_rows,
)
from ai_worker.risk_model.audit.phase4_algorithms import fast_auc, splits  # noqa: E402
from ai_worker.risk_model.audit.phase7_thresholds import model  # noqa: E402

OUT = Path("docs/planning/model_audit")
FIG = OUT / "figures"
plt.rcParams["font.family"] = "AppleGothic"
plt.rcParams["axes.unicode_minus"] = False

S3 = ["z", "age", "early", "late", "post"]
S5 = S3 + ["waist", "sbp"]
KO = {
    "z": "LDL 나이별 백분위(z)", "age": "나이", "stage": "폐경 단계", "waist": "허리둘레", "sbp": "수축기 혈압",
    "meno": "폐경 상태", "ysm": "폐경 후 경과 연수", "bmi": "체질량지수", "dbp": "이완기 혈압", "smoke": "현재 흡연",
    "alc": "음주 빈도", "aerobic": "유산소 신체활동", "edu": "교육", "inc": "가구 소득", "htn": "고혈압 진단",
    "bpmed": "혈압약 복용", "dm": "당뇨 진단", "fhx": "고지혈증 가족력", "menarche": "초경 연령", "preg": "임신 횟수",
    "oc": "경구피임약 경험",
}  # fmt: skip
STAGE_COLS = {"early", "late", "post"}
MENO_COLS = {"meno_nat", "meno_surg", "meno_oth"}


def _group(name: str) -> str:
    if name in STAGE_COLS:
        return "stage"
    if name in MENO_COLS:
        return "meno"
    return name


def contrib_lr(m, x, cols):
    """로지스틱: 계수 × 표준화 값(학습 평균 0). 폐경 단계·상태 더미는 하나로 합친다."""
    imp, sc, lr = m.steps[0][1], m.steps[1][1], m.steps[-1][1]
    phi = sc.transform(imp.transform(x)) * lr.coef_[0]
    return _merge(pd.DataFrame(phi, columns=cols))


def contrib_spline(m, x, cols):
    """스플라인 로지스틱: 변수별 기저 함수 × 계수의 합 − 학습 평균."""
    imp, sc, sp, lr = (s[1] for s in m.steps)
    b = sp.transform(sc.transform(imp.transform(x)))
    k = b.shape[1] // len(cols)
    phi = np.column_stack([b[:, i * k : (i + 1) * k] @ lr.coef_[0, i * k : (i + 1) * k] for i in range(len(cols))])
    return _merge(pd.DataFrame(phi, columns=cols)), k


def contrib_ebm(m, x):
    imp, ebm = m.steps[0][1], m.steps[-1][1]
    sc = ebm.eval_terms(imp.transform(x))
    return pd.DataFrame(sc, columns=list(ebm.term_names_))


def tname(t: str, cols: list[str], ko: bool = False) -> str:
    """EBM 항 이름(feature_0003, feature_0001 & feature_0010)을 변수 이름으로."""
    parts = [cols[int(x.split("_")[-1])] if x.startswith("feature_") else x for x in t.split(" & ")]
    return " × ".join(KO.get(_group(x), x) if ko else x for x in parts)


def _merge(df):
    out = pd.DataFrame(index=df.index)
    for c in df.columns:
        g = _group(c)
        out[g] = out.get(g, 0) + df[c]
    return out


def center(df, ref):
    return df - ref.mean()


def beeswarm(phi: pd.DataFrame, vals: pd.DataFrame, title: str, path: Path, top: int = 12):
    order = phi.abs().mean().sort_values(ascending=True).index[-top:]
    fig, ax = plt.subplots(figsize=(7.5, 0.45 * len(order) + 1.5))
    rng = np.random.default_rng(0)
    for i, f in enumerate(order):
        v = vals[f] if f in vals else pd.Series(np.zeros(len(phi)))
        r = v.rank(pct=True).fillna(0.5).to_numpy()
        ax.scatter(phi[f], i + rng.uniform(-0.25, 0.25, len(phi)), c=r, cmap="coolwarm", s=4, alpha=0.6)
    ax.set_yticks(range(len(order)), [KO.get(f, f) for f in order])
    ax.axvline(0, color="grey", lw=0.8)
    ax.set_xlabel("기여도 (로그 오즈, 학습 평균 대비 · 인과 효과 아님)")
    ax.set_title(title + "\n(색: 변수 값 순위, 파랑 낮음 → 빨강 높음)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def dependence(phi, vals, feats, title, path):
    fig, axes = plt.subplots(1, len(feats), figsize=(3.6 * len(feats), 3.2))
    for ax, f in zip(np.atleast_1d(axes), feats, strict=True):
        ax.scatter(vals[f], phi[f], s=4, alpha=0.4)
        ax.axhline(0, color="grey", lw=0.8)
        ax.set_xlabel(KO.get(f, f))
        ax.set_ylabel("기여도 (로그 오즈)")
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def pdp(m, x, cols, feats, title, path):
    fig, axes = plt.subplots(1, len(feats), figsize=(3.6 * len(feats), 3.2))
    rows = []
    for ax, f in zip(np.atleast_1d(axes), feats, strict=True):
        i = cols.index(f)
        r = partial_dependence(m, x, [i], grid_resolution=30, percentiles=(0.02, 0.98))
        g, a = r["grid_values"][0], r["average"][0]
        ax.plot(g, a * 100)
        ax.set_xlabel(KO.get(f, f))
        ax.set_ylabel("평균 예측 확률 (%)")
        rows += [
            {"model": title, "feature": f, "value": float(gv), "mean_pred": float(av)}
            for gv, av in zip(g, a, strict=True)
        ]
    fig.suptitle(f"부분 의존도 — {title}", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return rows


def oof_perm(est, x, y, g, cols, reps=1):
    """바깥 검증 폴드에서 순열 중요도(AUROC 감소). 더미 묶음은 묶어서 섞지 않고 열별로 낸 뒤 합친다."""
    sp = splits(y, g)[:reps]
    imp = np.zeros(len(cols))
    n = 0
    for rep in sp:
        for fi, ti in rep:
            m = clone(est).fit(x[fi], y[fi])
            r = permutation_importance(m, x[ti], y[ti], scoring="roc_auc", n_repeats=5, random_state=0)
            imp += r.importances_mean
            n += 1
    s = pd.Series(imp / n, index=cols)
    return s.groupby([_group(c) for c in cols]).sum().sort_values(ascending=False)


def cv_auc(est, x, y, g, reps=5):
    sp = splits(y, g)[:reps]
    tot = np.zeros(len(y))
    for rep in sp:
        p = np.zeros(len(y))
        for fi, ti in rep:
            p[ti] = clone(est).fit(x[fi], y[fi]).predict_proba(x[ti])[:, 1]
        tot += p
    return tot / len(sp)


def drop_one(name, d, cols, y, g):
    base = fast_auc(y, cv_auc(model(name), d[cols].to_numpy(float), y, g))
    rows = [{"dropped": "(없음)", "roc_auc": base, "d_auc": 0.0}]
    groups = sorted({_group(c) for c in cols}, key=lambda s: cols.index(next(c for c in cols if _group(c) == s)))
    for gname in groups:
        keep = [c for c in cols if _group(c) != gname]
        a = fast_auc(y, cv_auc(model(name), d[keep].to_numpy(float), y, g))
        rows.append({"dropped": gname, "roc_auc": a, "d_auc": a - base})
    return rows


def boot_auc(y, p, clusters, n=1000, seed=20261208):
    rng = np.random.default_rng(seed)
    uniq, inv = np.unique(clusters, return_inverse=True)
    idx = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    a = []
    for _ in range(n):
        ii = np.concatenate([idx[k] for k in rng.integers(0, len(uniq), len(uniq))])
        if 0 < y[ii].sum() < len(ii):
            a.append(fast_auc(y[ii], p[ii]))
    return np.percentile(a, [2.5, 97.5])


def subgroups(task, d, y, p, clusters, defs):
    rows = []
    for label, mask in defs:
        mask = np.asarray(mask)
        yy, pp = y[mask], p[mask]
        r = {"task": task, "subgroup": label, "n": int(mask.sum()), "events": int(yy.sum()),
             "obs_rate": float(yy.mean()) if mask.any() else np.nan, "mean_pred": float(pp.mean()) if mask.any() else np.nan}  # fmt: skip
        if yy.sum() >= 20 and (len(yy) - yy.sum()) >= 20:
            lo, hi = boot_auc(yy, pp, clusters[mask])
            r.update({"roc_auc": fast_auc(yy, pp), "lo": lo, "hi": hi})
        rows.append(r)
    return rows


def swan_race(sids):
    from ai_worker.risk_model.korea_check import race

    r = race()
    return pd.Series(sids).map(r).to_numpy()


def main() -> None:  # noqa: C901
    warnings.filterwarnings("ignore")
    FIG.mkdir(parents=True, exist_ok=True)
    imp_rows, drop_rows, sub_rows, pdp_rows, dir_rows, case_rows = [], [], [], [], [], []

    u, _ = swan_all()
    tr = p1_labels(train_rows(u))
    # ---- P0 S3 LR ----
    d0 = tr.reset_index(drop=True)
    x0, y0, g0 = d0[S3].to_numpy(float), d0.y.to_numpy(int), d0.sid.to_numpy()
    m0 = model("LR").fit(x0, y0)
    phi0 = contrib_lr(m0, x0, S3)
    vals0 = d0[S3].assign(stage=d0.stage.map({"pre": 0, "early": 1, "late": 2, "post": 3}))
    beeswarm(phi0, vals0, "P0 시연 모델(S3 로지스틱) 기여도 요약", FIG / "p0_shap_summary.png")
    dependence(phi0, vals0, ["z", "age"], "P0 기여도 의존도", FIG / "p0_shap_dependence.png")
    pdp_rows += pdp(m0, x0, S3, ["z", "age"], "P0 S3 LR", FIG / "p0_pdp.png")
    share = phi0.abs().mean() / phi0.abs().mean().sum()
    perm = oof_perm(model("LR"), x0, y0, g0, S3)
    for f in phi0.columns:
        imp_rows.append({"task": "P0", "model": "S3 LR", "feature": f, "mean_abs_contrib": phi0[f].abs().mean(),
                         "share": share[f], "perm_auc_drop": perm.get(f, np.nan)})  # fmt: skip
    drop_rows += [{"task": "P0", "model": "S3 LR", **r} for r in drop_one("LR", d0, S3, y0, g0)]
    lr = m0.steps[-1][1]
    for c, b, s in zip(S3, lr.coef_[0], m0.steps[1][1].scale_, strict=True):
        dir_rows.append(
            {"task": "P0", "feature": c, "or_per_sd": float(np.exp(b)), "or_per_unit": float(np.exp(b / s))}
        )
    p0 = cv_auc(model("LR"), x0, y0, g0)
    rc = swan_race(d0.sid)
    sub_rows += subgroups("P0", d0, y0, p0, g0, [
        ("전체", np.ones(len(y0), bool)),
        ("나이 46 미만", d0.age < 46), ("나이 46~49", d0.age.between(46, 49.999)), ("나이 50 이상", d0.age >= 50),
        ("폐경 전", d0.stage == "pre"), ("이행기 초기", d0.stage == "early"),
        ("이행기 후기", d0.stage == "late"), ("폐경 후", d0.stage == "post"),
        ("코호트 A", d0.src == d0.src.unique()[0]), ("코호트 B", d0.src != d0.src.unique()[0]),
        ("동아시아계(중국·일본)", np.isin(rc, [2, 3])), ("백인", rc == 4), ("흑인", rc == 1),
    ])  # fmt: skip
    for r in sub_rows:
        if r["subgroup"].startswith("코호트"):
            r["subgroup"] += f" ({d0.src.unique()[0] if r['subgroup'].endswith('A') else 'B'})"

    # ---- P1a S5 LR_스플라인 ----
    d1 = tr[tr.y_p1a.notna()].reset_index(drop=True)
    x1, y1, g1 = d1[S5].to_numpy(float), d1.y_p1a.to_numpy(int), d1.sid.to_numpy()
    m1 = model("LR_스플라인").fit(x1, y1)
    phi1, _ = contrib_spline(m1, x1, S5)
    phi1 = center(phi1, phi1)
    vals1 = d1[S5].assign(stage=d1.stage.map({"pre": 0, "early": 1, "late": 2, "post": 3}))
    beeswarm(phi1, vals1, "P1a 스플라인 로지스틱(S5) 기여도 요약", FIG / "p1a_shap_summary.png")
    dependence(phi1, vals1, ["z", "waist", "sbp"], "P1a 기여도 의존도", FIG / "p1a_shap_dependence.png")
    pdp_rows += pdp(m1, x1, S5, ["z", "waist", "sbp"], "P1a S5 LR_스플라인", FIG / "p1a_pdp.png")
    share = phi1.abs().mean() / phi1.abs().mean().sum()
    perm = oof_perm(model("LR_스플라인"), x1, y1, g1, S5)
    for f in phi1.columns:
        imp_rows.append({"task": "P1a", "model": "S5 LR_스플라인", "feature": f, "mean_abs_contrib": phi1[f].abs().mean(),
                         "share": share[f], "perm_auc_drop": perm.get(f, np.nan)})  # fmt: skip
    drop_rows += [{"task": "P1a", "model": "S5 LR_스플라인", **r} for r in drop_one("LR_스플라인", d1, S5, y1, g1)]

    # ---- P2 K2 EBM (+ K2 LR 방향 비교) ----
    k = p2_features(knhanes_p2())
    k = k[k.year < 2024].reset_index(drop=True)  # 2024 = 잠긴 시험 자료
    k2 = P2_SETS["K2"]
    x2, y2 = k[k2].to_numpy(float), k.y.to_numpy(int)
    m2 = model("EBM").fit(x2, y2)
    ebm = m2.steps[-1][1]
    terms = contrib_ebm(m2, x2)
    main_terms = [t for t in terms.columns if " & " not in t]
    phi2 = pd.DataFrame({t: terms[t] for t in main_terms})
    phi2.columns = [k2[int(t.split("_")[-1])] if t.startswith("feature_") else t for t in phi2.columns]
    inter = terms[[t for t in terms.columns if " & " in t]]
    phi2m = _merge(phi2)
    phi2m["상호작용 합"] = inter.sum(axis=1) if inter.shape[1] else 0.0
    vals2 = k[k2].copy()
    vals2["meno"] = k.meno_nat * 1 + k.meno_surg * 2 + k.meno_oth * 3
    beeswarm(phi2m, vals2, "P2 EBM(K2) 기여도 요약", FIG / "p2_shap_summary.png", top=14)
    top2 = [f for f in phi2m.abs().mean().sort_values(ascending=False).index if f in k2][:4]
    dependence(phi2m, vals2, top2, "P2 EBM 기여도 의존도 (상위 연속·이진 변수)", FIG / "p2_shap_dependence.png")
    pdp_rows += pdp(m2, x2, k2, [f for f in ["age", "waist", "ysm", "bmi"] if f in k2], "P2 k2 EBM", FIG / "p2_pdp.png")
    share = phi2m.abs().mean() / phi2m.abs().mean().sum()
    perm = oof_perm(model("EBM"), x2, y2, None, k2)
    for f in phi2m.columns:
        imp_rows.append({"task": "P2", "model": "K2 EBM", "feature": f, "mean_abs_contrib": phi2m[f].abs().mean(),
                         "share": share[f], "perm_auc_drop": perm.get(f, np.nan)})  # fmt: skip
    # 방향: EBM 기여도와 변수 값의 순위 상관, LR 오즈비
    mlr = model("LR").fit(x2, y2)
    b = mlr.steps[-1][1].coef_[0]
    for i, c in enumerate(k2):
        g = _group(c)
        v = k[c]
        ok = v.notna()
        rho = (
            pd.Series(phi2[c][ok].to_numpy()).corr(pd.Series(v[ok].to_numpy()), method="spearman")
            if c in phi2
            else np.nan
        )
        dir_rows.append(
            {"task": "P2", "feature": c, "group": g, "or_per_sd": float(np.exp(b[i])), "ebm_rank_corr": rho}
        )
    ebm_imp = pd.Series(ebm.term_importances(), index=ebm.term_names_).sort_values(ascending=False)
    ebm_imp.rename(index=lambda t: " & ".join(k2[int(s.split("_")[-1])] if s.startswith("feature_") else s
                                              for s in t.split(" & "))).to_csv(OUT / "phase8_ebm_term_importance.csv", header=["importance"], float_format="%.4f")  # fmt: skip
    p2o = cv_auc(model("EBM"), x2, y2, None, reps=2)
    sub_rows += subgroups("P2", k, y2, p2o, k.psu.to_numpy(), [
        ("전체", np.ones(len(y2), bool)), ("나이 40~49", k.age < 50), ("나이 50~64", k.age >= 50),
        ("월경 중", (k.meno_nat == 0) & (k.meno_surg == 0) & (k.meno_oth == 0)),
        ("자연 폐경", k.meno_nat == 1), ("수술 폐경", k.meno_surg == 1),
    ])  # fmt: skip

    # ---- 가상 인물 사례 ----
    from ai_worker.demo.personas import PERSONAS
    from ai_worker.demo.predict import predict_demo

    for ps in PERSONAS:
        r = predict_demo(ps.data)
        row = {"task": "P0", "case": ps.title, "branch": r["branch"], "prob": r["probability"]}
        if r["contributions"]:
            for it in r["contributions"]["items"]:
                row[it["feature"].split(" (")[0]] = it["value"]
        case_rows.append(row)
    med = pd.Series(np.nanmedian(x2, axis=0), index=k2)
    personas2 = {
        "가상 A · 45세 월경 중, 정상 체중, 가족력 없음": dict(age=45, meno_nat=0, meno_surg=0, meno_oth=0, ysm=0, bmi=21.5, waist=74, fhx=0),
        "가상 B · 55세 자연 폐경 5년, 허리 88, 가족력 있음": dict(age=55, meno_nat=1, ysm=5, bmi=25.5, waist=88, fhx=1),
        "가상 C · 60세 자연 폐경 10년, 당뇨·혈압약": dict(age=60, meno_nat=1, ysm=10, bmi=25, waist=86, dm=1, htn=1, bpmed=1),
    }  # fmt: skip
    for name, over in personas2.items():
        row_x = med.copy()
        for kk, vv in over.items():
            row_x[kk] = vv
        xx = row_x.to_numpy(float).reshape(1, -1)
        t = contrib_ebm(m2, xx).iloc[0]
        case_rows.append({"task": "P2", "case": name, "prob": float(m2.predict_proba(xx)[0, 1]),
                          "prob_k2_lr": float(mlr.predict_proba(xx)[0, 1]),
                          **{tname(c, k2, ko=True): round(float(v), 3) for c, v in t.items() if abs(v) >= 0.05}})  # fmt: skip

    for nm, rows in [("importance", imp_rows), ("drop_one", drop_rows), ("subgroups", sub_rows),
                     ("pdp", pdp_rows), ("direction", dir_rows), ("cases", case_rows)]:  # fmt: skip
        pd.DataFrame(rows).to_csv(OUT / f"phase8_{nm}.csv", index=False, float_format="%.4f")
    print("저장: phase8_*.csv, figures/*.png")


if __name__ == "__main__":
    main()
