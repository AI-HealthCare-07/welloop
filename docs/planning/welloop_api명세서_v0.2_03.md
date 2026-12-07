# WELLOOP API 명세서 v0.2 — 영역 03 (모델 적용 조건 판정·예측·건강지표 기록·대시보드)

## 03. 모델 적용 조건 판정 · 예측 · 건강지표 기록 · 대시보드

* **관련 테이블**: `users`(`sex` 참조), `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions`(내부 전용), `health_logs`, `blood_pressure_logs`, `record_change_logs`, `safety_alerts`, `checkup_records`, `questionnaires`, `weekly_summaries`

* **관련 요구사항**: `REQ-PRED-001~013`, `REQ-LOG-002`, `REQ-LOG-005~006`, `REQ-DASH-001~005`, `DR-004`, `DR-013~014`, `DR-021`, `DR-023`, `DR-029`, `NFR-103`, `SR-011~013`, `SR-025`, `SR-027~029`, `SR-035`, `SR-037`, `SR-040`

* **공통 Enum 정의**:

  * `Model_branch` *(ERD v3.0)*:

    * `A`: LDL-C 외 적용 조건 충족 + 활용 가능한 LDL-C 미보유(유효기간 초과 및 모델 2 이행기 후기 진입 전 검사·시점 확인 불가 포함) → 예측 없음

    * `B`: 적용·검증 조건 충족 + 활용 가능한 LDL-C 보유 (사용자 제공은 `provision_status`로 별도 관리 `SR-012`, `SR-040`)

    * `C`: 모델 적용 조건 미충족 또는 확인 불가 (**C 사유와 A 사유가 동시에 해당하면 반드시 `C` 분기로 판정**)

  * `Model_name` *(ERD v3.0)*:

    * `MODEL_1`: C3 8변수 로지스틱 회귀 (폐경 전·이행기 초기, 예측 기간 5년, 적용 범위 `DR-014`: 나이 42~52세, LDL 25~160, 허리 59~168, SBP 80~227, LDL 유효기간 2년)

    * `MODEL_2`: 이행기 후기·폐경 후 예측 모델 (예측 기간 3년, 적용 범위 `DR-029`: 나이 44~56세, LDL 42~160, 허리 61~138, SBP 84~192, LDL 유효기간 1년 및 단계 진입 이후 검사 — **검증 통과는 사용자 제공 승인이 아니며(`REQ-PRED-008`), 활용 승인 전은 C 사유가 아니라 `provision_status`로 관리 `REQ-PRED-002`**)

  * `Care_track` *(ERD v3.0)*: `PREVENTION` (예방 흐름) / `MANAGEMENT` (관리 흐름 — 진단·복약자) / `PENDING_VISIT` (LDL-C 160 이상 진료 여부 재확인 대기 — 예측 보류)

  * `Determination_status` *(ERD v3.0)*: `DONE` (판정 완료) / `INPUT_ERROR` (입력 오류 — 판정하지 않고 수정 요청) / `FAILED` (처리 실패·시스템 장애 `REQ-PRED-012` — 정상 결과로 표시 금지) *(건강정보 동의 `HEALTH_DATA` 철회 시에는 새로 재판정하지 않고 미판정(동의 철회) 상태로 기록·안내)*

  * `Provision_status` *(ERD v3.0 · 분기·사유 코드와 별도 관리 `REQ-PRED-002`)*:

    * `NOT_APPROVED`: 사용자 제공 미승인 (현재 모든 판정의 기본값)

    * `LEGAL_REVIEW_PENDING`: 법적 검토 미완료 (미승인과 동일 처리, 구분 기록)

    * `APPROVED`: 사용자 제공 승인 (`TBD-009` 결정 전 미사용)

  * `Determination_trigger` *(ERD v3.0 · `REQ-PRED-005`)*: `INITIAL` (초기 평가 완료) / `CHECKUP_UPDATE` (검사 결과 입력·수정·삭제) / `PROFILE_UPDATE` (폐경 단계·Q0·진단·복약·과거 지질 이력 `IN-028`·안면홍조·야간발한 빈도·흡연 상태·생년월일·성별 변경) / `MEASUREMENT_UPDATE` (실측 허리둘레·혈압 갱신) / `LDL_EXPIRED` (LDL 유효기간 경과) / `AGE_BOUNDARY` (A 분기 현재 만 나이가 적용 연령 경계를 지날 때 — 확인 방식은 `TBD-019`) / `USER_REQUEST` (정기 자동 재평가 없이 사용자 직접 요청에 따른 적용 조건 재평가 — 24번 위험도 재산출과 구분)

  * `Reason_code` *(ERD v3.0 `determination_reasons` 12종 — 한 판정에 복수 반환 가능 `reason_codes[]`, 승인 상태는 `provision_status`로, 처리 실패는 `status = FAILED`로 분리)*:

    * `MALE`: **[C]** 남성 (12/2 결정에 따라 회원가입 시 필수 입력된 `users.sex == MALE` 기준 재사용)

    * `OUT_OF_AGE_RANGE`: **[C]** 적용 연령 범위 밖 (LDL-C 검사 당시 모델 1 만 42~52세, 모델 2 만 44~56세 — 활용 가능한 LDL-C 미보유 A 분기 후보 시에는 현재 만 나이로 잠정 판정)

    * `MENOPAUSE_UNKNOWN`: **[C]** 폐경 단계 판단 불가 (`UNDETERMINED` 또는 `null`)

    * `MENSTRUAL_CONFOUNDER`: **[C]** Q0 월경 기반 분류 제한 조건(수술·호르몬제·임신·수유 등 통합 `IN-024~025`) 해당(`YES`) 또는 모름(`UNKNOWN`)

    * `EXISTING_HIGH_LDL`: **[C]** 고LDL 진단·지질강하제 현재 복용 또는 모름(`UNKNOWN`) → 관리 흐름 (`MODEL_2`는 과거 고LDL·지질강하제 이력 `past_lipid_history` 해당·모름 포함 `DR-029`)

    * `LDL_OVER_160`: **[C]** 최신 `160 <= LDL-C < 190` mg/dL — 상담 안내 및 예측 보류 (`PENDING_VISIT`)

    * `LDL_OVER_190`: **[C]** 최신 `LDL-C >= 190` mg/dL — 진료 권유 강화 및 예측 보류 (`REQ-PRED-001`, `SR-014`)

    * `LDL_TG_OVER_400`: **[C]** 동일 검사 시점 TG 400 mg/dL 이상 (`OVER_400`) — 모델 적용 제외 및 진료 상담 안내 (`DR-021`)

    * `INPUT_OUT_OF_RANGE`: **[C]** 실측 허리둘레·SBP·LDL-C가 모델별 학습·검증 허용 범위(`DR-014`, `DR-029`) 밖

    * `REQUIRED_INPUT_MISSING`: **[C]** LDL-C 외 필수 입력 결측 또는 LDL 검사일 기준 유효기간 내 실측값(허리둘레 2년·SBP 1년) 미보유 (`DR-023`)

    * `LDL_MISSING`: **[A]** 활용 가능한 LDL-C 없음 (모델 2의 이행기 후기 진입 전 검사·검사 시점 확인 불가 포함 `DR-029`)

    * `LDL_EXPIRED`: **[A]** LDL-C 유효기간 초과 (모델 1 2년, 모델 2 1년 초과)

  * `Bp_source` *(ERD v3.0)*: `CLINIC` (`checkup_records`) / `HOME` (`blood_pressure_logs`)

  * `Bp_measure_timing` *(ERD v3.0 · 요구사항 §3.5, `SR-035`)*: `JUST_NOW` (방금 — 측정값으로 즉시 안전 프로토콜 적용) / `TODAY` (오늘 — 현재 재측정 권고 후 새 값으로 적용) / `ONE_TWO_DAYS_AGO` (1~2일 전 — 현재 재측정 권고 후 새 값으로 적용) / `THREE_PLUS_DAYS_AGO` (3일 이상 전/그 외 — 기록만 보존, 현재 급성 판정에 미사용)

  * `Alert_type` *(ERD v3.0 `safety_alerts` 통일)*: `EMERGENCY_119` (응급 증상 또는 저혈압+실신·악화 → 즉시 119 최우선) / `REMEASURE` (증상 없는 `SBP>180`·`DBP>120` 또는 `SBP<90`·`DBP<60` → 1~2분 후 재측정 권고) / `CONTACT_CLINICIAN` (재측정 후에도 `SBP>180` 또는 `DBP>120` 지속 → 의료진 연락) / `CLINIC_VISIT` (저혈압 `SBP<90` 또는 `DBP<60` + 증상 지속 → 진료 안내) / `CONSULT` (LDL 160·190, TG 400, 주간 평균 135/85 등 상담 권유)

### 03 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 20 | `POST` | `/api/v1/determinations` | 모델 적용 조건 판정(A/B/C 분기 · 가입 `sex` 재사용 · `reason_codes[]` · 기준 날짜 기록) | P0 | REQ-PRED-001~008, 011~013, DR-013, SR-012, SR-040 |
| 21 | `GET` | `/api/v1/determinations/latest` | 최신 모델 적용 판정 및 건강관리 안내 결과 조회 (`FAILED` 시 과거 결과 대체 금지) | P0 | REQ-DASH-003, REQ-PRED-012, SR-012 |
| 22 | `GET` | `/api/v1/determinations` | 모델 적용 판정 이력 목록 조회 (확률·등급·SHAP 필드 미포함) | P0 | REQ-PRED-011, REQ-PRED-013, REQ-DASH-003 |
| 23 | `POST` | `/api/v1/determinations/recheck` | 건강정보·검사값 변경 또는 사용자 요청(`USER_REQUEST`)에 따른 적용 조건 재판정 | P0 | REQ-PRED-005 |
| 24 | `POST` | `/api/v1/predictions/reevaluate` | 최신 정보 기반 위험도 재평가 요청 (사용자 제공 사용 제한 — 23번과 구분) | 사용 제한 | REQ-DASH-004, SR-028, SR-040 |
| 25 | `POST` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 (`health_logs`, 추정값 저장 금지) | P0 | REQ-LOG-002, DR-023 |
| 26 | `GET` | `/api/v1/health-logs` | 체중·실측 허리둘레 기록 목록 조회 | P0 | REQ-LOG-002, SR-037 |
| 27 | `PATCH` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 수정 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-002, REQ-LOG-005, SR-037 |
| 28 | `DELETE` | `/api/v1/health-logs/{health_log_id}` | 체중·실측 허리둘레 기록 삭제 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-002, REQ-LOG-005, SR-037 |
| 28-1 | `POST` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 (`measure_timing`, `is_remeasure`, `SR-035` 안전 프로토콜) | P0 | REQ-LOG-002, DR-014, NFR-103, SR-035 |
| 28-2 | `GET` | `/api/v1/blood-pressure-logs` | 가정혈압 기록 목록 조회 | P0 | REQ-LOG-002, SR-037 |
| 28-3 | `PATCH` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 수정 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-002, REQ-LOG-005, SR-035, SR-037 |
| 28-4 | `DELETE` | `/api/v1/blood-pressure-logs/{bp_log_id}` | 가정혈압 기록 삭제 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-002, REQ-LOG-005, SR-037 |
| 29 | `GET` | `/api/v1/dashboard` | 건강 추적 대시보드 조회 (실제 LDL-C 및 실측 지표 추이, 미기록 구분) | P0 | REQ-DASH-001~003, REQ-DASH-005, SR-012, SR-028~029 |

### 20. 모델 적용 조건 판정(A/B/C 분기) 및 건강관리 안내 산출 · P0

* **Method / Endpoint**: `POST /api/v1/determinations` *(기존 `/api/v1/predictions` 경로 호환 별칭 지원 가능)*

* **Description**: 회원가입 시 필수로 입력된 계정 성별·생년월일(`users.sex`, `users.birth_date`), 완료된 초기 건강 평가(`questionnaire_id`), 선택 연결된 검진 기록(`checkup_record_id`), 최신 유효 실측 허리둘레·수축기 혈압을 바탕으로 ERD v3.0 `model_determinations` 및 `determination_reasons` 구조에 맞춰 **판정 상태(`status`) + 사용자 제공 승인 상태(`provision_status`) + 내부 분기(`branch`: `A`/`B`/`C`) + 적용 모델·버전(`applied_model`, `model_version`) + 입력 기준 날짜·혈압 출처(`waist_measured_on`, `sbp_measured_on`, `sbp_source`) + 복수 사유 코드 배열(`reason_codes[]`)**을 저장·반환한다(`REQ-PRED-001~011`, `DR-013`). 공식 검토(`TBD-009`) 전까지 개인별 예측 확률(`risk_predictions.probability`)·등급·신호 단계·SHAP 필드는 응답·관리자·리포트·LLM 어디에도 노출하지 않는다(`REQ-PRED-006`, `REQ-PRED-013`, `SR-012`, `SR-040`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 미동의·철회 시 `403 CONSENT_REQUIRED`, 미성년 확인 계정 `status = RESTRICTED`는 `403 USER_RESTRICTED`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Body**:

  ```json
  {
    "questionnaire_id": 105,
    "checkup_record_id": 52,
    "trigger_type": "INITIAL"
  }
  ```

* **Response Body (`201 Created` — `B` 분기 예시: `status = DONE`, `provision_status = NOT_APPROVED`, `reason_codes = []` 분리 및 기준 날짜·출처 포함)**:

  ```json
  {
    "determination_id": 301,
    "questionnaire_id": 105,
    "checkup_record_id": 52,
    "trigger_type": "INITIAL",
    "status": "DONE",
    "branch": "B",
    "care_track": "PREVENTION",
    "applied_model": "MODEL_1",
    "model_version": "c3-logreg-v1",
    "prediction_horizon_years": 5,
    "provision_status": "NOT_APPROVED",
    "waist_measured_on": "2026-11-15",
    "sbp_measured_on": "2026-11-15",
    "sbp_source": "CLINIC",
    "policy_version": "elig-v3.0",
    "reason_codes": [],
    "reason_messages": [
      "초기 건강 평가와 유효기간 내 검사 결과가 확인되어 임상 지침 기반 맞춤형 관리 영역을 안내해 드립니다."
    ],
    "management_areas": [
      {
        "category": "DIET",
        "title": "영양 및 식습관",
        "priority": 1,
        "guideline_summary": "포화지방 섭취를 줄이고 식이섬유가 풍부한 식단을 유지하는 것이 LDL 콜레스테롤 관리에 권장됩니다."
      },
      {
        "category": "WAIST",
        "title": "체중·허리둘레",
        "priority": 2,
        "guideline_summary": "폐경 이행기 복부비만 예방을 위해 규칙적인 유산소 활동과 실측 허리둘레 관리가 도움이 됩니다."
      }
    ],
    "checkup_guide": {
      "guide_type": "REGULAR_CHECKUP",
      "message": "정기적인 혈중 지질검사와 의료진 상담을 통해 수치 변화를 꾸준히 확인하세요."
    },
    "safety_alert": null,
    "disclaimer": "본 안내는 의료적 진단이나 확정적인 질환 발생 판단이 아니며, 치료 및 처방을 대체하지 않습니다.",
    "determined_at": "2026-11-26T14:20:00+09:00"
  }
  ```

* **Response Body (`201 Created` — `C` 분기 복수 사유 예시: Q0 월경 제한 조건 + LDL 미보유 동시 해당 시 C 우선 및 복수 사유 반환)**:

  ```json
  {
    "determination_id": 302,
    "questionnaire_id": 106,
    "checkup_record_id": null,
    "trigger_type": "INITIAL",
    "status": "DONE",
    "branch": "C",
    "care_track": "PREVENTION",
    "applied_model": null,
    "model_version": null,
    "prediction_horizon_years": null,
    "provision_status": "NOT_APPROVED",
    "waist_measured_on": "2026-11-26",
    "sbp_measured_on": "2026-11-26",
    "sbp_source": "HOME",
    "policy_version": "elig-v3.0",
    "reason_codes": [
      "MENSTRUAL_CONFOUNDER",
      "LDL_MISSING"
    ],
    "reason_messages": [
      "월경 기반 폐경 단계 분류 제한 조건에 해당하거나 확인이 어려워 AI 모델 대신 임상 지침 기반 일반 건강관리 흐름으로 안내해 드립니다."
    ],
    "management_areas": [
      {
        "category": "DIET",
        "title": "영양 및 식습관",
        "priority": 1,
        "guideline_summary": "포화지방·트랜스지방 섭취를 줄이고 채소·통곡물 위주의 식사 습관을 실천해 보세요."
      }
    ],
    "checkup_guide": {
      "guide_type": "GENERAL_MEDICAL_FOLLOWUP",
      "message": "국가건강검진 또는 담당 의료진이 안내한 검사 주기에 맞춰 지질 수치를 확인하세요."
    },
    "safety_alert": null,
    "disclaimer": "본 안내는 의료적 진단이나 처방을 대체하지 않습니다.",
    "determined_at": "2026-11-26T14:22:00+09:00"
  }
  ```

* **Response Body (`200 OK` — 처리 실패·시스템 장애 대체 경로 `status = FAILED`, `REQ-PRED-012`)**:

  ```json
  {
    "determination_id": 303,
    "questionnaire_id": 105,
    "checkup_record_id": 52,
    "trigger_type": "INITIAL",
    "status": "FAILED",
    "branch": null,
    "care_track": null,
    "applied_model": null,
    "model_version": null,
    "prediction_horizon_years": null,
    "provision_status": "NOT_APPROVED",
    "waist_measured_on": null,
    "sbp_measured_on": null,
    "sbp_source": null,
    "policy_version": "elig-v3.0",
    "reason_codes": [],
    "error_notice": "일시적인 시스템 오류로 판정 처리를 완료하지 못했습니다. 일반 건강관리, 맞춤형 챌린지 및 기록 기능은 정상적으로 이용하실 수 있습니다.",
    "management_areas": [
      {
        "category": "DIET",
        "title": "영양 및 식습관",
        "priority": 1,
        "guideline_summary": "임상 지침에 따른 건강한 식습관 챌린지부터 시작해 보세요."
      }
    ],
    "disclaimer": "본 서비스는 의료적 진단을 대체하지 않습니다.",
    "determined_at": "2026-11-26T14:25:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `200 OK` (`status = FAILED` 대체 경로) / `400 Bad Request` (`status = INPUT_ERROR` 입력 수정 요청) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (존재하지 않거나 타인 소유의 `questionnaire_id`·`checkup_record_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `users`(`sex`, `birth_date`), `model_determinations`, `determination_reasons`, `model_versions`, `risk_predictions`(내부 전용, `TBD-009`) · `REQ-PRED-001~013`, `DR-004`, `DR-013~014`, `DR-021`, `DR-023`, `DR-029`, `SR-011~013`, `SR-040`

* **비고**:

  * **가입 성별(`users.sex`) 재사용 및 기준 날짜·출처 기록 (`REQ-ASMT-001`, `REQ-PRED-001`, `REQ-PRED-011`, `DR-013~014`, `DR-023`, `DR-029`)**: 성별은 회원가입 시 필수로 저장된 `users.sex`(`FEMALE` | `MALE`)를 그대로 재사용하여 남성(`MALE`)이면 `reason_codes`에 `MALE`(`branch = "C"`)을 부여한다. LDL-C 기준 날짜는 `checkup_record_id`의 `checkup_date`이며, 판정에 사용한 실측 허리둘레 측정일(`waist_measured_on`, 검사일 기준 2년 이내)과 수축기 혈압 측정일·출처(`sbp_measured_on`, 검사일 기준 1년 이내, `sbp_source`: `CLINIC` | `HOME`), `B` 분기 시 `model_version`을 반드시 기록·반환한다.

  * **처리 실패(`status = FAILED`) 표시 원칙 (`REQ-PRED-012`)**: 가장 최근 판정 시도가 `FAILED`이면 화면에는 처리 실패 상태와 일반 안내를 표시하며, 과거 `DONE` 결과를 현재 유효 결과인 것처럼 대체 표시하지 않는다(과거 `DONE`은 22번 이력으로만 조회).

### 21. 최신 분기 판정 및 건강관리 안내 결과 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations/latest`

* **Description**: 사용자의 가장 최근 판정 행(`determined_at` 최신)의 `status`, `provision_status`, `branch`, `applied_model`, `model_version`, `waist_measured_on`, `sbp_measured_on`, `sbp_source`, `reason_codes[]` 및 건강관리 안내를 조회한다(`REQ-DASH-003`, `REQ-PRED-012`). 가장 최근 행이 `status == "FAILED"`이면 과거 `DONE` 결과로 대체하지 않고 `FAILED` 상태를 그대로 반환한다. 동의 철회·미성년 제한 계정이라도 본인 판정 기록 열람 권리로 조회 가능하다(`SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Response Body (`200 OK`)**: 20번(`POST /api/v1/determinations`) 응답 본문과 동일

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found`

* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons` · `REQ-DASH-003`, `REQ-PRED-012`, `SR-012`, `SR-037`

### 22. 모델 적용 판정 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/determinations`

* **Description**: 사용자의 판정 이력(`model_determinations` 및 `determination_reasons`)을 최신순으로 조회한다(`REQ-PRED-011`, `TBD-018`). 개인별 예측 확률(`risk_predictions`)·등급·신호 단계·SHAP 필드는 포함하지 않는다(`REQ-PRED-013`, `SR-012`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `status` (`DONE` | `FAILED` | `ALL`, 기본 `ALL`), `page` (기본 `1`), `size` (기본 `10`)

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "determination_id": 310,
        "trigger_type": "CHECKUP_UPDATE",
        "status": "DONE",
        "branch": "B",
        "care_track": "PREVENTION",
        "applied_model": "MODEL_2",
        "model_version": "m2-logreg-v1",
        "prediction_horizon_years": 3,
        "provision_status": "NOT_APPROVED",
        "waist_measured_on": "2026-11-15",
        "sbp_measured_on": "2026-11-15",
        "sbp_source": "CLINIC",
        "policy_version": "elig-v3.0",
        "reason_codes": [],
        "determined_at": "2026-11-26T15:00:00+09:00"
      },
      {
        "determination_id": 301,
        "trigger_type": "INITIAL",
        "status": "DONE",
        "branch": "A",
        "care_track": "PREVENTION",
        "applied_model": null,
        "model_version": null,
        "prediction_horizon_years": null,
        "provision_status": "NOT_APPROVED",
        "waist_measured_on": "2026-11-10",
        "sbp_measured_on": "2026-11-10",
        "sbp_source": "HOME",
        "policy_version": "elig-v3.0",
        "reason_codes": [
          "LDL_EXPIRED"
        ],
        "determined_at": "2026-11-10T10:20:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 10,
    "disclaimer": "판정 및 안내 이력은 실제 혈액검사 결과와 구분되며, 질환의 호전이나 치료 효과를 의미하지 않습니다."
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `model_determinations`, `determination_reasons` · `REQ-PRED-011`, `REQ-PRED-013`, `REQ-DASH-003`, `DR-004`, `DR-013`, `SR-012`, `SR-037`, `TBD-018`

### 23. 모델 적용 조건 재판정 (사용자 요청 재평가 포함) · P0

* **Method / Endpoint**: `POST /api/v1/determinations/recheck`

* **Description**: 검사 결과 갱신(`CHECKUP_UPDATE`), 프로필·복약·과거 지질 이력(`IN-028`)·폐경 단계·안면홍조/야간발한 빈도·흡연 상태·성별(`users.sex`)·생년월일 변경(`PROFILE_UPDATE`), 실측 허리둘레·혈압 갱신(`MEASUREMENT_UPDATE`), 유효기간 만료(`LDL_EXPIRED`), A 분기 현재 만 나이의 적용 연령 경계 경과(`AGE_BOUNDARY`, `TBD-019`) 또는 **정기 자동 재평가 없이 사용자의 직접 적용 조건 재확인 요청(`USER_REQUEST` — 24번 위험도 재산출이 아님)** 시 전체 적용 조건을 재판정하고 새 판정 이력과 `reason_codes[]`를 저장한다(`REQ-PRED-005`). 자동 `A → B` 또는 `MODEL_1 → MODEL_2` 전환을 무작정 보장하지 않고 현 시점 유효 입력 기준으로 엄격히 다시 판정한다.

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Body**:

  ```json
  {
    "trigger_type": "USER_REQUEST"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "determination_id": 315,
    "trigger_type": "USER_REQUEST",
    "status": "DONE",
    "previous_branch": "B",
    "current_branch": "C",
    "branch_changed": true,
    "care_track": "MANAGEMENT",
    "applied_model": null,
    "model_version": null,
    "provision_status": "NOT_APPROVED",
    "waist_measured_on": "2026-11-26",
    "sbp_measured_on": "2026-11-26",
    "sbp_source": "HOME",
    "policy_version": "elig-v3.0",
    "reason_codes": [
      "EXISTING_HIGH_LDL"
    ],
    "reason_messages": [
      "지질강하제 복용 이력이 확인되어 신규 발생 예측 대상에서 관리 흐름으로 전환되었습니다."
    ],
    "determined_at": "2026-11-26T16:00:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`

* **관련 테이블 · 요구사항**: `users`(`sex`), `model_determinations`, `determination_reasons`, `questionnaires`, `checkup_records`, `health_logs`, `blood_pressure_logs`, `medication_status_logs` · `REQ-PRED-005`, `TBD-007`, `TBD-019`

* **비고**: **건강정보 동의(`HEALTH_DATA`) 철회 시 처리 원칙 (`REQ-AUTH-003`, `REQ-PRED-005`)**: 사용자가 `HEALTH_DATA` 동의를 철회한 경우에는 기존 건강정보를 읽어 새로 재판정(`POST /api/v1/determinations/recheck`)하지 않고, 현재 상태를 **"미판정(동의 철회)"**으로 구분 기록·표시하며 재동의 전까지 신규 판정을 차단(`403 CONSENT_REQUIRED`)한다.

### 24. 최신 정보 기반 위험도 재평가 요청 · 사용 제한

* **Method / Endpoint**: `POST /api/v1/predictions/reevaluate`

* **Description**: 최신 건강정보를 바탕으로 모델 예측 확률·위험도를 다시 산출하는 **위험도 재평가의 사용자 제공은 공식 법적·의학적 검토(`TBD-009`, `SR-040`) 완료 전까지 사용 제한(비활성)** 한다(`REQ-DASH-004`). 건강정보·검사값 변경이나 사용자 직접 요청에 따른 **모델 적용 조건 재판정(`USER_REQUEST`)은 본 API가 아닌 23번(`POST /api/v1/determinations/recheck`)을 사용**한다(`REQ-PRED-005`, `SR-028`).

* **인증**: 필요

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Body**:

  ```json
  {
    "questionnaire_id": 112,
    "checkup_record_id": 58
  }
  ```

* **Response Body (`403 Forbidden` — 공식 승인 전 사용 제한 상태)**: `{ "detail": "개인별 위험도 재산출 기능은 현재 제공 제한 상태입니다. 적용 조건 재판정(/api/v1/determinations/recheck)을 이용해 주세요.", "code": "FEATURE_RESTRICTED" }`

* **Status Code**: `403 Forbidden` (현재 사용 제한) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `risk_predictions`, `model_determinations` · `REQ-DASH-004`, `REQ-PRED-005`, `DR-014`, `SR-028~029`, `SR-040`, `TBD-007`, `TBD-009`

### 25. 체중·실측 허리둘레 기록 · P0

* **Method / Endpoint**: `POST /api/v1/health-logs`

* **Description**: ERD v3.0 `health_logs` 구조에 따라 사용자가 일상에서 측정한 체중(`weight`) 및 **줄자로 직접 측정한 실측 허리둘레(`waist_size`, 추정값 저장 금지 `DR-023`)**를 측정일(`log_date`)과 함께 기록한다(`REQ-LOG-002`). 하루에 여러 번 기록해도 덮어쓰지 않고 모든 측정값을 보존한다(가정혈압은 `28-1번` `/api/v1/blood-pressure-logs`로 분리).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Body**:

  ```json
  {
    "log_date": "2026-11-26",
    "weight": 57.8,
    "waist_size": 80.5
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "health_log_id": 88,
    "log_date": "2026-11-26",
    "weight": 57.8,
    "waist_size": 80.5,
    "created_at": "2026-11-26T07:31:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` (`weight`와 `waist_size` 모두 `null`이거나 §3.6 신체계측 허용 범위 위반 시 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `health_logs` · `REQ-LOG-002`, `DR-023`, `NFR-103`

### 26. 체중·실측 허리둘레 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/health-logs`

* **Description**: 사용자가 기록한 체중 및 실측 허리둘레 내역을 최신순으로 조회한다. 동의 철회·미성년 제한 계정이라도 본인 기록 열람 권리로 조회 가능하다(`SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`)

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "health_log_id": 88,
        "log_date": "2026-11-26",
        "weight": 57.8,
        "waist_size": 80.5,
        "created_at": "2026-11-26T07:31:00+09:00",
        "updated_at": null
      }
    ],
    "total": 1,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `health_logs` · `REQ-LOG-002`, `SR-003`, `SR-037`

### 27. 체중·실측 허리둘레 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/health-logs/{health_log_id}`

* **Description**: 본인이 작성한 체중·실측 허리둘레 기록을 수정하고, 수정된 컬럼명(`changed_fields`, 이전 수치 미보존)과 시각을 **`record_change_logs`(`changed_at + 30일` 만료 파기)**에 기록한다(`REQ-LOG-002`, `REQ-LOG-005`).

* **인증**: 필요

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `health_log_id` (bigint)

* **Request Body**:

  ```json
  {
    "waist_size": 80.0
  }
  ```

* **Response Body (`200 OK`)**: 수정된 `health_logs` 객체 반환

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `health_log_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `DR-023`, `SR-003`, `SR-037`

### 28. 체중·실측 허리둘레 기록 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/health-logs/{health_log_id}`

* **Description**: 본인이 작성한 체중·실측 허리둘레 기록 1건을 삭제하고 **`record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기)**를 남긴다(`REQ-LOG-002`, `REQ-LOG-005`, `SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `health_log_id` (bigint)

* **Response Body (`204 No Content`)**: (본문 없음)

* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `health_log_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-037`

### 28-1. 가정혈압 기록 (`blood_pressure_logs` · 측정 시점 및 안전 프로토콜) · P0

* **Method / Endpoint**: `POST /api/v1/blood-pressure-logs`

* **Description**: ERD v3.0 `blood_pressure_logs` 테이블 기준에 따라 가정혈압(`pressure_systolic`, `pressure_diastolic`), 측정 일시(`measured_at`), **측정 시점 분류(`measure_timing`: `JUST_NOW` | `TODAY` | `ONE_TWO_DAYS_AGO` | `THREE_PLUS_DAYS_AGO`)**, 이상 혈압 후 1~2분 뒤 재측정 여부(`is_remeasure`)를 기록하고 `SR-035` 안전 프로토콜을 적용한다(`REQ-LOG-002`, `DR-014`).
  * **혈압 안전 기준 및 측정 시점 규칙 (`SR-035`, 요구사항 §3.5)**:
    1. **응급 증상 최우선**: `has_emergency_symptom: true`(또는 저혈압 + 실신·의식 변화·급격한 악화)인 경우 혈압 수치·측정 시점·재측정 여부와 무관하게 즉시 `alert_type = "EMERGENCY_119"` 안내를 최우선 반환하고 모든 챌린지 독려를 중단한다.
    2. **3일 이상 전 측정값 (`THREE_PLUS_DAYS_AGO`)**: 기록만 보존하며 현재 급성 안전 판정(`safety_alerts`)에는 사용하지 않는다.
    3. **방금(`JUST_NOW`) · 오늘(`TODAY`) · 1~2일 전(`ONE_TWO_DAYS_AGO`) 이상 혈압 (`SBP > 180` 또는 `DBP > 120`, 저혈압 `SBP < 90` 또는 `DBP < 60`)**: 응급 증상이 없고 `is_remeasure == false`이면 **1~2분 안정 후 재측정(`alert_type = "REMEASURE"`)**을 권고하며, 재측정(`is_remeasure == true`) 후에도 고혈압 지속 시 `CONTACT_CLINICIAN`, 저혈압 및 증상 지속 시 `CLINIC_VISIT`을 안내하고 관련 신체활동 챌린지를 `SAFETY_HOLD`로 전환한다(`safety_alerts.restricts_challenge = true`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Body**:

  ```json
  {
    "measured_at": "2026-11-26T07:30:00+09:00",
    "pressure_systolic": 182,
    "pressure_diastolic": 122,
    "measure_timing": "JUST_NOW",
    "is_remeasure": false,
    "has_emergency_symptom": false,
    "confirm_extreme_value": false
  }
  ```

* **Response Body (`201 Created` — 증상 없는 `SBP > 180` 또는 `DBP > 120` 1~2분 재측정 권고 예시)**:

  ```json
  {
    "bp_log_id": 41,
    "measured_at": "2026-11-26T07:30:00+09:00",
    "pressure_systolic": 182,
    "pressure_diastolic": 122,
    "measure_timing": "JUST_NOW",
    "is_remeasure": false,
    "safety_alert": {
      "alert_type": "REMEASURE",
      "reason_code": "BP_HIGH_180_120",
      "restricts_challenge": true,
      "title": "1~2분간 안정을 취한 뒤 혈압을 다시 측정해 주세요",
      "message": "수축기 혈압 180 mmHg 초과 또는 이완기 혈압 120 mmHg 초과가 확인되었습니다. 흉통·호흡곤란·마비 등 응급 증상이 있다면 재측정하지 말고 즉시 119에 연락하시고, 증상이 없다면 편안한 자세로 1~2분간 안정을 취한 뒤 재측정해 주세요."
    },
    "created_at": "2026-11-26T07:31:00+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 가정혈압 기록 및 안전 판정 성공

  * `400 Bad Request`: 허용 범위 위반(`SBP`: 일반 `70~250`, 오타 재확인 `50~69`·`251~300`, 그 외 거부 / `DBP`: 일반 `30~170`, 오타 재확인 `20~29`·`171~200`, 그 외 거부 / `SBP <= DBP` 거부 `NFR-103`), `measure_timing` 누락 (`VALIDATION_ERROR`)

  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `safety_alerts`, `user_challenges` · `REQ-LOG-002`, `DR-014`, `NFR-103`, `SR-035`

### 28-2. 가정혈압 기록 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/blood-pressure-logs`

* **Description**: 기록된 가정혈압(`blood_pressure_logs`) 원본 내역을 측정 일시(`measured_at`) 최신순으로 조회한다. 본인 열람 권리는 동의 철회·미성년 제한 시에도 유지된다(`SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`)

* **Response Body (`200 OK`)**: `items[]` (`bp_log_id`, `measured_at`, `pressure_systolic`, `pressure_diastolic`, `measure_timing`, `is_remeasure`, `created_at`), `total`, `page`, `size` 반환

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `blood_pressure_logs` · `REQ-LOG-002`, `SR-003`, `SR-037`

### 28-3. 가정혈압 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/blood-pressure-logs/{bp_log_id}`

* **Description**: 본인의 가정혈압 기록을 정정하고 수정 메타데이터를 **`record_change_logs`(30일 보관 후 파기, 원시값 미보존)**에 남기며 필요 시 안전 상태를 재확인한다(`REQ-LOG-002`, `REQ-LOG-005`, `SR-035`, `SR-037`).

* **인증**: 필요

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `bp_log_id` (bigint)

* **Request Body**: `{ "pressure_systolic": 126, "pressure_diastolic": 82, "measure_timing": "JUST_NOW" }`

* **Response Body (`200 OK`)**: 수정된 가정혈압 기록 객체 및 `safety_alert` 반환

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (타인 소유 또는 미존재 ID `SR-003`)

* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `record_change_logs`, `safety_alerts` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-035`, `SR-037`

### 28-4. 가정혈압 기록 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/blood-pressure-logs/{bp_log_id}`

* **Description**: 본인의 가정혈압 기록 1건을 삭제하고 **`record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기)**를 기록한다(`REQ-LOG-002`, `REQ-LOG-005`, `SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `bp_log_id` (bigint)

* **Response Body (`204 No Content`)**: (본문 없음)

* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)

* **관련 테이블 · 요구사항**: `blood_pressure_logs`, `record_change_logs` · `REQ-LOG-002`, `REQ-LOG-005`, `SR-003`, `SR-037`

### 29. 건강 추적 대시보드 조회 · P0

* **Method / Endpoint**: `GET /api/v1/dashboard`

* **Description**: 실제 LDL-C 검사 추이(이전 검사 대비 변화량 포함 — 입력 사전 미등재인 목표 LDL 필드는 제외), 실측 건강지표 추이(가정혈압 주간 평균·실측 허리둘레·주간 유효 유산소 시간), 주간 챌린지 요약(`weekly_summaries` — `NO_RECORD`와 `0%` 구분) 및 현재 판정 상태(`status`, `provision_status`, `branch`, `reason_codes[]`)를 분리하여 반환한다(`REQ-DASH-001~003`, `REQ-DASH-005`).

* **인증**: 필요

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
      "applied_model": "MODEL_1",
      "model_version": "c3-logreg-v1",
      "prediction_horizon_years": 5,
      "provision_status": "NOT_APPROVED",
      "reason_codes": [],
      "determined_at": "2026-11-26T14:20:00+09:00"
    },
    "lipid_checkup_trends": {
      "has_records": true,
      "unit": "mg/dL",
      "latest_change_from_previous": -9,
      "points": [
        {
          "checkup_date": "2026-09-01",
          "ldl_cholesterol": 145
        },
        {
          "checkup_date": "2026-11-15",
          "ldl_cholesterol": 136
        }
      ]
    },
    "health_metric_trends": {
      "home_bp_weekly_avg": {
        "has_records": true,
        "reference_line": {
          "systolic": 135,
          "diastolic": 85,
          "note": "가정혈압 관리 참고 기준선 (첫날 제외 5일 이상 측정 시 산출, 진단 기준 아님)"
        },
        "points": [
          {
            "week_start": "2026-11-16",
            "measured_days": 6,
            "avg_systolic": 124.2,
            "avg_diastolic": 79.5,
            "first_day_excluded": true
          }
        ]
      },
      "waist_size_trends": {
        "has_records": true,
        "reference_line_cm": 85.0,
        "points": [
          { "date": "2026-11-01", "waist_size": 82.0, "weight": 58.4 },
          { "date": "2026-11-26", "waist_size": 80.5, "weight": 57.8 }
        ]
      },
      "weekly_aerobic_minutes": [
        { "week_start": "2026-11-09", "effective_minutes": 120 },
        { "week_start": "2026-11-16", "effective_minutes": 155 }
      ]
    },
    "challenge_achievement_trends": {
      "has_records": true,
      "points": [
        { "week_start": "2026-11-09", "overall_rate": 72, "result": "ALMOST" },
        { "week_start": "2026-11-16", "overall_rate": 85, "result": "ALMOST" }
      ]
    },
    "disclaimer": "실제 검사 수치, 건강지표 기록 및 챌린지 달성률은 각각 별도의 참고 지표이며, 생활습관 달성률 향상이나 지표 변화가 질환 예방·치료 효과를 보장하지 않습니다."
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `checkup_records`, `health_logs`, `blood_pressure_logs`, `exercise_logs`, `weekly_summaries`, `model_determinations`, `determination_reasons` · `REQ-DASH-001~003`, `REQ-DASH-005`, `DR-014`, `DR-023`, `SR-012`, `SR-028~029`