"""모델 1 적용 연령 확대 대안 검토 (설계 v0.6 4.4절).

검토하는 대안
    1. 나이 변수를 뺀 7변수 모델 — C3 대비 성능·보정 (학습 세트 교차검증)
    2. SWAN 후속 방문(V1)을 새 기준 시점으로 쓴 코호트 — 53세 이상 인원·발생 건수와,
       기존 C3(V0 학습)를 그 코호트에 적용했을 때 나이 처리 방식별(그대로 / 52세로 상한 / 나이 제외) 보정
    3. 기준 시점 V1·V3·V4 코호트 — 53세 이상의 예측 대비 실제 발생(O/E)을 같은 기준 시점의 52세 이하와 비교
       - V8 이후 공개본에는 지질 검사값이 없다. LDL로 발생을 확인할 수 있는 V7까지만 추적한다.
         그래서 추적 기간이 V1 5년(V2~V6), V3 4년(V4~V7), V4 3년(V5~V7)로 다르다.
       - 모델 예측은 5년 확률이라 추적이 짧으면 실제가 낮게 나온다. 그래서 53세 이상의 기대 발생을
         같은 기준 시점 52세 이하의 O/E로 보정해 비교한다 (추적 기간 차이를 상쇄하기 위함).
       - V3·V4의 흡연은 '지난 방문 이후 규칙적 흡연'(SMOKERE)이라 기저의 '현재 흡연'과 정의가 다르다.
       - 53세 이상은 한 사람이 여러 기준 시점에 해당하면 가장 이른 기준 시점만 쓴다.
         52세 이하(보정 기준)는 각 기준 시점의 대상자를 모두 쓴다. 신뢰구간은 사람 단위로 다시 뽑는다.

주의
    - 홀드아웃을 쓰지 않는다 (DR-019). V1 코호트도 학습 세트 참여자만 쓴다.
    - 집계 수치만 출력한다 (DR-015·DR-016).
    - V1 코호트의 결과는 V1 이후 5년(V3~V6) 안의 LDL 160 이상 또는 지질강하제 시작이다.
      V2에는 지질 검사가 없어 swan_eda와 같이 판정 방문에서 빠진다.
    - V1의 흡연은 '현재 흡연'(SMOKER1, 0/1)이라 기저 정의와 같다.
    - V1에는 기저와 같은 호르몬제 문항이 없다. SWAN은 호르몬제 사용자를 별도 폐경 단계 코드로 분류하므로
      폐경 전·이행기 초기 코드(5·4)만 남겨 갈음한다.
    - V3 이후를 기준 시점으로 쓰려면 5년 뒤(V8) 자료가 필요한데 받지 않았다.

실행
    uv run python -m ai_worker.risk_model.age_extension
"""

from __future__ import annotations

import glob

import numpy as np
import pandas as pd
import pyreadstat
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from ai_worker.risk_model.eda.swan_eda import DATA_DIR, VISITS, clean, judgeable, load_followup, sav_path
from ai_worker.risk_model.lag_validation import FEATURES, ece10, load_train, make_model, paired_bootstrap, yes

REPEATS = 20
BOOT_SEED = 20261130
N_BOOT = 2000
INDEX_VISITS = (1, 3, 4)
LAST_LDL_VISIT = 7  # V8 이후 공개본에는 지질 검사값이 없다
EXTRA_VISITS = {2: "ICPSR_29401"}  # 지질 검사가 없어 swan_eda.VISITS에 없는 방문 (지질강하제 복용만 있음)
NO_AGE = [c for c in FEATURES if c != "AGE0"]
AGE_CAP = 52


def oof(train: pd.DataFrame, features: list[str]) -> np.ndarray:
    y = train.y.to_numpy()
    total = np.zeros(len(train))
    for seed in range(REPEATS):
        for fit_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=seed).split(train, y):
            model = make_model().fit(train.iloc[fit_idx][features].to_numpy(), y[fit_idx])
            total[test_idx] += model.predict_proba(train.iloc[test_idx][features].to_numpy())[:, 1]
    return total / REPEATS


def no_age_report(train: pd.DataFrame) -> None:
    y = train.y.to_numpy()
    p_c3, p_7 = oof(train, FEATURES), oof(train, NO_AGE)
    d_auc, d_ece = paired_bootstrap(y, p_c3, p_7)
    print("=== 1. 나이 변수를 뺀 7변수 모델 (학습 세트 교차검증) ===")
    print(f"  C3 AUROC {roc_auc_score(y, p_c3):.3f}, ECE {ece10(y, p_c3):.1f}%")
    print(f"  7변수 AUROC {roc_auc_score(y, p_7):.3f}, ECE {ece10(y, p_7):.1f}%  차이 AUROC {d_auc}, ECE(%p) {d_ece}")
    bands = pd.cut(train.AGE0, [41, 44, 47, 50, 52], labels=["42-44", "45-47", "48-50", "51-52"])
    for band in bands.cat.categories:
        m = (bands == band).to_numpy()
        print(
            f"    {band}세 n={m.sum()}, 실제 {y[m].mean() * 100:.1f}%, "
            f"C3 예측 {p_c3[m].mean() * 100:.1f}%, 7변수 예측 {p_7[m].mean() * 100:.1f}%"
        )


def v1_cohort(train: pd.DataFrame) -> pd.DataFrame:
    """학습 세트 참여자의 V1 방문을 기준 시점으로 한 코호트. 열 이름은 기저 변수 이름에 맞춘다."""
    raw, _ = pyreadstat.read_sav(sav_path(1))
    raw = raw.set_index("SWANID").reindex(train.index)
    smoker = clean(raw["SMOKER1"])
    if not set(smoker.dropna().unique()) <= {0.0, 1.0}:
        raise ValueError("SMOKER1 코딩이 0/1이 아닙니다.")
    d = pd.DataFrame(
        {
            "AGE0": clean(raw["AGE1"]),
            "WAIST0": clean(raw["WAIST1"]),
            "status": clean(raw["STATUS1"]),
            "HOTFLAS0": clean(raw["HOTFLAS1"]),
            "NITESWE0": clean(raw["NITESWE1"]),
            "smoke_now": smoker,
            "sbp": pd.concat([clean(raw["SYSBP11"]), clean(raw["SYSBP21"])], axis=1).mean(axis=1),
            "LDLRESU0": clean(raw["LDLRESU1"]),
            "off": yes(clean(raw["CHOLST11"])) == False,  # noqa: E712 — 미복용 확인만
        },
        index=train.index,
    )
    d["peri"] = (d.status == 4).astype(float)
    d = d[d.status.isin([4, 5]) & d.off & (d.LDLRESU0 < 160)]
    # 결과: V1 이후 5년(방문 2~6) 안의 발생. 판정 가능한 방문이 없거나 기간 끝까지 관찰되지 않은 음성은 뺀다
    fu = load_followup()
    f = fu[fu.visit.between(2, 6) & fu.SWANID.isin(d.index)]
    event = f.groupby("SWANID").apply(lambda g: bool((g.ldl >= 160).any() or g.med.any()))
    last_obs = fu[judgeable(fu)].groupby("SWANID").visit.max()
    in_window = f[judgeable(f)].SWANID.unique()
    d["y"] = event.reindex(d.index).fillna(False).astype(bool)
    keep = d.y | (last_obs.reindex(d.index) >= 6)
    return d[keep & d.index.isin(in_window)]


def v1_report(train: pd.DataFrame) -> None:
    d = v1_cohort(train).dropna(subset=FEATURES)
    y = d.y.to_numpy()
    print("\n=== 2. V1을 기준 시점으로 한 코호트 (학습 세트 참여자, 8개 입력이 모두 있는 사람) ===")
    print(f"  n={len(d)}, 발생 {int(y.sum())}건 ({y.mean() * 100:.1f}%), 나이 {d.AGE0.min():.0f}~{d.AGE0.max():.0f}세")
    old = (d.AGE0 >= 53).to_numpy()
    print(f"  53세 이상 n={old.sum()}, 발생 {int(y[old].sum())}건")

    c3 = make_model().fit(train[FEATURES], train.y)
    seven = make_model().fit(train[NO_AGE], train.y)
    capped = d[FEATURES].copy()
    capped["AGE0"] = capped["AGE0"].clip(upper=AGE_CAP)
    preds = {
        "C3 나이 그대로": c3.predict_proba(d[FEATURES])[:, 1],
        f"C3 나이 {AGE_CAP}세 상한": c3.predict_proba(capped)[:, 1],
        "7변수(나이 제외)": seven.predict_proba(d[NO_AGE])[:, 1],
    }
    for name, p in preds.items():
        line = (
            f"  [{name}] 전체 AUROC {roc_auc_score(y, p):.3f}, ECE {ece10(y, p):.1f}%, 예측 평균 {p.mean() * 100:.1f}%"
        )
        line += f" / 53세 이상 예측 평균 {p[old].mean() * 100:.1f}% (실제 {y[old].mean() * 100:.1f}%)"
        print(line)


def visit_path(v: int) -> str:
    if v in VISITS:
        return sav_path(v)
    hits = glob.glob(str(DATA_DIR / EXTRA_VISITS[v] / "DS0001" / "*-Data.sav"))
    if not hits:
        raise FileNotFoundError(f"V{v} 자료가 없습니다")
    return hits[0]


def followup_long() -> pd.DataFrame:
    """V1~V7의 LDL과 지질강하제 복용(True/False/결측). V2는 LDL이 없다."""
    frames = []
    for v in range(1, LAST_LDL_VISIT + 1):
        raw, _ = pyreadstat.read_sav(visit_path(v))
        ldl = clean(raw[f"LDLRESU{v}"]) if f"LDLRESU{v}" in raw else pd.Series(np.nan, index=raw.index)
        med = yes(clean(raw[f"CHOLST1{v}"]))
        frames.append(pd.DataFrame({"SWANID": raw.SWANID, "visit": v, "ldl": ldl.to_numpy(), "med": med.to_numpy()}))
    return pd.concat(frames, ignore_index=True)


def index_cohort(v: int, train: pd.DataFrame, fu: pd.DataFrame) -> pd.DataFrame:
    raw, _ = pyreadstat.read_sav(visit_path(v))
    raw = raw.set_index("SWANID").reindex(train.index)
    if v == 1:
        smoke = clean(raw["SMOKER1"])
        if not set(smoke.dropna().unique()) <= {0.0, 1.0}:
            raise ValueError("SMOKER1 코딩이 0/1이 아닙니다.")
    else:
        smoke = yes(clean(raw[f"SMOKERE{v}"])).astype(float)
    d = pd.DataFrame(
        {
            "AGE0": clean(raw[f"AGE{v}"]),
            "WAIST0": clean(raw[f"WAIST{v}"]),
            "status": clean(raw[f"STATUS{v}"]),
            "HOTFLAS0": clean(raw[f"HOTFLAS{v}"]),
            "NITESWE0": clean(raw[f"NITESWE{v}"]),
            "smoke_now": smoke,
            "sbp": pd.concat([clean(raw[f"SYSBP1{v}"]), clean(raw[f"SYSBP2{v}"])], axis=1).mean(axis=1),
            "LDLRESU0": clean(raw[f"LDLRESU{v}"]),
            "off": yes(clean(raw[f"CHOLST1{v}"])) == False,  # noqa: E712
        },
        index=train.index,
    )
    d["peri"] = (d.status == 4).astype(float)
    d = d[d.status.isin([4, 5]) & d.off & (d.LDLRESU0 < 160)].dropna(subset=FEATURES)
    years = min(5, LAST_LDL_VISIT - v)
    win = fu[fu.visit.between(v + 1, v + years) & fu.SWANID.isin(d.index)]
    hit = (win.ldl >= 160) | (win.med == True)  # noqa: E712
    event = hit.groupby(win.SWANID).any()
    ok = win.ldl.notna() | (win.med == True)  # noqa: E712
    last = fu[fu.ldl.notna() | (fu.med == True)].groupby("SWANID").visit.max()  # noqa: E712
    d["y"] = event.reindex(d.index).fillna(False).astype(bool)
    keep = d.y | (last.reindex(d.index) >= v + years)
    d = d[keep & d.index.isin(win.SWANID[ok].unique())].copy()
    d["index_visit"], d["years"] = v, years
    return d


def multi_index_report(train: pd.DataFrame) -> None:
    fu = followup_long()
    data = pd.concat([index_cohort(v, train, fu) for v in INDEX_VISITS])
    data["old"] = data.AGE0 >= 53
    # 53세 이상은 사람당 가장 이른 기준 시점 하나, 52세 이하는 기준 시점마다 모두
    data = data.reset_index().sort_values("index_visit")
    data = pd.concat([data[~data.old], data[data.old].drop_duplicates("SWANID")]).set_index("SWANID")
    c3 = make_model().fit(train[FEATURES], train.y)
    seven = make_model().fit(train[NO_AGE], train.y)
    capped = data[FEATURES].copy()
    capped["AGE0"] = capped["AGE0"].clip(upper=AGE_CAP)
    preds = {
        "C3 나이 그대로": c3.predict_proba(data[FEATURES])[:, 1],
        f"C3 나이 {AGE_CAP}세 상한": c3.predict_proba(capped)[:, 1],
        "7변수(나이 제외)": seven.predict_proba(data[NO_AGE])[:, 1],
    }
    print("\n=== 3. 기준 시점 V1·V3·V4 코호트 (학습 세트 참여자) ===")
    for v in INDEX_VISITS:
        m = data.index_visit == v
        for grp, g in [("52세 이하", ~data.old), ("53세 이상", data.old)]:
            mm = (m & g).to_numpy()
            p = preds["C3 나이 그대로"][mm]
            yy = data.y.to_numpy()[mm]
            print(
                f"  V{v}({int(data.years[m].iloc[0])}년 추적) {grp}: n={mm.sum()}, 발생 {int(yy.sum())}건 "
                f"({yy.mean() * 100:.1f}%), C3 예측 평균 {p.mean() * 100:.1f}%"
            )
    y = data.y.to_numpy()
    old = data.old.to_numpy()
    iv = data.index_visit.to_numpy()

    def ratio(idx: np.ndarray, p: np.ndarray) -> float:
        """53세 이상 O / (같은 기준 시점 52세 이하 O/E로 보정한 53세 이상 E)."""
        o53, e53 = 0.0, 0.0
        for v in INDEX_VISITS:
            young = idx[(iv[idx] == v) & ~old[idx]]
            older = idx[(iv[idx] == v) & old[idx]]
            if len(young) == 0 or len(older) == 0 or p[young].sum() == 0:
                continue
            o53 += y[older].sum()
            e53 += p[older].sum() * y[young].sum() / p[young].sum()
        return o53 / e53 if e53 > 0 else np.nan

    ages = data.AGE0[data.old]
    print(
        f"  53세 이상 합계 n={old.sum()}, 발생 {int(y[old].sum())}건, 나이 {ages.min():.0f}~{ages.max():.0f}세 "
        f"(53세 {int((ages == 53).sum())}명, 54세 {int((ages == 54).sum())}명, 55세 이상 {int((ages >= 55).sum())}명)"
    )
    rng = np.random.default_rng(BOOT_SEED)
    rows = np.arange(len(data))
    ids = data.index.to_numpy()
    by_person = [rows[ids == pid] for pid in np.unique(ids)]
    for name, p in preds.items():
        point = ratio(rows, p)
        boots = []
        for _ in range(N_BOOT):
            pick = rng.integers(0, len(by_person), len(by_person))
            boots.append(ratio(np.concatenate([by_person[i] for i in pick]), p))
        lo, hi = np.nanpercentile(boots, [2.5, 97.5])
        print(f"  [{name}] 53세 이상 실제/기대 (52세 이하 기준 보정) {point:.2f} ({lo:.2f}~{hi:.2f})")


def main() -> None:
    train = load_train()
    print(f"학습 세트 {len(train)}명 — 홀드아웃 미사용")
    no_age_report(train)
    v1_report(train)
    multi_index_report(train)


if __name__ == "__main__":
    main()
