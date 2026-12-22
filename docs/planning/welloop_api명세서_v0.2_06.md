<!-- 06 START -->
# WELLOOP API 명세서 v0.2 — 부록: 영역 06 (관리자 기능 · 후속/미구현)

## [부록 · 후속(미구현)] 06. 관리자 (통계 집계 · 모니터링 · 마스터 및 안전 기준 관리)

* **관련 테이블**: `users`, `model_determinations`, `determination_reasons`, `model_versions`, `challenges`, `user_challenges`, `challenge_logs`, `weekly_challenge_results`, `user_streaks`, `llm_usage_logs`, `safety_alerts`, `system_error_logs`, `wording_rules`, `message_templates`, `operational_policies`, `admin_logs` *(향후 커뮤니티 신고 처리 확장 시 `community_reports`, `community_posts`, `community_comments` 연계 `#146`)*
* **관련 요구사항**: `REQ-ADMIN-001~007`, `REQ-AUTH-002`, `REQ-AUTH-005`, `REQ-CHAL-002`, `REQ-CHAL-004`, `REQ-CHAL-008`, `REQ-CHAL-010`, `REQ-PRED-001~002`, `REQ-PRED-006~008`, `REQ-PRED-011~014`, `REQ-NOTI-007`, `REQ-COMM-004`, `NFR-101~102`, `NFR-105`, `NFR-107~108`, `DR-021`, `DR-030`, `SR-004`, `SR-008~009`, `SR-012`, `SR-014`, `SR-030`, `SR-033`, `SR-035`, `SR-038~041`
* **공통 Enum 정의 (ERD v3.0 정합)**:
  * `Role`: `USER` / `ADMIN`
  * `User_status`: `ACTIVE` / `RESTRICTED` / `WITHDRAWN` (탈퇴 계정은 `401 ACCOUNT_NOT_FOUND` 차단)
  * `Model_name`: `UNIFIED` (통합 모델 `unified-pct-v0.2-candidate` — 현재 B 분기 적용) / `MODEL_1`·`MODEL_2` (연구 이력 보존, 서비스 계산 미사용)
  * `Admin_action_type`: `LOGIN` / `STATS_VIEW` / `CHALLENGE_CHANGE` / `SAFETY_KEYWORD_CHANGE` / `POLICY_CHANGE` / `PERSONAL_DATA_VIEW` / `PERSONAL_DATA_DOWNLOAD`
  * `Wording_rule_kind` *(API 63~66)*: `BANNED_EXPRESSION` (금지 표현) / `EMERGENCY` (응급 119 최우선 안내) / `MEDICAL_BAN` (진단·처방·검사해석 차단) / `HORMONE_BAN` (호르몬 요법 권고 차단) *(요구사항 근거가 없는 `MENTAL_CRISIS` 제외)*
  * `Keyword_severity`: `HIGH` / `MEDIUM`
  * `Alert_type`: `EMERGENCY_119` / `REMEASURE` / `CONTACT_CLINICIAN` / `CLINIC_VISIT` / `CONSULT`
  * `System_component`: `API_SERVER` / `ML_PREDICTION` / `LLM_COACH` / `OCR_IMAGE` / `DATABASE`
  * `Log_level`: `WARN` / `ERROR`

> **후속(미구현) 부록 안내 (`2026-12-22` dev 기준)**: 관리자 기능(`54`~`68번`) 전체는 현행 백엔드에 미구현 상태이며 일정상 후속 범위로 분류해 부록으로 이동했습니다. 키워드·고정 문구(`63~66번`)는 현재 코드 상수로 동작합니다.

### 06 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 54 | `POST` | `/api/v1/admin/login` | 관리자 로그인 (`ADMIN` 역할 검증 · 전용 JWT 발급 · `last_login_at` 갱신 · 429 요청 제한) | P1 | REQ-ADMIN-001, REQ-AUTH-005, SR-008, SR-038 |
| 55 | `GET` | `/api/v1/admin/stats/users` | 사용자 증감 및 A/B/C 분기·`UNIFIED`·`provision_status`·사유 코드 13종 집계 (`LT_5`·역산 방지) | P1 | REQ-ADMIN-002, REQ-PRED-006, REQ-PRED-013, DR-030, SR-009 |
| 56 | `GET` | `/api/v1/admin/stats/challenges` | 챌린지 v0.3(3개 영역 5개) 참여율 및 달성률 집계 (`NO_RECORD` 구분 · `LT_5` 마스킹) | P1 | REQ-ADMIN-003, REQ-CHAL-002, REQ-CHAL-004, SR-009 |
| 57 | `GET` | `/api/v1/admin/stats/llm-usage` | 외부 AI(OCR·식단 인식 MVP 기록 / LLM 코칭 보류) 호출·토큰·비용·지연시간 집계 | P1 | REQ-ADMIN-004, NFR-108, SR-009 |
| 58 | `GET` | `/api/v1/admin/monitoring/system` | 시스템 오류율·응답시간·판정 실패 대체 경로·안전 알림 및 메모리/PDF 처리 현황 모니터링 | P1 | REQ-ADMIN-005, REQ-PRED-012, NFR-101~102, NFR-105 |
| 59 | `GET` | `/api/v1/admin/monitoring/error-logs` | 마스킹된 운영 오류 로그 조회 (PII·`user_id`·수치·원본/텍스트·PDF 비밀번호·개인 추론 제외) | P1 | REQ-ADMIN-005, REQ-PRED-013, NFR-105, SR-004, SR-039 |
| 59-1 | `GET` | `/api/v1/admin/audit-logs` | 관리자 접근·정보주체 처리 및 설정 변경(`before_value`/`after_value`) 보안 감사 이력 조회 | P1 | REQ-ADMIN-006, REQ-AUTH-005, SR-009, SR-038 |
| 60 | `GET` | `/api/v1/admin/challenges` | 챌린지 마스터 카탈로그 조회 (v0.3 5종 · `source_label`·`verify_method`·`is_physical` 포함) | TBD | REQ-ADMIN-007, REQ-CHAL-002, REQ-CHAL-010 |
| 61 | `POST` | `/api/v1/admin/challenges` | 신규 챌린지 마스터 등록 (현재 `REQ-ADMIN-007` 범위 밖 — 향후 확장 검토) | TBD | REQ-ADMIN-007, REQ-CHAL-002, NFR-107 |
| 62 | `PATCH` | `/api/v1/admin/challenges/{challenge_id}` | 챌린지 마스터 안내 문구(`description`)·노출 여부(`is_active`)만 수정 (`REQ-ADMIN-007`) | TBD | REQ-ADMIN-007, REQ-CHAL-002, REQ-CHAL-008, NFR-107 |
| 63 | `GET` | `/api/v1/admin/safety-keywords` | 의료·응급 안전 키워드(`wording_rules`) 목록 조회 (`template_code` 참조) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 |
| 64 | `POST` | `/api/v1/admin/safety-keywords` | 의료·응급 안전 키워드 등록 (`template_code` 참조 · 감사 로그 기록) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 |
| 65 | `PATCH` | `/api/v1/admin/safety-keywords/{keyword_id}` | 의료·응급 안전 키워드 수정·비활성화 (`is_active: false` 권장) | P1 | SR-030, SR-033, REQ-NOTI-007, NFR-107 |
| 66 | `DELETE` | `/api/v1/admin/safety-keywords/{keyword_id}` | 의료·응급 안전 키워드 삭제 (`change_reason` 본문 전달) | P1 | SR-030, SR-033, NFR-107 |
| 67 | `GET` | `/api/v1/admin/operational-policies` | 주요 운영·안전 기준(`operational_policies`, `elig-v3.0`, 7개 혈압 구간) 및 통합 모델(`DR-030`) 범위 조회 | TBD | NFR-107, REQ-PRED-001, REQ-PRED-006, DR-021, DR-030, SR-035 |
| 68 | `PATCH` | `/api/v1/admin/operational-policies/{policy_id}` | 운영·안전 기준 변경 및 변경 전·후 값(`before_value`/`after_value`) 이력 저장 | TBD | NFR-107, SR-035, SR-040 |

### 54. 관리자 로그인 · P1

* **Method / Endpoint**: `POST /api/v1/admin/login`
* **Description**: 관리자 계정(`users.role == "ADMIN"`, `users.status == "ACTIVE"`)을 인증하고 전용 `access_token`을 발급하며, 성공 시 `last_login_at` 갱신 및 로그인 시도를 감사 이력(`admin_logs`)에 기록한다(`REQ-ADMIN-001`, `REQ-ADMIN-006`, `REQ-AUTH-005`). ERD v3.0에서 `users.name`이 삭제됨에 따라 응답에는 `user_id`, `email`, `role`을 반환한다.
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

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` — 비밀번호 불일치 및 `WITHDRAWN` 계정 통일; `ACCOUNT_NOT_FOUND`는 유효한 토큰 검증 시에만 반환) / `403 Forbidden` (일반 회원 `role == "USER"` 시도) / `423 Locked` (`ACCOUNT_LOCKED`, `locked_until` 반환) / `429 Too Many Requests` (`RATE_LIMIT_EXCEEDED`, Redis 기반 단시간 반복 로그인 시도 제한)
* **관련 테이블 · 요구사항**: `users`, `admin_logs`, Redis(Rate Limit) · `REQ-ADMIN-001`, `REQ-ADMIN-006`, `REQ-AUTH-005`, `SR-004`, `SR-008`, `SR-038`, `NFR-105`

### 55. 사용자 증감 및 A/B/C 분기·적용 사유 코드별 집계 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/users`
* **Description**: 지정한 기간 동안의 사용자 증감 현황과 A/B/C 서비스 분기 분포, 모델별(`UNIFIED` 3년 통합 모델 `unified-pct-v0.2-candidate` 중심, `MODEL_1`·`MODEL_2`는 연구 이력 보존용) 분포, **사용자 제공 승인 상태(`provision_status_counts`)** 및 **ERD v3.0 `Reason_code` 13종(`MALE`, `OUT_OF_AGE_RANGE`, `MENOPAUSE_UNKNOWN`, `MENSTRUAL_CONFOUNDER`, `EXISTING_HIGH_LDL`, `LDL_OVER_160`, `LDL_OVER_190`, `LDL_TG_OVER_400`, `TG_UNKNOWN`, `INPUT_OUT_OF_RANGE`, `REQUIRED_INPUT_MISSING`, `LDL_MISSING`, `LDL_EXPIRED`)별 집계 수**를 조회한다(`REQ-ADMIN-002`, `DR-030` — 유효기간 2년이 지난 만료 검사는 해당 검사의 TG 상태와 무관하게 다른 C 사유가 없으면 `LDL_EXPIRED` A 분기로 집계 `#143`). 교육 프로젝트에서는 B 분기에 통합 모델 예측·SHAP을 제공(실제 출시 시 제외 `SR-040`)하나, 관리자 집계 화면에는 개인 식별 정보, 개별 건강 수치, 개인 단위 AI 추론 결과(확률·등급·SHAP)를 일절 내보내지 않는다(`REQ-PRED-013`, `SR-009`).
  * **5명 미만 마스킹 및 역산 방지(보완 마스킹) 규칙 (`REQ-ADMIN-002`, `ADMIN_MIN_CELL_SIZE`)**:
    1. 모든 집계 셀은 `{ "value": number | null, "masked": "LT_5" | "COMPLEMENTARY" | null }` 객체 형식으로 반환한다.
    2. `0`건은 소수 정보주체가 존재하지 않으므로 `{ "value": 0, "masked": null }`로 표시하며, **`1~4`명(`1 <= count < 5`)인 셀은 `{ "value": null, "masked": "LT_5" }`("5명 미만")로 마스킹**한다.
    3. **역산 방지(2차 보완 마스킹)**: 총합이나 일자별 시계열(`series[]`)에서 `LT_5` 셀이 **단 1개만 존재하여 차감으로 정확한 인원이 역산될 수 있는 경우**, 동일 차원의 최소 인원 인접 셀 1개 이상을 `{ "value": null, "masked": "COMPLEMENTARY" }`로 함께 숨긴다.
* **인증**: 관리자 (`ADMIN`, `WITHDRAWN` 토큰 `401 ACCOUNT_NOT_FOUND` 차단)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 필수), `to_date` (`YYYY-MM-DD`, 필수), `interval` (`DAY` | `WEEK` | `MONTH`, 기본 `DAY`)
* **Response Body (`200 OK`)**:

  ```json
  {
    "period": {
      "from_date": "2026-12-07",
      "to_date": "2026-12-08"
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
      "UNIFIED": { "value": 195, "masked": null },
      "MODEL_1": { "value": 0, "masked": null },
      "MODEL_2": { "value": 0, "masked": null }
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
      "TG_UNKNOWN": { "value": 9, "masked": null },
      "INPUT_OUT_OF_RANGE": { "value": null, "masked": "LT_5" },
      "REQUIRED_INPUT_MISSING": { "value": 0, "masked": null },
      "LDL_MISSING": { "value": 152, "masked": null },
      "LDL_EXPIRED": { "value": 33, "masked": null }
    },
    "series": [
      {
        "date": "2026-12-07",
        "new_users": { "value": null, "masked": "LT_5" },
        "withdrawn_users": { "value": 0, "masked": null },
        "active_users": { "value": 142, "masked": null }
      },
      {
        "date": "2026-12-08",
        "new_users": { "value": 5, "masked": null },
        "withdrawn_users": { "value": null, "masked": "LT_5" },
        "active_users": { "value": 156, "masked": null }
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `users`, `model_determinations`, `determination_reasons`, `admin_logs` · `REQ-ADMIN-002`, `REQ-ADMIN-006`, `REQ-PRED-006`, `REQ-PRED-011`, `REQ-PRED-013`, `DR-030`, `SR-009`

### 56. 카테고리·챌린지별 참여율 및 달성률 집계 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/challenges`
* **Description**: 챌린지 설계 v0.3(§2, §5, §5.6.1) 기준 **MVP 3개 챌린지 영역(`DIET`, `ACTIVITY`, `SMOKING`) 및 개별 챌린지 5종(`DIT-10` 식단 사진 기록, `ACT-11` 제자리 걷기, `ACT-12` 스쿼트, `ACT-13` 앉아서 팔 들기, `SMK-10` 금연 연속 일수)**별 참여율·주간 평균 달성률(`0~100`)을 집계 조회한다(`REQ-ADMIN-003`). (`WAIST`는 건강 기록 영역으로 관리하며 `OUTDOOR`·`REST`는 v0.3에서 챌린지 제외됨; 외출·심호흡·온도계 관련 집계 없음)
  * **달성률 계산 기준 (`REQ-CHAL-004`, 챌린지 설계 v0.3 §6.2)**: `ONCE`, `TOOL`, 기록이 3일 미만인 `STREAK`, 토·일 시작 적응 주, `PAUSED`·`SAFETY_HOLD` 중인 주 및 **기록이 없는 주(`NO_RECORD`)는 `0%`로 치지 않고 미집계(`null`)로 평균에서 제외**한다.
  * **5명 미만 마스킹**: 참여 인원이 `1~4`명인 항목은 55번과 동일한 규칙(`"masked": "LT_5"` 및 역산 방지 `COMPLEMENTARY`)을 적용한다(`REQ-ADMIN-002~003`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `from_date` (필수), `to_date` (필수), `category` (`Challenge_category`: `DIET` | `ACTIVITY` | `SMOKING` | `WAIST` | `ALCOHOL` | `OUTDOOR` | `REST`, 선택)
* **Response Body (`200 OK`)**: `min_cell_size_threshold: 5`, `overall`, `by_category[]`, `by_challenge[]` (`DIT-10`, `ACT-11`, `ACT-12`, `ACT-13`, `SMK-10` 포함) 반환 (`LT_5` 및 보완 마스킹 동일 적용)
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `challenges`, `user_challenges`, `challenge_logs`, `weekly_challenge_results`, `user_streaks`, `admin_logs` · `REQ-ADMIN-003`, `REQ-ADMIN-006`, `REQ-CHAL-002`, `REQ-CHAL-004`, `SR-009`

### 57. 외부 AI(LLM·OCR·이미지 인식) 사용량 및 비용 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/stats/llm-usage`
* **Description**: 요구사항 PR #81 (a)안 및 ERD v3.0 `llm_usage_logs` 기준에 따라 **MVP에서 기록하는 외부 OCR(검진 결과지) 및 식단 사진 인식(`FOOD_RECOGNITION`)**의 기간별 호출 횟수, 입·출력 토큰 수, 추정 비용(USD), 지연시간(`latency_ms`)을 집계 조회한다(`REQ-ADMIN-004`, `NFR-108`). (`COACH` LLM 코칭 기록 및 `blocked_rule_codes`·`regenerated` 집계는 코칭 기능 구현 보류 기간 중 `0`으로 처리)
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `from_date` (필수), `to_date` (필수), `group_by` (`DAY` | `FEATURE` | `MODEL`, 기본 `FEATURE`)
* **Response Body (`200 OK`)**: `budget_status`, `totals`, `items[]` 반환
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `llm_usage_logs`, `admin_logs` · `REQ-ADMIN-004`, `NFR-108`, `SR-009`

### 58. 시스템 운영 현황 모니터링 · P1

* **Method / Endpoint**: `GET /api/v1/admin/monitoring/system`
* **Description**: API 응답시간(P95), 구성 요소(`API_SERVER`, `ML_PREDICTION`, `LLM_COACH`, `OCR_IMAGE`, `DATABASE`) 상태, 판정 실패 대체 경로(`model_determinations.status == 'FAILED'`, `REQ-PRED-012`) 및 응급·이상 안전 알림(`safety_alerts`) 발동 건수를 조회한다(`REQ-ADMIN-005`, `NFR-101~102`, `NFR-105`). 검진 PDF는 디스크 저장 없이 메모리(10MB 상한, 텍스트 PDF 직접 추출 5초 타임아웃)로 처리하며, 식단 사진은 인식·확인 후 즉시 파기(사진 앨범 미도입)된다(`NFR-101`, `SR-039`, `TBD-035`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `window` (`1h` | `24h` | `7d`, 기본 `24h`)
* **Response Body (`200 OK`)**: `components[]`, `safety_and_fallback_counters` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `safety_alerts`, `model_determinations`, `system_error_logs`, `admin_logs` · `REQ-ADMIN-005`, `REQ-PRED-012`, `NFR-101~102`, `NFR-105`, `SR-035`, `SR-039`

### 59. 마스킹된 운영 오류 로그 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/monitoring/error-logs`
* **Description**: ERD v3.0 `system_error_logs` 기준에 따라 **개인 식별정보(`user_id` 포함), 민감 건강정보(검사 수치, TG 수치, 검진 결과지·식단 사진 경로 및 OCR 전체 텍스트), 암호화 PDF 비밀번호(요청 본문 전달 후 즉시 폐기, 쿼리스트링 금지), 개인 단위 내부 AI 모델 추론 결과(확률·등급·SHAP)가 일절 포함되지 않고 마스킹 처리된** 기술 운영 오류 로그를 최신순으로 조회한다(`REQ-ADMIN-005`, `REQ-PRED-013`, `NFR-105`, `SR-004`, `SR-039`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `component` (`System_component`, 선택), `level` (`Log_level`: `WARN` | `ERROR`, 기본 `ERROR`), `page` (기본 `1`), `size` (기본 `20`)
* **Response Body (`200 OK`)**: 마스킹된 `items[]` 반환
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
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
        "occurred_at": "2026-12-08T16:10:00+09:00",
        "expires_at": "2028-12-08T16:10:00+09:00"
      },
      {
        "audit_log_id": 512,
        "admin_user_id": 999,
        "admin_email_masked": "adm***@welloop.example.com",
        "subject_user_id": null,
        "action_type": "POLICY_CHANGE",
        "target_resource": "operational_policies/1",
        "change_reason": "고LDL 진료 권유 경계값 검증 기준 정합 반영",
        "before_value": { "caution_value": 160.0, "danger_value": 190.0, "policy_version": "elig-v2.0" },
        "after_value": { "caution_value": 160.0, "danger_value": 190.0, "policy_version": "elig-v3.0" },
        "client_ip_masked": "211.36.***.12",
        "occurred_at": "2026-12-08T15:45:00+09:00",
        "expires_at": "2028-12-08T15:45:00+09:00"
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
* **Description**: 챌린지 설계 v0.3(§3, §5) 기준으로 등록된 챌린지 마스터 카탈로그(MVP 5종 `DIT-10`, `ACT-11` 제자리 걷기, `ACT-12` 스쿼트, `ACT-13` 앉아서 팔 들기, `SMK-10` 금연 연속 일수 및 단계별 목표 `level_targets`, 안전 제외 조건 `safety_exclusion_rules`, 챌린지 안내서용 출처 문구 `source_label`, 확인 방식 `verify_method`, 신체활동 여부 `is_physical` 포함)를 조회한다(`REQ-ADMIN-007`, `REQ-CHAL-002`, `REQ-CHAL-010`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**:
  * `category` (`Challenge_category`, 선택): 특정 영역 필터링 (`DIET` | `ACTIVITY` | `SMOKING` | `WAIST` | `ALCOHOL` | `OUTDOOR` | `REST`)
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
        "description": "가정통신문과 일일 식사 확인 표로 식습관 실천 항목을 확인해 보세요.",
        "challenge_cycle": "WEEKLY",
        "goal_type": "DAILY_CHECKLIST",
        "intensity": null,
        "level_targets": {
          "level_1": 3,
          "level_2": 5,
          "level_3": 7,
          "unit": "일"
        },
        "safety_exclusion_rules": [],
        "clinical_guideline_ref": "G1,G2",
        "source_label": "출처: 한국지질·동맥경화학회 「이상지질혈증 진료지침」 제5판(2022)",
        "verify_method": "PHOTO,BUTTON",
        "is_physical": false,
        "is_active": true,
        "updated_at": "2026-12-08T10:00:00+09:00"
      },
      {
        "challenge_id": 211,
        "code": "ACT-11",
        "category": "ACTIVITY",
        "title": "제자리 걷기",
        "description": "1분 한 판을 원하는 만큼 이어 하며 앉아 있는 시간을 줄여 보세요.",
        "challenge_cycle": "WEEKLY",
        "goal_type": "WEEKLY_TOTAL",
        "intensity": "LIGHT",
        "level_targets": {
          "level_1": 60,
          "level_2": 100,
          "level_3": 150,
          "unit": "분"
        },
        "safety_exclusion_rules": ["PROHIBITED", "SEATED_ONLY", "UNKNOWN"],
        "clinical_guideline_ref": "G7,G1,G5,G6",
        "source_label": "출처: 보건복지부·한국건강증진개발원 「한국인을 위한 신체활동 지침서」(2023)",
        "verify_method": "CAMERA,TIMER,BUTTON",
        "is_physical": true,
        "is_active": true,
        "updated_at": "2026-12-08T10:00:00+09:00"
      }
    ],
    "total": 5,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `challenges` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `REQ-CHAL-010`, `TBD-011`, `TBD-025`

### 61. 신규 챌린지 마스터 등록 · TBD (현재 `REQ-ADMIN-007` 범위 밖 — 향후 확장 검토)

* **Method / Endpoint**: `POST /api/v1/admin/challenges`
* **Description**: 챌린지 설계서 개정에 따른 신규 챌린지 마스터 항목을 등록하고 `admin_logs`에 변경 이력을 남긴다(`REQ-CHAL-002`, `SR-017`, `NFR-107`). *(현재 `REQ-ADMIN-007` 기준 관리자 변경 허용 범위는 기존 챌린지의 **노출 여부 `is_active` 및 안내 문구 `description` 수정**으로 한정되어 있으므로 본 신규 등록 API는 현재 범위 밖이며, 챌린지 설계 v0.3 P2 후보 `ACT-14`·`ACT-15` 등 확정 시 별도 검토한다.)*
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`
* **Request Body**:

  ```json
  {
    "code": "ACT-14",
    "category": "ACTIVITY",
    "title": "앉아서 박수치기",
    "description": "의자에 앉아 팔을 움직이며 가볍게 박수를 쳐 보세요.",
    "challenge_cycle": "WEEKLY",
    "goal_type": "WEEKLY_DAYS",
    "intensity": "LIGHT",
    "level_targets": {
      "level_1": 2,
      "level_2": 3,
      "level_3": 5,
      "unit": "일"
    },
    "safety_exclusion_rules": ["PROHIBITED", "UNKNOWN"],
    "clinical_guideline_ref": "G6",
    "source_label": "출처: 보건복지부·한국건강증진개발원 「한국인을 위한 신체활동 지침서」(2023)",
    "verify_method": "CAMERA,TIMER,BUTTON",
    "is_physical": true,
    "is_active": false,
    "change_reason": "P2 챌린지 설계 확정 후 등록 예시"
  }
  ```

* **Response Body (`201 Created`)**: `{ "challenge_id": 214, "code": "ACT-14", "title": "앉아서 박수치기", "is_active": false, "created_at": "2026-12-08T15:30:00+09:00" }`
* **Status Code**: `201 Created` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `409 Conflict` (`CHALLENGE_DUPLICATED`)
* **관련 테이블 · 요구사항**: `challenges`, `admin_logs` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `SR-017~023`, `NFR-107`

### 62. 챌린지 마스터 안내 문구 수정 및 활성/비활성 처리 · TBD

* **Method / Endpoint**: `PATCH /api/v1/admin/challenges/{challenge_id}`
* **Description**: `REQ-ADMIN-007` 확정 범위에 따라 기존 챌린지의 **안내 문구(`description` — 문구 표준표 금지어·효능 단정 표현 검사 적용) 또는 노출 여부(`is_active`)만 수정**한다. **안전 제외 조건(`safety_exclusion_rules`), 추천 조건(`recommend_rule`), 단계별 목표 수치(`level_targets`) 변경 요청은 거부(`400`)한다(`REQ-ADMIN-007`).** 비활성화(`is_active: false`) 시 진행 중 챌린지는 `end_reason = ADMIN_DEACTIVATED`로 처리하되 미달성으로 보지 않고 기존 기록·구슬·배지는 유지한다(`REQ-CHAL-008`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Path)**: `challenge_id` (bigint)
* **Request Body**:

  ```json
  {
    "description": "1분 한 판을 원하는 만큼 이어 하며 가볍게 몸을 움직여 보세요.",
    "is_active": true,
    "change_reason": "v0.3 안내 문구 다듬기 (1분 한 판 기준 반영)"
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "challenge_id": 211,
    "code": "ACT-11",
    "title": "제자리 걷기",
    "description": "1분 한 판을 원하는 만큼 이어 하며 가볍게 몸을 움직여 보세요.",
    "is_active": true,
    "audit_log_id": 515,
    "updated_at": "2026-12-08T15:35:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`, `SAFETY_EXCLUSION_IMMUTABLE`, `LEVEL_TARGETS_IMMUTABLE`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`
* **관련 테이블 · 요구사항**: `challenges`, `admin_logs`, `wording_rules` · `REQ-ADMIN-007`, `REQ-CHAL-002`, `REQ-CHAL-008`, `NFR-107`

### 63. 의료·응급 안전 키워드 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/admin/safety-keywords`
* **Description**: 규칙 기반 안전장치 키워드(`wording_rules` 테이블: `BANNED_EXPRESSION`, `EMERGENCY` 119 최우선 안내, `MEDICAL_BAN` 진단·처방·검사해석 차단, `HORMONE_BAN` 호르몬제 권고 차단) 목록을 조회한다(`SR-030`, `SR-033`). **고정 문구 원칙(`REQ-NOTI-007`) 준수를 위해 자유 서술 안내문 대신 검수된 고정 문구 템플릿 코드(`template_code`, 예: 응급 119 안내 `MSG-021`)를 참조한다.**
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Query)**: `kind` (`Wording_rule_kind`, 선택), `is_active` (boolean, 선택), `page` (기본 `1`), `size` (기본 `20`)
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
        "updated_at": "2026-12-08T09:00:00+09:00"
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
        "updated_at": "2026-12-08T09:00:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates` · `SR-030`, `SR-033`, `REQ-NOTI-007`, `NFR-107`

### 64. 의료·응급 안전 키워드 등록 · P1

* **Method / Endpoint**: `POST /api/v1/admin/safety-keywords`
* **Description**: 응급 증상 표현이나 약물·호르몬제 처방/변경 차단 키워드를 검수된 고정 문구 템플릿 코드(`template_code`, 예: `MSG-021`)에 매핑하여 `wording_rules`에 등록하고 `admin_logs`에 감사 이력을 남긴다(`SR-030`, `SR-033`, `SR-035`, `REQ-NOTI-007`, `NFR-107`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`
* **Request Body**:

  ```json
  {
    "keyword": "한쪽 팔 마비",
    "kind": "EMERGENCY",
    "severity": "HIGH",
    "mapped_alert_type": "EMERGENCY_119",
    "template_code": "MSG-021",
    "is_active": true,
    "change_reason": "뇌졸중 조기증상 응급 키워드 보강 (SR-033, SR-035, 챌린지 설계 v0.3 4.3)"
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
    "created_at": "2026-12-08T15:40:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `409 Conflict` (`KEYWORD_DUPLICATED`)
* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates`, `admin_logs` · `SR-030`, `SR-033`, `SR-035`, `REQ-NOTI-007`, `NFR-107`
* **구현 보류 및 임의 변경 제한 (`SR-033`, `SR-035`, `NFR-107`)**: 관리자가 응급 안내 규칙(`EMERGENCY`) 및 필수 의료·임상 안전 차단 규칙을 임의로 변경·비활성화·삭제할 수 없도록 제한하며, 변경 권한 및 검증 절차 확정 전에는 **구현 보류** 상태로 관리한다.

### 65. 의료·응급 안전 키워드 수정·비활성화 · P1

* **Method / Endpoint**: `PATCH /api/v1/admin/safety-keywords/{keyword_id}`
* **Description**: 등록된 안전 키워드의 심각도, 참조 고정 템플릿 코드(`template_code`) 또는 활성화 상태(`is_active`)를 수정하고 변경 전·후 값과 사유를 `admin_logs`에 저장한다(`REQ-NOTI-007`, `NFR-107`).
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
    "updated_at": "2026-12-08T15:42:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`
* **관련 테이블 · 요구사항**: `wording_rules`, `message_templates`, `admin_logs` · `SR-030`, `SR-033`, `REQ-NOTI-007`, `NFR-107`
* **구현 보류 및 임의 변경 제한 (`SR-033`, `SR-035`, `NFR-107`)**: 관리자가 응급 안내 규칙(`EMERGENCY`) 및 필수 의료·임상 안전 차단 규칙을 임의로 변경·비활성화·삭제할 수 없도록 제한하며, 변경 권한 및 검증 절차 확정 전에는 **구현 보류** 상태로 관리한다.

### 66. 의료·응급 안전 키워드 삭제 · P1

* **Method / Endpoint**: `DELETE /api/v1/admin/safety-keywords/{keyword_id}`
* **Description**: 오등록된 안전 키워드를 삭제하고 삭제된 키워드 정보와 사유를 `admin_logs`에 기록한다(`NFR-107`). 서버 접근 로그 노출을 방지하기 위해 삭제 사유(`change_reason`)는 요청 본문(JSON)으로 전달받으며, 실제 운영 중 오탐 방지는 **65번 `PATCH`의 `is_active: false`** 사용을 권장한다.
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Path)**: `keyword_id` (bigint)
* **Request Body**:
  ```json
  {
    "change_reason": "중복 유의어 오등록 정리"
  }
  ```
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `400 Bad Request` (`change_reason` 누락) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`
* **관련 테이블 · 요구사항**: `wording_rules`, `admin_logs` · `SR-030`, `SR-033`, `NFR-107`
* **구현 보류 및 임의 변경 제한 (`SR-033`, `SR-035`, `NFR-107`)**: 관리자가 응급 안내 규칙(`EMERGENCY`) 및 필수 의료·임상 안전 차단 규칙을 임의로 변경·비활성화·삭제할 수 없도록 제한하며, 변경 권한 및 검증 절차 확정 전에는 **구현 보류** 상태로 관리한다.

### 67. 주요 운영·안전 기준 및 경계값 조회 · TBD

* **Method / Endpoint**: `GET /api/v1/admin/operational-policies`
* **Description**: ERD v3.0 `operational_policies` 테이블에 적용 중인 정책 버전(`policy_version`: `elig-v3.0`), **통합 모델(`UNIFIED` `unified-pct-v0.2-candidate`, `DR-030`: LDL-C 검사 당시 만 42~56세, LDL-C 25 이상 160 미만, 3년 예측, LDL-C 유효기간 2년)** 적용 범위, TG 3상태 정책(`DR-021`, 만료 검사는 판정 제외 `#143`), LDL 160/190 및 **7개 혈압 구간·고·저혈압 동시 충족 예외 안전 경계값(`#148`, `#149`, `#152`, `#158`, `#179`, `#180`: `SBP ≤ DBP` 입력 오류 우선 거부 및 수치 기반 안전 판정 제외, 단독 극심한 고혈압 `SBP ≥ 220`·극심한 저혈압 `SBP < 80` 즉시 119[단, 극심한 고혈압 동시 충족 `DBP < 60`은 일시 제한 + 즉시 증상 확인, 미응답 시 제한 유지·즉시 119 조건 및 신속 평가 권고], 매우 높은 혈압 `> 180`/`> 120`·저혈압 `< 90`/`< 60` 최초 `"방금"` 측정 즉시 일시 제한 및 재측정, 높은 혈압 `≥ 160`/`≥ 100`·일반 고혈압 `≥ 135`/`≥ 85`·일반 동시 충족 제한 없이 재측정·활동 자제·상담, 공통 응급 증상 시 수치·검증 무관 119 최우선 `SR-035`)**, 관리자 최소 집계 인원(`ADMIN_MIN_CELL_SIZE = 5`)을 조회한다(`NFR-107`).
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Authorization: Bearer {admin_access_token}`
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
        "verification_ref": "요구사항 정의서 v3.0 REQ-PRED-001 · SR-014",
        "description": "160 이상 상담 안내·신규 예측 보류, 190 이상 빠른 시일 내 진료 권유 강화 (검사 유효기간 경과와 무관하게 이상 소견 상담 안내 유지 #143)",
        "updated_by": 999,
        "updated_at": "2026-12-10T09:00:00+09:00"
      },
      {
        "policy_id": 2,
        "policy_key": "BP_EMERGENCY_THRESHOLDS",
        "metric": "blood_pressure",
        "unit": "mmHg",
        "caution_value": 135.0,
        "danger_value": 180.0,
        "extra_config": {
          "extreme_high_systolic_ge": 220,
          "very_high_systolic_gt": 180,
          "very_high_diastolic_gt": 120,
          "high_systolic_ge": 160,
          "high_diastolic_ge": 100,
          "elevated_systolic_ge": 135,
          "elevated_diastolic_ge": 85,
          "low_systolic_lt": 90,
          "low_diastolic_lt": 60,
          "extreme_low_systolic_lt": 80,
          "recheck_rest_minutes": [1, 2],
          "hold_on_just_now_only": true,
          "checkup_bp_restricts_challenge": false,
          "release_non_emergency_when_out_of_restrict_band": true,
          "clinician_confirm_emergency_only": true,
          "mixed_bp_exception_enabled": true,
          "swapped_bp_skip_safety_eval": true,
          "resume_reminder_next_day": true,
          "emergency_symptom_119_priority": true
        },
        "verification_ref": "요구사항 정의서 v3.0 SR-035·NFR-103 (#148, #157, #179) · 챌린지 설계 v0.3 4.3·8장 (#152, #159) · ERD (#149, #163, #180)",
        "description": "7개 혈압 구간 및 고·저혈압 동시 충족 예외 대응(#179). SBP ≤ DBP는 입력 거부만 하고 안전 판정 미수행. 공통 응급 증상·극심한 저혈압(<80)·단독 극심한 고혈압(≥220)은 즉시 119 및 응급 제한(극심한 고혈압 동시 충족은 일시 제한 + 즉시 증상 확인). 비응급 제한은 입력 검증을 통과한 '방금' 재측정으로만 해제하고 의료진 재개 확인은 응급 제한 전용이며, 독려는 해제 다음 날 재개",
        "updated_by": 999,
        "updated_at": "2026-12-10T09:00:00+09:00"
      },
      {
        "policy_id": 3,
        "policy_key": "UNIFIED_MODEL_ELIGIBILITY_AND_EXPOSURE",
        "metric": "model_prediction_policy",
        "unit": null,
        "caution_value": null,
        "danger_value": null,
        "extra_config": {
          "active_model": "UNIFIED",
          "unified": {
            "version": "unified-pct-v0.2-candidate",
            "pct_table": "ldl_pct_by_age_v2.json:pooled",
            "horizon_years": 3,
            "ldl_valid_years": 2,
            "ldl_valid_years_note": "2026-12-08 팀 결정 (TBD-005·DR-030). 만료 검사는 동일 검사 TG 상태와 무관하게 A 분기 처리 (#143)",
            "age_range": [42, 56],
            "ldl_range": [25, 160]
          },
          "tg_policy": "THREE_STATE_NO_RAW_VALUE_VALID_LDL_ONLY_C_BRANCH",
          "project_b_branch_prediction_enabled": true,
          "production_release_prediction_excluded": true
        },
        "verification_ref": "요구사항 정의서 v3.0 DR-030, REQ-PRED-001~002·006~007 (PR #122, #137, #143)",
        "description": "통합 모델(DR-030, 통합 국건영 백분위 표 v0.2) 적용 범위 관리. 교육 프로젝트에서는 B 분기 예측·SHAP을 제공하되 실제 출시 시 제외(SR-040). 모델 1·2는 연구 이력으로 보존",
        "updated_by": 999,
        "updated_at": "2026-12-10T09:00:00+09:00"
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
        "updated_at": "2026-12-08T09:00:00+09:00"
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden`
* **관련 테이블 · 요구사항**: `operational_policies`, `admin_logs` · `NFR-107`, `REQ-PRED-001~002`, `REQ-PRED-006~008`, `DR-021`, `DR-030`, `SR-012`, `SR-014`, `SR-035`, `SR-040`

### 68. 운영·안전 기준 변경 및 변경 이력 저장 · TBD

* **Method / Endpoint**: `PATCH /api/v1/admin/operational-policies/{policy_id}`
* **Description**: 임상 안전 경계값 등 운영 기준 변경은 **응급 안내 규칙(`SR-035`) 및 임상 안전 기준을 관리자가 임의로 변경·비활성화할 수 없도록 제한**하며, 변경 권한 및 검증 절차 확정 전에는 **구현 보류** 상태로 관리한다(`NFR-107`). 향후 승인된 범위 내 변경 시에도 검증 근거 문서 참조(`verification_ref`)와 변경 사유(`change_reason`) 입력을 강제하고 `admin_logs`에 변경 전·후 설정값(`before_value`, `after_value`)을 보존한다. 모델 적용 조건 임의 변경 및 `TBD-009`·`SR-040` 미승인 상태의 실제 출시용 예측 활성화는 차단한다.
* **인증**: 관리자 (`ADMIN`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {admin_access_token}`
* **Request Parameter (Path)**: `policy_id` (bigint)
* **Request Body**:

  ```json
  {
    "caution_value": 160.0,
    "danger_value": 190.0,
    "new_policy_version": "elig-v3.1",
    "verification_ref": "요구사항 정의서 v3.0 및 챌린지 설계 v0.3 정합 반영",
    "change_reason": "고LDL 진료 권유 경계값 검증 기준 정합 확인"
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
    "audit_log_id": 516,
    "updated_at": "2026-12-08T15:45:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` / `404 Not Found`
* **관련 테이블 · 요구사항**: `operational_policies`, `admin_logs` · `NFR-107`, `REQ-PRED-001`, `REQ-PRED-006`, `REQ-PRED-008`, `DR-030`, `SR-012`, `SR-035`, `SR-040`

### 📋 06 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
|---|---|---|---|
| 1 | 관리자 감사 로그 보관 기간 및 오류 로그 마스킹 규칙 | `TBD-020`, `TBD-030`, `REQ-ADMIN-002~003`, `REQ-ADMIN-006`, `NFR-105`, `SR-038~039` | `1~4`명 `LT_5` 및 2차 보완 마스킹(`COMPLEMENTARY`), 13종 `Reason_code` 집계(`#143` 만료 검사 TG 제외 반영), PII/수치/원본/PDF 비밀번호 로그 제외 반영 완료. 감사 로그(`59-1번`, 탈퇴 후 보존) 보관 기간(기준안 2년 이상) 및 오류 로그(`59번`) 마스킹 정규식 확인 필요 |
| 2 | 운영 기준(`67~68번`) 7개 혈압 구간·통합 모델 v0.2 반영 및 챌린지 마스터(`60~62번`) 범위 | `NFR-107`, `REQ-ADMIN-007`, `DR-030`, `SR-035`, `#148`, `#158` | `67번`에 7개 혈압 구간 경계값·`"방금"` 값 전용 제한·`unified-pct-v0.2-candidate`·LDL 유효기간 2년 반영 완료. 관리자 변경 허용 범위는 기존 챌린지의 `description`·`is_active`로 한정 |
| 3 | 외부 AI(OCR·식단 인식) 사용량·비용 수집 기준 | `REQ-ADMIN-004`, `NFR-108`, `SR-041` | `llm_usage_logs` 기반 OCR·식단 인식 집계 및 `COACH` 구현 보류 반영 완료. 외부 서비스 위탁·국외 이전 검토 전 합성 데이터 운영 기준 확인 필요 |
| 4 | 커뮤니티 신고 관리자 처리 API (향후 확장) | `REQ-COMM-004`, 요구사항 `4.12`, `#146` | `#146` 커뮤니티 게시판 도입에 따라 3건 누적 자동 숨김(`is_hidden = true`)된 글·댓글의 관리자 검토(숨김 유지·복구 `resolved_at`·위해 가능성 우선 처리·이용 제한) API는 관리자 기능(P1/P2) 설계 시 추가 |
<!-- 06 END -->