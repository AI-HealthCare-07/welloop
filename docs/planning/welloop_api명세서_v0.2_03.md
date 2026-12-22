<!-- 03 START -->
# WELLOOP API 명세서 v0.2 — 영역 03 (모델 적용 조건 판정·예측·SHAP·건강지표 기록·대시보드)

## 03. 모델 적용 조건 판정 · AI 예측 · SHAP · 건강지표 기록 · 대시보드

* **관련 테이블**: `users`(`sex`, `birth_date` 참조), `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions`(B 분기 예측 이력), `health_logs`, `blood_pressure_logs`, `sleep_logs`, `record_change_logs`, `safety_alerts`, `checkup_records`, `questionnaires`, `exercise_logs`, `weekly_summaries`
* **관련 요구사항**: `REQ-PRED-001~014`, `REQ-LOG-002`, `REQ-LOG-005~007`, `REQ-CHAL-002`, `REQ-NOTI-002`, `REQ-DASH-001~005`, `IN-063~064`, `IN-067`, `DR-004`, `DR-007~014`, `DR-021~023`, `DR-030`, `NFR-103`, `SR-011~014`, `SR-021`, `SR-025`, `SR-027~029`, `SR-035`, `SR-037`, `SR-040`, `TBD-015`
* **공통 Enum 정의 (ERD v3.0 정합)**:
  * `Model_branch`: `A` (LDL-C 외 조건 충족, 활용 가능한 유효기간 2년 이내 LDL-C 없음 → 예측 없음) / `B` (통합 모델 적용 조건 충족 → 3년 예측 및 SHAP 제공) / `C` (적용 조건 미충족 또는 확인 불가 — C 우선)
  * `Model_name`: `UNIFIED` (통합 모델 `unified-pct-v0.2-candidate`, 현재 B 분기 적용 모델 `DR-030`) / `MODEL_1`·`MODEL_2` (연구 이력 보존용, 서비스 계산 미사용)
  * `Care_track`: `PREVENTION` (예방 흐름) / `MANAGEMENT` (관리 흐름 — 진단·복약자) / `PENDING_VISIT` (LDL-C 160 이상 진료 여부 재확인 대기 — 예측 보류)
  * `Determination_status`: `DONE` (판정 완료) / `INPUT_ERROR` (입력 오류 — 수정 요청) / `FAILED` (처리 실패·시스템 장애 `REQ-PRED-012` — 정상 결과 및 과거 DONE 대체 표시 금지)
  * `Provision_status`: `NOT_APPROVED` (사용자 제공 미승인) / `LEGAL_REVIEW_PENDING` (법적 검토 미완료) / `APPROVED` (사용자 제공 승인)
  * `Determination_trigger` *(`REQ-PRED-005`)*: `INITIAL` (초기 평가 완료) / `CHECKUP_UPDATE` (LDL-C·TG 상태·검사일 입력·수정·삭제) / `PROFILE_UPDATE` (Q0~Q2·진단·복약·생년월일·성별 변경) / `LDL_EXPIRED` (LDL-C 유효기간 2년 경과 → A 재판정, 이전 예측 이력 유지) / `AGE_BOUNDARY` (A 분기 현재 만 나이가 적용 연령 경계 통과) / `USER_REQUEST` (사용자 직접 재판정 요청)
  * `Reason_code` *(ERD v3.0 `determination_reasons` 13종)*:
    * `[C]`: `MALE` (남성) / `OUT_OF_AGE_RANGE` (유효 LDL-C 보유 시 검사 당시 만 42~56세 밖, 유효 LDL-C 없음·만료 시 현재 만 나이 기준) / `MENOPAUSE_UNKNOWN` (폐경 단계 판단 불가) / `MENSTRUAL_CONFOUNDER` (Q0 해당·모름) / `EXISTING_HIGH_LDL` (고LDL 진단·지질강하제 현재 복용·모름) / `LDL_OVER_160` (유효 LDL-C `160 <= LDL-C < 190`) / `LDL_OVER_190` (유효 LDL-C `LDL-C >= 190`) / `LDL_TG_OVER_400` (**유효기간 2년 이내 LDL-C가 있을 때** 같은 검사 TG 400 이상 — 진료 상담 안내; 만료 검사는 판정에서 제외 `#143`) / `TG_UNKNOWN` (**유효기간 2년 이내 LDL-C가 있을 때** 같은 검사 TG 미확인 — 안내: "같은 검사의 중성지방 상태를 확인하면 예측할 수 있어요", 이상 소견·재검사 권고 아님, LDL-C 없음·유효기간 2년 경과 시 미부여 `DR-021`·`DR-030`·`TBD-005`) / `INPUT_OUT_OF_RANGE` (유효 LDL-C 25 미만) / `REQUIRED_INPUT_MISSING` (통합 모델 미사용, Enum 값만 유지)
    * `[A]`: `LDL_MISSING` (LDL-C 없음) / `LDL_EXPIRED` (LDL-C 유효기간 2년 초과 — 동일 검사의 TG 상태와 무관하게 다른 C 사유가 없으면 A `#143`)
  * `Bp_measure_timing` *(`SR-035`)*: `JUST_NOW` (방금 — 안전 제한 설정·해제 판정 대상) / `TODAY` (오늘) / `ONE_TWO_DAYS_AGO` (1~2일 전) / `THREE_PLUS_DAYS_AGO` (3일 이상 전)
  * `Alert_type` *(`SR-035`, `#148`, `#149`, `#179`, `#180`)*: `EMERGENCY_119` (공통 응급 증상, 극심한 고·저혈압 최초 측정 즉시[단, 극심한 고혈압 동시 충족 `DBP < 60`은 증상 양성 시에만], 또는 재측정 지속 + 증상 양성) / `REMEASURE` (일반 범위 밖 1~2분 후 재측정, 일반 동시 충족 재측정 및 극심한 고혈압 동시 충족 증상 음성 시 재측정) / `CONTACT_CLINICIAN`·`CLINIC_VISIT` (매우 높은 혈압·저혈압 재측정 지속 + 증상 음성·미응답 시 당일 상담·진료, 극심한 고혈압 동시 충족 지속 시 긴급 의료진 평가 권고) / `CONSULT` (높은 혈압·일반 고혈압 지속 및 일반 동시 충족 지속 시 제한 없이 상담·무리한 활동 자제 안내, 지질 이상 소견 상담)
  * `Safety_clear_reason` *(`#149`, `#163`, `#179`, `#180`)*: `REMEASURE_NORMAL` (옛 이름 유지 — 비응급 제한 중 다시 `"방금"` 잰 값이 입력 검증을 통과하고 제한 구간인 매우 높은 혈압·저혈압보다 완화되어 일반 범위·높은 혈압·일반 고혈압이 되면 해제) / `CLINICIAN_CONFIRMED` (**응급 제한 `EMERGENCY_119` 해제 전용** — 의료진에게 활동 재개 가능 안내를 받았다는 사용자 확인 표시; 비응급 제한은 재측정으로만 해제)

> **실제 출시 제한 및 시연 모드 안내 (`SR-040`, `REQ-PRED-014`)**: 본 영역의 B 분기 예측·SHAP(`20`~`24번`) 및 대시보드 `latest_prediction`은 교육·연구용 프로젝트 구현 범위(`PREDICTION_ENABLED = True`)이며, 실제 상용 출시 시에는 스위치를 `False`로 전환해 예측·SHAP 및 내부 추론(`risk_predictions` 생성)을 제외하고 공통 건강관리 안내만 반환한다. 별도의 교육용 시연 모드(`/demo`)는 프론트엔드 브라우저 자체 계산(`demoPredict.ts`)으로 동작하므로 백엔드 API를 두지 않는다.

### 03 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 20 | `POST` | `/api/v1/determinations` | 통합 모델 적용 조건 판정(A/B/C) 및 B 분기 예측·SHAP 실행 | P0 | `REQ-PRED-001~013`, `DR-030` |
| 21 | `GET` | `/api/v1/determinations/latest` | 최신 판정 결과 및 B 분기 예측·SHAP 조회 (`FAILED` 대체 금지) | P0 | `REQ-DASH-003`, `REQ-PRED-012` |
| 22 | `GET` | `/api/v1/determinations` | 모델 적용 판정 및 B 분기 예측 이력 목록 조회 | P0 | `REQ-PRED-011`, `DR-013` |
| 23 | `POST` | `/api/v1/determinations/recheck` | 건강정보·검사값 변경 또는 사용자 요청(`USER_REQUEST`) 재판정 | P0 | `REQ-PRED-005` |
| 24 | `POST` | `/api/v1/predictions/reevaluate` | 입력 변경에 따른 B 분기 위험도·SHAP 재평가 (새 행 저장) | P0 | `REQ-DASH-004`, `REQ-PRED-011` |
| 25 | `POST` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 (`health_logs`, 추정값 금지 · 최근 1년) | P0 | `REQ-LOG-002`, `DR-023`, `NFR-103` |
| 26 | `GET` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 목록 조회 | P0 | `REQ-LOG-002`, `SR-037` |
| 27 | `PATCH` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 수정 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28 | `DELETE` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 삭제 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-1 | `POST` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 (7개 구간 안전 판정 · `"방금"` 값 제한 · 증상과 저장 독립 `SR-035`) | P0 | `REQ-LOG-002`, `NFR-103`, `SR-035`, `REQ-CHAL-002` |
| 28-2 | `GET` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 목록 조회 | P0 | `REQ-LOG-002`, `SR-037` |
| 28-3 | `PATCH` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 수정 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-4 | `DELETE` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 삭제 (`record_change_logs` 30일 보관) | P0 | `REQ-LOG-002`, `REQ-LOG-005` |
| 28-4-1 | `GET` | `/api/v1/safety/hold` | 현재 혈압 안전 제한(`SAFETY_HOLD`) 상태 조회 (날짜 경과 자동 해제 없음) | P0 | `SR-035`, `REQ-CHAL-002`, `TBD-015` |
| 28-4-2 | `POST` | `/api/v1/safety/hold/resume-confirm` | 응급 안전 제한(`EMERGENCY_119`) 의료진 재개 확인 표시 (`CLINICIAN_CONFIRMED`, 면책 근거 아님) | P0 | `SR-035`, `REQ-CHAL-002`, `REQ-NOTI-002` |
| 28-4-3 | `POST` | `/api/v1/safety/emergency-symptom` | 응급 의심 증상 알림. 기록을 저장하지 않아도 즉시 응급 제한 | P0 | `SR-035`, `REQ-CHAL-002` |
| 28-5 | `POST` | `/api/v1/sleep-logs` | 수면·기상 시간 기록 (`slept_at`, `woke_at`, `sleep_hours`. 같은 날 줄이 있으면 보낸 시각만 채움) | P1 | `REQ-LOG-007`, `IN-067`, `SR-037` |
| 28-6 | `GET` | `/api/v1/sleep-logs` | 수면·기상 시간 기록 내역 조회 | P1 | `REQ-LOG-007`, `IN-067`, `SR-003`, `SR-037` |
| 29 | `GET` | `/api/v1/dashboard` | 건강 추적 대시보드 통합 조회 (실측 추이·가정혈압 3일 평균·달성률·예측 분리) | P0 | `REQ-DASH-001~005`, `SR-012` |

---

### 20. 통합 모델 적용 조건 판정(A/B/C) 및 B 분기 예측·SHAP 실행 · P0

* **Method / Endpoint**: `POST /api/v1/determinations`
* **Description**: `users`(`sex`, `birth_date`), 최신 완료 문진(`questionnaire_id`), 검진 기록(`checkup_record_id`)을 바탕으로 통합 모델(`UNIFIED`, `unified-pct-v0.2-candidate`, `DR-030`) 적용 조건을 판정해 `model_determinations`와 `determination_reasons`에 저장한다. `branch == "B"`이고 `PREDICTION_ENABLED == True`인 경우 `risk_predictions`에 3년 예측 확률(`probability`)과 재현용 최소 입력(`input_snapshot`: LDL-C·통합 국건영 백분위 및 표준정규 `z`·검사일, 검사 당시 만 나이, 현재 폐경 단계·응답일)을 저장하고, **3변수 SHAP(`LDL-C 백분위`, `검사 당시 나이`, `현재 폐경 단계`)은 DB에 저장하지 않고 실시간 계산하여 함께 반환**한다(`REQ-PRED-006`, `009~011`).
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
  "model_version": "unified-pct-v0.2-candidate",
  "prediction_horizon_years": 3,
  "provision_status": "NOT_APPROVED",
  "policy_version": "elig-v3.0",
  "reason_codes": [],
  "reason_messages": [],
  "prediction": {
    "outcome_definition": "LDL-C 검사일부터 3년 이내 LDL-C 160 mg/dL 이상 또는 지질강하제 시작 (연구용 복합 결과)",
    "probability": 0.1894,
    "input_snapshot": {
      "ldl_cholesterol": 138,
      "ldl_percentile": 73.0,
      "ldl_percentile_z": 0.6128,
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
          "value": 1.2386,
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
  "notices": [],
  "disclaimers": [
    "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
    "외부 자료(중국 CHARLS) 점검은 v0.1 기준이며 기준에 미달했고, 현행 v0.2(계수 동일·백분위 표 변경)의 독립 외부 검증 및 한국인 검증은 수행되지 않았어요.",
    "기준 LDL-C 검사일로부터 3년 이내 기준입니다(서비스 이용일부터가 아님).",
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
  "notices": [],
  "disclaimers": ["모델 적용 조건 판정은 의학적 진단이 아니에요."],
  "safety_alert": { "alert_type": "CONSULT", "reason_code": "LDL_OVER_160" },
  "determined_at": "2026-12-08T14:22:00+09:00"
}
```
* **Status Code**: `201 Created` / `200 OK` (`status = FAILED`, `branch = null` 처리 실패 대체 경로 — C 분기로 오인하거나 과거 DONE 결과로 대체 표시 금지 `REQ-PRED-012`, `#138`) / `400 Bad Request` (`status = INPUT_ERROR` 또는 완료된 초기 평가 없음) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `users`, `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions` · `REQ-PRED-001~013`, `DR-010`, `DR-013`, `DR-021~022`, `DR-030`, `SR-012`, `SR-027`, `SR-040`
* **비고**:
  * **유효기간 2년 경과 검사의 판정 일원화 (`REQ-PRED-002`, `007`, `#143`)**: LDL-C 검사일로부터 **2년**이 지난 만료 검사는 해당 검사의 TG 상태(`OVER_400`, `UNKNOWN`)나 LDL 수치(`>= 160` 등)와 관계없이 모델 적용 판정에서 제외(LDL-C 미보유와 동일 취급)하며, 다른 C 사유가 없으면 `branch = "A"`, `reason_codes = ["LDL_EXPIRED"]`, `safety_alert = null`로 반환한다(단, `02 구역 17번` 검진 저장 경로의 이상 소견 상담 안내는 유지).
  * **이행기 후기·폐경 후 불확실성 고정 안내 (`REQ-PRED-006`, `#102`)**: `menopause_status`가 `LATE_PERI` 또는 `POST`인 B 분기 응답에는 `stage_uncertainty_notice`에 `"이 단계는 값이 크게 달라질 수 있어요"`를 고정 반환하며, 확률 범위(구간)는 표시하지 않는다.
  * **SHAP 기여값 `0` 구분 (`#142`)**: 기여값(`value`)이 반올림 기준 `0`(예: `|value| < 0.0001`)인 경우 계산값을 올렸다고 표시되지 않도록 `direction`을 `"NEUTRAL"`(영향 없음)로 처리한다(`> 0`이면 `"INCREASE"`, `< 0`이면 `"DECREASE"`).
  * **금지 표현·기준 확률 미반환·노출 제한 (`SR-012`, `REQ-PRED-006`, `REQ-PRED-013`)**: 위험 등급·점수·지수·신호등·상대위험도 및 학습 평균 기준 확률(`baseline_probability`) 필드는 응답에 포함하지 않으며, 개인별 `probability`와 `shap`은 본인 결과 화면·대시보드 외 관리자·로그·알림·리포트·커뮤니티·LLM에 노출하지 않는다.
  * **LDL-C 측정 방법 미수집 (`DR-022`·`DR-030`, `#122`)**: 측정 방법은 수집하지 않고 국건영 통합 백분위 표(`ldl_pct_by_age_v2.json`의 `pooled`)를 일괄 적용하며 `model_version`(`unified-pct-v0.2-candidate`)으로 버전을 식별한다.

---

### 21. 최신 분기 판정 및 B 분기 예측·SHAP 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations/latest`
* **Description**: 사용자의 가장 최근 판정 행(`determined_at` 최신)과 B 분기인 경우 최신 예측·SHAP 결과를 조회한다. 가장 최근 시도가 `status == "FAILED"`이면 과거 `DONE` 결과로 대체하지 않고 `FAILED` 상태를 그대로 반환하며(`REQ-PRED-012`), LDL-C 유효기간(2년) 경과로 `branch == "A"`(`LDL_EXPIRED`)가 된 경우에도 기존 `risk_predictions` 이력은 삭제하지 않고 유지한다(`REQ-PRED-007`, `011`).
* **인증**: 필요 (본인 열람 권리 보장 `SR-037`)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**: `20번` 응답 본문과 동일
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-003`, `REQ-PRED-007`, `REQ-PRED-012`, `SR-037`

---

### 22. 모델 적용 판정 및 예측 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations`
* **Description**: 사용자의 판정 이력(`model_determinations`·`determination_reasons`)과 연결된 B 분기 예측 이력(`risk_predictions`: `probability`, `model_version`)을 최신순으로 조회한다(`REQ-PRED-011`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `status` (`DONE` | `FAILED` | `ALL`, 기본 `ALL`), `page` (기본 `1`), `size` (기본 `10`, 최대 `100`)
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
      "model_version": "unified-pct-v0.2-candidate",
      "prediction_horizon_years": 3,
      "provision_status": "NOT_APPROVED",
      "policy_version": "elig-v3.0",
      "reason_codes": [],
      "probability": 0.1894,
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
* **Description**: `CHECKUP_UPDATE`, `PROFILE_UPDATE`(Q0~Q2·진단·복약·생년월일·성별 변경), `LDL_EXPIRED`(2년 경과), `AGE_BOUNDARY`, `USER_REQUEST` 계기로 전체 적용 조건을 재판정하고 새 판정 이력을 저장한다(`REQ-PRED-005`). B 분기이면 최신 입력으로 예측·SHAP을 새 행으로 함께 갱신한다(`REQ-DASH-004`). 건강정보 동의(`HEALTH_DATA`) 철회 또는 미성년 제한(`RESTRICTED`) 상태에서는 재판정하지 않는다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**: `{ "trigger_type": "USER_REQUEST" }`
* **Response Body (`201 Created` / 실패 시 `200 OK`)**: `20번` 응답 구조 + `"previous_branch": "A"`, `"branch_changed": true`
* **Status Code**: `201 Created` / `200 OK` (`FAILED`) / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-PRED-005`, `REQ-DASH-004`, `TBD-007`

---

### 24. 최신 정보 기반 위험도 재평가 요청 · P0

* **Method / Endpoint**: `POST /api/v1/predictions/reevaluate`
* **Description**: 모델 입력(LDL-C 검사값·검사일, 현재 폐경 단계) 또는 적용 조건(동일 검사 시점 TG 상태 등) 변경 시 적용 조건을 재판정하고, B 분기이면 통합 모델(`UNIFIED`) 예측과 SHAP을 재산출하여 **`risk_predictions`에 새 행으로 저장(이전 행 덮어쓰기 금지)**한다(`REQ-DASH-004`, `REQ-PRED-011`). `model_determinations`에는 요청에 전달된 `trigger_type`(`CHECKUP_UPDATE` | `PROFILE_UPDATE` | `USER_REQUEST`, 기본 `USER_REQUEST`)을 기록한다. 챌린지 달성률이나 실천 기록으로 위험도를 조정하지 않으며(`SR-028`), 실제 출시 시에는 제외한다(`SR-040`).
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
* **Response Body (`201 Created` / 실패 시 `200 OK`)**: `20번` 응답 본문과 동일
* **Status Code**: `201 Created` / `200 OK` (`FAILED`) / `400 Bad Request` (`trigger_type` 허용 범위 위반 등 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (존재하지 않거나 **타인 소유의 `questionnaire_id`·`checkup_record_id` 접근 시** `SR-003`)
* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-004`, `REQ-PRED-005`, `REQ-PRED-011`, `SR-028~029`, `SR-040`

---

### 25. 체중·실측 허리둘레 기록 · P0

* **Method / Endpoint**: `POST /api/v1/health-logs`
* **Description**: ERD v3.0 `health_logs`에 따라 체중(`weight`) 및 **줄자로 직접 측정한 실측 허리둘레(`waist_size`, 추정값·대치 금지 `DR-023`, `#139`)**를 실제 측정일(`log_date`, 최근 1년 이내·미래 불가 `§3.6`)과 함께 기록한다(`REQ-LOG-002`, `IN-063`). 키(`questionnaires.height`)가 있는 경우 BMI(`13` 미만·`50` 초과) 및 허리둘레/키 비율(`80%` 초과) 교차 확인을 함께 수행하며, 과거 측정값은 추이 확인에만 사용한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "log_date": "2026-12-08",
  "weight": 57.8,
  "waist_size": 80.5,
  "confirm_extreme_value": false
}
```
* **Response Body (`201 Created`)**:
```json
{
  "health_log_id": 88,
  "log_date": "2026-12-08",
  "weight": 57.8,
  "waist_size": 80.5,
  "created_at": "2026-12-08T07:31:00+09:00",
  "updated_at": "2026-12-08T07:31:00+09:00"
}
```
* **Status Code**:
  * `201 Created`: 저장 성공
  * `400 Bad Request`:
    * `weight`·`waist_size` 둘 다 누락, 미래 날짜 또는 최근 1년 이전 `log_date`, 소수 첫째 자리 초과, 허용 거부 범위 이탈(`weight` < 20 또는 > 300 kg, `waist_size` < 40 또는 > 200 cm) (`VALIDATION_ERROR`)
    * 오타 재확인 범위(`weight` 20~34.9 / 150.1~300, `waist_size` 40~54.9 / 130.1~200, BMI < 13 또는 > 50, 허리둘레 > 키×80%)인데 `confirm_extreme_value: false`인 경우 (`CONFIRM_REQUIRED`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `health_logs`, `questionnaires`(`height` 교차 확인) · `REQ-LOG-002`, `IN-063`, `DR-023`, `NFR-103`

---

### 26. 체중·실측 허리둘레 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/health-logs`
* **Description**: 기록한 체중 및 실측 허리둘레 내역을 최신순으로 조회한다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`, 최대 `100`)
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
* **Request Body**: `{ "waist_size": 80.0, "confirm_extreme_value": false }`
* **Response Body (`200 OK`)**: 수정된 `health_logs` 객체 반환
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR` | `CONFIRM_REQUIRED`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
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

### 28-1. 가정혈압 기록 (`blood_pressure_logs` · 7개 구간 안전 프로토콜) · P0

* **Method / Endpoint**: `POST /api/v1/blood-pressure-logs`
* **Description**: ERD v3.0 `blood_pressure_logs`에 따라 가정혈압(`pressure_systolic`, `pressure_diastolic` 둘 다 필수), 측정 일시(`measured_at`), 측정 시점 분류(`measure_timing`), 재측정 여부(`is_remeasure`)를 기록하고 개정된 `SR-035` **7개 혈압 구간 안전 프로토콜(`#148`, `#149`, `#152`, `#158`)**을 입력 검증·저장 여부와 독립적으로 적용한다(`REQ-LOG-002`, `REQ-CHAL-002`, `NFR-103`). 증상 문진 응답 원문은 DB에 저장하지 않으며, **증상 응답 여부와 관계없이 혈압 기록은 저장하고** 안전 안내는 `safety_alert`(400 오류 본문 포함)로 즉시 반환한다.
  * **혈압 7개 구간별 안전 대응 및 신체활동 제한 (`SR-035`, `measure_timing == "JUST_NOW"` 기준)**:
    1. **극심한 고혈압 (`SBP ≥ 220`, 동시 충족 미해당) / 극심한 저혈압 (`SBP < 80`)**: 증상 문진 없이 **최초 측정 즉시 `EMERGENCY_119`(`BP_EXTREME_HIGH_220` / `BP_EXTREME_LOW_80`, 오타 확인 `CONFIRM_REQUIRED`보다 우선)** 안내, 신체활동(`is_physical`) 챌린지 응급 제한(`restricts_challenge = true`) 및 모든 챌린지 독려 알림 중단.
    2. **매우 높은 혈압 (`SBP > 180` 또는 `DBP > 120`) / 저혈압 (`SBP < 90` 또는 `DBP < 60`)**: **최초 측정 즉시 신체활동 챌린지 일시 제한(`SAFETY_HOLD`, `restricts_challenge = true`)** + 1~2분 안정 후 재측정(`REMEASURE`) 안내. 재측정 후에도 해당 구간이 유지되면 증상 문진(고혈압 7항목 / 저혈압 8항목 — **저혈압 목록에서 '피로' 제외**)을 적용해 하나라도 양성이면 즉시 `EMERGENCY_119`(응급 제한 전환), 음성이면 당일 의료진 상담·진료 안내(`CONTACT_CLINICIAN` / `CLINIC_VISIT`) 및 일시 제한 유지(**미응답은 음성으로 간주하지 않으며**, 일시 제한을 유지하고 증상 발생 시 즉시 119 및 당일 상담·진료를 함께 안내 `#179`).
    3. **높은 혈압 (`SBP ≥ 160` 또는 `DBP ≥ 100`) / 일반 고혈압 (`SBP ≥ 135` 또는 `DBP ≥ 85`)**: **신체활동 챌린지 제한 미적용(`restricts_challenge = false`)**. 최초 측정 시 1~2분 후 재측정(`REMEASURE`) 안내, 재측정 후에도 지속 시 무리한 활동 자제 및 상담·진료(`CONSULT`) 안내.
    4. **일반 범위 (`SBP 90~134` 및 `DBP 60~84`)**: 별도 안전 경고 없음.
  * **측정 시점(`measure_timing`)·재측정(`is_remeasure`)·해제 기준 및 예외 규칙 (`#152`, `#158`, `#159`, `#162`, `#163`, `#179`, `#180`)**:
    * **제한 설정·해제는 `"방금"`(`JUST_NOW`) 측정값으로만 판정**: `TODAY`·`ONE_TWO_DAYS_AGO`·`THREE_PLUS_DAYS_AGO` 과거 측정값은 기록만 저장하고 현재 혈압을 다시 재서 `"방금"`으로 입력하도록(필요시 의료진 상담 포함) 안내하며, 신규 제한을 걸거나 기존 제한을 해제하지 않는다.
    * **재측정 여부 명시 전달 (`is_remeasure`)**: 재측정 안내에 따른 측정인지 새로운 측정인지는 클라이언트가 `is_remeasure`로 명시 전달하며, 동일 날짜의 이전 이상 기록이나 입력 경과 시간으로 추론하지 않는다(최초 측정값 미저장 또는 동일 수치 재측정도 인정하되, 입력 중간값·오타 수정은 제외 `#179`, `#180`).
    * **비응급 제한 해제 (`REMEASURE_NORMAL` 전용)**: 비응급 일시 제한은 **의료진 확인 버튼이 아닌 재측정으로만 해제**한다. 다시 `"방금"` 잰 값이 **입력 검증을 통과하고**(동시 충족 지속 등으로 저장 거부 시 미해제) 제한 구간(매우 높은 혈압·저혈압)보다 완화되면(일반 범위뿐 아니라 높은 혈압·일반 고혈압으로 내려온 경우 포함) 일시 제한을 즉시 해제하고 변경된 구간의 재측정 후 안내를 제공한다. 미재측정 시 날짜가 바뀌어도 제한은 유지된다.
    * **응급 제한 해제 (`CLINICIAN_CONFIRMED` 전용) 및 독려 재개 시점 (`REQ-CHAL-002`, `REQ-NOTI-002`)**: 이미 확인된 응급 제한(`EMERGENCY_119`)은 정상 혈압을 다시 기록해도 자동 해제되지 않으며, `28-4-2번`(`POST /api/v1/safety/hold/resume-confirm`) 의료진 재개 확인으로만 해제된다. 실천 독려 알림은 제한 해제 당일에는 보내지 않고 **해제 다음 날부터 재개**한다.
    * **`SBP ≤ DBP`(칸 바뀜) 안전 판정 제외 (`#179`, `#180`)**: `pressure_systolic <= pressure_diastolic`인 경우 유효한 혈압값이 아니므로 즉시 입력·저장을 거부(`400`)하고 칸 바뀜 안내만 제공하며, **해당 수치에 기반한 혈압 안전 판정(`safety_alerts` 행 생성)은 수행하지 않는다**(사용자가 수정한 값으로 안전 판정; 단, 공통 응급 증상 대응 및 기존 안전 제한 유지는 그대로 적용).
    * **고·저혈압 동시 충족(`SBP ≥ 135 & DBP < 60` 또는 `SBP < 90 & DBP ≥ 85`, 단 `SBP > DBP`) 별도 예외 안전 대응 (`#179`, `#180`)**:
      1. **일반 동시 충족** (매우 높은·극심한 구간 미포함, 예: `150/55`): 최초 입력값 확인 및 1~2분 후 재측정(`REMEASURE`, `restricts_challenge = false` — 신규 제한 없음, 기존 제한 해제도 아님), 재측정 후에도 지속 시 입력·저장 거부(`400`) + 의료진 상담·진료 권고(`CONSULT`).
      2. **매우 높은 혈압 포함** (예: `190/55`): 최초 측정부터 일시 제한(`REMEASURE`, `restricts_challenge = true`) 및 1~2분 후 재측정 → 지속 시 저장 거부(`400`)와 독립적으로 고혈압 증상 문진 및 결과별 대응 적용.
      3. **극심한 고혈압(`SBP ≥ 220`) 포함** (예: `225/55`): 즉시 119가 아니라 **일시 제한(`REMEASURE`, `restricts_challenge = true`) + 즉시 고혈압 증상 확인**을 적용한다.
         * **증상 양성**: 즉시 `EMERGENCY_119` 및 응급 제한 전환(재측정 후 확인된 경우에도 동일).
         * **증상 음성**: 입력값 확인 및 1~2분 후 재측정 안내 → 재측정 후에도 지속 시 입력·저장 거부(`400`)와 함께 긴급한 의료진 평가 권고(`CONTACT_CLINICIAN`) 및 일시 제한 유지.
         * **증상 미응답 (`SR-035`)**: **음성으로 간주하지 않으며**, 관련 활동 일시 제한을 유지하고 응급 의심 증상 발생 시 즉시 119 안내 및 신속한 의료진 평가를 권고한다(재측정 지속 시 입력·저장 거부 `400` 독립 적용).
      4. **공통 응급 증상 동반**: 혈압 수치·측정 시점·입력 검증·저장 여부와 무관하게 즉시 `EMERGENCY_119` 및 응급 제한을 우선 적용한다(`safety_alerts`는 `blood_pressure_logs`와 FK로 묶여 있지 않으므로 저장이 거부되어도 안전 대응 행은 독립 기록 `#179 f0ae303`, `#180 2c831af`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "measured_at": "2026-12-10T07:30:00+09:00",
  "pressure_systolic": 186,
  "pressure_diastolic": 96,
  "measure_timing": "JUST_NOW",
  "is_remeasure": false,
  "has_emergency_symptom": false,
  "high_bp_symptom": null,
  "low_bp_symptom": null,
  "confirm_extreme_value": false
}
```
  *(참고: 개별 증상 추가 문진 폐지에 따라 기존 `high_bp_symptom_acute`, `low_bp_symptom_acute` 필드는 사용하지 않으며 전달되더라도 `null`로 무시한다 `#148`, `#158`.)*
* **Response Body (`201 Created`)**:
```json
{
  "bp_log_id": 41,
  "measured_at": "2026-12-10T07:30:00+09:00",
  "pressure_systolic": 186,
  "pressure_diastolic": 96,
  "measure_timing": "JUST_NOW",
  "is_remeasure": false,
  "warnings": [],
  "safety_alert": {
    "alert_type": "REMEASURE",
    "reason_code": "BP_HIGH_180_120",
    "restricts_challenge": true,
    "title": "혈압이 매우 높아요. 1~2분 쉬고 다시 재 보세요",
    "message": "수축기 180 mmHg 초과 또는 이완기 120 mmHg 초과가 확인되었습니다. 다시 잴 때까지 몸을 움직이는 챌린지는 쉬어요."
  },
  "created_at": "2026-12-10T07:30:05+09:00"
}
```
* **Status Code**:
  * `201 Created`: 가정혈압 저장 및 안전 안내 반환 완료 (맥압 `pressure_systolic - pressure_diastolic < 10`은 저장을 허용하되 `warnings`로 확인 안내 반환)
  * `400 Bad Request`:
    * `pressure_systolic <= pressure_diastolic`(칸 바뀜 안내만 반환, 수치 기반 `safety_alerts` 미생성 `#179`), 허용 거부 범위 이탈(`SBP < 50` 또는 `> 300`, `DBP < 20` 또는 `> 200`), `measured_at`이 `measure_timing` 또는 최근 1년 범위와 불일치, 재측정 후 고·저혈압 동시 충족 지속 (`VALIDATION_ERROR` — **단, `SBP > DBP`이면서 의료적 안전 대응이 필요한 경우 저장이 거부되어도 `safety_alerts` 행을 남기고 400 응답 본문에 `safety_alert`를 함께 담아 응급·안전 안내가 차단되지 않게 한다 `#138`, `#179`, `#180`**)
    * 오타 재확인 범위(`SBP 50~69` / `251~300`, `DBP 20~29` / `171~200`)인데 `confirm_extreme_value: false`인 경우 (`CONFIRM_REQUIRED` — 극심한 저혈압 `SBP 50~69`는 오타 확인보다 `EMERGENCY_119` `safety_alert`를 우선 표시)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `safety_alerts`, `user_challenges` · `REQ-LOG-002`, `REQ-CHAL-002`, `REQ-NOTI-002`, `NFR-103`, `SR-035`, `TBD-015`

---

### 28-2. 가정혈압 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/blood-pressure-logs`
* **Description**: 기록된 가정혈압(`blood_pressure_logs`) 원본 내역을 측정 일시(`measured_at`) 최신순으로 조회한다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`, 최대 `100`)
* **Response Body (`200 OK`)**: `items[]` (`bp_log_id`, `measured_at`, `pressure_systolic`, `pressure_diastolic`, `measure_timing`, `is_remeasure`, `created_at`), `total`, `page`, `size`
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `blood_pressure_logs` · `REQ-LOG-002`, `SR-003`, `SR-037`

---

### 28-3. 가정혈압 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/blood-pressure-logs/{bp_log_id}`
* **Description**: 본인의 가정혈압 기록을 기간 제한 없이 정정하고 `record_change_logs`(30일 보관 후 파기)에 메타데이터를 남긴다(`REQ-LOG-005`, `SR-035`, `#179`, `#275`). **기존 기록의 정정이나 오타 수정(`PATCH`)은 새 측정·재측정이 아니므로, 수치 정정만으로는 안전 제한(`SAFETY_HOLD` 및 응급 제한)을 새로 걸거나 해제하지 않으며 정정 안내(`notice`)만 반환한다.**
  * **`is_remeasure` 변경 불가**: 재측정 여부를 기존과 다른 값으로 바꾸려 하면 `400 VALIDATION_ERROR`로 거부한다.
  * **`measure_timing` 서버 자동 결정**: `measured_at`을 수정하면 기록 생성일(`created_at`, KST) 기준으로 서버가 시점 분류를 다시 정한다(생성일 당일이면 기존 `JUST_NOW`·`TODAY` 유지, 다른 분류를 `JUST_NOW`로 변경 불가, 기록 생성일 이후 일시 수정 불가). 서버 산출값과 다른 `measure_timing`을 전달하면 `400 VALIDATION_ERROR`를 반환한다.
  * **응급 증상 예외**: 현재 응급 의심 증상(`has_emergency_symptom: true` 또는 `*_acute: true`)이 포함되면 입력이 거부(`400`)되는 경우를 포함해 `EMERGENCY_119` `safety_alert` 반환 및 응급 제한을 적용한다.
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `bp_log_id` (bigint)
* **Request Body**: `{ "measured_at": "2026-12-10T07:30:00+09:00", "pressure_systolic": 126, "pressure_diastolic": 82, "confirm_extreme_value": false }`
* **Response Body (`200 OK`)**: 수정된 가정혈압 기록 객체 및 `safety_alert` 반환
* **Status Code**: `200 OK` / `400 Bad Request` (`SBP ≤ DBP`, `is_remeasure` 변경 시도, 생성일 이후 `measured_at`, 서버 산출값과 다른 `measure_timing` 등 `VALIDATION_ERROR` | `CONFIRM_REQUIRED` — 현재 응급 의심 증상 동반 시 400 본문에 `safety_alert` 포함) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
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

### 28-4-1. 현재 혈압·응급 안전 제한 상태 조회 · P0

* **Method / Endpoint**: `GET /api/v1/safety/hold`
* **Description**: 미해제된 `safety_alerts`(`restricts_challenge = true`, `cleared_at IS NULL`)를 기준으로 현재 안전 제한 여부(`held`), 제한 사유(`reason`: `HIGH` | `LOW` | `EMERGENCY`), 제한 시작 시각(`since`), 제한 범위(`hold_physical_challenges`, 응급 제한 시 `hold_all_challenges = true`)를 조회한다(`SR-035`, `REQ-CHAL-002`, `#137`, `#138`). 안전 제한은 다음 날이 되어도 자동으로 풀리지 않는다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "held": true,
  "reason": "HIGH",
  "since": "2026-12-10T07:30:05+09:00",
  "hold_physical_challenges": true,
  "hold_all_challenges": false
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `safety_alerts` · `SR-035`, `REQ-CHAL-002`, `REQ-NOTI-002`, `TBD-015`

---

### 28-4-2. 응급 안전 제한 의료진 재개 확인 표시 · P0

* **Method / Endpoint**: `POST /api/v1/safety/hold/resume-confirm`
* **Description**: **응급 제한(`EMERGENCY_119`)**으로 멈춘 신체활동 챌린지에 대해 사용자가 `"의료진으로부터 활동을 다시 시작해도 된다는 안내를 받았어요"`를 확인 표시하여 미해제 응급 안전 제한(`safety_alerts`)을 `cleared_reason = 'CLINICIAN_CONFIRMED'`(`cleared_at = 현재 시각`)로 해제한다(`SR-035`, `REQ-CHAL-002`, `REQ-NOTI-002`, `#137`, `#179`, `#180` — 비응급 제한 `HIGH`·`LOW`는 본 확인 버튼이 아닌 입력 검증을 통과한 `"방금"` 재측정 `REMEASURE_NORMAL`로만 해제). **이 확인 표시는 사용자 본인의 입력일 뿐 의학적 판정이나 법적 면책 근거로 사용하지 않으며**, 해제 당일에는 실천 독려 알림을 보내지 않고 다음 날부터 재개한다(`REQ-NOTI-002`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "confirmed": true
}
```
* **Response Body (`200 OK`)**:
```json
{
  "cleared_count": 1,
  "held": false,
  "reason": null,
  "since": null,
  "hold_physical_challenges": false,
  "hold_all_challenges": false
}
```
* **Status Code**: `200 OK` / `400 Bad Request` (`confirmed != true` 시 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `safety_alerts`, `user_challenges` · `SR-035`, `REQ-CHAL-002`, `REQ-NOTI-002`

---

### 28-4-3. 응급 의심 증상 알림 · P0

* **Method / Endpoint**: `POST /api/v1/safety/emergency-symptom`
* **Description**: 운동 뒤 통증 확인이나 혈압 기록의 증상 문항에서 응급 의심 증상을 고른 즉시 `safety_alerts`에 `EMERGENCY_119` 제한을 남긴다. 운동·혈압 기록을 저장했는지와 관계없다(`SR-035`, 챌린지 설계서 v0.3 4.3). 이미 응급 제한 중이면 새로 쌓지 않는다. 어떤 증상인지는 받지도 저장하지도 않는다. 해제는 `28-4-2번`으로만 한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Body**: `source`는 증상을 고른 화면 (`BP_LOG` | `EXERCISE_LOG`)
```json
{
  "source": "EXERCISE_LOG"
}
```
* **Response Body (`200 OK`)**:
```json
{
  "held": true,
  "reason": "EMERGENCY",
  "since": "2026-12-22T15:54:52+09:00",
  "hold_physical_challenges": true,
  "hold_all_challenges": true
}
```
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `safety_alerts` · `SR-035`, `REQ-CHAL-002`

---

### 28-5. 수면·기상 시간 기록 · P1

* **Method / Endpoint**: `POST /api/v1/sleep-logs`
* **Description**: `sleep_logs`(챌린지 v0.3 건강 기록 이동, `IN-067`, `#144` 테이블 생성 완료)에 잠든 시각(`slept_at`)과 일어난 시각(`woke_at`)을 기록하고 두 시각이 모두 있을 때 `sleep_hours`를 자동 계산한다("잘게요"만 누른 상태는 `woke_at: null`, `sleep_hours: null`). 챌린지 달성 판정은 두지 않는다. `log_date`는 일어난 날이며, 같은 사용자·같은 날 줄이 있으면 새로 만들지 않고 요청에 넣은 시각만 바꾼다(`200 OK`, 보내지 않은 시각은 그대로). 밤에 "잘게요"를 누르면 `log_date`가 내일이 될 수 있어 내일까지 허용하되, 내일 줄에는 `woke_at`을 넣을 수 없다. 검사: 둘 중 하나는 필수, `woke_at`의 날짜 = `log_date`, `slept_at`은 `log_date` 또는 그 전날, `woke_at > slept_at`, 24시간 이하, 아직 오지 않은 시각(5분 여유) 불가, 새 줄은 최근 1년. 이미 있는 줄을 바꾸면 `record_change_logs`에 바뀐 항목 이름을 남긴다(`REQ-LOG-005`). *(2026-12-21 서버 연결, 이전에는 `501`.)*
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
* **관련 테이블 · 요구사항**: `sleep_logs`, `record_change_logs` · `REQ-LOG-005`, `REQ-LOG-007`, `IN-067`, `SR-037`

---

### 28-6. 수면·기상 시간 기록 내역 조회 · P1

* **Method / Endpoint**: `GET /api/v1/sleep-logs`
* **Description**: 기간별 수면·기상 기록(`log_date`, `slept_at`, `woke_at`, `sleep_hours`) 목록을 조회한다(`SR-037`). 최근 일어난 날부터 정렬한다. *(2026-12-21 서버 연결, 이전에는 `501`.)*
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date`, `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `14`)
* **Response Body (`200 OK`)**: `items[]` (`log_date`, `slept_at`, `woke_at`, `sleep_hours`, `created_at`, `updated_at`), `total`, `page`, `size`
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `sleep_logs` · `REQ-LOG-007`, `IN-067`, `SR-003`, `SR-037`

---

### 29. 건강 추적 대시보드 통합 조회 · P0

* **Method / Endpoint**: `GET /api/v1/dashboard`
* **Description**: 실제 LDL-C 추이, 실측 건강지표 추이(혈압 추이·**가정혈압 주간 평균**·실측 허리둘레 성별 참고 기준선·주간 운동 총 분 및 중강도 이상 유산소 분), 주간 챌린지 요약(`weekly_summaries` — `NO_RECORD`는 `overall_rate: null`, `0%`로 치지 않음), 현재 판정 상태를 반환한다(`REQ-DASH-001~003`, `005`).
  * **혈압 출처 구분 및 주간 평균 산출 규칙 (`REQ-LOG-002`, `IN-064`, `#137`, `#155`, `#157`)**: 건강 기록·혈압 추이에는 가정혈압(`blood_pressure_logs`, 출처 `HOME`)과 검진 혈압(`checkup_records`, 출처 `CHECKUP`, 측정일 = `checkup_date`)을 출처를 구분하여 함께 표시할 수 있으나, **가정혈압 주간 평균(`home_bp_weekly_avg`, 참고선 `135/85`)은 검진 혈압을 제외하고 해당 주 가정혈압 측정일이 최소 `5일 이상`(`BP_WEEKLY_MIN_DAYS = 5`)일 때만, 그 주 첫 측정일 값은 빼고(`first_day_excluded = true`) 나머지 날의 모든 측정값(같은 날 여러 번·다시 잰 값 포함)으로 산출**한다(5일 미만이면 그 주는 `points`에 넣지 않음). 기준은 챌린지 설계서 v0.3 8장(G9 표 5)을 따른다(2026-12-22, #275 후속).
  * **예측 분리 및 비노출 조건 (`REQ-DASH-003`, `REQ-PRED-012`, `SR-040`)**: `branch == "B"`이고 `PREDICTION_ENABLED == True`인 경우 가장 최근 예측 요약(`latest_prediction`)을 기준 LDL-C 검사일·모델 버전·고정 안내와 함께 표시하되 실측 LDL-C 추이 및 챌린지 달성률 그래프와는 분리한다. **`branch`가 `A` 또는 `C`로 전환되었거나, 최신 판정 상태가 처리 실패(`status == "FAILED"`)이거나, 건강정보 동의(`HEALTH_DATA`)가 철회된 경우에는 이전 예측 결과를 노출하지 않고 `latest_prediction: null`을 반환한다.**
* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 미성년 제한 계정 `RESTRICTED`는 `403 USER_RESTRICTED` 차단)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `period` (`2w` | `1m` | `3m` | `6m` | `1y`, 기본 `3m`)
* **Response Body (`200 OK`)**:
```json
{
  "period": "3m",
  "current_determination": {
    "status": "DONE",
    "branch": "B",
    "care_track": "PREVENTION",
    "applied_model": "UNIFIED",
    "model_version": "unified-pct-v0.2-candidate",
    "prediction_horizon_years": 3,
    "provision_status": "NOT_APPROVED",
    "reason_codes": [],
    "determined_at": "2026-12-08T14:20:00+09:00"
  },
  "latest_prediction": {
    "prediction_id": 201,
    "model_version": "unified-pct-v0.2-candidate",
    "checkup_date": "2026-11-15",
    "probability": 0.1894,
    "stage_uncertainty_notice": null,
    "disclaimers": [
      "검증되지 않은 연구용 모델이 계산한 값 · 진단 아님 · 예방 효과 아님",
      "외부 자료(중국 CHARLS) 점검은 이전 버전(v0.1) 기준이며 기준에 미달했고, 현행 버전(v0.2)의 독립 외부 검증 및 한국인 검증은 수행되지 않았어요.",
      "기준 LDL-C 검사일로부터 3년 이내 기준입니다(서비스 이용일부터가 아님).",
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
    "blood_pressure_points": [
      { "date": "2026-11-15", "source": "CHECKUP", "pressure_systolic": 122, "pressure_diastolic": 78 },
      { "date": "2026-12-08", "source": "HOME", "pressure_systolic": 124, "pressure_diastolic": 80 }
    ],
    "home_bp_weekly_avg": {
      "has_records": true,
      "min_required_days": 3,
      "reference_line": { "systolic": 135, "diastolic": 85 },
      "points": [
        { "week_start": "2026-11-16", "measured_days": 4, "avg_systolic": 124.2, "avg_diastolic": 79.5 }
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
* **관련 테이블 · 요구사항**: `checkup_records`, `health_logs`, `blood_pressure_logs`, `sleep_logs`, `exercise_logs`, `weekly_summaries`, `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-DASH-001~005`, `IN-064`, `SR-012`, `SR-028~029`, `SR-040`
<!-- 03 END -->