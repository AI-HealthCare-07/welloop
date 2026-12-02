"""알고리즘 비교 탐색 — 모델 1·2 학습 세트 중첩 교차검증 (설계 v0.8 탐색 분석, 채택 아님).

목적
    현재 로지스틱 회귀(기준)보다 나은 알고리즘이 있는지, 같은 입력 변수로 학습 세트 안에서만 비교한다.
    홀드아웃(모델 1·2)은 이미 소진되어 쓰지 않는다. 결과가 좋아도 바로 채택하지 않고
    '검증 전 후보'로만 기록한다(DR-019·DR-026).

고정 내용 (실행 전에 정함)
    - 자료: 모델 1 학습 세트(lag_validation.load_train, C3 8변수), 모델 2 학습 세트(model2_model.build 후
      분할 시드 20261201의 학습 부분, FINAL 6변수). 입력 변수는 바꾸지 않는다.
    - 후보 5개 (아래 CANDIDATES). 기준은 현재 서비스 모델과 같은 파이프라인(튜닝 없음).
    - 중첩 교차검증: 바깥 5겹 × 반복 5회(시드 0~4), 안쪽 3겹에서 하이퍼파라미터를 로그 손실로 고른다.
      반복별 바깥 OOF 예측을 평균해 지표를 낸다(기존 v0.5~v0.7과 같은 방식, 반복 수만 5회).
    - 지표: AUROC, AUPRC, 10분위 ECE(DR-010 방식), Brier.
      기준 대비 차이: AUROC·ECE를 같은 사람 대응 부트스트랩 2,000회로 95% CI(lag_validation.paired_bootstrap).
    - 해석 규칙: CI가 0을 포함하면 "통계적으로 유의한 차이가 확인되지 않음". 동등성 근거로 쓰지 않는다.

주의
    - 집계 수치만 출력한다 (DR-015·DR-016). 사람별 예측값은 저장소 밖 캐시에만 둔다.
    - 실행 시간이 길어 후보별로 나눠 돌릴 수 있다: `--only m1:hgb`. 결과는 캐시에 저장되고 `--report`가 모은다.
    - 캐시마다 계산 당시 커밋·설정을 함께 저장하고, `--report`는 현재 코드와 다르면 경고한다(버전이 섞이지 않게).
    - 캐시에는 참여자별 예측값과 결과가 들어 있다. 분석이 끝나면 `--clean`으로 지운다.

실행
    uv run python -m ai_worker.risk_model.algo_compare            # 전부 계산 후 보고
    uv run python -m ai_worker.risk_model.algo_compare --only m1:mlp
    uv run python -m ai_worker.risk_model.algo_compare --report
    uv run python -m ai_worker.risk_model.algo_compare --clean     # 캐시 삭제
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

from ai_worker.risk_model.lag_validation import FEATURES as M1_FEATURES
from ai_worker.risk_model.lag_validation import ece10, load_train, make_model, paired_bootstrap
from ai_worker.risk_model.model2_model import FINAL as M2_FEATURES
from ai_worker.risk_model.model2_model import SPLIT_SEED as M2_SPLIT_SEED
from ai_worker.risk_model.model2_model import build

REPEATS = 5
OUTER_K = 5
INNER_K = 3
CONTINUOUS = ["AGE0", "WAIST0", "sbp", "LDLRESU0"]
CACHE = Path(os.environ.get("WELLOOP_ALGO_CACHE", Path.home() / ".cache" / "welloop_algo_compare"))


def code_commit() -> str:
    """분석 코드 폴더가 마지막으로 바뀐 커밋 — 문서만 바뀐 커밋에는 경고하지 않는다.
    git이 없거나 저장소가 아니면(zip으로 받은 경우 등) "unknown"으로 두고 계산은 계속한다."""
    here = Path(__file__).resolve().parent
    try:
        rev = subprocess.run(["git", "log", "-1", "--format=%h", "--", "."], capture_output=True, text=True, cwd=here)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], capture_output=True, text=True, cwd=here)
    except OSError:
        return "unknown"
    if rev.returncode != 0 or not rev.stdout.strip():
        return "unknown"
    return rev.stdout.strip() + ("+수정됨" if dirty.stdout.strip() else "")


def clean_cache() -> None:
    """이 스크립트가 만든 파일만 지운다. 폴더는 비었을 때만 지운다(환경변수로 넓은 경로를 지정한 경우 대비)."""
    removed = 0
    names = "|".join(NAMES)
    if CACHE.is_dir():
        for f in CACHE.iterdir():
            if f.is_file() and re.fullmatch(rf"m[12]_(y\.npy|({names})(\.npy|_meta\.json|_params\.txt))", f.name):
                f.unlink()
                removed += 1
        if not any(CACHE.iterdir()):
            CACHE.rmdir()
    print(f"캐시 파일 {removed}개 삭제: {CACHE}")


def settings() -> dict:
    """캐시와 함께 저장할 계산 조건. 하나라도 다르면 같은 표에 섞으면 안 된다."""
    grids = {c: repr(g) for c, (_, g) in candidates(M1_FEATURES).items()}
    return {
        "commit": code_commit(),
        "repeats": REPEATS,
        "outer_k": OUTER_K,
        "inner_k": INNER_K,
        "grids": grids,
    }


def spline_model(features: list[str]):
    cont = [i for i, c in enumerate(features) if c in CONTINUOUS]
    rest = [i for i, c in enumerate(features) if c not in CONTINUOUS]
    pre = ColumnTransformer(
        [
            ("spline", make_pipeline(SimpleImputer(strategy="median"), SplineTransformer(degree=3)), cont),
            ("linear", SimpleImputer(strategy="median"), rest),
        ]
    )
    return make_pipeline(pre, StandardScaler(), LogisticRegression(max_iter=5000))


def candidates(features: list[str]) -> dict[str, tuple[object, dict | None]]:
    return {
        "lr": (make_model(), None),
        "lr_reg": (
            make_pipeline(
                SimpleImputer(strategy="median"),
                StandardScaler(),
                LogisticRegression(solver="liblinear", max_iter=5000),
            ),
            {"logisticregression__penalty": ["l1", "l2"], "logisticregression__C": [0.01, 0.03, 0.1, 0.3, 1.0]},
        ),
        "spline": (
            spline_model(features),
            {
                "columntransformer__spline__splinetransformer__n_knots": [3, 4, 5],
                "logisticregression__C": [0.1, 1.0],
            },
        ),
        "hgb": (
            HistGradientBoostingClassifier(min_samples_leaf=20, random_state=0),
            {"learning_rate": [0.03, 0.1], "max_depth": [2, 3], "max_iter": [100, 300]},
        ),
        "mlp": (
            make_pipeline(
                SimpleImputer(strategy="median"), StandardScaler(), MLPClassifier(max_iter=2000, random_state=0)
            ),
            {"mlpclassifier__hidden_layer_sizes": [(4,), (8,), (16,)], "mlpclassifier__alpha": [1e-3, 1e-2, 1e-1]},
        ),
    }


NAMES = {
    "lr": "기준: 로지스틱 (현재 모델)",
    "lr_reg": "규제 로지스틱 (L1·L2)",
    "spline": "스플라인 로지스틱",
    "hgb": "부스팅 (HGB)",
    "mlp": "신경망 (은닉층 1개)",
}


def load(model: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    with contextlib.redirect_stdout(io.StringIO()):
        if model == "m1":
            train, feats = load_train(), M1_FEATURES
        else:
            d, _ = build()
            train, _ = train_test_split(d, test_size=0.3, stratify=d.y, random_state=M2_SPLIT_SEED)
            feats = M2_FEATURES
    return train[feats].to_numpy(dtype=float), train.y.to_numpy().astype(int), feats


def nested_oof(model: str, cand: str) -> None:
    x, y, feats = load(model)
    est, grid = candidates(feats)[cand]
    total = np.zeros(len(y))
    chosen: Counter[str] = Counter()
    for seed in range(REPEATS):
        outer = StratifiedKFold(OUTER_K, shuffle=True, random_state=seed)
        for fit_idx, test_idx in outer.split(x, y):
            if grid is None:
                fitted = make_model().fit(x[fit_idx], y[fit_idx])
            else:
                inner = StratifiedKFold(INNER_K, shuffle=True, random_state=1000 + seed)
                search = GridSearchCV(est, grid, scoring="neg_log_loss", cv=inner, n_jobs=-1)
                search.fit(x[fit_idx], y[fit_idx])
                fitted = search.best_estimator_
                chosen[str(sorted(search.best_params_.items()))] += 1
            total[test_idx] += fitted.predict_proba(x[test_idx])[:, 1]
    CACHE.mkdir(parents=True, exist_ok=True)
    np.save(CACHE / f"{model}_{cand}.npy", total / REPEATS)
    np.save(CACHE / f"{model}_y.npy", y)
    (CACHE / f"{model}_{cand}_meta.json").write_text(json.dumps(settings(), ensure_ascii=False), encoding="utf-8")
    (CACHE / f"{model}_{cand}_params.txt").write_text(
        "\n".join(f"{n}회 {p}" for p, n in chosen.most_common()), encoding="utf-8"
    )
    print(f"{model}:{cand} 계산 완료 (n={len(y)}, 발생 {int(y.sum())})")


def check_meta(model: str, cand: str, now: dict) -> str:
    f = CACHE / f"{model}_{cand}_meta.json"
    if not f.exists():
        return "  ⚠ 계산 조건 기록 없음 (이전 버전 캐시) — 다시 계산 권장"
    old = json.loads(f.read_text(encoding="utf-8"))
    diff = [k for k in now if old.get(k) != now[k]]
    return f"  ⚠ 현재 코드와 계산 조건이 다름: {', '.join(diff)} (캐시 {old.get('commit')})" if diff else ""


def report() -> None:
    now = settings()
    print(f"현재 코드 {now['commit']}")
    print(f"중첩 교차검증: 바깥 {OUTER_K}겹 × 반복 {REPEATS}회, 안쪽 {INNER_K}겹(로그 손실로 선택). 홀드아웃 미사용")
    for model, title in [("m1", "모델 1 (C3 8변수)"), ("m2", "모델 2 (6변수)")]:
        if not (CACHE / f"{model}_y.npy").exists():
            print(f"\n=== {title}: 미계산 ===")
            continue
        y = np.load(CACHE / f"{model}_y.npy")
        ref = np.load(CACHE / f"{model}_lr.npy")
        print(f"\n=== {title} 학습 세트 n={len(y)}, 발생 {int(y.sum())} ({y.mean() * 100:.1f}%) ===")
        print("  후보 | AUROC | AUPRC | ECE | Brier | 기준 대비 AUROC 차이 (95% CI) | ECE 차이 %p (95% CI)")
        for cand, name in NAMES.items():
            path = CACHE / f"{model}_{cand}.npy"
            if not path.exists():
                print(f"  {name}: 미계산")
                continue
            warn = check_meta(model, cand, now)
            if warn:
                print(warn)
            p = np.load(path)
            line = (
                f"  {name} | {roc_auc_score(y, p):.3f} | {average_precision_score(y, p):.3f} | "
                f"{ece10(y, p):.1f}% | {brier_score_loss(y, p):.4f}"
            )
            if cand != "lr":
                d_auc, d_ece = paired_bootstrap(y, ref, p)
                line += f" | {d_auc} | {d_ece}"
            print(line)
        print("  선택된 하이퍼파라미터 (바깥 25개 접힘 중 횟수, 상위 2개)")
        for cand in NAMES:
            f = CACHE / f"{model}_{cand}_params.txt"
            if f.exists():
                top = f.read_text(encoding="utf-8").splitlines()[:2]
                print(f"    {cand}: " + " / ".join(top))


def main() -> None:
    warnings.filterwarnings("ignore", category=ConvergenceWarning)
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="m1:hgb 처럼 하나만 계산")
    ap.add_argument("--report", action="store_true", help="캐시에 있는 결과만 보고")
    ap.add_argument("--clean", action="store_true", help="캐시(참여자별 예측값) 삭제")
    a = ap.parse_args()
    if a.clean:
        clean_cache()
        return
    if a.only:
        model, cand = a.only.split(":")
        nested_oof(model, cand)
        return
    if not a.report:
        for model in ["m1", "m2"]:
            for cand in NAMES:
                nested_oof(model, cand)
    report()


if __name__ == "__main__":
    main()
