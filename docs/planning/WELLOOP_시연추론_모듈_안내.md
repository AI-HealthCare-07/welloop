# WELLOOP 교육용 시연 추론 모듈 안내

> **국건영 자료 출처:** 국민건강영양조사, 2022-2024. 질병관리청 (The Korea National Health and Nutrition Examination Survey (KNHANES), 2022-2024. Korea Disease Control and Prevention Agency). 원시자료는 반출하지 않았고 집계 결과만 적었다(국건영 원시자료 이용지침 제8조).

- 작성: 김도엽 (AI 모델링) · 2026-12-07
- 대상: 프론트(시연 화면 `/demo`), 백엔드(참고)
- 코드: `ai_worker/demo/predict.py`, `ai_worker/demo/personas.py`, 테스트 `ai_worker/demo/tests/test_predict.py`
- 모델: `unified-pct-v0.2-candidate` (계수는 v0.1·커밋 7f34ad8과 같고, 백분위 표만 직접·계산 통합 표로 바꿈, 2026-12-08 팀 결정·DR-030). 모델이 바뀌어도 함수 사용법은 그대로 둔다
- 근거: REQ-PRED-014 교육용 시연 모드(PR #92 제안), #92 리뷰의 DR-030 제안(시연 모델·데이터 조건)

---

## 1. 무엇을 하나

가상 인물 한 명의 입력을 받아 다음을 돌려준다.

1. 시연용 A/B/C 판정과 사유
2. B 분기일 때 3년 내 LDL-C 160 이상 또는 지질강하제 시작 확률(연구용 복합 결과)
3. 입력별 기여도(로지스틱 회귀의 정확한 SHAP 값, 로그 오즈 단위)
4. 같은 나이 한국 여성 중 LDL-C 위치(5 단위 백분위)
5. 화면에 항상 고정할 표시 문구와 모델 버전

**실제 사용자 데이터에는 쓰지 않는다.** 실제 계정의 입력·건강기록을 넣지 않고, 결과를 실제 계정에 저장하지 않는다(REQ-PRED-006·011, PR #92).

외부 의존성이 없다(표준 라이브러리만). 저장된 집계표·계수 JSON만 읽으므로 원자료 없이 어디서나 돈다.

---

## 2. 사용법

```python
from ai_worker.demo.predict import DemoInput, predict_demo, compare_ldl
from ai_worker.demo.personas import PERSONAS, LDL_COMPARISON_BASE, LDL_COMPARISON_VALUES

result = predict_demo(PERSONAS[2].data)          # 가상 인물 한 명
rows = compare_ldl(LDL_COMPARISON_BASE, LDL_COMPARISON_VALUES)  # 출발 LDL-C만 다른 가상 인물 비교
```

### 2.1 입력 `DemoInput`

| 필드 | 형식 | 설명 |
|---|---|---|
| `age` | int | LDL-C 검사 당시 만 나이 |
| `stage` | `pre` / `early` / `late` / `post` / `unknown` | 폐경 전 / 이행기 초기 / 이행기 후기 / 폐경 후 / 판정 불가 |
| `ldl` | float 또는 None | LDL-C (mg/dL). 없으면 A 분기 |
| `ldl_method` | `direct` / `friedewald` / `unknown` | v0.2부터 계산에 쓰지 않는다(측정 방법 미수집, 모든 입력에 통합 표). 예전 호출과의 호환을 위해 남겨 둔 필드 |
| `tg_status` | `lt400` / `ge400` / `unknown` | 같은 검사의 중성지방 상태. 기본값 `unknown`이라 B 예시는 `lt400`을 넣어야 한다 |
| `diagnosed` | bool | 고LDL콜레스테롤혈증 진단 |
| `on_lipid_drug` | bool | 지질강하제 현재 복용 |
| `menstrual_confounder` | bool | Q0 월경 기반 분류 제한 조건 해당 |

### 2.2 출력 (B 분기 예: 가상 인물 3)

```json
{
  "model_version": "unified-pct-v0.2-candidate",
  "labels": ["가상 데이터 · 교육용 · 예방 효과 아님", "검증되지 않은 연구용 모델", "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님"],
  "branch": "B",
  "reasons": [],
  "horizon_years": 3,
  "outcome": "3년 내 LDL-C 160 mg/dL 이상 또는 지질강하제 시작 (연구용 복합 결과)",
  "probability": 0.4676,
  "contributions": {
    "unit": "로그 오즈 (학습 평균 대비, 인과 효과 아님)",
    "baseline_probability": 0.0474,
    "items": [
      {"feature": "LDL-C 백분위", "value": 1.5318},
      {"feature": "나이", "value": 0.8193},
      {"feature": "폐경 단계 (이행기 후기)", "value": 0.5203}
    ]
  },
  "ldl_percentile": {"rank": 80, "label": "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 80번째쯤", "table": "pooled"},
  "notes": []
}
```

- A·C 분기는 `probability`·`contributions`가 `null`이고 `reasons`에 코드와 안내 문구가 들어간다.
- `ldl_percentile`은 분기와 상관없이 LDL-C가 있고 나이가 40~59세면 채운다. 예를 들어 나이 때문에 C가 된 58세도 위치는 보여 줄 수 있다.
- `baseline_probability`는 모든 입력이 학습 평균일 때의 확률이다. 기여도 합 = 로그 오즈(확률) − 로그 오즈(기준 확률).

### 2.3 판정 사유 코드

| 분기 | 코드 | 조건 |
|---|---|---|
| C | `diagnosed_or_medicated` | 진단 또는 지질강하제 복용 |
| C | `ldl_ge_160` | LDL-C 160 이상 |
| C | `tg_ge_400` | 중성지방 400 이상 |
| C | `tg_unknown` | 중성지방 상태 미확인 (LDL-C가 있을 때만, #128) |
| C | `menstrual_confounder` | Q0 해당 |
| C | `stage_unknown` | 폐경 단계 판정 불가 |
| C | `age_out_of_range` | 검사 당시 나이가 학습 범위(42~56세) 밖 |
| C | `ldl_out_of_range` | LDL-C 25 미만 |
| A | `ldl_missing` | 다른 조건은 충족하고 LDL-C만 없음 |

C 조건이 하나라도 있으면 LDL-C가 없어도 C다. 단, `tg_unknown`은 LDL-C가 있을 때만 붙고, LDL-C가 없으면 A(`ldl_missing`)다. 실제 계정에서는 LDL-C 유효기간(2년)이 지난 경우도 LDL-C가 없는 것과 같게 A다(#128). 시연은 유효기간을 쓰지 않는다. 시연과 프로젝트 B 분기 예측은 같은 적용 조건을 쓴다(DR-030).

---

## 3. 가상 인물 (`personas.py`)

직접 만든 값이다. SWAN·국건영·NHANES의 개별 기록을 복사하거나 조금 바꾼 값이 아니다(DR-015·016).

| key | 인물 | 분기 | 3년 확률 | LDL-C 위치 |
|---|---|---|---|---|
| `p44_pre_low` | 44세 · 폐경 전 · LDL-C 105 | B | 2.4% | 40번째쯤 |
| `p48_early_mid` | 48세 · 이행기 초기 · 138 | B | 18.9% | 75번째쯤 |
| `p51_late_high` | 51세 · 이행기 후기 · 152 | B | 46.8% | 80번째쯤 |
| `p54_post_mid` | 54세 · 폐경 후 · 128 | B | 19.6% | 50번째쯤 |
| `p47_early_noldl` | 47세 · 이행기 초기 · LDL-C 없음 | A | — | — |
| `p50_late_ge160` | 50세 · 이행기 후기 · 168 | C (`ldl_ge_160`) | — | 90번째쯤 |
| `p58_post_age` | 58세 · 폐경 후 · 122 | C (`age_out_of_range`) | — | 40번째쯤 |

**출발 LDL-C 비교** (`compare_ldl`, 48세 · 이행기 초기)

| LDL-C | 100 | 115 | 130 | 145 | 155 |
|---|---|---|---|---|---|
| 3년 확률 | 2.7% | 6.8% | 14.0% | 24.5% | 34.4% |
| 위치 | 25번째쯤 | 45번째쯤 | 65번째쯤 | 80번째쯤 | 85번째쯤 |

---

## 4. 화면 규칙 (반드시 지킬 것)

| 규칙 | 내용 | 근거 |
|---|---|---|
| 고정 표시 | `labels` 세 문구와 `model_version`을 시연 화면에 항상 보여 준다 | REQ-PRED-014, DR-013 |
| 분리 | 실제 서비스 탭(예: "내 건강")이 아니라 분리된 시연 화면에서만 보여 준다. 실제 계정 데이터를 불러오지 않는다 | REQ-PRED-014 |
| LDL-C 비교 표현 | `compare_ldl`은 "출발 LDL-C가 다른 가상 인물끼리 비교"로 설명한다. "LDL이 내려가서 위험이 줄었다", 같은 사람의 월별 추이처럼 그리지 않는다 | SR-028·029, REQ-DASH-004 |
| 생활습관 효과 | 허리둘레·혈압·챌린지 달성률을 예측 변화와 나란히 놓지 않는다. 통합 모델은 이 값들을 입력으로 쓰지 않는다 | SR-029, 통합 모델 탐색 결과 |
| 기여도 | "주요 요인" 정도로 표시하고 원인으로 쓰지 않는다. LDL-C 백분위가 가장 크게 나오는 것이 정상이다 | SR-027, REQ-PRED-009 |
| 백분위 문구 | "같은 나이 한국 여성 100명을 LDL-C 낮은 순으로 세우면 ○번째쯤". "상위 ○%", "위험군"은 쓰지 않는다 | 법률·의학적 검토서 3.2 |
| A·C 예시 | B 인물만 보여 주지 말고 A·C 예시를 함께 둔다 | #92 리뷰 |
| 확률 표현 | "연구용 모델이 계산한 3년 값"으로 쓰고 "발병 확률", "당신의 위험"으로 쓰지 않는다 | SR-040 |

---

## 5. 검증

- **학습 모델과 일치 (v0.1 확인, v0.2도 계수·계산식이 같음):** 통합 코호트 1,679명 전원을 이 모듈과 sklearn 파이프라인에 각각 넣었을 때 최대 확률 차이가 0.00005였다. 출력을 소수 넷째 자리에서 반올림해서 생기는 차이다.
- **테스트 17개 통과** (`uv run pytest ai_worker/demo/tests`): 분기, 고정 표시, 기여도 합, LDL-C 증가에 따른 단조 증가, 측정 방법 무시·통합 표 사용, 통합 표가 직접·계산 표 사이에 있음, v0.2가 v0.1 계수를 그대로 씀, C 사유별 판정, 백분위 5 단위 반올림(0.5는 올림, TS와 같게).
- `ruff check`, `ruff format`, `mypy ai_worker/demo` 통과.
- 이 테스트는 `app/tests`가 아니라서 CI(`scripts/ci/run_test.sh`)에는 아직 들어가지 않는다. CI에 넣을지는 명석님·승환님과 정한다.

---

## 6. 남은 일

| 항목 | 담당 | 비고 |
|---|---|---|
| 통합 후보 채택 여부 | 팀 (#94 결정 ①) | REQ-PRED-014는 아직 "모델 1·2의 동작"으로 적혀 있다. 채택되지 않으면 모델 파일과 판정 조건을 기존 모델 기준으로 바꾼다 |
| ~~시연용 엔드포인트 또는 정적 JSON~~ | — | **해결:** 프론트에서 브라우저 계산(`frontend/src/logic/demoPredict.ts`). 엔드포인트가 필요 없다. 파이썬 모듈과 결과가 같은지는 `npm run check:demo`로 확인 |
| 시연 화면 | — | **해결:** `/demo`에 연결함. 챌린지 데모(아티팩트)의 옛 예측 카드는 은지님 쪽에서 내리거나 `/demo`로 안내 |
| 시연 모드 진입 방식·SHAP 포함 여부 | 팀 (TBD-009) | 기여도 출력은 준비돼 있고, 쓸지 말지는 화면에서 정한다 |
