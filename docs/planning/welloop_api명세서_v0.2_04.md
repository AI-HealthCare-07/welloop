# WELLOOP API 명세서 v0.2 — 영역 04 (맞춤형 챌린지·실천 기록·증상·복약·게이미피케이션)

## 04. 맞춤형 생활습관 챌린지 · 실천 · 증상 · 복약 · 게이미피케이션

* **관련 테이블**: `user_categories`, `challenges`, `user_challenges`, `challenge_logs`, `challenge_log_items`, `weekly_challenge_results`, `weekly_summaries`, `level_suggestions`, `exercise_types`, `exercise_logs`, `sleep_logs`, `mrs_logs`, `medication_status_logs`, `record_change_logs`, `safety_alerts`, `user_streaks`, `user_badges`, `model_determinations`, `determination_reasons`
* **관련 요구사항**: `REQ-CHAL-001~004`, `REQ-CHAL-006`, `REQ-CHAL-008`, `REQ-CHAL-010`, `REQ-LOG-001`, `REQ-LOG-005`, `REQ-LOG-007~008`, `REQ-PRED-005`, `REQ-GAME-001~003`, `REQ-FOOD-003`, `DR-023`, `SR-003`, `SR-017~026`, `SR-034~035`, `SR-037`, `SR-043`, `TBD-013`, `TBD-015~018`, `TBD-030`, `TBD-032`, `TBD-036`
* **공통 Enum 정의**:
  * `Health_care_area` *(`REQ-CHAL-001` 4.5 건강관리 관심 영역 8종 — 챌린지 수행 영역과 구분)*: `DIET` / `ACTIVITY` / `WEIGHT_WAIST` / `SMOKING_CESSATION` / `SLEEP_REST` / `VITAMIN_D_OUTDOOR` / `MENOPAUSE_SYMPTOM` / `HEALTH_MONITORING`
  * `Challenge_category` *(ERD v3.0 · 챌린지 설계서 5장 기준 MVP 챌린지 9개 + 기록 도구 1개: `DIT-10`, `ACT-11~14`, `SMK-10`, `OUT-10`, `RST-11~13`)*: `DIET` (식습관 `DIT-10`, 핵심) / `ACTIVITY` (신체활동 `ACT-11~14`, 핵심) / `WAIST` (체중·허리둘레 — 설계서 5.6.1에 따라 MVP 단독 챌린지 없음, 건강 기록 `health_logs`로 관리·코드만 유지) / `SMOKING` (금연 `SMK-10`, 핵심·흡연자 대상 — 간접흡연은 안내 콘텐츠) / `ALCOHOL` (절주 — MVP 제외, 값만 유지) / `OUTDOOR` (야외활동 `OUT-10`, 보조) / `REST` (수면·휴식 `RST-11~12` 및 수면 기록 도구 `RST-13`, 보조)
  * `Challenge_cycle` *(ERD v3.0)*: `DAILY` (일간 챌린지) / `WEEKLY` (주간 챌린지 — `assigned_date`는 해당 주 월요일 고정)
  * `Goal_type` *(ERD v3.0 · 챌린지 설계서 v0.2)*: `WEEKLY_DAYS` (주 N일 실천) / `WEEKLY_COUNT` (주 N회 실천, 하루 최대 1회) / `WEEKLY_TOTAL` (주 N분 — 집 유산소 타이머 `source = TIMER` 시간(체감 강도 무관 휴식 포함 그대로 합산) + 직접 입력 `source = MANUAL` 기록 중 유산소·중강도 이상·10분 이상 기록(고강도 2배 환산)) / `ONCE` (한 번 하면 끝 — 달성률 제외) / `EVENT_RATIO` (상황 있는 날 중 N% — 기록 없는 주는 미집계) / `TOOL` (도구형 — 판정·달성률·연속 기록·단계 조정 및 동시 진행 개수 제외 `RST-13`) / `DAILY_CHECKLIST` (기록한 날마다 확인 항목 중 지킨 비율을 주 N일 분량 채우기 `DIT-10`, 항목 결과는 `challenge_log_items`) / `STREAK` (매일 지키기, 연속·누적 일수 `SMK-10`, `REQ-CHAL-006`, 단계 없음)
  * `Exercise_log_source` *(챌린지 설계서 5.2·5.2.1 · 차기 ERD `exercise_logs.source` 반영)*: `TIMER` (집 운동 타이머 완료 자동 생성 — `WEEKLY_TOTAL` 합산 시 체감 강도와 관계없이 휴식 포함 시간 그대로 반영) / `MANUAL` (사용자 직접 입력 — `WEEKLY_TOTAL` 합산 시 유산소·중강도 이상·10분 이상만 반영하며 고강도는 2배 환산)
  * `User_challenge_status` *(ERD v3.0)*: `ACTIVE` (진행 중) / `MAINTENANCE` (유지 모드 — 주 1회 확인) / `PAUSED` (잠시 쉬기 — 사용자 선택) / `SAFETY_HOLD` (안전 제한 `SR-035` — 실천 독려 알림 대상 제외) / `ENDED` (종료·변경 — 사유는 `end_reason`)
  * `Challenge_end_reason` *(ERD v3.0 · `REQ-CHAL-008`)*: `USER_STOPPED` (사용자가 그만둠·다른 챌린지로 변경 — 미달성 미처리) / `ADMIN_DEACTIVATED` (관리자 비활성화 — 미달성 미처리, 기존 기록·배지 유지) / `SAFETY_EXCLUDED` (안전 조건 변경으로 허용 불가 `IN-048`, `SR-020`) / `COMPLETED` (완료)
  * `Challenge_modify_action` *(`REQ-CHAL-008`)*: `STOP` (중도 중단) / `CHANGE_LEVEL` (단계 변경) / `REPLACE` (다른 챌린지로 교체)
  * `Event_result` *(ERD v3.0)*: `NO_EVENT` (상황 없음) / `KEPT` (상황 있음·지킴) / `NOT_KEPT` (상황 있음·못 지킴)
  * `Checklist_result` *(ERD v3.0 · `challenge_log_items`)*: `KEPT` (지켰어요 — 분자·분모 포함) / `NOT_KEPT` (못 지켰어요 — 「오늘 확인 마치기」 시 미체크 항목 반영, 분모만 포함; 날 단위 미기록은 `challenge_logs.checklist_closed_at = null`로 처리)
  * `Exercise_class` *(ERD v3.0)*: `AEROBIC` (유산소) / `STRENGTH` (근력 — 요가·필라테스 포함) / `FLEXIBILITY` (유연성 — 스트레칭·체조)
  * `Intensity` *(ERD v3.0)*: `LIGHT` (가벼움) / `MODERATE` (중강도) / `VIGOROUS` (고강도 — `v2.0 HARD`에서 변경)
  * `Yes_no_unknown` *(ERD v3.0 · `REQ-LOG-008`, `IN-068` 지질강하제 복용 상태)*: `NO` (아니오 / 미해당) / `YES` (예 / 해당) / `UNKNOWN` (모름)

### 04 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 30 | `GET` | `/api/v1/users/me/categories` | 내 건강관리 관심 영역 목록 조회 (`Health_care_area` 8종) | P0 | REQ-CHAL-001 |
| 31 | `PUT` | `/api/v1/users/me/categories` | 내 건강관리 관심 영역 선택 저장 | P0 | REQ-CHAL-001 |
| 32 | `GET` | `/api/v1/challenges/recommendations` | 임상 지침 기반 맞춤형 MVP 챌린지 추천 목록 조회 (`DIT-10`·`ACT-11~14`·`SMK-10`·`OUT-10`·`RST-11~13`) | P0 | REQ-CHAL-001~003, REQ-CHAL-010, DR-023, SR-017~023 |
| 33 | `POST` | `/api/v1/challenges/active` | 활성 챌린지 선택 및 배정 (`user_challenges`, `TOOL` 개수 제외) | P0 | REQ-CHAL-002, SR-020~021 |
| 34 | `GET` | `/api/v1/challenges/active` | 배정된 일간·주간 챌린지 진행 현황 및 달성률 조회 (연속·누적 일수 및 달성률 제외 규칙 포함) | P0 | REQ-CHAL-002, REQ-CHAL-004, REQ-CHAL-006 |
| 34-1 | `PATCH` | `/api/v1/challenges/active/{user_challenge_id}` | 활성 챌린지 중도 중단·단계 변경·교체 (`user_challenges.end_reason`) | P0 | REQ-CHAL-008, SR-020~021, SR-034 |
| 35 | `POST` | `/api/v1/challenges/weekly-transition` | 주간 결과 기반 다음 주 단계 변경·유지·휴식 제안 수락 (`level_suggestions`) | P0 | REQ-CHAL-002, REQ-GAME-002 |
| 36 | `POST` | `/api/v1/activity-logs` | 생활습관·운동 실천 기록 (`source: TIMER \| MANUAL`, 근력 `sets`/`reps`, 통증·응급 확인 포함) | P0 | REQ-LOG-001, REQ-CHAL-004, REQ-CHAL-006, SR-035 |
| 36-1 | `PUT` | `/api/v1/challenges/active/{user_challenge_id}/checklist-items` | 식단 확인 항목(`DIT-01~06`) 체크 상태 저장 (`challenge_log_items`, 자동 달성 확정 금지) | P1 | REQ-CHAL-004, REQ-FOOD-003, TBD-013, TBD-036 |
| 36-2 | `POST` | `/api/v1/challenges/active/{user_challenge_id}/checklist/close` | 식단 확인 「오늘 확인 마치기」 (`checklist_closed_at` 확정 및 미체크 `NOT_KEPT` 반영) | P1 | REQ-CHAL-004, TBD-013, TBD-036 |
| 37 | `PATCH` | `/api/v1/activity-logs/{log_id}` | 생활습관·운동 실천 기록 수정 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-001, REQ-LOG-005, SR-037, TBD-013 |
| 37-1 | `DELETE` | `/api/v1/activity-logs/{log_id}` | 생활습관·운동 실천 기록 삭제 (`record_change_logs` 30일 보관) | P0 | REQ-LOG-001, REQ-LOG-005, SR-037 |
| 38 | `POST` | `/api/v1/symptom-logs` | 폐경 관련 증상 MRS 11문항 기록 (`mrs_logs`) | P1 | REQ-LOG-007, SR-024, TBD-032 |
| 39 | `GET` | `/api/v1/symptom-logs` | 폐경 관련 증상 MRS 11문항 기록 내역 조회 (`mrs_logs`) | P1 | REQ-LOG-007, SR-003, SR-037 |
| 39-1 | `POST` | `/api/v1/sleep-logs` | 수면 기록 (`RST-13`, `IN-067` — 잠든 시각 `slept_at` · 일어난 시각 `woke_at` 기록) | P1 | REQ-LOG-007, SR-037, TBD-013 |
| 39-2 | `GET` | `/api/v1/sleep-logs` | 수면 기록 내역 조회 (`slept_at`, `woke_at`, 산출 수면 시간 포함) | P1 | REQ-LOG-007, SR-003, SR-037 |
| 40 | `POST` | `/api/v1/medication-logs` | 지질강하제 복용 상태 기록 (`medication_status_logs` · 재판정 연동) | P0(최소 범위) | REQ-LOG-008, REQ-PRED-005, SR-026, SR-043 |
| 41 | `PATCH` | `/api/v1/medication-logs/{medication_id}` | 지질강하제 복용 상태 변경 (`medication_status_logs` · 재판정 연동) | P0(최소 범위) | REQ-LOG-008, REQ-PRED-005, SR-026, SR-037, SR-043 |
| 42 | `GET` | `/api/v1/medication-logs` | 내 지질강하제 복용 상태 이력 조회 (`medication_status_logs`) | P0(최소 범위) | REQ-LOG-008, SR-003, SR-037, SR-043 |
| 43 | `GET` | `/api/v1/gamification/summary` | 연속 실천 기록(`user_streaks` — MVP는 연속 주 우선), 주간 목표 및 성취 배지(P2) 조회 | P1 (배지 P2) | REQ-GAME-001~003, REQ-CHAL-006, SR-034 |

### 30. 내 건강관리 관심 영역 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/users/me/categories`
* **Description**: 초기 건강 평가 결과로 도출된 관리 필요 영역 및 사용자가 활성화한 건강관리 관심 영역(`Health_care_area` 8종) 목록을 조회한다(`REQ-CHAL-001`). 건강관리 영역과 실제 챌린지 수행 영역(`Challenge_category`)은 구분하며, 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 설정 열람 권리로 조회 가능하다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:

  ```json
  {
    "categories": [
      { "category": "DIET", "label": "영양 및 식습관", "is_recommended": true, "enabled": true },
      { "category": "WEIGHT_WAIST", "label": "체중 및 복부비만", "is_recommended": true, "enabled": true },
      { "category": "ACTIVITY", "label": "신체활동 및 운동", "is_recommended": false, "enabled": true },
      { "category": "VITAMIN_D_OUTDOOR", "label": "비타민 D 및 야외활동", "is_recommended": false, "enabled": false }
    ]
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `user_categories` · `REQ-CHAL-001`, `SR-037`

### 31. 내 건강관리 관심 영역 선택 저장 · P0

* **Method / Endpoint**: `PUT /api/v1/users/me/categories`
* **Description**: 사용자가 관리하고 싶은 건강관리 관심 영역(`Health_care_area`)의 활성화 상태를 복합 PK `(user_id, category)` 기준으로 저장한다.
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "categories": [
      { "category": "DIET", "enabled": true },
      { "category": "ACTIVITY", "enabled": true },
      { "category": "VITAMIN_D_OUTDOOR", "enabled": true }
    ]
  }
  ```

* **Response Body (`200 OK`)**: `{ "updated_count": 3 }`
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `user_categories` · `REQ-CHAL-001`

### 32. 임상 지침 기반 맞춤형 챌린지 추천 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/challenges/recommendations`
* **Description**: 안전 제외 → 추천 조건 → 임상 우선순위 순서로 도출된 **MVP 챌린지 후보(9개 수행 챌린지 + 기록 도구 1개: `DIT-10`, `ACT-11~14`, `SMK-10`, `OUT-10`, `RST-11~13`)**와 안전 제외된 챌린지(제외 사유 포함)를 반환한다(`REQ-CHAL-001~003`, `REQ-CHAL-010`, `SR-017~023`). SHAP 및 모델 예측값은 추천에 활용하지 않으며, 체중·허리둘레는 단독 챌린지가 아닌 건강 기록(`health_logs`, 실측 전용 `DR-023`)으로 관리하고 절주(`ALCOHOL`)는 MVP에서 제외한다(챌린지 설계서 5장·5.6.1). 각 챌린지에 ERD v3.0 `challenges`의 `source_label`, `verify_method`, `is_physical` 정보를 함께 제공한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:

  ```json
  {
    "is_onboarding_period": true,
    "max_selectable_count": 3,
    "recommended_items": [
      {
        "challenge_id": 110,
        "code": "DIT-10",
        "category": "DIET",
        "title": "식단 사진 기록",
        "challenge_cycle": "WEEKLY",
        "goal_type": "DAILY_CHECKLIST",
        "recommended_level": 1,
        "target_value": 3,
        "target_unit": "일/주",
        "role_type": "CORE",
        "is_physical": false,
        "verify_method": "PHOTO,BUTTON",
        "source_label": "한국지질·동맥경화학회 이상지질혈증 진료지침",
        "priority_reason": "포화지방 줄이기·식이섬유 챙기기 등 핵심 식단 확인 항목(DIT-01~06)을 일상에서 점검합니다."
      },
      {
        "challenge_id": 510,
        "code": "OUT-10",
        "category": "OUTDOOR",
        "title": "낮 시간 가벼운 야외 활동하기",
        "challenge_cycle": "WEEKLY",
        "goal_type": "WEEKLY_DAYS",
        "recommended_level": 1,
        "target_value": 3,
        "target_unit": "일/주",
        "role_type": "SUB",
        "is_physical": true,
        "verify_method": "TIMER,BUTTON",
        "source_label": "참고: 일조·야외활동 건강관리 안내",
        "caution_note": "자외선이 강한 시간대를 피하고 자외선차단제를 적절히 사용하세요."
      }
    ],
    "excluded_items": [
      {
        "challenge_id": 211,
        "code": "ACT-11",
        "category": "ACTIVITY",
        "title": "집에서 중강도 유산소 운동하기",
        "excluded_reason_code": "SEATED_ONLY",
        "excluded_message": "의료진 안내에 따라 앉아서 하는 운동(ACT-13)만 허용되어 본 챌린지는 추천·선택에서 제외되었습니다."
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `challenges`, `questionnaires` · `REQ-CHAL-001~003`, `REQ-CHAL-010`, `DR-023`, `SR-017~023`

### 33. 활성 챌린지 선택 및 배정 · P0

* **Method / Endpoint**: `POST /api/v1/challenges/active`
* **Description**: 사용자가 수락한 챌린지와 단계(1~3단계, `STREAK`·`TOOL`은 단계 없음)를 선택해 `user_challenges`에 배정한다(`REQ-CHAL-002`). 직접 선택 시에도 안전 제외 조건(`SR-020~021`) 및 동시 진행 개수 제한(초기 2주 최대 3개, 이후 최대 5개 — `TOOL` 유형 `RST-13`은 동시 진행 개수에서 제외)을 검증한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "selections": [
      { "challenge_id": 110, "level": 1 },
      { "challenge_id": 211, "level": 1 },
      { "challenge_id": 510, "level": 1 }
    ]
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "assigned_items": [
      {
        "user_challenge_id": 501,
        "challenge_id": 110,
        "code": "DIT-10",
        "challenge_cycle": "WEEKLY",
        "started_on": "2026-11-23",
        "status": "ACTIVE",
        "current_level": 1,
        "adjusted_target_value": 3
      }
    ]
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `409 Conflict`
* **관련 테이블 · 요구사항**: `user_challenges`, `challenges` · `REQ-CHAL-002`, `REQ-CHAL-004`, `SR-020~021`

### 34. 배정된 일간·주간 챌린지 진행 현황 및 달성률 조회 · P0

* **Method / Endpoint**: `GET /api/v1/challenges/active`
* **Description**: 기준 날짜(및 주간)에 배정된 일간(`DAILY`)·주간(`WEEKLY`) 챌린지(`user_challenges`) 현황, 달성률, **연속 실천 일수(`streak_days` / `consecutive_days`) 및 누적 실천 일수(`total_days` / `cumulative_days`)**를 조회한다(`REQ-CHAL-004`, `REQ-CHAL-006`). **전체 주간 평균 달성률(`overall_weekly_achievement_rate`) 산정 시 `ONCE`, `TOOL`(`RST-13`) 및 기록이 없어 미집계된 `EVENT_RATIO` 유형은 평균 분모에서 제외하며, 미기록은 미달성이나 `0%`로 처리하지 않는다(`REQ-CHAL-004`, `REQ-FOOD-003`, 챌린지 설계서 §6).** 건강지표 수치, 증상 기록, 복약 여부, 식단 사진 인식 결과 자체는 달성률에 합산하지 않는다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `date` (`YYYY-MM-DD`, 기본 오늘), `cycle` (`DAILY` | `WEEKLY` | `ALL`, 기본 `ALL`)
* **Response Body (`200 OK`)**:

  ```json
  {
    "reference_date": "2026-11-26",
    "week_monday": "2026-11-23",
    "overall_weekly_achievement_rate": 0.83,
    "consecutive_days": 4,
    "cumulative_days": 19,
    "items": [
      {
        "user_challenge_id": 502,
        "challenge_id": 211,
        "code": "ACT-11",
        "category": "ACTIVITY",
        "title": "집에서 유산소 운동하기",
        "challenge_cycle": "WEEKLY",
        "goal_type": "WEEKLY_TOTAL",
        "status": "ACTIVE",
        "current_level": 1,
        "target_value": 60,
        "current_value": 50,
        "unit": "분",
        "achievement_rate": 0.83,
        "is_physical": true,
        "verify_method": "TIMER,BUTTON",
        "source_label": "한국지질·동맥경화학회 이상지질혈증 진료지침",
        "streak_days": null,
        "total_days": null,
        "is_completed": false,
        "included_in_overall_avg": true
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `user_challenges`, `challenge_logs`, `weekly_challenge_results`, `challenges` · `REQ-CHAL-004`, `REQ-CHAL-006`, `REQ-CHAL-010`, `SR-037`

### 34-1. 활성 챌린지 중도 중단 · 단계 변경 · 교체 · P0

* **Method / Endpoint**: `PATCH /api/v1/challenges/active/{user_challenge_id}`
* **Description**: 사용자가 진행 중인 활성 챌린지를 과도한 부담 없이 중도 중단(`STOP` → `status = ENDED`, `end_reason = USER_STOPPED`)하거나 목표 단계를 변경(`CHANGE_LEVEL`)·다른 챌린지로 교체(`REPLACE`)한다(`REQ-CHAL-008`, `SR-034`). **중단·변경·비활성화는 미달성으로 처리하지 않으며**, 교체 및 단계 변경 시 안전 제외 조건(`SR-020~021`)을 동일하게 검증하고 기존 실천 기록(`challenge_logs`)과 누적 실천 일수(`total_days`)는 보존한다.
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body**:

  ```json
  {
    "action": "REPLACE",
    "new_challenge_id": 214,
    "new_level": 1
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "previous_user_challenge_id": 502,
    "status": "ENDED",
    "end_reason": "USER_STOPPED",
    "new_assigned_item": {
      "user_challenge_id": 508,
      "challenge_id": 214,
      "code": "ACT-14",
      "challenge_cycle": "WEEKLY",
      "started_on": "2026-11-26",
      "status": "ACTIVE",
      "current_level": 1,
      "adjusted_target_value": 3
    },
    "updated_at": "2026-11-26T14:00:00+09:00"
  }
  ```

* **Status Code**:
  * `200 OK`: 챌린지 중단·단계 변경·교체 성공
  * `400 Bad Request`: 허용되지 않은 `action`, 안전 제외 대상 챌린지로 교체 시도 (`SAFETY_EXCLUDED`), 최대 활성 개수 초과 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: 동의 미확보·철회 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 제한 (`USER_RESTRICTED`)
  * `404 Not Found`: 존재하지 않거나 타인 소유의 `user_challenge_id` 접근 시 (`SR-003`)
* **관련 테이블 · 요구사항**: `user_challenges`, `challenges` · `REQ-CHAL-008`, `SR-003`, `SR-020~021`, `SR-034`

### 35. 주간 결과 기반 다음 주 단계 변경·유지·휴식 제안 수락 · P0

* **Method / Endpoint**: `POST /api/v1/challenges/weekly-transition`
* **Description**: 주간 달성 결과(`weekly_challenge_results`)에 따라 생성된 차주 제안(`level_suggestions`: 단계 상향·하향·교체·유지 모드)을 사용자가 수락(`ACCEPTED`) 또는 거절(`DECLINED`)하여 반영한다(`REQ-CHAL-002`). 사용자 수락 시에만 단계가 변경된다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "next_week_monday": "2026-11-30",
    "decisions": [
      { "suggestion_id": 71, "user_challenge_id": 502, "action": "ACCEPT", "next_level": 2 },
      { "suggestion_id": 72, "user_challenge_id": 501, "action": "ACCEPT", "next_level": 1 }
    ]
  }
  ```

* **Response Body (`200 OK`)**: `{ "next_week_monday": "2026-11-30", "applied_count": 2 }`
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `user_challenges`, `level_suggestions`, `weekly_challenge_results` · `REQ-CHAL-002`, `REQ-GAME-002`

### 36. 생활습관 및 운동 실천 기록 (타이머·직접입력 구분, 근력 세트·횟수, 통증·응급 확인 포함) · P0

* **Method / Endpoint**: `POST /api/v1/activity-logs`
* **Description**: 일반 챌린지 실천 여부(`challenge_logs`) 또는 운동 세션(`exercise_logs`: **기록 출처 `source`(`TIMER` | `MANUAL`)**, 종목 `exercise_type_id` 또는 `custom_name`, 실제 시간 `minutes` 1~300, 체감 강도 `intensity` 3단계, 집 근력 운동(`ACT-12`·`ACT-13`)용 **세트 수 `sets`·횟수 `reps`(선택)**, **실외 여부 `is_outdoor`**, **낮 시간 활동 여부 `is_daytime`**, 식후 여부 `is_after_meal`, **운동 중 통증·불편함 및 응급 증상 확인 `has_emergency_symptom` · `has_exercise_discomfort`**)을 기록하고 관련 챌린지 실적 및 연속·누적 일수를 갱신한다(`REQ-LOG-001`, `REQ-CHAL-004`, `REQ-CHAL-006`, 챌린지 설계서 4.3·5.2·5.2.1).
  * **집 운동 타이머 완료 처리 흐름 (별도 API 없이 본 36번 `source: "TIMER"`로 일원화)**:
    1. 사용자가 집 운동 타이머(`ACT-11~14` 등)를 완료(또는 중도 중단 확인)하면 프론트엔드 완료 모달에서 **① 체감 강도 3단계(`LIGHT` / `MODERATE` / `VIGOROUS` — 해당 챌린지의 설계 강도를 기본값으로 미리 선택)**와 **② "운동 중 통증이나 불편함이 있나요?"(`has_emergency_symptom` / `has_exercise_discomfort`, 설계서 4.3)**를 확인받은 뒤 본 `POST /api/v1/activity-logs`를 `source: "TIMER"`로 호출하여 운동 기록 1건과 연결된 `challenge_logs`를 자동 생성한다.
    2. **통증·응급 안내 최우선 (`SR-033`, `SR-035`, 설계서 4.3)**: 타이머 완료 또는 직접 입력 시 흉통·호흡곤란·어지러움·실신 등 응급 증상(`has_emergency_symptom: true`)이 확인되면 즉시 `safety_alert`(`alert_type = "EMERGENCY_119"`, `MSG-021`)를 최우선 반환하고 관련 신체활동 챌린지를 `SAFETY_HOLD` 전환한다. 비응급 근골격 통증·불편함(`has_exercise_discomfort: true`, `has_emergency_symptom: false`)인 경우 운동 중단·휴식 및 증상 지속 시 진료 상담(`alert_type = "CONSULT"`) 안내를 반환한다.
  * **`WEEKLY_TOTAL` 주간 시간 합산 구분 규칙 (챌린지 설계서 v0.2 5.2·6.1·6.2)**:
    1. **`source == "TIMER"` (집 유산소 타이머, 예: `ACT-11`)**: 사용자가 선택한 체감 강도(`LIGHT`/`MODERATE`/`VIGOROUS`)나 10분 미만 여부와 관계없이 **타이머 수행 시간(`minutes`, 중간 휴식 포함)을 그대로 1배 합산**한다.
    2. **`source == "MANUAL"` (직접 입력 운동 기록)**: **유산소(`AEROBIC`) 종목이면서 체감 강도 중강도(`MODERATE`) 이상이고 `minutes >= 10`인 기록만 `WEEKLY_TOTAL`에 합산**하며, 고강도(`VIGOROUS`)는 **2배 시간으로 환산**해 더한다(10분 미만 기록도 `exercise_logs`에는 그대로 보존 `REQ-LOG-001`). 자유 서술형 실천 메모(`IN-070`)는 수집하지 않는다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body 예시 1 (집 유산소 `ACT-11` 타이머 완료 후 체감 강도·통증 확인 자동 기록)**:

  ```json
  {
    "log_date": "2026-11-26",
    "source": "TIMER",
    "user_challenge_id": 502,
    "exercise_type_id": 11,
    "custom_name": null,
    "minutes": 20,
    "intensity": "MODERATE",
    "sets": null,
    "reps": null,
    "is_outdoor": false,
    "is_daytime": null,
    "is_after_meal": false,
    "event_result": null,
    "has_exercise_discomfort": false,
    "has_emergency_symptom": false
  }
  ```

* **Request Body 예시 2 (집 근력 운동 `ACT-12`·`ACT-13` 세트·횟수 선택 입력 또는 야외 낮 활동 `OUT-10` 직접 기록)**:

  ```json
  {
    "log_date": "2026-11-26",
    "source": "MANUAL",
    "user_challenge_id": 503,
    "exercise_type_id": 1,
    "custom_name": null,
    "minutes": 25,
    "intensity": "MODERATE",
    "sets": 3,
    "reps": 12,
    "is_outdoor": true,
    "is_daytime": true,
    "is_after_meal": true,
    "event_result": null,
    "has_exercise_discomfort": false,
    "has_emergency_symptom": false
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "log_id": 901,
    "log_date": "2026-11-26",
    "source": "TIMER",
    "is_outdoor": false,
    "is_daytime": null,
    "minutes": 20,
    "weekly_total_added_minutes": 20,
    "sets": null,
    "reps": null,
    "consecutive_days": 4,
    "cumulative_days": 19,
    "updated_challenges": [
      {
        "user_challenge_id": 502,
        "code": "ACT-11",
        "current_value": 50,
        "target_value": 60,
        "achievement_rate": 0.83,
        "is_completed": false
      }
    ],
    "safety_alert": null,
    "created_at": "2026-11-26T13:30:00+09:00"
  }
  ```

* **Status Code**:
  * `201 Created`: 실천 기록 및 챌린지 실적 자동 반영 성공
  * `400 Bad Request`: 운동 기록인데 `source`(`TIMER` | `MANUAL`) 누락, **`is_outdoor == false`인데 `is_daytime`에 `null`이 아닌 값(`true` 또는 `false`)을 보낸 경우**, 음수 `sets`·`reps`, 당일·전날 입력 허용 범위를 벗어난 날짜 입력 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (타인의 `user_challenge_id` 참조 시)
* **관련 테이블 · 요구사항**: `exercise_logs`(`source`, `sets`, `reps` 차기 ERD 반영 포함), `challenge_logs`, `user_challenges`, `weekly_challenge_results`, `safety_alerts` · `REQ-LOG-001`, `REQ-CHAL-004`, `REQ-CHAL-006`, `SR-033`, `SR-035`
* **ERD `is_daytime` 컬럼 검증 및 `OUT-10` 판정 규칙 (`REQ-LOG-001` · ERD v3.0 · 설계서 5.4 반영)**:
  1. `is_outdoor == false` (실내 활동): `is_daytime`은 반드시 `null`이어야 한다.
  2. `is_outdoor == true` (실외 활동): `is_daytime`은 선택 입력(`true` / `false` / `null`) 가능하며, **`is_outdoor: true`이면서 `is_daytime: true`이고 수행 시간 `minutes >= 15`(15분 이상)인 경우에만 `OUT-10`(낮 시간 야외 활동) 챌린지 달성 실적에 반영**한다.

### 36-1. 식단 확인 항목(`DIT-01~06`) 체크 상태 저장 · P1

* **Method / Endpoint**: `PUT /api/v1/challenges/active/{user_challenge_id}/checklist-items`
* **Description**: `DAILY_CHECKLIST` 유형(`DIT-10`) 챌린지의 당일·전날 확인 항목(`item_code`: `DIT-01~06`) 체크 상태(`KEPT`)를 `challenge_log_items`에 저장한다(챌린지 설계서 v0.2 5.1·9장). **「오늘 확인 마치기」(`36-2번`) 호출 전에는 눌러 둔 `KEPT` 항목만 저장되며, 미체크 항목을 `NOT_KEPT`로 확정하거나 당일 달성률을 확정하지 않고, 식단 기록 연동 제안(`was_suggested: true`)만으로 달성을 자동 확정하지 않는다(`REQ-FOOD-003`).**
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body**:

  ```json
  {
    "log_date": "2026-11-26",
    "kept_item_codes": ["DIT-01", "DIT-03"],
    "suggested_item_codes": ["DIT-03"]
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "user_challenge_id": 501,
    "log_date": "2026-11-26",
    "checklist_closed_at": null,
    "items": [
      { "item_code": "DIT-01", "result": "KEPT", "was_suggested": false },
      { "item_code": "DIT-03", "result": "KEPT", "was_suggested": true }
    ]
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `challenge_logs`, `challenge_log_items` · `REQ-CHAL-004`, `REQ-FOOD-003`, `SR-003`, `TBD-013`, `TBD-036`

### 36-2. 식단 확인 「오늘 확인 마치기」 · P1

* **Method / Endpoint**: `POST /api/v1/challenges/active/{user_challenge_id}/checklist/close`
* **Description**: `DAILY_CHECKLIST`(`DIT-10`) 챌린지에 대해 「오늘 확인 마치기」를 확정하여 `challenge_logs.checklist_closed_at`을 기록하고, 체크하지 않은 항목을 `NOT_KEPT`로 채워 당일 항목 비율(`DIT-01·02·03·04·06` 5개 기준, `DIT-05`는 주간 횟수로만 집계)을 산출한다. **「오늘 확인 마치기」를 누르지 않은 날(`checklist_closed_at == null`)은 그날 전체를 미기록으로 처리하며 달성률 `0%`로 보지 않는다(`REQ-CHAL-004`, 챌린지 설계서 v0.2 5.1·6.2).**
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body**: `{ "log_date": "2026-11-26" }`
* **Response Body (`200 OK`)**:

  ```json
  {
    "user_challenge_id": 501,
    "log_date": "2026-11-26",
    "checklist_closed_at": "2026-11-26T21:00:00+09:00",
    "kept_count": 2,
    "evaluated_item_total": 5,
    "daily_checklist_ratio": 0.4,
    "items": [
      { "item_code": "DIT-01", "result": "KEPT", "was_suggested": false },
      { "item_code": "DIT-02", "result": "NOT_KEPT", "was_suggested": false },
      { "item_code": "DIT-03", "result": "KEPT", "was_suggested": true },
      { "item_code": "DIT-04", "result": "NOT_KEPT", "was_suggested": false },
      { "item_code": "DIT-06", "result": "NOT_KEPT", "was_suggested": false }
    ]
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `challenge_logs`, `challenge_log_items`, `weekly_challenge_results` · `REQ-CHAL-004`, `REQ-FOOD-003`, `SR-003`, `TBD-013`, `TBD-036`

### 37. 생활습관·운동 실천 기록 수정 · P0

* **Method / Endpoint**: `PATCH /api/v1/activity-logs/{log_id}`
* **Description**: 당일·전날 입력한 실천·운동 기록(`minutes`, `intensity`, `sets`, `reps`, `is_outdoor`, `is_daytime` 포함 — `source`에 따른 `WEEKLY_TOTAL` 합산 규칙 동일 적용)을 수정하고 주간 챌린지 달성률 및 연속·누적 일수를 재계산하며, **수정 메타데이터(`changed_fields`, 이전 수치 미보존)를 `record_change_logs`(`changed_at + 30일` 만료 파기)에 기록**한다(`REQ-LOG-001`, `REQ-LOG-005`). (`is_outdoor`를 `false`로 변경 시 `is_daytime`은 자동으로 `null` 초기화)
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `log_id` (bigint)
* **Request Body**:

  ```json
  {
    "minutes": 30,
    "intensity": "MODERATE",
    "sets": 3,
    "reps": 15,
    "is_outdoor": true,
    "is_daytime": true
  }
  ```

* **Response Body (`200 OK`)**: 갱신된 실천 기록 및 `updated_challenges` 배열 반환
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (필수 동의 미확보 시 — 단, 본인 오입력 정정 권리는 보장 `SR-037`) / `404 Not Found` (존재하지 않거나 타인 소유의 `log_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `record_change_logs`, `user_challenges`, `weekly_challenge_results` · `REQ-LOG-001`, `REQ-LOG-005`, `SR-003`, `SR-037`, `TBD-013`

### 37-1. 생활습관·운동 실천 기록 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/activity-logs/{log_id}`
* **Description**: 본인이 작성한 실천·운동 기록 1건을 삭제하고 **`record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기)**를 기록한 뒤 주간 달성률 및 연속·누적 일수를 재계산한다(`REQ-LOG-001`, `REQ-LOG-005`, `SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `log_id` (bigint)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `record_change_logs`, `user_challenges`, `weekly_challenge_results` · `REQ-LOG-001`, `REQ-LOG-005`, `SR-003`, `SR-037`

### 38. 폐경 관련 증상 MRS 11문항 기록 · P1

* **Method / Endpoint**: `POST /api/v1/symptom-logs`
* **Description**: ERD v3.0 `mrs_logs` 기준에 맞춰 폐경 증상 평가(MRS) 11문항(`mrs_01` ~ `mrs_11`, 각 `0~4`점 또는 `null` 미응답)을 기록한다(`REQ-LOG-007`). 11문항 모두 응답(`is_complete: true`)한 경우에만 총점(`total_score`, `0~44`)을 계산하며, `mrs_02`(심장 불편감) 응답 시 심장 불편감 추가 안내를 함께 제공한다. **MRS 기록은 챌린지 달성률·게이미피케이션에 사용하지 않으며 질환·응급을 판단하지 않는다.**
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "recorded_at": "2026-11-26T20:00:00+09:00",
    "mrs_01": 2,
    "mrs_02": 1,
    "mrs_03": 2,
    "mrs_04": 1,
    "mrs_05": 1,
    "mrs_06": 0,
    "mrs_07": 2,
    "mrs_08": 1,
    "mrs_09": 0,
    "mrs_10": 1,
    "mrs_11": 2
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "mrs_log_id": 77,
    "recorded_at": "2026-11-26T20:00:00+09:00",
    "is_complete": true,
    "total_score": 11,
    "heart_discomfort_note": "심장 두근거림·불편감 항목에 응답하셨습니다. 증상이 잦거나 흉통·호흡곤란·어지러움이 동반되면 의료진 상담 또는 응급 안전 안내를 확인해 주세요.",
    "created_at": "2026-11-26T20:00:05+09:00"
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` (각 문항 `0~4` 범위 위반 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `mrs_logs` · `REQ-LOG-007`, `SR-024`, `SR-035`, `TBD-032`

### 39. 폐경 관련 증상 MRS 11문항 기록 내역 조회 · P1

* **Method / Endpoint**: `GET /api/v1/symptom-logs`
* **Description**: 기간별 MRS 11문항 증상 기록(`mrs_logs`) 목록을 조회한다. 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 기록 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `14`)
* **Response Body (`200 OK`)**: `items[]` (`mrs_log_id`, `recorded_at`, `mrs_01`~`mrs_11`, `is_complete`, `total_score`, `created_at`), `total`, `page`, `size` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `mrs_logs` · `REQ-LOG-007`, `SR-003`, `SR-037`, `TBD-032`

### 39-1. 수면 기록 (`RST-13` 잠든 시각 · 일어난 시각 기록) · P1

* **Method / Endpoint**: `POST /api/v1/sleep-logs`
* **Description**: 수면 기록 도구(`RST-13`, `Goal_type = TOOL` — 달성률·단계·연속 기록 제외) 및 `IN-067`에 따라 **잠든 시각(`slept_at`)과 일어난 시각(`woke_at`)**을 기록하고 수면 시간(`sleep_hours`)을 자동 산출해 `sleep_logs`에 저장한다(`REQ-LOG-007`, 챌린지 설계서 5장 `RST-13`, 차기 ERD `sleep_logs` 시각 컬럼 정리 반영).
  * **"잘게요 / 일어났어요" 버튼 및 직접 시각 입력 모두 지원**: 취침 시점에 「잘게요」 버튼을 누르면 `slept_at`만 먼저 기록(`woke_at: null`, 진행 중 수면)할 수 있고, 기상 시점에 「일어났어요」 버튼을 누르거나 아침에 `slept_at`·`woke_at`을 한 번에 직접 입력/보완하면 동일 `log_date`(기상일 기준 날짜) 행을 완료 처리하며 `sleep_hours`를 계산한다. 수정 시 `record_change_logs`(30일 보관)에 메타데이터를 남긴다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body (기상 완료 또는 직접 입력 예시 — 취침 「잘게요」 시점에는 `woke_at: null` 전달 가능)**:

  ```json
  {
    "log_date": "2026-11-26",
    "slept_at": "2026-11-25T23:30:00+09:00",
    "woke_at": "2026-11-26T06:30:00+09:00"
  }
  ```

* **Response Body (`201 Created` / 기상 시각 보완 갱신 시 `200 OK`)**:

  ```json
  {
    "log_date": "2026-11-26",
    "slept_at": "2026-11-25T23:30:00+09:00",
    "woke_at": "2026-11-26T06:30:00+09:00",
    "sleep_hours": 7.0,
    "created_at": "2026-11-26T06:31:00+09:00",
    "updated_at": "2026-11-26T06:31:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `200 OK` / `400 Bad Request` (`woke_at <= slept_at`이거나 물리적 허용 시간(예: 24시간 초과) 위반 시 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `sleep_logs`(`slept_at`, `woke_at` 반영), `record_change_logs` · `REQ-LOG-005`, `REQ-LOG-007`, `SR-037`, `TBD-013`

### 39-2. 수면 기록 내역 조회 · P1

* **Method / Endpoint**: `GET /api/v1/sleep-logs`
* **Description**: 기간별 수면 기록(`log_date`, 잠든 시각 `slept_at`, 일어난 시각 `woke_at`, 산출된 `sleep_hours`) 목록을 조회한다. 동의 철회·미성년 제한 계정이라도 본인 기록 열람 권리로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `14`)
* **Response Body (`200 OK`)**: `items[]` (`log_date`, `slept_at`, `woke_at`, `sleep_hours`, `created_at`, `updated_at`), `total`, `page`, `size` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `sleep_logs` · `REQ-LOG-007`, `SR-003`, `SR-037`

### 40. 지질강하제 복용 상태 기록 · P0 (최소 범위)

* **Method / Endpoint**: `POST /api/v1/medication-logs`
* **Description**: ERD v3.0 `medication_status_logs` 기준에 따라 지질강하제 복용 여부(`lipid_lowering_med`: `YES` / `NO` / `UNKNOWN`)와 대략적 시작·중단 시점(`changed_ym`, `YYYY-MM-01` 매월 1일 또는 `null`)만 최소 범위로 기록하고 모델 적용 조건 재판정(`trigger_type = PROFILE_UPDATE`, `REQ-PRED-005`)을 자동 실행한다(`REQ-LOG-008`, `IN-068`). 약물명·용량·처방전 및 일반 약물·호르몬제·영양제 상세 이력(`IN-069`)은 수집하지 않으며 복용 여부를 챌린지 점수에 반영하지 않는다(`SR-026`, `SR-043`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "lipid_lowering_med": "YES",
    "changed_ym": "2026-11-01"
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "medication_id": 12,
    "lipid_lowering_med": "YES",
    "changed_ym": "2026-11-01",
    "branch_recheck_triggered": true,
    "determination": {
      "status": "DONE",
      "branch": "C",
      "care_track": "MANAGEMENT",
      "provision_status": "NOT_APPROVED",
      "reason_codes": [
        "EXISTING_HIGH_LDL"
      ]
    },
    "disclaimer": "처방약·호르몬제·영양제의 복용 시작, 중단 또는 용량 변경은 반드시 담당 의료진과 상의하세요.",
    "recorded_at": "2026-11-26T16:00:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `medication_status_logs`, `model_determinations`, `determination_reasons` · `REQ-LOG-008`, `REQ-PRED-005`, `SR-026`, `SR-043`

### 41. 지질강하제 복용 상태 변경 · P0 (최소 범위)

* **Method / Endpoint**: `PATCH /api/v1/medication-logs/{medication_id}`
* **Description**: 지질강하제 복용 상태(`YES` / `NO` / `UNKNOWN`) 및 대략적 변경 시점(`changed_ym`)을 수정하고 모델 적용 조건을 재판정한다(`REQ-LOG-008`, `SR-043`).
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `medication_id` (bigint)
* **Request Body**: `{ "lipid_lowering_med": "NO", "changed_ym": "2026-11-01" }`
* **Response Body (`200 OK`)**: 수정된 복용 상태 객체 + `branch_recheck_triggered`, `determination` (`status`, `branch`, `care_track`, `provision_status`, `reason_codes[]`)
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (필수 동의 미확보 시 — 단, 본인 오입력 정정 권리는 보장 `SR-037`) / `404 Not Found` (존재하지 않거나 타인 소유의 `medication_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `medication_status_logs`, `model_determinations`, `determination_reasons` · `REQ-LOG-008`, `REQ-PRED-005`, `SR-003`, `SR-026`, `SR-037`, `SR-043`

### 42. 내 지질강하제 복용 상태 이력 조회 · P0 (최소 범위)

* **Method / Endpoint**: `GET /api/v1/medication-logs`
* **Description**: ERD v3.0 `medication_status_logs`에 기록된 지질강하제 복용 상태 이력을 조회한다(`REQ-LOG-008`). 동의 철회·미성년 제한 계정이라도 본인 기록 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `lipid_lowering_med` (`YES` | `NO` | `UNKNOWN` | `ALL`, 기본 `ALL`)
* **Response Body (`200 OK`)**: `items[]` (`medication_id`, `lipid_lowering_med`, `changed_ym`, `recorded_at`) 배열 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `medication_status_logs` · `REQ-LOG-008`, `SR-003`, `SR-037`, `SR-043`

### 43. 연속 실천 기록(Streak), 주간 목표 및 성취 배지 조회 · P1 (배지 P2)

* **Method / Endpoint**: `GET /api/v1/gamification/summary`
* **Description**: 서비스 전체 연속 달성 주수(`user_streaks.current_weeks`, `best_weeks` — **`TOOL` 유형 `RST-13` 제외, MVP는 연속 주 표시만 우선 제공 `REQ-GAME-001`, 챌린지 설계서 6.4**), 연속·누적 실천 일수, 이번 주 목표 달성 현황(`REQ-GAME-002`), 그리고 **P2 확장 성취 배지 목록(`user_badges`: 연속 주 `STREAK_2W`·`STREAK_4W`·`STREAK_8W`·`STREAK_12W`, 카테고리 첫 3단계 달성 `DIET_LEVEL3` 등, 연속 금연 `SMOKE_FREE_1W`·`SMOKE_FREE_4W`·`SMOKE_FREE_12W` — `SMOKE_FREE_*`는 `streak_confirmed_until`까지 확정된 연속 일수로만 판정하며 P2 미도입 시 빈 배열 `[]` 반환, 사용자 간 순위 미제공 `REQ-GAME-003`, `REQ-CHAL-006`)**을 조회한다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK` — P2 배지 도입 시 예시, MVP에서는 `earned_badges: []`)**:

  ```json
  {
    "consecutive_days": 4,
    "cumulative_days": 19,
    "challenge_streak": {
      "current_weeks": 4,
      "best_weeks": 5,
      "current_days": 4,
      "best_days": 12
    },
    "current_week_goal": {
      "target_rate": 0.6,
      "current_rate": 0.83,
      "is_achieved": true
    },
    "earned_badges": [
      {
        "badge_code": "STREAK_2W",
        "title": "2주 연속 이어가기",
        "earned_at": "2026-11-16T09:00:00+09:00"
      },
      {
        "badge_code": "STREAK_4W",
        "title": "4주 연속 이어가기",
        "earned_at": "2026-11-23T09:00:00+09:00"
      }
    ]
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `user_streaks`, `user_badges`(P2), `user_challenges`, `weekly_summaries` · `REQ-GAME-001~003`, `REQ-CHAL-006`, `SR-034`, `SR-037`