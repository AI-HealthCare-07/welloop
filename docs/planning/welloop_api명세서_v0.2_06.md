# WELLOOP API 명세서 v0.2 — 영역 06 (관리자 기능)

## 06. 관리자 (통계 집계 · 모니터링 · 마스터 및 안전 기준 관리)

* **관련 테이블**: `users`, `model_determinations`, `determination_reasons`, `challenges`, `user_challenges`, `challenge_logs`, `weekly_challenge_results`, `user_streaks`, `llm_usage_logs`, `safety_alerts`, `system_error_logs`, `wording_rules`, `message_templates`, `operational_policies`, `admin_logs`

* **관련 요구사항**: `REQ-ADMIN-001~007`, `REQ-PRED-013`, `REQ-NOTI-007`, `NFR-105`, `NFR-107~108`, `DR-014`, `DR-021`, `DR-029`, `SR-004`, `SR-008~009`, `SR-012`, `SR-030`, `SR-033`, `SR-035`, `SR-038~040`

* **공통 Enum 정의**:

  * `Role` *(ERD v3.0)*: `ADMIN`

  * `Admin_action_type` *(ERD v3.0)*: `LOGIN` / `STATS_VIEW` / `CHALLENGE_CHANGE` / `SAFETY_KEYWORD_CHANGE` / `POLICY_CHANGE` / `PERSONAL_DATA_VIEW` / `PERSONAL_DATA_DOWNLOAD`

  * `Wording_rule_kind` *(ERD v3.0 `wording_rules` · API 63\~66)*: `BANNED_EXPRESSION` (금지 표현) / `EMERGENCY` (응급 119 최우선 안내) / `MEDICAL_BAN` (진단·처방·복용 변경 차단) / `HORMONE_BAN` (호르몬 요법 권고 차단) *(요구사항 근거가 없는 `MENTAL_CRISIS` 제외)*

  * `Keyword_severity` *(ERD v3.0)*: `HIGH` / `MEDIUM`

  * `Alert_type` *(ERD v3.0 `safety_alerts` 통일)*: `EMERGENCY_119` / `REMEASURE` / `CONTACT_CLINICIAN` / `CLINIC_VISIT` / `CONSULT`

  * `System_component` *(ERD v3.0)*: `API_SERVER` / `ML_PREDICTION` / `LLM_COACH` / `OCR_IMAGE` / `DATABASE`

  * `Log_level` *(ERD v3.0)*: `WARN` / `ERROR`

### 06 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| 54 | `POST` | `/api/v1/admin/login` | 관리자 로그인 (`ADMIN` 역할 검증 · 전용 JWT 발급 · 429 요청 제한) | P1 | REQ-ADMIN-001, SR-008, SR-038 | 
| 55 | `GET` | `/api/v1/admin/stats/users` | 사용자 증감 및 A/B/C 분기·`provision_status`·사유 코드 12종별 집계 조회 (`LT_5`·역산 방지) | P1 | REQ-ADMIN-002, REQ-PRED-013, SR-009 | 
| 56 | `GET` | `/api/v1/admin/stats/challenges` | 챌린지 수행 영역·개별 MVP 챌린지별 참여율 및 달성률 집계 조회 (`LT_5` 마스킹) | P1 | REQ-ADMIN-003, REQ-CHAL-004, SR-009 | 
| 57 | `GET` | `/api/v1/admin/stats/llm-usage` | 외부 AI(LLM·OCR·이미지 인식) 호출 횟수·사용량·비용·지연시간 집계 조회 | P1 | REQ-ADMIN-004, NFR-108, SR-009 | 
| 58 | `GET` | `/api/v1/admin/monitoring/system` | 시스템 오류율·응답시간 및 외부 AI 연동 상태 모니터링 | P1 | REQ-ADMIN-005, NFR-101\~102, NFR-105 | 
| 59 | `GET` | `/api/v1/admin/monitoring/error-logs` | 마스킹된 운영 오류 로그 목록 조회 (검사·TG 수치·OCR 전체 텍스트·내부 추론 제외) | P1 | REQ-ADMIN-005, REQ-PRED-013, NFR-105, SR-004, SR-039 | 
| 59-1 | `GET` | `/api/v1/admin/audit-logs` | 관리자 접근·정보주체 처리 및 설정 변경(`before_value`/`after_value`) 보안 감사 이력 조회 | P1 | REQ-ADMIN-006, SR-009, SR-038 | 
| 60 | `GET` | `/api/v1/admin/challenges` | 챌린지 마스터 카탈로그 목록 조회 (`source_label`·`verify_method`·`is_physical` 포함) | TBD | REQ-ADMIN-007, REQ-CHAL-002, REQ-CHAL-010 | 
| 61 | `POST` | `/api/v1/admin/challenges` | 신규 챌린지 마스터 등록 (현재 `REQ-ADMIN-007` 범위 밖 — 향후 확장 검토) | TBD | REQ-ADMIN-007, REQ-CHAL-002, NFR-107 | 
| 62 | `PATCH` | `/api/v1/admin/challenges/{challenge_id}` | 챌린지 마스터 안내 문구·노출 여부 수정 (안전 제외·목표 수치 변경 불가) | TBD | REQ-ADMIN-007, REQ-CHAL-002, NFR-107 | 
| 63 | `GET` | `/api/v1/admin/safety-keywords` | 의료·응급 안전 키워드(`wording_rules`) 목록 조회 (`template_code` 참조) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 | 
| 64 | `POST` | `/api/v1/admin/safety-keywords` | 의료·응급 안전 키워드 등록 (`template_code` 참조 · 감사 로그 기록) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 | 
| 65 | `PATCH` | `/api/v1/admin/safety-keywords/{keyword_id}` | 의료·응급 안전 키워드 수정·비활성화 (`is_active: false` 권장) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 | 
| 66 | `DELETE` | `/api/v1/admin/safety-keywords/{keyword_id}` | 의료·응급 안전 키워드 삭제 (`change_reason` Query 전달) | P1 | SR-030, SR-033, NFR-107 | 
| 67 | `GET` | `/api/v1/admin/operational-policies` | 주요 운영·안전 기준(`operational_policies`) 및 모델 1·2 적용 범위 조회 | TBD | NFR-107, REQ-PRED-001, DR-014, DR-021, DR-029 | 
| 68 | `PATCH` | `/api/v1/admin/operational-policies/{policy_id}` | 운영·안전 기준 변경 및 변경 전·후 값(`before_value`/`after_value`) 이력 저장 | TBD | NFR-107, SR-035, SR-040 | 

### 54. 관리자 로그인 · P1

* **Method / Endpoint**: `POST /api/v1/admin/login`

* **Description**: 관리자 계정(`users.role == "ADMIN"`)을 인증하고 전용 `access_token`을 발급하며 로그인 시도를 감사 이력(`admin_logs`)에 기록한다(`REQ-ADMIN-001`, `REQ-ADMIN-006`). 입력 사전 및 ERD v3.0에서 `users.name`이 삭제됨에 따라 응답에는 `email`을 반환한다.

* **인증**: 불필요

* **Request Header**: `Content-Type: application/json`

* **Request Body**:

  ```json
  {
    "email": "admin@welloop.example.com",
    "password": "AdminSecure!2026"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "expires_in": 3600,
    "admin": { "user_id": 999, "email": "admin@welloop.example.com", "role": "ADMIN" }
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` / `403 Forbidden` / `423 Locked` / `429 Too Many Requests` (`RATE_LIMIT_EXCEEDED`, 단시간 반복 로그인 시도 및 무작위 대입 방지)

* **관련 테이블 · 요구사항**: `users`, `admin_logs` · `REQ-ADMIN-001`, `REQ-ADMIN-006`, `SR-008`, `SR-038`

### 55. 사용자 증감 및 A/B/C 분기·적용 사유 코드별 집계 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/users`

* **Description**: 지정한 기간 동안의 사용자 증감 현황과 A/B/C 서비스 분기 분포, 모델별(`MODEL_1` 5년 / `MODEL_2` 3년) 분포, **사용자 제공 승인 상태(`provision_status_counts`)** 및 **ERD v3.0 `Reason_code` 12종별 집계 수**를 조회한다(`REQ-ADMIN-002` — 12/2 결정으로 `users.sex`가 가입 필수(`FEMALE` | `MALE`)화됨에 따라 `SEX_UNKNOWN` 제외). 개인 식별 정보, 개별 건강 수치, 개인 단위 내부 AI 추론 결과(확률·등급·SHAP)는 일절 내보내지 않는다(`REQ-PRED-013`, `SR-009`).

  * **5명 미만 마스킹 및 역산 방지(보완 마스킹) 규칙 (`REQ-ADMIN-002`, `ADMIN_MIN_CELL_SIZE`)**:

    1. 모든 집계 셀은 `{ "value": number | null, "masked": "LT_5" | "COMPLEMENTARY" | null }` 객체 형식으로 반환한다.

    2. `0`건은 소수 정보주체가 존재하지 않으므로 `{ "value": 0, "masked": null }`로 표시하며, **`1~4`명(`1 <= count < 5`)인 셀은 `{ "value": null, "masked": "LT_5" }`("5명 미만")로 마스킹**한다.

    3. **역산 방지(2차 보완 마스킹)**: 총합(`new_users`, 분기 합계 등)이나 일자별 시계열(`series[]`)에서 `LT_5` 셀이 **단 1개만 존재하여 차감으로 정확한 인원이 역산될 수 있는 경우**, 동일 차원의 최소 인원 인접 셀 1개 이상(또는 상위 합계 셀)을 `{ "value": null, "masked": "COMPLEMENTARY" }`로 함께 숨긴다.

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 필수), `to_date` (`YYYY-MM-DD`, 필수), `interval` (`DAY` | `WEEK` | `MONTH`, 기본 `DAY`)

* **Response Body (`200 OK`)**:

  ```json
  {
    "period": {
      "from_date": "2026-11-25",
      "to_date": "2026-11-26"
    },
    "interval": "DAY",
    "min_cell_size_threshold": 5,
    "is_small_count_masked": true,
    "user_summary": {
      "total_users": { "value": 540, "masked": null },
      "new_users": { "value": null, "masked": "COMPLEMENTARY" },
      "withdrawn_users": { "value": null, "masked": "LT_5" },
      "active_users": { "value": 318, "masked": null },
      "assessment_completed_users": { "value": 490, "masked": null }
    },
    "branch_distribution": {
      "A": { "value": 185, "masked": null },
      "B": { "value": 195, "masked": null },
      "C": { "value": 110, "masked": null }
    },
    "model_distribution": {
      "MODEL_1": { "value": 140, "masked": null },
      "MODEL_2": { "value": 55, "masked": null }
    },
    "provision_status_counts": {
      "NOT_APPROVED": { "value": 490, "masked": null },
      "LEGAL_REVIEW_PENDING": { "value": 0, "masked": null },
      "APPROVED": { "value": 0, "masked": null }
    },
    "reason_code_counts": {
      "MALE": { "value": 18, "masked": null },
      "OUT_OF_AGE_RANGE": { "value": 5, "masked": null },
      "MENOPAUSE_UNKNOWN": { "value": null, "masked": "LT_5" },
      "MENSTRUAL_CONFOUNDER": { "value": 24, "masked": null },
      "EXISTING_HIGH_LDL": { "value": 36, "masked": null },
      "LDL_OVER_160": { "value": 6, "masked": null },
      "LDL_OVER_190": { "value": null, "masked": "LT_5" },
      "LDL_TG_OVER_400": { "value": 6, "masked": null },
      "INPUT_OUT_OF_RANGE": { "value": null, "masked": "LT_5" },
      "REQUIRED_INPUT_MISSING": { "value": 11, "masked": null },
      "LDL_MISSING": { "value": 152, "masked": null },
      "LDL_EXPIRED": { "value": 33, "masked": null }
    },
    "series": [
      {
        "date": "2026-11-25",
        "new_users": { "value": null, "masked": "LT_5" },
        "withdrawn_users": { "value": 0, "masked": null },
        "active_users": { "value": 142, "masked": null }
      },
      {
        "date": "2026-11-26",
        "new_users": { "value": 5, "masked": null },
        "withdrawn_users": { "value": null, "masked": "LT_5" },
        "active_users": { "value": 156, "masked": null }
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `users`, `model_determinations`, `determination_reasons`, `admin_logs` · `REQ-ADMIN-002`, `REQ-ADMIN-006`, `REQ-PRED-011`, `REQ-PRED-013`, `SR-009`

### 56. 카테고리·챌린지별 참여율 및 달성률 집계 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/challenges`

* **Description**: 챌린지 설계서 5장 및 04 영역 기준 **챌린지 수행 영역(`Challenge_category`: `DIET` · `ACTIVITY` · `SMOKING` · `OUTDOOR` · `REST` — `WAIST`는 설계서 5.6.1에 따라 MVP 단독 챌린지가 없으며 건강 기록 `health_logs`로 관리)** 및 개별 MVP 챌린지(`DIT-10`, `ACT-11~14`, `SMK-10`, `OUT-10`, `RST-11~12`)별 참여율·주간 평균 달성률을 집계 조회한다(`REQ-ADMIN-003`).

  * **달성률 계산 기준 (`REQ-CHAL-004`, 챌린지 설계서 §6)**: `ONCE`, `TOOL`(`RST-13`) 및 상황 미발생(`NO_EVENT` 미집계) `EVENT_RATIO` 유형은 달성률 평균에서 제외하며, **미기록은 `0%`로 치지 않는다.**

  * **5명 미만 마스킹**: 참여 인원이 `1~4`명인 항목은 55번과 동일한 규칙(`"masked": "LT_5"` 및 역산 방지 `COMPLEMENTARY`)에 따라 참여 인원·참여율·달성률을 함께 비표시 처리한다(`REQ-ADMIN-002~003`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `from_date` (필수), `to_date` (필수), `category` (`Challenge_category`: `DIET` | `ACTIVITY` | `WAIST` | `SMOKING` | `OUTDOOR` | `REST`, 선택)

* **Response Body (`200 OK`)**: `min_cell_size_threshold: 5`, `overall`, `by_category[]`, `top_challenges[]` 반환 (`LT_5` 및 보완 마스킹 동일 적용)

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `challenges`, `user_challenges`, `challenge_logs`, `weekly_challenge_results`, `user_streaks`, `admin_logs` · `REQ-ADMIN-003`, `REQ-ADMIN-006`, `REQ-CHAL-004`, `SR-009`

### 57. 외부 AI(LLM·OCR·이미지 인식) 사용량 및 비용 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/llm-usage`

* **Description**: LLM 코칭 및 외부 OCR·식단 이미지 인식 기능의 기간별 호출 횟수, 입·출력 토큰 수, 추정 비용(USD), 지연시간(`latency_ms`), 안전 가드레일 차단 건수(`blocked_rule_codes`)를 `llm_usage_logs` 기준으로 집계 조회한다(`REQ-ADMIN-004`, `NFR-108`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `from_date` (필수), `to_date` (필수), `group_by` (`DAY` | `FEATURE` | `MODEL`, 기본 `FEATURE`)

* **Response Body (`200 OK`)**: `budget_status`, `totals`, `items[]` 반환

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `llm_usage_logs`, `admin_logs` · `REQ-ADMIN-004`, `NFR-108`, `SR-009`

### 58. 시스템 운영 현황 모니터링 · P1

* **Method / Endpoint**: `GET /api/v1/admin/monitoring/system`

* **Description**: API 응답시간(P95), 외부 연동 상태, 판정·예측 실패 대체 경로(`model_determinations.status == 'FAILED'`) 및 응급·이상 안전 알림(`safety_alerts`) 발동 건수를 조회한다(`REQ-ADMIN-005`, `NFR-105`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `window` (`1h` | `24h` | `7d`, 기본 `24h`)

* **Response Body (`200 OK`)**: `components[]`, `safety_and_fallback_counters` 반환

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `safety_alerts`, `model_determinations`, `system_error_logs`, `admin_logs` · `REQ-ADMIN-005`, `NFR-101~102`, `NFR-105`

### 59. 마스킹된 운영 오류 로그 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/monitoring/error-logs`

* **Description**: 개인 식별정보(`user_id` 포함), 민감 건강정보(검사 수치, TG 수치, 검진 결과지·식단 사진 경로 및 OCR 전체 텍스트), **개인 단위 내부 AI 모델 추론 결과(확률·등급·SHAP)가 일절 포함되지 않고 마스킹 처리된** 기술 운영 오류 로그(`system_error_logs`)를 최신순으로 조회한다(`REQ-PRED-013`, `NFR-105`, `SR-004`, `SR-039`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `component` (`System_component`, 선택), `level` (`Log_level`: `WARN` | `ERROR`, 기본 `ERROR`), `page` (기본 `1`), `size` (기본 `20`)

* **Response Body (`200 OK`)**: 마스킹된 `items[]` 반환

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `system_error_logs`, `admin_logs` · `REQ-ADMIN-005`, `REQ-PRED-013`, `NFR-105`, `SR-004`, `SR-039`

### 59-1. 관리자 접근 · 정보주체 처리 및 설정 변경 보안 감사 이력 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/audit-logs`

* **Description**: 개인정보 안전성 확보조치(`SR-038`) 및 `REQ-ADMIN-006`에 따라 관리자의 로그인, 집계 조회, **정보주체(`subject_user_id`) 개인정보 열람·다운로드(다운로드 사유 필수 기록)**, 챌린지·안전 기준·운영 정책 변경(`before_value` / `after_value` 포함) 등 주요 행위 이력을 조회한다.

  * **탈퇴 후 보존 및 위·변조 방지 원칙 (`REQ-ADMIN-006`, `REQ-AUTH-005`, ERD v3.0 `admin_logs`)**:

    1. `subject_user_id`는 FK를 두지 않아 **회원 탈퇴·계정 삭제 후에도 보존기간(`expires_at`, 기준안 발생일로부터 2년 이상 `TBD-030`) 만료 시까지 파기하지 않고 유지**하며, 만료 후 정기 파기 배치 작업으로만 삭제한다.

    2. 시스템 장애 디버깅용 운영 오류 로그(`59번`, `system_error_logs`)와 분리 관리하며, 건강정보 수치 및 개인별 내부 추론 결과는 포함하지 않고 애플리케이션에서 수정·삭제를 허용하지 않는다(Append-only `REQ-PRED-013`, `SR-004`, `SR-038`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**: `admin_user_id` (bigint, 선택), `subject_user_id` (bigint, 선택: 처리 대상 정보주체 필터), `action_type` (`Admin_action_type`, 선택), `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `20`)

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "audit_log_id": 513,
        "admin_user_id": 999,
        "admin_email_masked": "adm***@welloop.example.com",
        "subject_user_id": 42,
        "action_type": "PERSONAL_DATA_DOWNLOAD",
        "target_resource": "users/42/privacy-export",
        "change_reason": "정보주체 본인 열람·사본 발급 민원 처리 (#CS-104)",
        "before_value": null,
        "after_value": null,
        "client_ip_masked": "211.36.***.12",
        "occurred_at": "2026-11-27T16:10:00+09:00",
        "expires_at": "2028-11-27T16:10:00+09:00"
      },
      {
        "audit_log_id": 512,
        "admin_user_id": 999,
        "admin_email_masked": "adm***@welloop.example.com",
        "subject_user_id": null,
        "action_type": "POLICY_CHANGE",
        "target_resource": "operational_policies/1",
        "change_reason": "고LDL 진료 권유 경계값 검증 결과 반영",
        "before_value": { "caution_value": 160.0, "danger_value": 190.0, "policy_version": "elig-v0.2" },
        "after_value": { "caution_value": 160.0, "danger_value": 190.0, "policy_version": "elig-v3.0" },
        "client_ip_masked": "211.36.***.12",
        "occurred_at": "2026-11-27T15:45:00+09:00",
        "expires_at": "2028-11-27T15:45:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `admin_logs`(Append-only 접속·감사 기록) · `REQ-ADMIN-006`, `REQ-AUTH-005`, `REQ-PRED-013`, `NFR-107`, `SR-004`, `SR-009`, `SR-038`, `TBD-020`, `TBD-030`

### 60. 챌린지 마스터 카탈로그 목록 조회 · TBD

* **Method / Endpoint**: `GET /api/v1/admin/challenges`

* **Description**: 관리자가 시스템에 등록된 수행 영역(`Challenge_category` — MVP 챌린지 9개 + 기록 도구 1개: `DIT-10`, `ACT-11~14`, `SMK-10`, `OUT-10`, `RST-11~13`)별 챌린지 마스터 카탈로그(활성·비활성 포함, 단계별 목표 `level_targets`, 안전 제외 조건 `safety_exclusion_rules`, 출처 문구 `source_label`, 실천 확인 방식 `verify_method`, 신체활동 여부 `is_physical` 포함)를 조회한다(`REQ-ADMIN-007`, `REQ-CHAL-002`, `REQ-CHAL-010`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**:

  * `category` (`Challenge_category`, 선택): 특정 챌린지 수행 영역 필터링 (`DIET` | `ACTIVITY` | `WAIST` | `SMOKING` | `OUTDOOR` | `REST`)

  * `is_active` (boolean, 선택): 활성 상태 필터링 (`true` | `false`, 미지정 시 전체)

  * `page` (integer, 선택, 기본 `1`)

  * `size` (integer, 선택, 기본 `20`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "challenge_id": 110,
        "code": "DIT-10",
        "category": "DIET",
        "title": "식단 사진 기록",
        "description": "포화지방 줄이기·식이섬유 챙기기 등 핵심 식단 확인 항목(DIT-01~06)을 일상에서 점검합니다.",
        "challenge_cycle": "WEEKLY",
        "goal_type": "DAILY_CHECKLIST",
        "level_targets": {
          "level_1": 3,
          "level_2": 5,
          "level_3": 6,
          "unit": "일/주"
        },
        "safety_exclusion_rules": [],
        "clinical_guideline_ref": "G1",
        "source_label": "한국지질·동맥경화학회 이상지질혈증 진료지침",
        "verify_method": "PHOTO,BUTTON",
        "is_physical": false,
        "is_active": true,
        "updated_at": "2026-11-26T10:00:00+09:00"
      },
      {
        "challenge_id": 211,
        "code": "ACT-11",
        "category": "ACTIVITY",
        "title": "집에서 유산소 운동하기",
        "description": "집 운동 타이머 또는 유산소 활동을 주간 목표 시간만큼 나누어 실천합니다.",
        "challenge_cycle": "WEEKLY",
        "goal_type": "WEEKLY_TOTAL",
        "level_targets": {
          "level_1": 60,
          "level_2": 100,
          "level_3": 150,
          "unit": "분"
        },
        "safety_exclusion_rules": ["PROHIBITED", "SEATED_ONLY", "UNKNOWN"],
        "clinical_guideline_ref": "G1",
        "source_label": "한국지질·동맥경화학회 이상지질혈증 진료지침",
        "verify_method": "TIMER,BUTTON",
        "is_physical": true,
        "is_active": true,
        "updated_at": "2026-11-26T10:00:00+09:00"
      }
    ],
    "total": 10,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**:

  * `200 OK`: 조회 성공

  * `400 Bad Request`: 허용되지 않은 `category` 또는 페이지 파라미터 오류 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: 관리자 권한(`ADMIN`) 없음

* **관련 테이블 · 요구사항**: `challenges` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `REQ-CHAL-010`, `REQ-ADMIN-001`, `TBD-028`

### 61. 신규 챌린지 마스터 등록 · TBD (현재 `REQ-ADMIN-007` 범위 밖 — 향후 확장 검토)

* **Method / Endpoint**: `POST /api/v1/admin/challenges`

* **Description**: 챌린지 설계서 개정에 따른 신규 생활습관 챌린지 마스터 항목을 등록하고 `admin_logs`에 변경 이력을 남긴다(`REQ-CHAL-002`, `SR-017`, `NFR-107`). *(주의: 현재 `REQ-ADMIN-007` 기준 관리자 변경 허용 범위는 기존 MVP 카탈로그 10개(`DIT-10`, `ACT-11~14`, `SMK-10`, `OUT-10`, `RST-11~13`)의 **노출 여부(`is_active`) 및 안내 문구(`description`) 수정**으로 한정되어 있으므로 본 신규 등록 API는 요구사항 범위 밖이며 향후 설계서 개정 및 `TBD-028` 확장 결정 시에만 활성화한다.)*

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "code": "RST-14",
    "category": "REST",
    "title": "잠들기 전 조도 낮추고 휴식하기",
    "description": "취침 전 밝은 화면과 조명을 줄이고 편안한 수면 준비 습관을 만듭니다.",
    "challenge_cycle": "WEEKLY",
    "goal_type": "WEEKLY_DAYS",
    "level_targets": {
      "level_1": 3,
      "level_2": 5,
      "level_3": 7,
      "unit": "일/주"
    },
    "safety_exclusion_rules": [],
    "clinical_guideline_ref": "G4",
    "source_label": "수면위생 건강관리 안내",
    "verify_method": "BUTTON",
    "is_physical": false,
    "is_active": true,
    "change_reason": "향후 챌린지 설계서 개정 항목 마스터 반영 예시"
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "challenge_id": 614,
    "code": "RST-14",
    "title": "잠들기 전 조도 낮추고 휴식하기",
    "is_active": true,
    "created_at": "2026-11-27T15:30:00+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 등록 성공

  * `400 Bad Request`: 필수값 누락, 단계별 목표치 역전(`level_1 > level_2`), 임상 안전 기준 위반 항목 (`VALIDATION_ERROR`)

  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (관리자 권한 없음 또는 `REQ-ADMIN-007` 범위 제한 비활성 상태) / `409 Conflict` (`CHALLENGE_DUPLICATED`)

* **관련 테이블 · 요구사항**: `challenges`, `admin_logs` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `SR-017~023`, `NFR-107`, `TBD-028`

### 62. 챌린지 마스터 안내 문구 수정 및 활성/비활성 처리 · TBD

* **Method / Endpoint**: `PATCH /api/v1/admin/challenges/{challenge_id}`

* **Description**: `REQ-ADMIN-007` 확정 범위에 따라 기존 챌린지의 **안내 문구(`description` — 문구 표준표 금지어 검사 적용) 또는 노출 여부(`is_active`)만 수정**한다. **관리자 화면·API에서 안전 제외 조건(`safety_exclusion_rules`), 추천 조건(`recommend_rule`), 단계별 목표 수치(`level_targets`)를 변경하는 요청은 거부(`400`)한다(`REQ-ADMIN-007`).** 기존 사용자의 과거 달성 이력(`user_challenges`, `challenge_logs`) 무결성 보존을 위해 물리 삭제(`DELETE`) 대신 `is_active: false` 비활성화를 원칙으로 하며, 변경 전·후 설정값(`before_value`, `after_value`)과 사유(`change_reason`)를 `admin_logs`에 기록한다(`REQ-ADMIN-006`, `NFR-107`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Path)**: `challenge_id` (bigint)

* **Request Body**:

  ```json
  {
    "description": "낮 시간대 가볍게 야외를 걸으며 일조 활동 습관을 만들어 보세요.",
    "is_active": false,
    "change_reason": "안내 문구 다듬기 및 계절 운영 조정에 따른 신규 배정 일시 중지"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "challenge_id": 510,
    "code": "OUT-10",
    "title": "낮 시간 가벼운 야외 활동하기",
    "description": "낮 시간대 가볍게 야외를 걸으며 일조 활동 습관을 만들어 보세요.",
    "is_active": false,
    "audit_log_id": 515,
    "updated_at": "2026-11-27T15:35:00+09:00"
  }
  ```

* **Status Code**:

  * `200 OK`: 수정 성공

  * `400 Bad Request`: 수정할 필드 없음, `change_reason` 누락, **안전 제외 조건(`safety_exclusion_rules`) 임의 해제·변경 시도 (`SAFETY_EXCLUSION_IMMUTABLE`) 또는 범위 밖인 목표 수치(`level_targets`) 변경 시도 (`REQ-ADMIN-007`)**, 안내 문구 금지어 위반 (`VALIDATION_ERROR`)

  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`

* **관련 테이블 · 요구사항**: `challenges`, `admin_logs`, `wording_rules` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `NFR-107`, `TBD-028`

* **비고**: `is_active: false` 처리 시 신규 추천·직접 선택 목록에서는 즉시 제외되며, 이미 진행 중인 사용자의 챌린지는 `end_reason = ADMIN_DEACTIVATED` 처리 정책(`TBD-015`)에 따르되 미달성으로 처리하지 않고 기존 기록·배지를 유지한다(`REQ-CHAL-008`).

### 63. 의료·응급 안전 키워드 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/safety-keywords`

* **Description**: LLM 코칭 및 사용자 입력 텍스트 검사에 즉시 적용되는 규칙 기반 안전장치 키워드(`wording_rules` 테이블: `BANNED_EXPRESSION`, `EMERGENCY` 119 최우선 안내, `MEDICAL_BAN` 진단·처방·검사해석 차단, `HORMONE_BAN` 호르몬제 권고 차단) 목록을 조회한다(`SR-030`, `SR-033`). **고정 문구 원칙(`REQ-NOTI-007`, 문구표준표 §8.3) 준수를 위해 관리자가 자유 서술 안내문을 직접 입력하지 않고 검수된 고정 문구 템플릿 코드(`template_code`, 예: 응급 119 안내 `MSG-021`)를 참조한다.**

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Query)**:

  * `kind` (`Wording_rule_kind`, 선택): `BANNED_EXPRESSION` | `EMERGENCY` | `MEDICAL_BAN` | `HORMONE_BAN`

  * `is_active` (boolean, 선택)

  * `page` (integer, 선택, 기본 `1`)

  * `size` (integer, 선택, 기본 `20`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "keyword_id": 1,
        "rule_code": "EMG-001",
        "keyword": "가슴 통증",
        "kind": "EMERGENCY",
        "severity": "HIGH",
        "mapped_alert_type": "EMERGENCY_119",
        "template_code": "MSG-021",
        "is_active": true,
        "updated_at": "2026-11-26T09:00:00+09:00"
      },
      {
        "keyword_id": 14,
        "rule_code": "BAN-H01",
        "keyword": "호르몬제 추천",
        "kind": "HORMONE_BAN",
        "severity": "HIGH",
        "mapped_alert_type": null,
        "template_code": "MSG-024",
        "is_active": true,
        "updated_at": "2026-11-26T09:00:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates` · `SR-030`, `SR-033`, `REQ-NOTI-007`, `NFR-107`

### 64. 의료·응급 안전 키워드 등록 · P1

* **Method / Endpoint**: `POST /api/v1/admin/safety-keywords`

* **Description**: 새로운 응급 증상 표현이나 약물·호르몬제 처방/변경 차단 키워드를 검수된 고정 문구 템플릿 코드(`template_code`, 예: `MSG-021`)에 매핑하여 `wording_rules`에 등록하고 `admin_logs`에 감사 이력을 남긴다(`SR-030`, `SR-033`, `REQ-NOTI-007`, `NFR-107`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "keyword": "한쪽 팔 마비",
    "kind": "EMERGENCY",
    "severity": "HIGH",
    "mapped_alert_type": "EMERGENCY_119",
    "template_code": "MSG-021",
    "is_active": true,
    "change_reason": "뇌졸중 전조 응급 키워드 보강 (SR-033, SR-035)"
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "keyword_id": 25,
    "keyword": "한쪽 팔 마비",
    "kind": "EMERGENCY",
    "severity": "HIGH",
    "template_code": "MSG-021",
    "is_active": true,
    "created_at": "2026-11-27T15:40:00+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 등록 성공

  * `400 Bad Request`: 필수값 누락, 허용되지 않은 `kind`·`severity` 또는 등록되지 않은 `template_code` 참조 (`VALIDATION_ERROR`)

  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `409 Conflict` (`KEYWORD_DUPLICATED`)

* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates`, `admin_logs` · `SR-030`, `SR-033`, `SR-035`, `REQ-NOTI-007`, `NFR-107`

### 65. 의료·응급 안전 키워드 수정·비활성화 · P1

* **Method / Endpoint**: `PATCH /api/v1/admin/safety-keywords/{keyword_id}`

* **Description**: 등록된 안전 키워드의 심각도, 참조 고정 템플릿 코드(`template_code`) 또는 활성화 상태(`is_active`)를 수정하고 변경 사유를 감사 로그에 저장한다(`REQ-NOTI-007`, `NFR-107`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Path)**: `keyword_id` (bigint)

* **Request Body**:

  ```json
  {
    "severity": "HIGH",
    "template_code": "MSG-021",
    "is_active": true,
    "change_reason": "응급 고정 문구 템플릿(MSG-021) 매핑 확인"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "keyword_id": 25,
    "keyword": "한쪽 팔 마비",
    "severity": "HIGH",
    "template_code": "MSG-021",
    "is_active": true,
    "updated_at": "2026-11-27T15:42:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`

* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates`, `admin_logs` · `SR-030`, `SR-033`, `REQ-NOTI-007`, `NFR-107`

### 66. 의료·응급 안전 키워드 삭제 · P1

* **Method / Endpoint**: `DELETE /api/v1/admin/safety-keywords/{keyword_id}`

* **Description**: 오등록된 안전 키워드를 삭제하고 삭제된 키워드 정보와 사유를 `admin_logs`에 기록한다(`NFR-107`). 클라이언트·프록시의 `DELETE` Body 유실을 방지하기 위해 삭제 사유(`change_reason`)는 Query 파라미터로 전달받으며, 실제 운영 중 오탐 방지를 위한 비활성화는 **65번 `PATCH`의 `is_active: false`(소프트 비활성화) 사용을 기본 원칙으로 권장**한다.

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter**: Path `keyword_id` (bigint) · Query `change_reason` (string, 필수: 예 `"중복 유의어 오등록 정리"`)

* **Request Body**: -

* **Response Body (`204 No Content`)**: (본문 없음)

* **Status Code**: `204 No Content` / `400 Bad Request` (`change_reason` 쿼리 파라미터 누락) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`

* **관련 테이블 · 요구사항**: `wording_rules`, `admin_logs` · `SR-030`, `SR-033`, `NFR-107`

### 67. 주요 운영·안전 기준 및 경계값 조회 · TBD

* **Method / Endpoint**: `GET /api/v1/admin/operational-policies`

* **Description**: ERD v3.0 `operational_policies` 테이블에 적용 중인 모델 적용 조건 판정 정책 버전(`policy_version`), **모델 1(`DR-014`: 나이 42\~52, LDL 25\~160, 허리 59\~168, SBP 80\~227, LDL 2년)·모델 2(`DR-029`: 나이 44\~56, LDL 42\~160, 허리 61\~138, SBP 84\~192, LDL 1년 및 단계 진입 이후) 검증 허용 범위**, 실측 허용 기간(허리둘레 2년·혈압 1년), TG 3상태 정책(`DR-021`), 임상 이상 소견(`LDL-C 160/190`) 및 **혈압 안전 경계값(`SBP > 180` 또는 `DBP > 120` 1\~2분 재측정, 저혈압 `SBP < 90` 또는 `DBP < 60`, 응급 증상 시 119 최우선 `SR-035`)**, 관리자 최소 집계 인원 정책(`ADMIN_MIN_CELL_SIZE = 5`), 개별 예측 사용자 제공 제한 플래그(`SR-012`, `SR-040` — **검증 통과는 사용자 제공 승인이 아님 `REQ-PRED-008`**)를 조회한다(`NFR-107`).

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Authorization: Bearer {admin_access_token}`

* **Request Parameter**: -

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "active_policy_version": "elig-v3.0",
    "items": [
      {
        "policy_id": 1,
        "policy_key": "LDL_SAFETY_THRESHOLDS",
        "metric": "ldl_cholesterol",
        "unit": "mg/dL",
        "caution_value": 160.0,
        "danger_value": 190.0,
        "verification_ref": "요구사항 정의서 v3.0 REQ-PRED-001",
        "description": "160 이상 신규 예측 보류·상담 안내, 190 이상 빠른 시일 내 진료 권유 강화",
        "updated_by": 999,
        "updated_at": "2026-11-26T09:00:00+09:00"
      },
      {
        "policy_id": 2,
        "policy_key": "BP_EMERGENCY_THRESHOLDS",
        "metric": "blood_pressure",
        "unit": "mmHg",
        "caution_value": 135.0,
        "danger_value": 180.0,
        "extra_config": {
          "home_bp_diastolic_ref": 85,
          "high_bp_systolic_gt": 180,
          "high_bp_diastolic_gt": 120,
          "recheck_rest_minutes": [1, 2],
          "low_bp_systolic_lt": 90,
          "low_bp_diastolic_lt": 60,
          "emergency_symptom_119_priority": true
        },
        "verification_ref": "요구사항 정의서 v3.0 SR-035",
        "description": "응급 증상 시 즉시 119 최우선 안내. 증상 없이 SBP > 180 또는 DBP > 120 시 1~2분 안정 후 재측정 및 지속 시 의료진 연락, 저혈압(SBP < 90 또는 DBP < 60) 안전 안내 적용 (SR-035)",
        "updated_by": 999,
        "updated_at": "2026-11-26T09:00:00+09:00"
      },
      {
        "policy_id": 3,
        "policy_key": "MODEL_1_2_ELIGIBILITY_AND_EXPOSURE",
        "metric": "model_prediction_policy",
        "unit": null,
        "caution_value": null,
        "danger_value": null,
        "extra_config": {
          "model_1": {
            "version": "c3-logreg-v1",
            "horizon_years": 5,
            "ldl_valid_years": 2,
            "age_range": [42, 52],
            "ldl_range": [25, 160],
            "waist_range_cm": [59, 168],
            "sbp_range_mmhg": [80, 227]
          },
          "model_2": {
            "version": "m2-logreg-v1",
            "horizon_years": 3,
            "ldl_valid_years": 1,
            "require_ldl_after_stage_entry": true,
            "age_range": [44, 56],
            "ldl_range": [42, 160],
            "waist_range_cm": [61, 138],
            "sbp_range_mmhg": [84, 192]
          },
          "measured_waist_valid_years_from_ldl": 2,
          "measured_bp_valid_years_from_ldl": 1,
          "tg_policy": "THREE_STATE_NO_RAW_VALUE_C_BRANCH",
          "user_prediction_exposure_restricted": true,
          "expose_probability": false,
          "expose_shap": false
        },
        "verification_ref": "요구사항 정의서 v3.0 DR-014, DR-029",
        "description": "모델 1(DR-014)·모델 2(DR-029) 검증 적용 범위 및 실측 유효기간(허리 2년·혈압 1년). 모델 검증 통과는 사용자 제공 승인이 아니며(REQ-PRED-008), 공식 검토(TBD-009) 전 개별 예측 제공은 사용 제한(SR-012, SR-040)",
        "updated_by": 999,
        "updated_at": "2026-11-26T09:00:00+09:00"
      },
      {
        "policy_id": 4,
        "policy_key": "ADMIN_MIN_CELL_SIZE",
        "metric": "admin_stats_masking",
        "unit": "명",
        "caution_value": 5.0,
        "danger_value": null,
        "extra_config": {
          "complementary_masking_enabled": true
        },
        "verification_ref": "요구사항 정의서 v3.0 REQ-ADMIN-002~003",
        "description": "관리자 집계 1~4명 LT_5 마스킹 및 2차 보완 마스킹(역산 방지) 적용 기준",
        "updated_by": 999,
        "updated_at": "2026-11-26T09:00:00+09:00"
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`

* **관련 테이블 · 요구사항**: `operational_policies`, `admin_logs` · `NFR-107`, `REQ-PRED-001`, `REQ-PRED-008`, `DR-014`, `DR-021`, `DR-029`, `SR-012`, `SR-014`, `SR-035`, `SR-040`

### 68. 운영·안전 기준 변경 및 변경 이력 저장 · TBD

* **Method / Endpoint**: `PATCH /api/v1/admin/operational-policies/{policy_id}`

* **Description**: 임상 안전 경계값 등 허용된 운영 기준을 수정한다. **기존 검증 범위를 벗어나는 임의 변경을 방지하기 위해 검증 근거 문서 참조(`verification_ref`)와 변경 사유(`change_reason`) 입력을 강제**하며, 변경 시 새 `policy_version`을 부여하고 **`admin_logs`에 변경 전·후 설정값(`before_value`, `after_value`)을 영구 보존**한다(`NFR-107`). 모델 적용 조건(`DR-026`)은 관리자 화면에서 임의로 변경할 수 없으며, 개별 예측 사용자 제공 여부는 `TBD-009`·`SR-040` 결정 사항이므로 설정값으로 강제 활성화할 수 없다.

* **인증**: 관리자 (`ADMIN`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`

* **Request Parameter (Path)**: `policy_id` (bigint)

* **Request Body**:

  ```json
  {
    "caution_value": 160.0,
    "danger_value": 190.0,
    "new_policy_version": "elig-v3.1",
    "verification_ref": "PR #48 임상 지침 및 안전 기준 검토 합의본",
    "change_reason": "고LDL 진료 권유 경계값 검증 결과 반영"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "policy_id": 1,
    "policy_key": "LDL_SAFETY_THRESHOLDS",
    "active_policy_version": "elig-v3.1",
    "caution_value": 160.0,
    "danger_value": 190.0,
    "audit_log_id": 512,
    "updated_at": "2026-11-27T15:45:00+09:00"
  }
  ```

* **Status Code**:

  * `200 OK`: 기준 변경 및 감사 이력(`before_value`, `after_value`) 기록 성공

  * `400 Bad Request`: `caution_value >= danger_value` 논리 역전, `change_reason` 또는 `verification_ref` 누락, 모델 적용 조건 임의 변경(`DR-026`) 또는 공식 검토(`TBD-009`, `SR-040`) 미완료 상태에서 개별 예측 확률·등급·SHAP 강제 활성화 시도 (`VALIDATION_ERROR`)

  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`

* **관련 테이블 · 요구사항**: `operational_policies`, `admin_logs` · `NFR-107`, `REQ-PRED-001`, `REQ-PRED-008`, `DR-026`, `SR-012`, `SR-035`, `SR-040`

### 📋 06 구역 미확정 사항(TBD) 및 팀 확인 포인트

| \# | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 | 
| ----- | ----- | ----- | ----- | 
| 1 | 관리자 감사 로그 보관 기간 및 오류 로그 마스킹 규칙 | `TBD-020`, `TBD-030`, `REQ-ADMIN-002~003`, `REQ-ADMIN-006`, `SR-038` | 집계 `1~4`명 `LT_5` 및 2차 보완 마스킹(`COMPLEMENTARY`) 확정 반영 완료. 접속·감사 기록(`59-1번`, 탈퇴 후 보존) 법정 보관 기간(기준안 2년 이상) 및 오류 로그(`59번`) 마스킹 정규식 백엔드 확정 필요 | 
| 2 | 운영 기준(`67~68번`) 및 챌린지 마스터(`60~62번`) MVP 범위 | `NFR-107`, `REQ-ADMIN-007`, `TBD-026`, `TBD-028` | **요구사항(`REQ-ADMIN-007`)상 관리자 변경은 기존 챌린지의 '노출 여부·안내 문구'로 한정되어 `61번` 신규 등록과 `62번` 목표 수치(`level_targets`) 수정은 범위 밖**임. `60·62번`(문구·노출 한정) 및 `67~68번`(`operational_policies`) MVP 포함 여부 협의 필요 | 
| 3 | 외부 AI(LLM·OCR·이미지 인식) 사용량·비용 수집 기준 | `REQ-ADMIN-004`, `NFR-108` | ERD v3.0의 자체 `llm_usage_logs` 테이블 적재를 기본 기준으로 하며, Langfuse 등 외부 옵저버빌리티 도구 연동은 선택 사항으로 운영 | 