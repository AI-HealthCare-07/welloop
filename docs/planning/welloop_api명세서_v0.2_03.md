<!-- 03 START -->
# WELLOOP API 명세서 v0.2 — 영역 03 (모델 적용 조건 판정·예측·SHAP·건강지표 기록·대시보드)

## 03. 모델 적용 조건 판정 · AI 예측 · SHAP · 건강지표 기록 · 대시보드

* **관련 테이블**: `users`(`sex`, `birth_date` 참조), `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions`(B 분기 예측 이력), `health_logs`, `blood_pressure_logs`, `sleep_logs`, `record_change_logs`, `safety_alerts`, `checkup_records`, `questionnaires`, `exercise_logs`, `weekly_summaries`, `user_care_plans`(제안)
* **관련 요구사항**: `REQ-PRED-001~014`, `REQ-LOG-002`, `REQ-LOG-005~007`, `REQ-DASH-001~005`, `DR-004`, `DR-007~013`, `DR-021~023`, `DR-030`, `NFR-103`, `SR-011~013`, `SR-021`, `SR-025`, `SR-027~029`, `SR-035`, `SR-037`, `SR-040`
* **공통 Enum 정의 (ERD v3.0 정합)**:
  * `Model_branch`: `A` (LDL-C 외 조건 충족, 활용 가능한 LDL-C 없음 → 예측 없음) / `B` (통합 모델 적용 조건 충족 → 3년 예측 및 SHAP 제공) / `C` (적용 조건 미충족 또는 확인 불가 — C 우선)
  * `Model_name`: `UNIFIED` (통합 모델 `unified-pct-v0.1-candidate`, 현재 B 분기 적용 모델 `DR-030`) / `MODEL_1`·`MODEL_2` (연구 이력 보존용, 서비스 계산 미사용)
  * `Care_track`: `PREVENTION` (예방 흐름) / `MANAGEMENT` (관리 흐름 — 진단·복약자) / `PENDING_VISIT` (LDL-C 160 이상 진료 여부 재확인 대기 — 예측 보류)
  * `Determination_status`: `DONE` (판정 완료) / `INPUT_ERROR` (입력 오류 — 수정 요청) / `FAILED` (처리 실패·시스템 장애 `REQ-PRED-012` — 정상 결과 및 과거 DONE 대체 표시 금지)
  * `Provision_status`: `NOT_APPROVED` (사용자 제공 미승인) / `LEGAL_REVIEW_PENDING` (법적 검토 미완료) / `APPROVED` (사용자 제공 승인)
  * `Determination_trigger` *(`REQ-PRED-005`)*: `INITIAL` (초기 평가 완료) / `CHECKUP_UPDATE` (LDL-C·TG 상태·검사일 입력·수정·삭제) / `PROFILE_UPDATE` (Q0~Q2·진단·복약·생년월일·성별 변경) / `LDL_EXPIRED` (LDL-C 유효기간 1년 경과 → A 재판정, 이전 예측 이력 유지) / `AGE_BOUNDARY` (A 분기 현재 만 나이가 적용 연령 경계 통과) / `USER_REQUEST` (사용자 직접 재판정 요청)
  * `Reason_code` *(ERD v3.0 `determination_reasons` 12종)*:
    * `[C]`: `MALE` (남성) / `OUT_OF_AGE_RANGE` (LDL-C 검사 당시 만 42~56세 밖, LDL-C 없으면 현재 만 나이) / `MENOPAUSE_UNKNOWN` (폐경 단계 판단 불가) / `MENSTRUAL_CONFOUNDER` (Q0 해당·모름) / `EXISTING_HIGH_LDL` (고LDL 진단·지질강하제 현재 복용·모름) / `LDL_OVER_160` (`160 <= LDL-C < 190`) / `LDL_OVER_190` (`LDL-C >= 190`) / `LDL_TG_OVER_400` (같은 검사 TG 400 이상) / `INPUT_OUT_OF_RANGE` (LDL-C 25 미만) / `REQUIRED_INPUT_MISSING` (통합 모델 미사용, Enum 값만 유지)
    * `[A]`: `LDL_MISSING` (LDL-C 없음) / `LDL_EXPIRED` (LDL-C 유효기간 1년 초과)
  * `Bp_measure_timing` *(`SR-035`)*: `JUST_NOW` (방금) / `TODAY` (오늘) / `ONE_TWO_DAYS_AGO` (1~2일 전) / `THREE_PLUS_DAYS_AGO` (3일 이상 전/그 외)
  * `Alert_type`: `EMERGENCY_119` / `REMEASURE` / `CONTACT_CLINICIAN` / `CLINIC_VISIT` / `CONSULT`

> **실제 출시 제한 및 시연 모드 안내 (`SR-040`, `REQ-PRED-014`)**: 본 영역의 B 분기 예측·SHAP(`20`~`24번`) 및 대시보드 `latest_prediction`은 교육·연구용 프로젝트 구현 범위이며, 실제 상용 출시 시에는 예측·SHAP 및 내부 추론(`risk_predictions` 생성)을 제외한다. 별도의 교육용 시연 모드(`/demo`)는 프론트엔드 브라우저 자체 계산(`demoPredict.ts`)으로 동작하므로 백엔드 API를 두지 않는다.

### 03 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 20 | `POST` | `/api/v1/determinations` | 통합 모델 적용 조건 판정(A/B/C) 및 B 분기 예측·SHAP 실행 | P0 | `REQ-PRED-001~013`, `DR-030` |
| 21 | `GET` | `/api/v1/determinations/latest` | 최신 판정 결과 및 B 분기 예측·SHAP 조회 (`FAILED` 대체 금지) | P0 | `REQ-DASH-003`, `REQ-PRED-012` |
| 22 | `GET` | `/api/v1/determinations` | 모델 적용 판정 및 B 분기 예측 이력 목록 조회 | P0 | `REQ-PRED-011`, `DR-013` |
| 23 | `POST` | `/api/v1/determinations/recheck` | 건강정보·검사값 변경 또는 사용자 요청(`USER_REQUEST`) 재판정 | P0 | `REQ-PRED-005` |
| 24 | `POST` | `/api/v1/predictions/reevaluate` | 입력 변경에 따른 B 분기 위험도·SHAP 재평가 (새 행 저장) | P0 | `REQ-DASH-004`, `REQ-PRED-011` |
| 25 | `POST` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 (`health_logs`, 추정값 금지) | P0 | `REQ-LOG-002`, `DR-023` |
| 26 | `GET` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 목록 조회 | P0 | `REQ-LOG-002`, `SR-037` |
| 27 | `PATCH` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 수정 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28 | `DELETE` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 삭제 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-1 | `POST` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 (`measure_timing`, `is_remeasure`, `SR-035`) | P0 | `REQ-LOG-002`, `NFR-103`, `SR-035` |
| 28-2 | `GET` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 목록 조회 | P0 | `REQ-LOG-002`, `SR-037` |
| 28-3 | `PATCH` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 수정 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-4 | `DELETE` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 삭제 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-5 | `POST` | `/api/v1/sleep-logs` | 수면·기상 시간 기록 (`slept_at`, `woke_at`, `sleep_hours`) | P1 | `REQ-LOG-007`, `SR-037` |
| 28-6 | `GET` | `/api/v1/sleep-logs` | 수면·기상 시간 기록 내역 조회 | P1 | `REQ-LOG-007`, `SR-003`, `SR-037` |
| 29 | `GET` | `/api/v1/dashboard` | 건강 추적 대시보드 통합 조회 (실측 추이·달성률·최근 예측 분리) | P0 | `REQ-DASH-001~005`, `SR-012` |

---

### 20. 통합 모델 적용 조건 판정(A/B/C) 및 B 분기 예측·SHAP 실행 · P0

* **Method / Endpoint**: `POST /api/v1/determinations` *(기존 `/api/v1/predictions` 경로 별칭 지원 가능)*
* **Description**: `users`(`sex`, `birth_date`), 최신 완료 문진(`questionnaire_id`), 검진 기록(`checkup_record_id`)을 바탕으로 통합 모델(`UNIFIED`, `unified-pct-v0.1-candidate`, `DR-030`) 적용 조건을 판정해 `model_determinations`와 `determination_reasons`에 저장한다. `branch == "B"`인 경우 `risk_predictions`에 3년 예측 확률(`probability`)과 재현용 최소 입력(`input_snapshot`: LDL-C·측정 방법·백분위 z·검사일, 검사 당시 만 나이, 현재 폐경 단계·응답일)을 저장하고, **3변수 SHAP(`LDL-C 백분위`, `검사 당시 나이`, `현재 폐경 단계`)은 DB에 저장하지 않고 실시간 계산하여 함께 반환**한다(`REQ-PRED-006`, `009~011`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`, `status = RESTRICTED`는 `403 USER_RESTRICTED`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "questionnaire_id": 105,
  "checkup_record_id": 52,
  "trigger_type": "INITIAL"
}
```
* **Response Body (`201 Created` — `B` 분기 예시)**:
```json
{
  "determination_id": 301,
  "prediction_id": 201,
  "questionnaire_id": 105,
  "checkup_record_id": 52,
  "trigger_type": "INITIAL",
  "status": "DONE",
  "branch": "B",
  "care_track": "PREVENTION",
  "applied_model": "UNIFIED",
  "model_version": "unified-pct-v0.1-candidate",
  "prediction_horizon_years": 3,
  "provision_status": "NOT_APPROVED",
  "policy_version": "elig-v3.0",
  "reason_codes": [],
  "prediction": {
    "outcome_definition": "LDL-C 검사일부터 3년 이내 LDL-C 160 mg/dL 이상 또는 지질강하제 시작 (연구용 복합 결과)",
    "probability": 0.1542,
    "ldl_percentile_table_used": "DIRECT",
    "input_snapshot": {
      "ldl_cholesterol": 138,
      "ldl_measure_method": "DIRECT",
      "ldl_percentile_z": 0.5244,
      "checkup_date": "2026-11-15",
      "age_at_checkup": 48,
      "menopause_status": "EARLY_PERI",
      "menopause_responded_on": "2026-12-08"
    },
    "shap": {
      "unit": "로그 오즈 (학습 평균 대비, 인과 효과 아님)",
      "items": [
        {
          "feature": "LDL_PERCENTILE",
          "label": "LDL-C 백분위",
          "value": 0.9913,
          "direction": "INCREASE",
          "is_modifiable": false,
          "note": "실제 검사값 기반 항목이에요. 관리 방법은 의료진 상담과 진료지침 생활요법을 참고해 주세요."
        },
        {
          "feature": "AGE_AT_CHECKUP",
          "label": "검사 당시 나이",
          "value": 0.2997,
          "direction": "INCREASE",
          "is_modifiable": false,
          "note": "바꿀 수 없는 개인 특성이에요."
        },
        {
          "feature": "MENOPAUSE_STATUS",
          "label": "현재 폐경 단계 (이행기 초기)",
          "value": 0.0089,
          "direction": "INCREASE",
          "is_modifiable": false,
          "note": "바꿀 수 없는 개인 특성이에요."
        }
      ]
    },
    "stage_uncertainty_notice": null
  },
  "disclaimers": [
    "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
    "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
    "확률 값이 실제보다 높게 잡혀 있을 수 있어요."
  ],
  "safety_alert": null,
  "determined_at": "2026-12-08T14:20:00+09:00"
}
```
* **Response Body (`201 Created` — `C` 분기 예시)**:
```json
{
  "determination_id": 302,
  "prediction_id": null,
  "questionnaire_id": 106,
  "checkup_record_id": 53,
  "trigger_type": "INITIAL",
  "status": "DONE",
  "branch": "C",
  "care_track": "PENDING_VISIT",
  "applied_model": null,
  "model_version": null,
  "prediction_horizon_years": null,
  "provision_status": "NOT_APPROVED",
  "policy_version": "elig-v3.0",
  "reason_codes": ["LDL_OVER_160"],
  "reason_messages": [
    "LDL-C가 160 mg/dL 이상으로 확인되어 신규 발생 예측 대상에서 제외돼요. 검사 결과는 의료진과 상의해 보세요."
  ],
  "prediction": null,
  "disclaimers": ["모델 적용 조건 판정은 의학적 진단이 아니에요."],
  "safety_alert": { "alert_type": "CONSULT", "reason_code": "LDL_OVER_160" },
  "determined_at": "2026-12-08T14:22:00+09:00"
}
```
* **Status Code**: `201 Created` / `200 OK` (`status = FAILED` 처리 실패 대체 경로 — 과거 DONE 대체 표시 금지 `REQ-PRED-012`) / `400 Bad Request` (`status = INPUT_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `users`, `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions` · `REQ-PRED-001~013`, `DR-010`, `DR-013`, `DR-022`, `DR-030`, `SR-012`, `SR-027`, `SR-040`
* **비고**:
  * **이행기 후기·폐경 후 불확실성 고정 안내 (`REQ-PRED-006`, `#102`)**: `menopause_status`가 `LATE_PERI` 또는 `POST`인 B 분기 응답에는 `stage_uncertainty_notice`에 `"이 단계는 값이 크게 달라질 수 있어요"`를 고정 반환하며, 확률 범위(구간)는 표시하지 않는다.
  * **금지 표현 및 노출 제한 (`SR-012`, `REQ-PRED-013`)**: 위험 등급·점수·지수·신호등·상대위험도 필드는 응답에 포함하지 않으며, 개인별 `probability`와 `shap`은 본인 결과 화면·대시보드 외 관리자·로그·알림·리포트·LLM에 노출하지 않는다.
  * **기준 확률 미반환 (`REQ-PRED-006`, `SR-012`)**: 학습 평균 기준 확률(`baseline_probability`)은 상대위험도("평균의 N배")로 오인될 수 있으므로 API 응답에 포함하지 않는다.
  * **LDL-C 측정 방법 필드 (`#116 결정 전 임시`)**: `ldl_measure_method`와 `ldl_percentile_table_used`는 `#116` 결정 전 임시 필드다(`DR-022`, `TBD-005`). ⓐ 결과지 표기 기록 방식으로 확정 시 16-1·17번에 측정 방법 입력 경로를 추가하고, **ⓑ 모든 사용자에게 통합 표를 일괄 적용하는 방식으로 확정 시 `ldl_measure_method` 등 측정 방법 구분 칸은 삭제**한다.

---

### 21. 최신 분기 판정 및 B 분기 예측·SHAP 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations/latest`
* **Description**: 사용자의 가장 최근 판정 행(`determined_at` 최신)과 B 분기인 경우 최신 예측·SHAP 결과를 조회한다. 가장 최근 시도가 `status == "FAILED"`이면 과거 `DONE` 결과로 대체하지 않고 `FAILED` 상태를 그대로 반환하며(`REQ-PRED-012`), LDL-C 유효기간(1년) 경과로 `branch == "A"`(`LDL_EXPIRED`)가 된 경우에도 기존 `risk_predictions` 이력은 삭제하지 않고 유지한다(`REQ-PRED-007`, `011`).
* **인증**: 필요 (본인 열람 권리 보장 `SR-037`)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**: `20번` 응답 본문과 동일
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-003`, `REQ-PRED-007`, `REQ-PRED-012`, `SR-037`

---

### 22. 모델 적용 판정 및 예측 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations`
* **Description**: 사용자의 판정 이력(`model_determinations`·`determination_reasons`)과 연결된 B 분기 예측 이력(`risk_predictions`: `probability`, `model_version`, 적용한 백분위 표 `ldl_percentile_table_used` `(#116 결정 대기)`)을 최신순으로 조회한다(`REQ-PRED-011`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `status` (`DONE` | `FAILED` | `ALL`, 기본 `ALL`), `page` (기본 `1`), `size` (기본 `10`)
* **Response Body (`200 OK`)**:
```json
{
  "items": [
    {
      "determination_id": 310,
      "prediction_id": 205,
      "trigger_type": "CHECKUP_UPDATE",
      "status": "DONE",
      "branch": "B",
      "care_track": "PREVENTION",
      "applied_model": "UNIFIED",
      "model_version": "unified-pct-v0.1-candidate",
      "prediction_horizon_years": 3,
      "provision_status": "NOT_APPROVED",
      "policy_version": "elig-v3.0",
      "reason_codes": [],
      "probability": 0.1542,
      "ldl_percentile_table_used": "DIRECT",
      "determined_at": "2026-12-08T15:00:00+09:00"
    }
  ],
  "total": 1,
  "page": 1,
  "size": 10,
  "disclaimer": "판정 및 예측 이력은 실제 혈액검사 결과와 구분되며, 질환의 호전이나 치료 효과를 의미하지 않습니다."
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-PRED-011`, `DR-013`, `SR-037`

---

### 23. 모델 적용 조건 재판정 (사용자 요청 재판정 포함) · P0

* **Method / Endpoint**: `POST /api/v1/determinations/recheck`
* **Description**: `CHECKUP_UPDATE`, `PROFILE_UPDATE`(Q0~Q2·진단·복약·생년월일·성별 변경), `LDL_EXPIRED`(1년 경과), `AGE_BOUNDARY`, `USER_REQUEST` 계기로 전체 적용 조건을 재판정하고 새 판정 이력을 저장한다(`REQ-PRED-005`). B 분기이면 최신 입력으로 예측·SHAP을 새 행으로 함께 갱신한다(`REQ-DASH-004`). 건강정보 동의(`HEALTH_DATA`) 철회 시에는 재판정하지 않고 미판정(동의 철회) 상태로 처리한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**: `{ "trigger_type": "USER_REQUEST" }`
* **Response Body (`201 Created`)**: `20번` 응답 구조 + `"previous_branch": "A"`, `"branch_changed": true`
* **Status Code**: `201 Created` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-PRED-005`, `REQ-DASH-004`, `TBD-007`

---

### 24. 최신 정보 기반 위험도 재평가 요청 · P0

* **Method / Endpoint**: `POST /api/v1/predictions/reevaluate`
* **Description**: 모델 입력(LDL-C 검사값·검사일, 현재 폐경 단계) 변경 시 적용 조건을 재판정하고, B 분기이면 통합 모델(`UNIFIED`) 예측과 SHAP을 재산출하여 **`risk_predictions`에 새 행으로 저장(이전 행 덮어쓰기 금지)**한다(`REQ-DASH-004`, `REQ-PRED-011`). `model_determinations`에는 요청에 전달된 `trigger_type`(`CHECKUP_UPDATE` | `PROFILE_UPDATE` | `USER_REQUEST`, 기본 `USER_REQUEST`)을 기록한다. 챌린지 달성률이나 실천 기록으로 위험도를 조정하지 않으며(`SR-028`), 실제 출시 시에는 제외한다(`SR-040`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "questionnaire_id": 112,
  "checkup_record_id": 58,
  "trigger_type": "CHECKUP_UPDATE"
}
```
* **Response Body (`201 Created`)**: `20번` 응답 본문과 동일
* **Status Code**: `201 Created` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (존재하지 않거나 **타인 소유의 `questionnaire_id`·`checkup_record_id` 접근 시** `SR-003`)
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-004`, `REQ-PRED-005`, `REQ-PRED-011`, `SR-028~029`, `SR-040`

---

### 25. 체중·실측 허리둘레 기록 · P0

* **Method / Endpoint**: `POST /api/v1/health-logs`
* **Description**: ERD v3.0 `health_logs`에 따라 체중(`weight`) 및 **줄자로 직접 측정한 실측 허리둘레(`waist_size`, 추정값 저장 금지 `DR-023`)**를 측정일(`log_date`)과 함께 기록한다(`REQ-LOG-002`). 하루 여러 번 기록해도 덮어쓰지 않고 모두 보존한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "log_date": "2026-12-08",
  "weight": 57.8,
  "waist_size": 80.5
}
```
* **Response Body (`201 Created`)**:
```json
{
  "health_log_id": 88,
  "log_date": "2026-12-08",
  "weight": 57.8,
  "waist_size": 80.5,
  "created_at": "2026-12-08T07:31:00+09:00"
}
```
* **Status Code**: `201 Created` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `health_logs` · `REQ-LOG-002`, `DR-023`, `NFR-103`

---

### 26. 체중·실측 허리둘레 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/health-logs`
* **Description**: 기록한 체중 및 실측 허리둘레 내역을 최신순으로 조회한다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`)
* **Response Body (`200 OK`)**: `items[]` (`health_log_id`, `log_date`, `weight`, `waist_size`, `created_at`, `updated_at`), `total`, `page`, `size`
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `health_logs` · `REQ-LOG-002`, `SR-003`, `SR-037`

---

### 27. 체중·실측 허리둘레 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/health-logs/{health_log_id}`
* **Description**: 본인의 체중·실측 허리둘레 기록을 수정하고 변경 컬럼명(`changed_fields`, 이전 수치 미보존)을 `record_change_logs`(30일 보관 후 파기)에 기록한다(`REQ-LOG-005`).
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `health_log_id` (bigint)
* **Request Body**: `{ "waist_size": 80.0 }`
* **Response Body (`200 OK`)**: 수정된 `health_logs` 객체 반환
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `health_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-037`

---

### 28. 체중·실측 허리둘레 기록 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/health-logs/{health_log_id}`
* **Description**: 본인의 체중·실측 허리둘레 기록 1건을 삭제하고 `record_change_logs`에 삭제 메타데이터(30일 보관 후 파기)를 남긴다(`REQ-LOG-005`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `health_log_id` (bigint)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `health_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-037`

---

### 28-1. 가정혈압 기록 (`blood_pressure_logs` · 안전 프로토콜) · P0

* **Method / Endpoint**: `POST /api/v1/blood-pressure-logs`
* **Description**: ERD v3.0 `blood_pressure_logs`에 따라 가정혈압(`pressure_systolic`, `pressure_diastolic` 둘 다 필수), 측정 일시(`measured_at`), 측정 시점 분류(`measure_timing`), 재측정 여부(`is_remeasure`)를 기록하고 `SR-035` 안전 프로토콜을 독립 적용한다(`REQ-LOG-002`, `NFR-103`).
  * `has_emergency_symptom: true`이면 수치·시점과 무관하게 `EMERGENCY_119` 최우선 반환, `is_physical` 챌린지 `SAFETY_HOLD` 전환 및 모든 챌린지 실천 독려 중단.
  * `THREE_PLUS_DAYS_AGO`는 기록만 보존하고 현재 급성 판정에 미사용.
  * `JUST_NOW`·`TODAY`·`ONE_TWO_DAYS_AGO`에서 이상 혈압(`SBP > 180` 또는 `DBP > 120`, `SBP < 90` 또는 `DBP < 60`)이 **최초 확인된 시점부터 즉시 `is_physical` 챌린지를 `SAFETY_HOLD`로 제한**하고(`safety_alerts.restricts_challenge = true`), 1~2분 재측정(`REMEASURE`)을 권고한다. 재측정 후에도 고혈압 지속 시 `CONTACT_CLINICIAN`, 저혈압·증상 지속 시 `CLINIC_VISIT`을 안내한다.
  * **재측정 미실시·거부 및 제한 해제 조건 (`SR-035`, `TBD-015`)**: 재측정을 하지 않거나 거절해도 이상 혈압을 해소 상태로 변경하지 않고 안전 제한을 유지한다. 비응급 이상 혈압은 재측정 정상·증상 없음 확인 후 다음 날부터 해제하며, 응급 의심으로 제한된 경우에는 사용자가 의료진에게 활동 재개 가능 여부를 확인했다는 표시 후 다음 날부터 해제한다(사용자 확인 버튼은 의학적 판정이나 면책 근거가 아님).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "measured_at": "2026-12-08T07:30:00+09:00",
  "pressure_systolic": 182,
  "pressure_diastolic": 122,
  "measure_timing": "JUST_NOW",
  "is_remeasure": false,
  "has_emergency_symptom": false,
  "confirm_extreme_value": false
}
```
* **Response Body (`201 Created`)**:
```json
{
  "bp_log_id": 41,
  "measured_at": "2026-12-08T07:30:00+09:00",
  "pressure_systolic": 182,
  "pressure_diastolic": 122,
  "measure_timing": "JUST_NOW",
  "is_remeasure": false,
  "safety_alert": {
    "alert_type": "REMEASURE",
    "reason_code": "BP_HIGH_180_120",
    "restricts_challenge": true,
    "title": "1~2분간 안정을 취한 뒤 혈압을 다시 측정해 주세요",
    "message": "수축기 혈압 180 mmHg 초과 또는 이완기 혈압 120 mmHg 초과가 확인되었습니다. 응급 증상이 있다면 즉시 119에 연락하시고, 증상이 없다면 1~2분 안정 후 재측정해 주세요."
  },
  "created_at": "2026-12-08T07:31:00+09:00"
}
```
* **Status Code**: `201 Created` / `400 Bad Request` (`NFR-103` 범위 위반 또는 `SBP <= DBP`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `safety_alerts`, `user_challenges` · `REQ-LOG-002`, `NFR-103`, `SR-035`

---

### 28-2. 가정혈압 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/blood-pressure-logs`
* **Description**: 기록된 가정혈압(`blood_pressure_logs`) 원본 내역을 측정 일시(`measured_at`) 최신순으로 조회한다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`)
* **Response Body (`200 OK`)**: `items[]` (`bp_log_id`, `measured_at`, `pressure_systolic`, `pressure_diastolic`, `measure_timing`, `is_remeasure`, `created_at`), `total`, `page`, `size`
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs` · `REQ-LOG-002`, `SR-003`, `SR-037`

---

### 28-3. 가정혈압 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/blood-pressure-logs/{bp_log_id}`
* **Description**: 본인의 가정혈압 기록을 정정하고 `record_change_logs`(30일 보관 후 파기)에 메타데이터를 남기며 안전 상태를 재확인한다(`REQ-LOG-005`, `SR-035`).
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `bp_log_id` (bigint)
* **Request Body**: `{ "pressure_systolic": 126, "pressure_diastolic": 82, "measure_timing": "JUST_NOW" }`
* **Response Body (`200 OK`)**: 수정된 가정혈압 기록 객체 및 `safety_alert` 반환
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `record_change_logs`, `safety_alerts` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-035`, `SR-037`

---

### 28-4. 가정혈압 기록 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/blood-pressure-logs/{bp_log_id}`
* **Description**: 본인의 가정혈압 기록 1건을 삭제하고 `record_change_logs`에 삭제 메타데이터(30일 보관 후 파기)를 기록한다(`REQ-LOG-005`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `bp_log_id` (bigint)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-037`

---

### 28-5. 수면·기상 시간 기록 · P1

* **Method / Endpoint**: `POST /api/v1/sleep-logs`
* **Description**: `sleep_logs`(챌린지 v0.3 건강 기록 이동, `IN-067`)에 잠든 시각(`slept_at`)과 일어난 시각(`woke_at`)을 기록하고 두 시각이 모두 있을 때 `sleep_hours`를 자동 계산한다("잘게요"만 누른 상태는 `woke_at: null`, `sleep_hours: null`). 챌린지 달성 판정은 두지 않는다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "log_date": "2026-12-08",
  "slept_at": "2026-12-07T23:30:00+09:00",
  "woke_at": "2026-12-08T06:30:00+09:00"
}
```
* **Response Body (`201 Created` / 기상 시각 보완 시 `200 OK`)**:
```json
{
  "log_date": "2026-12-08",
  "slept_at": "2026-12-07T23:30:00+09:00",
  "woke_at": "2026-12-08T06:30:00+09:00",
  "sleep_hours": 7.0,
  "created_at": "2026-12-08T06:31:00+09:00",
  "updated_at": "2026-12-08T06:31:00+09:00"
}
```
* **Status Code**: `201 Created` / `200 OK` / `400 Bad Request` (`woke_at <= slept_at` 등 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `sleep_logs`, `record_change_logs` · `REQ-LOG-005`, `REQ-LOG-007`, `SR-037`

---

### 28-6. 수면·기상 시간 기록 내역 조회 · P1

* **Method / Endpoint**: `GET /api/v1/sleep-logs`
* **Description**: 기간별 수면·기상 기록(`log_date`, `slept_at`, `woke_at`, `sleep_hours`) 목록을 조회한다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `14`)
* **Response Body (`200 OK`)**: `items[]` (`log_date`, `slept_at`, `woke_at`, `sleep_hours`, `created_at`, `updated_at`), `total`, `page`, `size`
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `sleep_logs` · `REQ-LOG-007`, `SR-003`, `SR-037`

---

### 29. 건강 추적 대시보드 통합 조회 · P0

* **Method / Endpoint**: `GET /api/v1/dashboard`
* **Description**: 실제 LDL-C 추이, 실측 건강지표 추이(가정혈압 주간 평균·허리둘레 성별 기준선·주간 운동 총 분 및 중강도 이상 유산소 분), 주간 챌린지 요약(`weekly_summaries` — `NO_RECORD`는 `overall_rate: null`), 현재 판정 상태를 반환한다(`REQ-DASH-001~003`, `005`). `branch == "B"`인 경우 가장 최근 예측 요약(`latest_prediction`)을 기준 LDL-C 검사일·모델 버전·고정 안내와 함께 표시하되, **실측 LDL-C 추이 및 챌린지 달성률 그래프와는 분리**한다(`REQ-DASH-003`, 실제 출시 시 제외 `SR-040`). **`branch`가 `A` 또는 `C`로 전환되었거나, 최신 판정 상태가 처리 실패(`status == "FAILED"`)이거나, 건강정보 동의(`HEALTH_DATA`)가 철회된 경우에는 이전 예측 결과를 노출하지 않고 `latest_prediction: null`을 반환한다**(`REQ-PRED-012`, `REQ-AUTH-005`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `period` (`1m` | `3m` | `6m` | `1y`, 기본 `3m`)
* **Response Body (`200 OK`)**:
```json
{
  "period": "3m",
  "current_determination": {
    "status": "DONE",
    "branch": "B",
    "care_track": "PREVENTION",
    "applied_model": "UNIFIED",
    "model_version": "unified-pct-v0.1-candidate",
    "prediction_horizon_years": 3,
    "provision_status": "NOT_APPROVED",
    "reason_codes": [],
    "determined_at": "2026-12-08T14:20:00+09:00"
  },
  "latest_prediction": {
    "prediction_id": 201,
    "model_version": "unified-pct-v0.1-candidate",
    "checkup_date": "2026-11-15",
    "probability": 0.1542,
    "stage_uncertainty_notice": null,
    "disclaimers": [
      "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
      "외부 자료(중국 CHARLS) 점검에서 기준 미달 · 한국인 검증 아님",
      "확률 값이 실제보다 높게 잡혀 있을 수 있어요."
    ]
  },
  "lipid_checkup_trends": {
    "has_records": true,
    "unit": "mg/dL",
    "latest_change_from_previous": -9,
    "points": [
      { "checkup_date": "2026-09-01", "ldl_cholesterol": 145 },
      { "checkup_date": "2026-11-15", "ldl_cholesterol": 136 }
    ]
  },
  "health_metric_trends": {
    "home_bp_weekly_avg": {
      "has_records": true,
      "reference_line": { "systolic": 135, "diastolic": 85 },
      "points": [
        { "week_start": "2026-11-16", "measured_days": 6, "avg_systolic": 124.2, "avg_diastolic": 79.5, "first_day_excluded": true }
      ]
    },
    "waist_size_trends": {
      "has_records": true,
      "reference_line_cm": 85.0,
      "points": [
        { "date": "2026-11-01", "waist_size": 82.0, "weight": 58.4 },
        { "date": "2026-12-08", "waist_size": 80.5, "weight": 57.8 }
      ]
    },
    "weekly_exercise_minutes": {
      "moderate_plus_aerobic_reference_minutes": 150,
      "points": [
        { "week_start": "2026-11-16", "total_minutes": 160, "moderate_plus_aerobic_minutes": 120 }
      ]
    }
  },
  "challenge_achievement_trends": {
    "has_records": true,
    "points": [
      { "week_start": "2026-11-16", "overall_rate": 85, "result": "ALMOST" },
      { "week_start": "2026-11-23", "overall_rate": null, "result": "NO_RECORD" }
    ]
  },
  "disclaimer": "실제 검사 수치, 건강지표 기록, 챌린지 달성률 및 연구용 모델 예측은 각각 별도의 참고 지표이며, 생활습관 달성률 향상이나 지표 변화가 질환 예방·치료 효과를 보장하지 않습니다."
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `checkup_records`, `health_logs`, `blood_pressure_logs`, `sleep_logs`, `exercise_logs`, `weekly_summaries`, `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-001~005`, `SR-012`, `SR-028~029`, `SR-040`
<!-- 03 END -->