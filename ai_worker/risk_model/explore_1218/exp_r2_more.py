"""12/18 R² 추가 탐색: 아직 안 해 본 방향만. 집계만 출력. 홀드아웃 제외. CHARLS 안 씀.

실행 (저장소 루트): PYTHONPATH=. uv run --group analysis python ai_worker/risk_model/explore_1218/exp_r2_more.py

G1. 다른 지질로 흔들림 걸러내기: SWAN LDL-C = TC − HDL − TG/5. 이번 TG·HDL·TC가 "자기 평소"보다 얼마나 벗어났는지
    (이번 값 − 이전 평균)를 넣는다. 12/11에는 이번 TG·HDL 값만 넣어 봤다(+0.003).
G2. 이전 검사를 3개보다 많이 (최대 6개)
G3. 비선형 항 (제곱, 곱)
G4. 경과 연수별 변화량 R² (같은 모델)
G5. 목표 바꾸기: 도착 무렵 측정 3개 이상 평균, 창 ±2.5년
G6. 개인 내 흔들림이 큰 사람: 이전 값 SD가 큰 사람은 이번 값을 덜 믿도록 (이번 값 × SD 상호작용)
탐색이다. 여러 방법을 한꺼번에 비교한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from ai_worker.risk_model import ldl_forecast as lf
from ai_worker.risk_model import ldl_forecast_usual as usual_mod
from ai_worker.risk_model.model2_cohort import clean, visit_file
from ai_worker.risk_model.unified_pct_model import holdout_ids

sys.path.insert(0, str(Path(__file__).parent))
from exp_weights import HEAD, boot, chg, oof, pr  # noqa: E402

KMAX = 6
LABS = {"TRIGRES": "tg", "HDLRESU": "hdl", "CHOLRES": "tc"}


def labs(v: int) -> pd.DataFrame:
    path = visit_file(v)
    _, meta = pyreadstat.read_sav(path, metadataonly=True)
    use = {f"{k}{v}": n for k, n in LABS.items() if f"{k}{v}" in meta.column_names}
    raw, _ = pyreadstat.read_sav(path, usecols=["SWANID", *use])
    d = pd.DataFrame({"sid": raw.SWANID, "visit": v})
    for c, n in use.items():
        d[n] = clean(raw[c]).to_numpy()
    return d


def usual(p, m, win, nmin, name):
    t = m[["sid", "visit", "visit_t", "age_t"]].merge(
        p[["sid", "visit", "age", "ldl"]].rename(columns={"visit": "v2", "age": "a2", "ldl": "l2"}), on="sid"
    )
    t = t[(t.v2 > t.visit) & ((t.a2 - t.age_t).abs() <= win)]
    u = t.groupby(["sid", "visit", "visit_t"]).l2.agg(["mean", "size"]).reset_index()
    u = u[u["size"] >= nmin].rename(columns={"mean": name}).drop(columns="size")
    return m.merge(u, on=["sid", "visit", "visit_t"], how="left")


def build():
    p = lf.load_panel()
    h1, h2 = holdout_ids()
    p = p[~p.sid.isin(h1 | h2)]
    ex = pd.concat([labs(v) for v in [0, *lf.LIPID_VISITS]], ignore_index=True)
    p = p.merge(ex, on=["sid", "visit"], how="left")
    p["ltg"] = np.log(p.tg.clip(lower=20))
    m = lf.build_pairs(p)
    m = m.drop(columns=[c for c in ("ltg", "hdl", "tc", "tg") if c in m]).merge(
        p[["sid", "visit", "ltg", "hdl", "tc"]], on=["sid", "visit"], how="left"
    )
    s = m[["sid", "visit", "age"]].drop_duplicates()
    q = s.merge(
        p[["sid", "age", "ldl", "ltg", "hdl", "tc"]].rename(
            columns={"age": "age_p", "ldl": "ldl_p", "ltg": "ltg_p", "hdl": "hdl_p", "tc": "tc_p"}
        ),
        on="sid",
    )
    q["gap"] = q.age - q.age_p
    q = q[q.gap.between(*usual_mod.PRIOR_GAP)].sort_values("gap")
    q["lag"] = q.groupby(["sid", "visit"]).cumcount() + 1
    agg = {}
    for k in (3, KMAX):
        a = q[q.lag <= k].groupby(["sid", "visit"])
        agg[k] = a.agg(
            mean=("ldl_p", "mean"),
            n=("ldl_p", "size"),
            sd=("ldl_p", "std"),
            ltg=("ltg_p", "mean"),
            hdl=("hdl_p", "mean"),
            tc=("tc_p", "mean"),
        ).add_suffix(f"_{k}")
    m = m.merge(pd.concat(agg.values(), axis=1).reset_index(), on=["sid", "visit"], how="left")
    m = usual_mod.add_usual(p, m)
    m = usual(p, m, 1.5, 3, "usual3_t")
    m = usual(p, m, 2.5, 2, "usualw_t")
    m = m[(m.n_3 >= 1) & (m.usual_n >= usual_mod.USUAL_MIN)].reset_index(drop=True)
    m["mean3"] = m.mean_3
    m["tg_dev"] = m.ltg - m.ltg_3
    m["hdl_dev"] = m.hdl - m.hdl_3
    m["tc_dev"] = m.tc - m.tc_3
    m["nonhdl_dev"] = (m.tc - m.hdl) - (m.tc_3 - m.hdl_3)
    m["sd3"] = m.sd_3.fillna(m.sd_3.median())
    return p, m


def main():
    p, m = build()
    k3 = (np.round(m.h) == 3).to_numpy()
    ok = m[["tg_dev", "hdl_dev", "tc_dev"]].notna().all(axis=1).to_numpy()
    pr(
        f"대상 {len(m):,}쌍, {m.sid.nunique():,}명, 3년 쌍 {int(k3.sum()):,}. 지질 3종 이번·이전 모두 있음 {ok.mean():.1%}"
    )
    ref = oof(m, ["mean3"])

    def row(name, d, kk, pp, rr):
        dd = d[kk]
        lo, hi = boot(dd, rr[kk], pp[kk]) if rr is not None else (np.nan, np.nan)
        pr(
            f"| {name} | {chg(dd, pp[kk]):.3f} | {chg(dd, pp[kk], 'usual_t'):.3f} | {chg(d, pp):.3f} | {np.mean(np.abs(dd.ldl_t - pp[kk])):.2f} | "
            + ("기준 |" if rr is None else f"{lo:+.3f} ~ {hi:+.3f} |")
        )

    pr("\n=== G1. 다른 지질이 '자기 평소'에서 벗어난 정도 (지질 3종 다 있는 쌍) ===")
    d = m[ok].reset_index(drop=True)
    dk = (np.round(d.h) == 3).to_numpy()
    r = oof(d, ["mean3"])
    pr(HEAD)
    row("기준: 이번 LDL + 이전 평균", d, dk, r, None)
    row("+ 이번 TG·HDL 값 (12/11 방식)", d, dk, oof(d, ["mean3", "ltg", "hdl"]), r)
    row("+ TG 벗어남 (이번 − 이전 평균, 로그)", d, dk, oof(d, ["mean3", "tg_dev"]), r)
    row("+ TG·HDL 벗어남", d, dk, oof(d, ["mean3", "tg_dev", "hdl_dev"]), r)
    row("+ TG·HDL·TC 벗어남", d, dk, oof(d, ["mean3", "tg_dev", "hdl_dev", "tc_dev"]), r)
    row("+ non-HDL 벗어남", d, dk, oof(d, ["mean3", "nonhdl_dev"]), r)
    row("+ 이전 TC·HDL·TG 평균", d, dk, oof(d, ["mean3", "tc_3", "hdl_3", "ltg_3"]), r)
    row("+ 전부", d, dk, oof(d, ["mean3", "tg_dev", "hdl_dev", "tc_dev", "tc_3", "hdl_3", "ltg_3"]), r)

    pr("\n=== G2. 이전 검사 최대 6개 ===")
    pr(f"이전 검사 개수 분포(최대 6): {m.n_6.value_counts().sort_index().to_dict()}")
    m["mean6"] = m.mean_6
    pr(HEAD)
    row("최근 3개 평균 = 기준", m, k3, ref, None)
    row("최근 6개까지 평균", m, k3, oof(m, ["mean6"]), ref)
    row(
        "3개 평균 + 4~6번째 평균 따로",
        m,
        k3,
        oof(
            m.assign(
                old=np.where(m.n_6 > 3, (m.mean6 * m.n_6 - m.mean3 * m.n_3) / (m.n_6 - m.n_3).clip(lower=1), m.mean3)
            ),
            ["mean3", "old"],
        ),
        ref,
    )
    for c in (4, 5, 6):
        kk = (m.n_6 >= c).to_numpy()
        sub = m[kk].reset_index(drop=True)
        s3 = (np.round(sub.h) == 3).to_numpy()
        if s3.sum() >= 50:
            a, b = oof(sub, ["mean3"]), oof(sub, ["mean6"])
            pr(
                f"  이전 {c}개 이상 쌍 {len(sub):,} (3년 {int(s3.sum())}): 3개 평균 {chg(sub[s3], a[s3]):.3f}/{chg(sub[s3], a[s3], 'usual_t'):.3f} → 6개까지 {chg(sub[s3], b[s3]):.3f}/{chg(sub[s3], b[s3], 'usual_t'):.3f}"
            )

    pr("\n=== G3. 비선형 항 ===")
    for c in ("ldl", "mean3"):
        m[f"{c}2"] = (m[c] - 115) ** 2 / 100
    m["ldlxm"] = (m.ldl - 115) * (m.mean3 - 115) / 100
    m["dev"] = m.ldl - m.mean3
    m["absdev"] = m.dev.abs()
    m["h2"] = m.h**2
    m["ldlxsd"] = (m.ldl - 115) * m.sd3 / 10
    pr(HEAD)
    row("기준", m, k3, ref, None)
    row("+ 제곱·곱 (LDL², 평균², LDL×평균)", m, k3, oof(m, ["mean3", "ldl2", "mean32", "ldlxm"]), ref)
    row("+ 벗어남 크기 |이번−이전|", m, k3, oof(m, ["mean3", "absdev"]), ref)
    row("+ 경과²", m, k3, oof(m, ["mean3", "h2"]), ref)
    row("G6. + 이번 값 × 이전 값 들쭉날쭉(SD)", m, k3, oof(m, ["mean3", "sd3", "ldlxsd"]), ref)

    pr("\n=== G4. 경과 연수별 변화량 R² (기준 모델, 이전 값 없는 모델) ===")
    p0 = oof(m, [])
    pr("| 경과 | 쌍 | 이전 안 씀 (한 번/평소값) | 이전 평균 씀 (한 번/평소값) |\n|---|---|---|---|")
    for y in range(1, 8):
        kk = (np.round(m.h) == y).to_numpy()
        if kk.sum() >= 100:
            dd = m[kk]
            pr(
                f"| {y}년 | {int(kk.sum()):,} | {chg(dd, p0[kk]):.3f} / {chg(dd, p0[kk], 'usual_t'):.3f} | {chg(dd, ref[kk]):.3f} / {chg(dd, ref[kk], 'usual_t'):.3f} |"
            )

    pr("\n=== G5. 목표(채점 기준) 바꾸기, 3년 쌍 ===")
    for name, col in (
        ("평소값 (±1.5년, 2개 이상) = 지금", "usual_t"),
        ("±1.5년, 3개 이상", "usual3_t"),
        ("±2.5년, 2개 이상", "usualw_t"),
    ):
        kk = k3 & m[col].notna().to_numpy()
        dd = m[kk]
        pr(
            f"  {name}: 쌍 {int(kk.sum()):,}, 변화량 R² 이전 안 씀 {chg(dd, p0[kk], col):.3f} → 이전 평균 씀 {chg(dd, ref[kk], col):.3f}"
        )
    kk = k3 & m.usual3_t.notna().to_numpy() & (m.n_3 == 3).to_numpy()
    if kk.sum() >= 50:
        pr(
            f"  [최선 조합] 이전 3개 + 목표 3개 이상 평균: 쌍 {int(kk.sum())}, 변화량 R² {chg(m[kk], ref[kk], 'usual3_t'):.3f}"
        )


if __name__ == "__main__":
    main()
