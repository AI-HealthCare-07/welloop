<!-- 04 START -->
# WELLOOP API 명세서 v0.2 — 영역 04 (맞춤형 챌린지·실천 기록·증상·복약·게이미피케이션)

## 04. 맞춤형 생활습관 챌린지 · 실천 · 증상 · 복약 · 게이미피케이션

* **관련 테이블**: `user_categories`, `challenges`, `user_challenges`(`quit_intention`, `started_on` 포함), `challenge_logs`, `challenge_log_items`, `weekly_challenge_results`, `weekly_summaries`, `level_suggestions`(후속), `exercise_types`, `exercise_logs`, `mrs_logs`, `questionnaires`(현재 복약 상태 `IN-027`), `record_change_logs`, `safety_alerts`, `user_streaks`, `model_determinations`, `determination_reasons`, `risk_predictions` *(수면·기상 기록 `sleep_logs`는 챌린지 v0.3에 따라 03 구역 건강 기록 API `28-5`·`28-6번`으로 이동)*
* **관련 요구사항**: `REQ-CHAL-001~011`, `REQ-LOG-001`, `REQ-LOG-005`, `REQ-LOG-007~008`, `REQ-PRED-005`, `REQ-DASH-004~005`, `REQ-GAME-001~006`, `REQ-FOOD-003`, `IN-050`, `IN-061~062`, `IN-066`, `IN-094`, `DR-023`, `DR-030`, `SR-003`, `SR-017~026`, `SR-033~035`, `SR-037`, `SR-043`, `TBD-011~018`, `TBD-025`, `TBD-030`, `TBD-032`, `TBD-036`
* **공통 Enum 정의 (ERD v3.0 · 챌린지 설계 v0.3 정합)**:
  * `Challenge_category` *(v0.3 기준 MVP 챌린지 3개 영역 5종: `DIT-10`, `ACT-11~13`, `SMK-10`)*:
    * `DIET`: 식습관 (`DIT-10` 식단 사진 기록 / 뉴트로 테마 표기 「양은 도시락」, 핵심)
    * `ACTIVITY`: 신체활동 (`ACT-11` 제자리 걷기 · `ACT-12` 의자에 앉았다 일어나기 · `ACT-13` 앉아서 팔 들기, 핵심 — P2 후보 `ACT-14` 앉아서 박수치기 · `ACT-15` 한 발 균형잡기)
    * `WAIST`: 체중·허리둘레 (단독 챌린지 없음 — 건강 기록 `health_logs` 영역 활성화 켜기·끄기용; 허리둘레 주 1회 측정 독려 알림은 12/10 정책 `#141`로 제외)
    * `SMOKING`: 금연 (`SMK-10` 금연 연속 일수·출석부, 핵심·흡연자 대상)
    * `ALCOHOL` / `OUTDOOR` / `REST`: MVP 챌린지 미사용 (Enum 값만 유지; 수면 시간은 건강 기록 `sleep_logs`)
  * `Challenge_cycle`: `DAILY` (일간 챌린지) / `WEEKLY` (주간 챌린지 — 주 시작 기준 월요일 `week_start`, 한국 시간)
  * `Goal_type`:
    * `WEEKLY_DAYS`: 주 N일 실천 (`ACT-12` 의자에 앉았다 일어나기 주 1·2·3일, `ACT-13` 앉아서 팔 들기 주 3·5·5일 — 하루 여러 판 해도 1일)
    * `WEEKLY_TOTAL`: 주 N분 채우기 (`ACT-11` 제자리 걷기 주 60·100·150분 — `ACT-11` 휴대폰 움직임 센서 게임 `TIMER` 판 시간 `rounds × 1분`[쉰 시간 제외, `ACT-12·13` 판 미포함] + 직접 입력 `MANUAL` 기록 중 유산소 `AEROBIC`·강도 무관·10분 이상 기록을 시간 그대로 1배 합산; 고강도 2배 환산은 중강도 이상 **유산소** 운동 시간 집계에만 사용)
    * `DAILY_CHECKLIST`: 기록한 날마다 확인 항목(`DIT-01·02·03·04·06` 5개) 중 지킨 비율을 주 N일 분량(주 3·5·7일) 채우기 (`DIT-10`, `DIT-05` 등푸른 생선은 주간 횟수만 별도 표시)
    * `STREAK`: 매일 지키기, 현재 연속 일수(개근)와 누적 일수(정근) 집계 (`SMK-10`, 단계 없음, 주간 기록 3일 미만 시 달성률 미집계)
    * `WEEKLY_COUNT` / `ONCE` / `EVENT_RATIO` / `TOOL`: v0.3 MVP 미사용 (Enum 값만 유지)
  * `Exercise_log_source`:
    * `TIMER`: 집 운동 휴대폰 움직임 센서 게임(`ACT-11~13`)에서 「그만하기」 클릭 시 자동 생성 (`minutes = rounds × 1분` 고정, 판 사이 휴식 제외, 유리구슬 지급 원본)
    * `MANUAL`: 사용자 운동 기록 직접 입력 (`IN-062` 종목·시간·체감 강도, 게임을 안 할 때 대체 수단 포함 — 챌린지 달성에는 반영하되 유리구슬 미지급)
  * `User_challenge_status`: `ACTIVE` (진행 중) / `MAINTENANCE` (유지 모드 — 주 1회 확인) / `PAUSED` (잠시 쉬기) / `SAFETY_HOLD` (안전 제한 `SR-035` — 실천 독려 알림 제외, 미달성 미처리) / `ENDED` (종료·변경 — 사유는 `end_reason`)
  * `Challenge_end_reason` (`REQ-CHAL-008`): `USER_STOPPED` / `ADMIN_DEACTIVATED` / `SAFETY_EXCLUDED` / `COMPLETED`
  * `Challenge_modify_action` *(`34-1번`, `#137`)*: `STOP` (중도 중단) / `PAUSE` (잠시 쉬기) / `RESUME` (다시 시작) / `CHANGE_LEVEL` (단계 변경 — 다음 주 월요일부터 적용) / `REPLACE` (다른 챌린지로 교체)
  * `Checklist_result`: `KEPT` (지켰어요 — 분자·분모 포함) / `NOT_KEPT` (못 지켰어요 — 「오늘 확인 마치기」 확정 시 미체크 항목 반영, 분모만 포함; 확정 전 날 단위 미기록은 `checklist_closed_at = null`)
  * `Weekly_result`: `ACHIEVED` (100% — "참 잘했어요") / `ALMOST` (60~99% — "잘했어요") / `STARTED` (1~59% — "시작했어요", 실적 `> 0`이면 내림으로 `0%`가 되지 않도록 최소 `1%` 보장 `#137`) / `RESTED` (0% — 쉬어 간 주) / `NO_RECORD` (기록 없음 — `0%`와 구분 `REQ-DASH-005`)
  * `Suggestion_type`: `LEVEL_UP` / `LEVEL_DOWN` / `SWITCH` / `MAINTAIN`
  * `Suggestion_status`: `PENDING` / `ACCEPTED` / `DECLINED`
  * `Exercise_class`: `AEROBIC` (유산소 — `기타` 직접 입력 종목 포함 `#137`) / `STRENGTH` (근력 — 요가·필라테스·앉아서 하는 운동 포함) / `FLEXIBILITY` (유연성 — 스트레칭·체조, 운동 기록으로만 보존)
  * `Intensity`: `LIGHT` (가벼움) / `MODERATE` (중강도) / `VIGOROUS` (고강도)
  * `Yes_no_unknown` (`IN-027` 현재 지질강하제 복용 여부 / `IN-050` 금연 의향): `NO` (아니오 / 미복용 / 아직 없음) / `YES` (예 / 복용 중 / 있음) / `UNKNOWN` (모름)

### 04 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 30 | `GET` | `/api/v1/users/me/categories` | 내 관리·기록 카테고리 활성화 목록 조회 (`Challenge_category` 정합 · 현재 `501`) | P0 | `REQ-CHAL-001` |
| 31 | `PUT` | `/api/v1/users/me/categories` | 내 관리·기록 카테고리 켜기·끄기 저장 (현재 `501`) | P0 | `REQ-CHAL-001` |
| 32 | `GET` | `/api/v1/challenges/recommendations` | 임상 지침 기반 맞춤형 MVP 챌린지 5종 추천 조회 (개수 제한 없음 · 출처는 설정 화면으로 분리) | P0 | `REQ-CHAL-001~003`, `REQ-CHAL-010`, `DR-023`, `SR-017~021` |
| 33 | `POST` | `/api/v1/challenges/active` | 활성 챌린지 선택 및 배정 (`SMK-10` 전용 `quit_intention`·`started_on` 포함) | P0 | `REQ-CHAL-002`, `REQ-CHAL-006`, `SR-020~021` |
| 34 | `GET` | `/api/v1/challenges/active` | 진행 중 챌린지 현황·달성률(0~100)·금연 개근/정근·`show_quit_support`·MRS 안내 여부 조회 | P0 | `REQ-CHAL-002`, `REQ-CHAL-004`, `REQ-CHAL-006`, `REQ-DASH-005` |
| 34-1 | `PATCH` | `/api/v1/challenges/active/{user_challenge_id}` | 활성 챌린지 중도 중단·잠시 쉬기·재개·단계 변경·교체 (`STOP`·`PAUSE`·`RESUME`·`CHANGE_LEVEL`·`REPLACE`) | P0 | `REQ-CHAL-008`, `SR-020~021`, `SR-034` |
| 35-0 | `GET` | `/api/v1/challenges/weekly-transition` | 지난주 주간 결과(4단계 + 기록 없음) 및 다음 주 단계 조정 제안 목록 조회 | P0/P1 | `REQ-CHAL-002`, `REQ-GAME-002` |
| 35 | `POST` | `/api/v1/challenges/weekly-transition` | 주간 결과 기반 다음 주 단계 변경·유지·교체 제안 수락·거절 응답 | P0/P1 | `REQ-CHAL-002`, `REQ-GAME-002` |
| 35-1 | `GET` | `/api/v1/exercise-types` | 운동 기록 종목 마스터 목록 조회 (집 운동 3종·일상 종목·`기타` 총 19종) | P0 | `REQ-LOG-001` |
| 36 | `POST` | `/api/v1/activity-logs` | 챌린지 실천(금연 출석 `is_done`) 및 운동 세션(종목·`custom_name`·시간/`rounds`·강도) 기록 | P0 | `REQ-LOG-001`, `REQ-CHAL-004~006`, `SR-035` |
| 36-1 | `PUT` | `/api/v1/challenges/active/{user_challenge_id}/checklist-items` | 식단 일일 식사 확인(`DIT-01~06`) 체크 상태 임시 저장 (`challenge_log_items`) | P1 | `REQ-CHAL-004`, `REQ-FOOD-003`, `TBD-013`, `TBD-036` |
| 36-2 | `POST` | `/api/v1/challenges/active/{user_challenge_id}/checklist/close` | 식단 확인 「오늘 확인 마치기」 확정 (`checklist_closed_at` 기록 및 하루 달성률 산출) | P1 | `REQ-CHAL-004`, `TBD-013`, `TBD-036` |
| 36-3 | `GET` | `/api/v1/challenges/active/{user_challenge_id}/checklist` | 날짜별 식단 확인(양은 도시락 그림 렌더링용) 기록 조회 (사진·앨범 없이 재구성) | P1 | `REQ-CHAL-004`, `REQ-FOOD-003`, `SR-037` |
| 37 | `PATCH` | `/api/v1/activity-logs/{log_id}` | 생활습관·운동 실천 기록 수정 (`?log_type=EXERCISE\|CHALLENGE`, `TIMER` 시간 고정, 30일 로그) | P0 | `REQ-LOG-001`, `REQ-LOG-005`, `SR-037`, `TBD-013` |
| 37-1 | `DELETE` | `/api/v1/activity-logs/{log_id}` | 생활습관·운동 실천 기록 삭제 (`?log_type=EXERCISE\|CHALLENGE`, 30일 로그 및 구슬 재계산) | P0 | `REQ-LOG-001`, `REQ-LOG-005`, `SR-037` |
| 38 | `POST` | `/api/v1/symptom-logs` | 폐경 관련 증상 MRS 11문항 기록 (`mrs_logs`, 미응답 `null` 유지 · 이용 허락 전 `501`) | P1 | `REQ-LOG-007`, `IN-066`, `SR-024`, `TBD-032` |
| 39 | `GET` | `/api/v1/symptom-logs` | 폐경 관련 증상 MRS 11문항 기록 내역 조회 (`mrs_logs` · 이용 허락 전 `501`) | P1 | `REQ-LOG-007`, `IN-066`, `SR-003`, `SR-037` |
| 40 | `GET` | `/api/v1/medication-status` | 현재 지질강하제 복용 여부 조회 (`IN-027`, 별도 변경 이력 미수집) | P0(최소 범위) | `REQ-LOG-008`, `SR-003`, `SR-037`, `SR-043` |
| 41 | `PATCH` | `/api/v1/medication-status` | 현재 지질강하제 복용 여부 갱신 (`IN-027` · 통합 모델 재판정 및 B 분기 재평가 연동) | P0(최소 범위) | `REQ-LOG-008`, `REQ-PRED-005`, `REQ-DASH-004`, `SR-026`, `SR-043` |
| 43 | `GET` | `/api/v1/gamification/summary` | 연속 실천 기록(`user_streaks` — MVP 연속 주 우선) 및 주간 생활통지표 요약 조회 | P1 | `REQ-GAME-001~004`, `REQ-CHAL-006`, `SR-034` |
| 43-1 | `GET` | `/api/v1/marbles` | 구슬 주머니 조회 (일별 획득 구슬 내역 · 유리구슬 일일 상한 적용 · 누적 모은 구슬 수) | P0/P1 (v0.3) | `REQ-GAME-003~006`, `SR-034` |

*(참고: 기존 `39-1`·`39-2번` `/api/v1/sleep-logs`는 03 구역 `28-5`·`28-6번`으로 이전되었으며, 기존 `42번` 복약 이력 목록 조회 및 `medication_status_logs` 테이블은 `IN-068` 폐기·`REQ-LOG-008` 개정에 따라 삭제되었다.)*

---

### 30. 내 관리·기록 카테고리 활성화 목록 조회 · P0
* **Method / Endpoint**: `GET /api/v1/users/me/categories`
* **Description**: `user_categories` 테이블(`Challenge_category` 기준, `#144` 테이블 생성 완료)에 따라 초기 건강 평가 결과로 추천된 우선순위(`priority` — 모델 예측값·SHAP 미사용)와 사용자가 켜거나 끈(`is_active`) 관리 영역 목록을 조회한다(`REQ-CHAL-001`). v0.3에서는 `DIET`, `ACTIVITY`, `SMOKING`(흡연자), 건강 기록 영역 단위인 `WAIST`(체중·실측 허리둘레 기록 영역 켜기·끄기용, 챌린지 배정 대상 아님) 4개 항목을 활성 대상으로 제공하며, 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 설정 열람 권리로 조회 가능하다(`SR-037`). *(현재 서버 라우터는 후속 서비스 연결 전까지 `501 NOT_IMPLEMENTED` 반환 `#137`, `#144`.)*
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "categories": [
    { "category": "DIET", "label": "영양 및 식습관", "priority": 1, "is_recommended": true, "is_active": true },
    { "category": "ACTIVITY", "label": "신체활동 및 운동", "priority": 2, "is_recommended": true, "is_active": true },
    { "category": "WAIST", "label": "체중·허리둘레 건강 기록", "priority": 3, "is_recommended": true, "is_active": true },
    { "category": "SMOKING", "label": "금연", "priority": null, "is_recommended": false, "is_active": false }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `501 Not Implemented` (`NOT_IMPLEMENTED` — 서비스 구현 연결 전)
* **관련 테이블 · 요구사항**: `user_categories` · `REQ-CHAL-001`, `SR-037`

---

### 31. 내 관리·기록 카테고리 켜기·끄기 저장 · P0
* **Method / Endpoint**: `PUT /api/v1/users/me/categories`
* **Description**: 사용자가 관리하고 싶은 영역(`Challenge_category`)의 활성화 상태(`is_active`)를 대리 키 `id` + 고유 제약 `(user_id, category)` 기준으로 저장한다. `WAIST`는 단독 챌린지를 배정하지 않고 건강 기록(`health_logs`) 영역 활성화 여부만 전환한다(12/10 정책 `#141`에 따라 허리둘레 주 1회 측정 독려 알림은 생성하지 않음). *(현재 서버 라우터는 후속 서비스 연결 전까지 `501 NOT_IMPLEMENTED` 반환 `#137`, `#144`.)*
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "categories": [
    { "category": "DIET", "is_active": true },
    { "category": "ACTIVITY", "is_active": true },
    { "category": "WAIST", "is_active": true }
  ]
}
```
* **Response Body (`200 OK`)**: `{ "updated_count": 3 }`
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `501 Not Implemented` (`NOT_IMPLEMENTED`)
* **관련 테이블 · 요구사항**: `user_categories` · `REQ-CHAL-001`

---

### 32. 임상 지침 기반 맞춤형 MVP 챌린지 추천 목록 조회 · P0
* **Method / Endpoint**: `GET /api/v1/challenges/recommendations`
* **Description**: 안전 제외 → 추천 조건 → 임상 우선순위 순서로 도출된 **챌린지 설계 v0.3 MVP 챌린지 5종(`DIT-10` 식단 사진 기록, `ACT-11` 제자리 걷기, `ACT-12` 의자에 앉았다 일어나기, `ACT-13` 앉아서 팔 들기, `SMK-10` 금연 연속 일수)** 후보와 안전 제외(잠금)된 챌린지 목록(`lock_kind`: `RESTRICTION` 운동 허용 범위 | `BP` 혈압·응급 안전 제한)을 반환한다(`REQ-CHAL-001~003`, `SR-017~021`, `SR-035`, `#137`).
  * **동시 진행 개수 제한 없음 (`TBD-012`)**: 안전 제외 조건에 해당하지 않으면 개수 제한 없이(`max_selectable_count: null`) 모두 수락 가능하며, 1순위인 `DIT-10`만 미리 선택된 상태(`is_preselected: true`)로 반환한다(`SMK-10`은 흡연자에게 추천하되 미리 선택해 두지 않음).
  * **출처 문구 분리 (`REQ-CHAL-010`, `#101`)**: 화면 글자 수를 줄이기 위해 추천 카드 응답에는 긴 `source_label`을 싣지 않고 근거 코드 배열(`evidence_refs`)과 `guide_anchor_key`만 제공하며, 프론트엔드의 정보 아이콘(ⓘ) 또는 「근거 보기」 링크로 정적 화면인 **설정 > 「챌린지 근거와 출처」**의 해당 챌린지로 바로 연결한다(`#320`).
  * **AI 예측값·SHAP·LDL 수치·검진 혈압 미사용**: 추천 이유(`priority_reason`)는 사용자가 입력한 사실로만 작성하며 예측 확률·SHAP·LDL-C 수치는 추천에 일절 사용하지 않는다(`REQ-CHAL-001`, `REQ-PRED-009`). 신체활동 잠금(`lock_kind = "BP"`)은 검진 혈압만으로는 걸지 않고 현재 `"방금"` 잰 가정혈압·응급 제한(`get_bp_hold`)으로만 판단한다(`#157`, `#158`).
  * **화면 표시명 및 게임 방식 안내**: 서버 DB 기본값은 `ACT-12` `"스쿼트"`, `ACT-13` 설명 `"의자에 앉아 1분 동안 팔을 들었다 내려요…"`, `verify_method` `"CAMERA,TIMER,BUTTON"`이며, 프론트 화면에서는 `ACT-12`를 `"의자에 앉았다 일어나기"`로 바꿔 보여 주고 휴대폰 움직임 센서 게임으로 동작한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK` — `exercise_restriction = LIGHT_WALK_OK` 사용자 예시)**:
```json
{
  "max_selectable_count": null,
  "recommended_items": [
    {
      "challenge_id": 110,
      "code": "DIT-10",
      "category": "DIET",
      "title": "식단 사진 기록",
      "description": "가정통신문과 일일 식사 확인 표로 식습관 실천 항목을 확인해 보세요.",
      "challenge_cycle": "WEEKLY",
      "goal_type": "DAILY_CHECKLIST",
      "intensity": null,
      "recommended_level": 1,
      "target_value": 3,
      "target_unit": "일",
      "is_recommended": true,
      "is_preselected": true,
      "is_physical": false,
      "verify_method": "PHOTO,BUTTON",
      "guide_anchor_key": "DIT-10",
      "evidence_refs": ["G1", "G2"],
      "priority_reason": "식습관이 LDL 관리의 기본이라 먼저 권해요",
      "notice": null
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
      "recommended_level": 1,
      "target_value": 60,
      "target_unit": "분",
      "is_recommended": true,
      "is_preselected": false,
      "is_physical": true,
      "verify_method": "CAMERA,TIMER,BUTTON",
      "guide_anchor_key": "ACT-11",
      "evidence_refs": ["G7", "G1", "G5", "G6"],
      "priority_reason": "권장 운동량(주 150분)을 조금씩 채워요",
      "notice": null
    },
    {
      "challenge_id": 213,
      "code": "ACT-13",
      "category": "ACTIVITY",
      "title": "앉아서 팔 들기",
      "description": "의자에 앉아 1분 동안 팔을 들었다 내려요…",
      "challenge_cycle": "WEEKLY",
      "goal_type": "WEEKLY_DAYS",
      "intensity": "LIGHT",
      "recommended_level": 1,
      "target_value": 3,
      "target_unit": "일",
      "is_recommended": true,
      "is_preselected": false,
      "is_physical": true,
      "verify_method": "CAMERA,TIMER,BUTTON",
      "guide_anchor_key": "ACT-13",
      "evidence_refs": ["G6"],
      "priority_reason": "앉아서 할 수 있는 가벼운 운동이에요",
      "notice": null
    }
  ],
  "excluded_items": [
    {
      "challenge_id": 212,
      "code": "ACT-12",
      "category": "ACTIVITY",
      "title": "스쿼트",
      "is_physical": true,
      "lock_kind": "RESTRICTION",
      "excluded_reason_code": "LIGHT_WALK_OK",
      "excluded_message": "의료진이 허용한 활동 범위(가벼운 걷기 가능)에 맞춰 중강도 운동은 잠겨 있어요. 의료진과 상의 후 이용할 수 있어요.",
      "guide_anchor_key": "ACT-12",
      "evidence_refs": ["G5", "G6", "G1", "R12"]
    }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (완료된 초기 건강 평가 없음)
* **관련 테이블 · 요구사항**: `challenges`, `questionnaires`, `health_logs`, `safety_alerts` · `REQ-CHAL-001~003`, `REQ-CHAL-009~011`, `DR-023`, `SR-017~021`, `SR-035`

---

### 33. 활성 챌린지 선택 및 배정 · P0
* **Method / Endpoint**: `POST /api/v1/challenges/active`
* **Description**: 사용자가 수락한 챌린지들을 `user_challenges`에 배정한다(`REQ-CHAL-002`, `IN-094`). 처음 시작할 때는 1단계(`SMK-10`은 단계가 없으나 ERD `not null, default: 1`에 맞춰 저장값 `1`로 기록하고 화면에는 단계를 표시하지 않음)로 시작하며, 주 중간 시작 시 남은 날 비율로 주간 목표를 일할 조정한다(토·일 시작은 적응 주로 당주 미집계, `WEEKLY_TOTAL`은 10분 단위 올림). **동시 진행 개수 상한은 없으나 안전 제외 조건(`SR-020`, 이상 혈압·응급 `SAFETY_HOLD`)은 직접 선택 시에도 엄격히 차단한다.**
  * **금연 출석부(`SMK-10`) 전용 필드 (`IN-050`, `#112`, `#117`)**: 금연 의향(`quit_intention`)은 초기 문진에서 묻지 않고 `SMK-10`을 시작할 때 시작일(`started_on`, 기본 오늘·사용자 변경 가능)과 함께 한 번만 받아 `user_challenges`에 저장한다. 출석부를 다시 시작하면 새 `user_challenges` 행에 기록되므로 문진을 수정해도 의향과 시작일이 덮어써지지 않으며, `quit_intention: "NO"`("아직 없어요")여도 출석부를 시작할 수 있다. 그 외 챌린지의 `started_on`은 서버가 오늘 날짜로 자동 설정한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "selections": [
    { "challenge_id": 110, "level": 1 },
    { "challenge_id": 211, "level": 1 },
    { "challenge_id": 310, "level": 1, "quit_intention": "NO", "started_on": "2026-12-08" }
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
      "title": "식단 사진 기록",
      "challenge_cycle": "WEEKLY",
      "goal_type": "DAILY_CHECKLIST",
      "started_on": "2026-12-08",
      "status": "ACTIVE",
      "current_level": 1,
      "adjusted_target_value": 3,
      "quit_intention": null
    },
    {
      "user_challenge_id": 502,
      "challenge_id": 211,
      "code": "ACT-11",
      "title": "제자리 걷기",
      "challenge_cycle": "WEEKLY",
      "goal_type": "WEEKLY_TOTAL",
      "started_on": "2026-12-08",
      "status": "ACTIVE",
      "current_level": 1,
      "adjusted_target_value": 60,
      "quit_intention": null
    },
    {
      "user_challenge_id": 505,
      "challenge_id": 310,
      "code": "SMK-10",
      "title": "금연 연속 일수",
      "challenge_cycle": "DAILY",
      "goal_type": "STREAK",
      "started_on": "2026-12-08",
      "status": "ACTIVE",
      "current_level": 1,
      "adjusted_target_value": null,
      "quit_intention": "NO"
    }
  ]
}
```
* **Status Code**:
  * `201 Created`: 활성 챌린지 배정 성공
  * `400 Bad Request`:
    * 안전 제외 대상 챌린지 선택 시도 (`SAFETY_EXCLUDED`)
    * `SMK-10`이 아닌 챌린지에 `quit_intention` 또는 `started_on`이 전달된 경우 (`VALIDATION_ERROR`)
    * `SMK-10`을 선택했으나 `quit_intention`(`YES` / `NO` / `UNKNOWN`)이 누락된 경우 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
  * `409 Conflict`: 이미 `ACTIVE` 중인 동일 챌린지 중복 신청
* **관련 테이블 · 요구사항**: `user_challenges`, `challenges` · `REQ-CHAL-002`, `REQ-CHAL-004`, `REQ-CHAL-006`, `IN-050`, `IN-094`, `SR-020~021`

---

### 34. 배정된 챌린지 진행 현황 · 달성률 · 생활통지표 보조 상태 조회 · P0
* **Method / Endpoint**: `GET /api/v1/challenges/active`
* **Description**: 챌린지 탭(교실 칠판·금연 출석부·생활통지표) 표시를 위해 현재 배정된 챌린지 진행 현황, 이번 주 계산 단계(`week_level`), 주간 달성률(`0~100` 정수, 미집계는 `null`)과 주간 결과(`weekly_result`), 식단 주간 기록률 및 등푸른 생선(`DIT-05`) 주간 횟수, 금연(`SMK-10`) 개근(`streak_days`)·정근(`total_days`)·금연 상담 안내 노출 여부(`show_quit_support`), 안전 제한·잠시 쉼 안내(`status_notice`, `lock_reason_code` — 잠긴 챌린지도 목록에서 빼지 않고 `"지금은 쉬어요 · 미달성으로 치지 않아요"`로 안내 `REQ-CHAL-008`), 그리고 **생활통지표의 「이번 달 몸 상태 적기」(마지막 MRS 기록 후 4주 경과 여부 `mrs_monthly_prompt_due`, MRS 이용 허락 `TBD-032` 전에는 `null`)** 표시 여부를 조회한다(`REQ-CHAL-004`, `REQ-CHAL-006`, `#137`), `started_on` 전 날짜는 기록할 수 없음, `recent_days`는 기준일까지 최근 7일 중 기록한 날만 포함.
  * **금연 상담 안내 계산 (`show_quit_support`, 설계서 v0.3 §5.3)**: 별도 DB 컬럼 없이 `challenge_logs`에서 최근 3일 연속 `is_done == false`("피웠어요") 여부를 서버가 계산해 `SMK-10` 항목에 `show_quit_support: true/false`로 반환한다(타 챌린지는 `null`).
  * **미집계 제외 및 최소 1% 규칙 (`REQ-DASH-005`, `#137`)**: 기록이 하루도 없는 챌린지, 기록이 3일 미만인 `STREAK`, 토·일 시작 적응 주, `PAUSED`·`SAFETY_HOLD` 중인 챌린지는 `achievement_rate: null`(`NO_RECORD`)로 반환하여 `0`(`0%`)과 구분하고 전체 주간 평균(`overall_weekly_rate`) 분모에서도 제외한다. 실적이 `0`보다 크면(예: 150분 목표에 1분 실천) 정수 내림으로 `0%`(`RESTED`)가 되지 않도록 최소 `1%`(`STARTED`)로 올린다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `date` (`YYYY-MM-DD`, 기본 오늘)
* **Response Body (`200 OK`)**:
```json
{
  "reference_date": "2026-12-08",
  "week_start": "2026-12-07",
  "overall_weekly_rate": 68,
  "overall_weekly_result": "ALMOST",
  "mrs_monthly_prompt_due": null,
  "items": [
    {
      "user_challenge_id": 501,
      "challenge_id": 110,
      "code": "DIT-10",
      "category": "DIET",
      "title": "식단 사진 기록",
      "challenge_cycle": "WEEKLY",
      "goal_type": "DAILY_CHECKLIST",
      "status": "ACTIVE",
      "current_level": 1,
      "week_level": 1,
      "target_value": 3.0,
      "actual_value": 1.6,
      "unit": "일",
      "achievement_rate": 53,
      "weekly_result": "STARTED",
      "weekly_recorded_days": 2,
      "weekly_elapsed_days": 2,
      "weekly_fish_count": 1,
      "is_today_closed": true,
      "is_physical": false,
      "verify_method": "PHOTO,BUTTON",
      "included_in_overall_avg": true,
      "status_notice": null,
      "lock_reason_code": null
    },
    {
      "user_challenge_id": 502,
      "challenge_id": 211,
      "code": "ACT-11",
      "category": "ACTIVITY",
      "title": "제자리 걷기",
      "challenge_cycle": "WEEKLY",
      "goal_type": "WEEKLY_TOTAL",
      "status": "ACTIVE",
      "current_level": 1,
      "week_level": 1,
      "target_value": 60.0,
      "actual_value": 50.0,
      "unit": "분",
      "achievement_rate": 83,
      "weekly_result": "ALMOST",
      "weekly_rounds": 20,
      "is_physical": true,
      "verify_method": "CAMERA,TIMER,BUTTON",
      "included_in_overall_avg": true,
      "status_notice": null,
      "lock_reason_code": null
    },
    {
      "user_challenge_id": 505,
      "challenge_id": 310,
      "code": "SMK-10",
      "category": "SMOKING",
      "title": "금연 연속 일수",
      "challenge_cycle": "DAILY",
      "goal_type": "STREAK",
      "status": "ACTIVE",
      "current_level": 1,
      "week_level": 1,
      "target_value": null,
      "actual_value": null,
      "unit": "일",
      "achievement_rate": null,
      "weekly_result": "NO_RECORD",
      "quit_intention": "NO",
      "streak_days": 12,
      "total_days": 40,
      "best_streak_days": 15,
      "today_is_done": true,
      "started_on": "2026-10-25",
      "recent_days": [
        { "log_date": "2026-12-02", "is_done": true },
        { "log_date": "2026-12-03", "is_done": true },
        { "log_date": "2026-12-04", "is_done": true },
        { "log_date": "2026-12-05", "is_done": true },
        { "log_date": "2026-12-06", "is_done": true },
        { "log_date": "2026-12-07", "is_done": true },
        { "log_date": "2026-12-08", "is_done": true }
      ],
      "show_quit_support": false,
      "is_physical": false,
      "verify_method": "BUTTON",
      "included_in_overall_avg": false,
      "status_notice": null,
      "lock_reason_code": null
    }
  ]
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `user_challenges`, `challenge_logs`, `challenge_log_items`, `weekly_challenge_results`, `mrs_logs`, `challenges`, `safety_alerts` · `REQ-CHAL-004`, `REQ-CHAL-006`, `REQ-CHAL-008`, `REQ-DASH-005`, `REQ-LOG-007`, `SR-037`

---

### 34-1. 활성 챌린지 중도 중단 · 잠시 쉬기 · 재개 · 단계 변경 · 교체 · P0
* **Method / Endpoint**: `PATCH /api/v1/challenges/active/{user_challenge_id}`
* **Description**: 진행 중인 활성 챌린지를 중도 중단(`STOP` → `status = ENDED`, `end_reason = USER_STOPPED`), 잠시 쉬기(`PAUSE` → `status = PAUSED`), 다시 시작(`RESUME` → `status = ACTIVE`, 안전 제외 조건 재검증), 목표 단계 변경(`CHANGE_LEVEL` — 새 단계는 다음 주 월요일 `effective_from`부터 적용), 또는 다른 챌린지로 교체(`REPLACE`, `SMK-10`으로 교체 시 `quit_intention` 전달)한다(`REQ-CHAL-008`, `SR-034`, `#137`). **중단·잠시 쉼·변경·비활성화는 미달성으로 처리하지 않으며**, 기존 실천 기록, 모은 구슬 수, 누적 실천 일수(`total_days`)는 그대로 보존한다.
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body (`REPLACE` 예시 — `action`: `STOP` | `PAUSE` | `RESUME` | `CHANGE_LEVEL` | `REPLACE`)**:
```json
{
  "action": "REPLACE",
  "new_challenge_id": 213,
  "new_level": 1,
  "quit_intention": null
}
```
* **Response Body (`200 OK`)**:
```json
{
  "previous_user_challenge_id": 502,
  "status": "ENDED",
  "end_reason": "USER_STOPPED",
  "current_level": 1,
  "effective_from": null,
  "notice": null,
  "new_assigned_item": {
    "user_challenge_id": 508,
    "challenge_id": 213,
    "code": "ACT-13",
    "title": "앉아서 팔 들기",
    "challenge_cycle": "WEEKLY",
    "goal_type": "WEEKLY_DAYS",
    "started_on": "2026-12-08",
    "status": "ACTIVE",
    "current_level": 1,
    "adjusted_target_value": 3,
    "quit_intention": null
  },
  "updated_at": "2026-12-08T14:00:00+09:00"
}
```
* **Status Code**: `200 OK` / `400 Bad Request` (`SAFETY_EXCLUDED`, `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `user_challenges`, `challenges`, `safety_alerts` · `REQ-CHAL-008`, `SR-003`, `SR-020~021`, `SR-034`, `SR-035`

---

### 35-0. 지난주 주간 결과 및 다음 주 단계 조정 제안 목록 조회 · P0/P1
* **Method / Endpoint**: `GET /api/v1/challenges/weekly-transition`
* **Description**: 직전 주(평가 완료 주 `evaluated_week_start`)의 챌린지별 주간 결과(4단계 도장 `ACHIEVED`·`ALMOST`·`STARTED`·`RESTED` 및 `NO_RECORD`, 성적 등급 미사용 `SR-034`)와 다음 주 월요일(`effective_from_monday`)부터 적용 가능한 단계 조정 제안(`LEVEL_UP`·`LEVEL_DOWN`·`SWITCH`·`MAINTAIN`) 및 최근 주간 이력을 조회한다(`REQ-CHAL-002`, `REQ-GAME-002`, `#137`, `#138`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "evaluated_week_start": "2026-11-30",
  "effective_from_monday": "2026-12-14",
  "items": [
    {
      "suggestion_id": null,
      "user_challenge_id": 502,
      "code": "ACT-11",
      "title": "제자리 걷기",
      "current_level": 1,
      "suggestion_type": "LEVEL_UP",
      "suggested_level": 2,
      "message": "2주 연속 목표를 달성했어요. 다음 주부터 2단계(주 100분)로 올려 볼까요?",
      "recent_weeks": [
        {
          "week_start": "2026-11-30",
          "level": 1,
          "target_value": 60.0,
          "actual_value": 65.0,
          "achievement_rate": 100,
          "result": "ACHIEVED",
          "stamp_label": "참 잘했어요",
          "message": "이번 주 목표를 달성했어요."
        }
      ]
    }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `user_challenges`, `weekly_challenge_results`, `level_suggestions`(후속) · `REQ-CHAL-002`, `REQ-GAME-002`, `SR-034`

---

### 35. 주간 결과 기반 다음 주 단계 변경·유지·교체 제안 응답 · P0/P1
* **Method / Endpoint**: `POST /api/v1/challenges/weekly-transition`
* **Description**: `35-0번`에서 조회한 단계 조정 제안에 대해 사용자의 수락(`ACCEPTED`) 또는 거절(`DECLINED`) 응답을 반영한다(`REQ-CHAL-002`, `#137`). 수락한 새 단계는 다음 주 월요일(`effective_from_monday`)부터 적용되며, 운동 제한 사용자에게는 집 운동을 최대 2단계까지만 제안한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "decisions": [
    { "suggestion_id": null, "user_challenge_id": 502, "status": "ACCEPTED", "suggestion_type": "LEVEL_UP" },
    { "suggestion_id": null, "user_challenge_id": 501, "status": "DECLINED", "suggestion_type": "MAINTAIN" }
  ]
}
```
* **Response Body (`200 OK`)**: `{ "processed_count": 2, "accepted_count": 1, "effective_from_monday": "2026-12-14" }`
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `user_challenges`, `level_suggestions`(후속), `weekly_challenge_results` · `REQ-CHAL-002`, `REQ-GAME-002`

---

### 35-1. 운동 기록 종목 마스터 목록 조회 · P0
* **Method / Endpoint**: `GET /api/v1/exercise-types`
* **Description**: `exercise_types` 테이블에 등록된 활성 운동 종목 목록(집 운동 3종, 일상 운동 15종 및 직접 입력용 **`기타` `exercise_type_id = 19`** 총 19종 `#137`)을 조회한다. 종목 선택 시 분류(`exercise_class`), 기본 체감 강도(`default_intensity`), 좌식 허용 여부(`is_seated`)를 제공한다(`#114`에 따라 실외·식후 구분 필드는 제외). `기타`(`id = 19`) 종목을 선택해 기록(`36번`)할 때는 사용자가 종목명(`custom_name`, 최대 30자)과 체감 강도(`intensity`)를 직접 입력해야 한다. `exercise_type_id = 12`는 화면에서는 `"의자에 앉았다 일어나기"`로 바꿔 보여 줌(서버 DB 기본값: `"스쿼트"`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "items": [
    { "exercise_type_id": 11, "name": "제자리 걷기", "exercise_class": "AEROBIC", "default_intensity": "LIGHT", "is_seated": false },
    { "exercise_type_id": 12, "name": "스쿼트", "exercise_class": "STRENGTH", "default_intensity": "MODERATE", "is_seated": false },
    { "exercise_type_id": 13, "name": "앉아서 하는 운동", "exercise_class": "STRENGTH", "default_intensity": "LIGHT", "is_seated": true },
    { "exercise_type_id": 1, "name": "빠르게 걷기", "exercise_class": "AEROBIC", "default_intensity": "MODERATE", "is_seated": false },
    { "exercise_type_id": 19, "name": "기타", "exercise_class": "AEROBIC", "default_intensity": "LIGHT", "is_seated": false }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `exercise_types` · `REQ-LOG-001`, `IN-062`

---

### 36. 챌린지 실천 및 운동 세션 기록 (휴대폰 움직임 센서 게임 판 수 `rounds` · 직접 입력 · 금연 출석 통합) · P0
* **Method / Endpoint**: `POST /api/v1/activity-logs`
* **Description**: 당일 또는 전날(수정 허용 기간)의 ① **집 운동 휴대폰 움직임 센서 게임 세션 완료(`source = "TIMER"`, `rounds` 판 수 필수)**, ② **일상 운동 직접 입력(`source = "MANUAL"`, 종목·시간·체감 강도 중심 `IN-062`, `#114`; `기타` 종목 `exercise_type_id = 19` 선택 시 `custom_name` 필수 `#137`)**, 또는 ③ **금연 출석부(`SMK-10`) 실천 여부(`is_done`: `true` 피우지 않았어요 / `false` 피웠어요)**를 기록하고 챌린지 실적·연속 일수·구슬 보상을 갱신한다(`REQ-LOG-001`, `REQ-CHAL-004~006`). 실외 여부·낮 시간 여부·식후 여부는 수집하지 않는다(`#114`).
  * **휴대폰 움직임 센서 게임(`source = "TIMER"`) 온디바이스 원칙 및 1분 한 판 규칙 (`REQ-CHAL-005`)**:
    1. 휴대폰 움직임 센서 데이터는 기기(온디바이스)에서만 처리하고 서버로 전송·저장하지 않는다(`SR-039`). 서버에는 「그만하기」 종료 시 1분을 채운 판 수(`rounds >= 1`), 실제 동작 시간(`minutes = rounds × 1` 고정, 판 사이 휴식 제외), 사용자가 확인한 체감 강도(`intensity`), 선택 입력 횟수(`reps`), 통증·응급 여부만 전송한다(센서 측정 횟수는 달성률·구슬 판정 미사용 `REQ-GAME-004`).
    2. 당일 누적 집 운동 시간이 60분을 넘으면 차단하지 않되 `coaching_notice`에 `"오늘 많이 움직였어요. 쉬어 가도 좋아요"`를 1회 반환한다.
    3. **응급 의심 증상 최우선 (`SR-033`, `SR-035`)**: `has_emergency_symptom: true`이면 **1분 미완료(`rounds` 미충족) 또는 기록값 검증 실패(`400`) 여부와 관계없이** 즉시 `safety_alert`(`alert_type = "EMERGENCY_119"`, `MSG-021`)를 최우선 반환하고 신체활동(`is_physical`) 챌린지를 `SAFETY_HOLD`로 전환하며 모든 독려를 중단한다.
  * **챌린지 실적 합산 및 유리구슬 지급 구분 (`TBD-013`, `#101`, `REQ-GAME-005`)**:
    1. **`ACT-11` 제자리 걷기 (`WEEKLY_TOTAL`)**: `ACT-11` 게임 판 시간(`TIMER`, `rounds × 1분`) + 직접 입력(`MANUAL`) 중 분류 **유산소(`AEROBIC`)**이면서 `minutes >= 10`인 기록을 체감 강도와 무관하게 시간 그대로 1배 합산한다(`10분 미만` 직접 입력 기록도 삭제하지 않고 운동 기록으로 보존). **근력(`STRENGTH`) 운동 시간은 강도와 무관하게 `ACT-11` 및 중강도 이상 유산소 운동 시간 집계에서 제외**하고 주간 근력 운동 일수(주 2일 기준)로 별도 집계한다.
    2. **`ACT-12` 스쿼트(화면 표시: 의자에 앉았다 일어나기) / `ACT-13` 앉아서 팔 들기 (`WEEKLY_DAYS`)**: 해당 게임 `1판 이상` 완료 시 당일 실천 인정. 게임을 안 할 때 직접 입력(`MANUAL`)에서 각각 근력(`STRENGTH`) 10분 이상 / `앉아서 하는 운동` 종목 10분 이상 기록 시 당일 실천 인정.
    3. **유리구슬 보상**: `source == "TIMER"`로 1분을 채운 판(`rounds`)마다 1개씩 지급하며, **하루 상한 = 현재 `ACT-11` 단계 주간 목표 ÷ 5일**(1단계 12개 · 2단계 20개 · 3단계 30개, `ACT-11` 미진행 시 12개; 상한 도달 후에도 운동 기록은 정상 저장되고 구슬만 멈춤). 직접 입력(`MANUAL`)은 챌린지 달성에만 반영하고 구슬은 미지급한다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body 예시 1 (집 운동 휴대폰 움직임 센서 게임 `ACT-11` 3판 완료 후 「그만하기」 기록)**:
```json
{
  "log_date": "2026-12-08",
  "source": "TIMER",
  "user_challenge_id": 502,
  "exercise_type_id": 11,
  "custom_name": null,
  "rounds": 3,
  "minutes": 3,
  "intensity": "LIGHT",
  "sets": null,
  "reps": null,
  "is_done": null,
  "has_exercise_discomfort": false,
  "has_emergency_symptom": false
}
```
* **Request Body 예시 2 (일상 운동 직접 입력 `MANUAL` — 종목·시간·체감 강도)**:
```json
{
  "log_date": "2026-12-08",
  "source": "MANUAL",
  "user_challenge_id": null,
  "exercise_type_id": 1,
  "custom_name": null,
  "rounds": null,
  "minutes": 30,
  "intensity": "MODERATE",
  "sets": null,
  "reps": null,
  "is_done": null,
  "has_exercise_discomfort": false,
  "has_emergency_symptom": false
}
```
* **Request Body 예시 3 (금연 출석부 `SMK-10` — "피우지 않았어요" 출석 도장 기록)**:
```json
{
  "log_date": "2026-12-08",
  "source": null,
  "user_challenge_id": 505,
  "exercise_type_id": null,
  "is_done": true,
  "has_emergency_symptom": false
}
```
* **Response Body (`201 Created` — 예시 1 휴대폰 움직임 센서 게임 3판 완료 응답)**:
```json
{
  "log_id": 901,
  "log_type": "EXERCISE",
  "log_date": "2026-12-08",
  "source": "TIMER",
  "rounds": 3,
  "minutes": 3,
  "weekly_total_added_minutes": 3,
  "moderate_plus_aerobic_added_minutes": 0,
  "marbles_earned": {
    "marble_type": "GLASS",
    "earned_count": 3,
    "today_glass_count": 5,
    "today_glass_limit": 12
  },
  "updated_challenges": [
    {
      "user_challenge_id": 502,
      "code": "ACT-11",
      "actual_value": 53.0,
      "target_value": 60.0,
      "achievement_rate": 88,
      "is_completed": false
    }
  ],
  "coaching_notice": null,
  "safety_alert": null,
  "created_at": "2026-12-08T13:30:00+09:00"
}
```
* **Status Code**: `201 Created` / `400 Bad Request` (당일·전날 외 `log_date`, `TIMER`에서 `rounds` 누락 또는 `minutes != rounds`, `MANUAL`에서 `rounds` 전달, `exercise_type_id = 19`[`기타`]인데 `custom_name` 누락, 운동 제한·혈압 안전 제한 중인 사용자의 `TIMER` 게임 시도 등 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `user_challenges`, `weekly_challenge_results`, `safety_alerts` · `REQ-LOG-001`, `IN-062`, `REQ-CHAL-004~006`, `REQ-GAME-005`, `REQ-GAME-003~004`, `SR-020`, `SR-033~035`

---

### 36-1. 식단 일일 식사 확인(`DIT-01~06`) 체크 상태 임시 저장 · P1
* **Method / Endpoint**: `PUT /api/v1/challenges/active/{user_challenge_id}/checklist-items`
* **Description**: `DIT-10`(양은 도시락 · 가정통신문 + 일일 식사 확인 표) 화면에서 당일·전날의 확인 항목(`DIT-01~06`) 중 사용자가 눌러 선택한 `KEPT` 항목을 `challenge_log_items`에 저장한다. **결재란 「오늘 확인 마치기」(`36-2번`) 도장을 찍기 전에는 확인 전 상태(`checklist_closed_at == null`)로 두며, 식단 사진 AI 인식에서 넘어온 체크 제안(`was_suggested: true`)만으로 달성을 자동 확정하지 않는다(`REQ-FOOD-003`).** 주간 생선 횟수(`weekly_fish_count`)는 하루 달성률에 넣지 않는 값이라, 도장을 찍기 전이라도 `DIT-05`를 누른 날을 바로 센다.
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body**:
```json
{
  "log_date": "2026-12-08",
  "kept_item_codes": ["DIT-01", "DIT-03", "DIT-05"],
  "suggested_item_codes": ["DIT-03", "DIT-05"]
}
```
* **Response Body (`200 OK`)**:
```json
{
  "user_challenge_id": 501,
  "log_date": "2026-12-08",
  "checklist_closed_at": null,
  "items": [
    { "item_code": "DIT-01", "result": "KEPT", "was_suggested": false },
    { "item_code": "DIT-03", "result": "KEPT", "was_suggested": true },
    { "item_code": "DIT-05", "result": "KEPT", "was_suggested": true }
  ]
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `challenge_logs`, `challenge_log_items` · `REQ-CHAL-004`, `REQ-FOOD-003`, `SR-003`, `TBD-013`, `TBD-036`

---

### 36-2. 식단 확인 「오늘 확인 마치기」 (양은 도시락 확정) · P1
* **Method / Endpoint**: `POST /api/v1/challenges/active/{user_challenge_id}/checklist/close`
* **Description**: 「오늘 확인 마치기」 버튼을 눌러 `challenge_logs.checklist_closed_at`을 기록하고 하루 확인을 확정한다(확인을 마쳐도 채운 칸이 보이도록 뚜껑은 닫지 않음). 체크하지 않은 항목은 `NOT_KEPT`로 채워 하루 달성률(`DIT-01·02·03·04·06` 5개 기준; `DIT-05` 등푸른 생선은 하루 1회까지 주간 횟수로만 집계)을 산출하며, 지킨 항목 수와 관계없이 **초록 사이다 구슬 1개**를 지급한다. **확인을 마치지 않은 날(`checklist_closed_at == null`)은 그날 전체를 미기록으로 처리하며 `0%`로 보지 않는다.**
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `user_challenge_id` (bigint)
* **Request Body**: `{ "log_date": "2026-12-08" }`
* **Response Body (`200 OK`)**:
```json
{
  "user_challenge_id": 501,
  "log_date": "2026-12-08",
  "checklist_closed_at": "2026-12-08T21:00:00+09:00",
  "kept_count": 2,
  "evaluated_item_total": 5,
  "daily_achievement_rate": 40,
  "weekly_fish_count": 1,
  "marble_earned": {
    "marble_type": "CIDER_GREEN",
    "earned_count": 1
  },
  "items": [
    { "item_code": "DIT-01", "result": "KEPT", "was_suggested": false },
    { "item_code": "DIT-02", "result": "NOT_KEPT", "was_suggested": false },
    { "item_code": "DIT-03", "result": "KEPT", "was_suggested": true },
    { "item_code": "DIT-04", "result": "NOT_KEPT", "was_suggested": false },
    { "item_code": "DIT-05", "result": "KEPT", "was_suggested": true },
    { "item_code": "DIT-06", "result": "NOT_KEPT", "was_suggested": false }
  ]
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `challenge_logs`, `challenge_log_items`, `weekly_challenge_results` · `REQ-CHAL-004`, `REQ-FOOD-003`, `REQ-GAME-004`, `SR-003`, `TBD-013`, `TBD-036`

---

### 36-3. 날짜별 식단 확인(양은 도시락 그림 렌더링용) 기록 조회 · P1
* **Method / Endpoint**: `GET /api/v1/challenges/active/{user_challenge_id}/checklist`
* **Description**: 식단 사진 앨범을 두지 않고 사진을 인식·확인 즉시 삭제함에 따라, 오늘 또는 지난 날짜의 **양은 도시락 그림**과 그날 확인한 끼니별 음식명(`meal_logs`·`meal_items`)을 별도 이미지 저장 없이 `challenge_log_items` 기록만으로 프론트엔드에서 다시 그릴 수 있도록 조회한다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter**: Path `user_challenge_id` (bigint) · Query `date` (`YYYY-MM-DD`, 필수)
* **Response Body (`200 OK`)**:
```json
{
  "user_challenge_id": 501,
  "log_date": "2026-12-08",
  "is_closed": true,
  "checklist_closed_at": "2026-12-08T21:00:00+09:00",
  "daily_achievement_rate": 60,
  "weekly_fish_count": 1,
  "items": [
    { "item_code": "DIT-01", "result": "KEPT" },
    { "item_code": "DIT-02", "result": "NOT_KEPT" },
    { "item_code": "DIT-03", "result": "KEPT" },
    { "item_code": "DIT-04", "result": "KEPT" },
    { "item_code": "DIT-05", "result": "KEPT" },
    { "item_code": "DIT-06", "result": "NOT_KEPT" }
  ],
  "confirmed_meals": [
    { "meal_type": "BREAKFAST", "food_names": ["잡곡밥"] },
    { "meal_type": "LUNCH", "food_names": ["시금치나물"] },
    { "meal_type": "DINNER", "food_names": ["고등어구이"] }
  ]
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `challenge_logs`, `challenge_log_items`, `meal_logs`, `meal_items` · `REQ-CHAL-004`, `REQ-FOOD-002~003`, `SR-003`, `SR-037`, `SR-039`

---

### 37. 생활습관·운동 실천 기록 수정 · P0
* **Method / Endpoint**: `PATCH /api/v1/activity-logs/{log_id}`
* **Description**: 수정 허용 기간(당일·전날) 안에 본인이 입력한 운동 기록(`log_type=EXERCISE`: `minutes`, `intensity`, `sets`, `reps`, `custom_name`) 또는 챌린지 출석 기록(`log_type=CHALLENGE`: 금연 `is_done`)을 수정하고 주간 달성률·연속 일수·구슬 수를 재계산하며, **수정 메타데이터(`changed_fields`, 이전 수치 미보존)를 `record_change_logs`(`changed_at + 30일` 만료 파기)에 기록**한다(`REQ-LOG-001`, `REQ-LOG-005`, `#137`).
  * **`TIMER` 기록 시간 수정 불가 (`REQ-CHAL-005`, `#99`)**: `source == "TIMER"`(휴대폰 움직임 센서 게임) 기록은 `rounds`와 `minutes`(= `rounds × 1분`)를 수정할 수 없으며, **체감 강도(`intensity`)와 선택 횟수(`reps`)만 수정 가능**하다. 직접 입력(`MANUAL`)은 `minutes`, `intensity`, `sets`, `reps`, `custom_name`을 수정할 수 있다.
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**:
  * Path `log_id` (bigint)
  * Query `log_type` (`EXERCISE` | `CHALLENGE`, 선택, 기본 `EXERCISE` — `exercise_logs`와 `challenge_logs`의 ID 공간을 구분 `#137`)
* **Request Body (`MANUAL` 운동 기록 수정 예시)**:
```json
{
  "minutes": 30,
  "intensity": "MODERATE",
  "sets": 3,
  "reps": 15
}
```
* **Response Body (`200 OK`)**: 갱신된 실천·운동 기록 및 `updated_challenges` 배열 반환
* **Status Code**: `200 OK` / `400 Bad Request` (당일·전날 경과 수정 시도, 또는 `TIMER` 기록의 `minutes`·`rounds` 변경 시도 `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `record_change_logs`, `user_challenges`, `weekly_challenge_results` · `REQ-LOG-001`, `REQ-LOG-005`, `REQ-CHAL-005`, `SR-003`, `SR-037`, `TBD-013`

---

### 37-1. 생활습관·운동 실천 기록 삭제 · P0
* **Method / Endpoint**: `DELETE /api/v1/activity-logs/{log_id}`
* **Description**: 본인이 작성한 운동 기록(`log_type=EXERCISE`) 또는 금연 출석 기록(`log_type=CHALLENGE`) 1건을 삭제하고 **`record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기)**를 기록한 뒤 주간 달성률, 연속·누적 일수 및 당일·전날 구슬 수를 재계산한다(`REQ-LOG-001`, `REQ-LOG-005`, `SR-037`, `#137`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter**:
  * Path `log_id` (bigint)
  * Query `log_type` (`EXERCISE` | `CHALLENGE`, 선택, 기본 `EXERCISE`)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `record_change_logs`, `user_challenges`, `weekly_challenge_results` · `REQ-LOG-001`, `REQ-LOG-005`, `SR-003`, `SR-037`

---

### 38. 폐경 관련 증상 MRS 11문항 기록 · P1
* **Method / Endpoint**: `POST /api/v1/symptom-logs`
* **Description**: `mrs_logs`(`#144` 테이블 생성 완료) 기준에 맞춰 폐경 증상 평가(MRS) 11문항(`mrs_01` ~ `mrs_11`, 각 `0~4`점 또는 `null` 미응답 — 미응답을 `0`점으로 대치 금지)을 기록한다(`REQ-LOG-007`, `IN-066`). 11문항 모두 응답(`is_complete: true`)한 경우에만 총점(`total_score`, `0~44`)을 계산하며, `mrs_02`(심장 불편감) `1점 이상` 응답 시 심장 불편감 안전 안내를 함께 제공한다. MRS 점수는 폐경 단계 판정·AI 예측 모델·주간 달성률·단계 조정·구슬 보상에 일절 사용하지 않는다(`REQ-GAME-004`). *(MRS 한국어판 이용 허락 `TBD-032` 해결 및 서비스 연결 전까지 현재 서버는 `501 NOT_IMPLEMENTED` 반환 `#137`, `#144`.)*
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "recorded_at": "2026-12-08T20:00:00+09:00",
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
  "recorded_at": "2026-12-08T20:00:00+09:00",
  "is_complete": true,
  "total_score": 13,
  "common_notice": "본 설문은 갱년기 증상의 정도를 확인하기 위한 자가평가 도구이며, 의학적 진단을 대신하지 않습니다. 증상이 지속되거나 악화되는 경우, 또는 일상생활에 불편을 겪는 경우 의료진과 상담하시기 바랍니다.",
  "heart_discomfort_note": "두근거림이나 심장 불편감은 갱년기 호르몬 변화와 관련될 수 있으나, 다른 질환에 의해서도 발생할 수 있습니다. 증상을 단순한 갱년기 현상으로 단정하지 마시기 바랍니다. 갑작스러운 흉통, 심한 호흡곤란, 실신 등 응급상황이 의심되는 증상이 있다면 즉시 119에 도움을 요청하시기 바랍니다.",
  "created_at": "2026-12-08T20:00:05+09:00"
}
```
* **Status Code**: `201 Created` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `501 Not Implemented` (`NOT_IMPLEMENTED` — 이용 허락 `TBD-032` 확인 전 비활성화)
* **관련 테이블 · 요구사항**: `mrs_logs`, `safety_alerts` · `REQ-LOG-007`, `IN-066`, `SR-024`, `SR-035`, `TBD-032`

---

### 39. 폐경 관련 증상 MRS 11문항 기록 내역 조회 · P1
* **Method / Endpoint**: `GET /api/v1/symptom-logs`
* **Description**: 기간별 MRS 11문항 증상 기록(`mrs_logs`) 목록을 조회한다. 점수 변화를 챌린지 효과로 해석하는 문구는 제공하지 않으며, 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 기록 열람 권리 행사로 조회할 수 있다(`SR-037`). *(이용 허락 `TBD-032` 확인 및 서비스 연결 전까지 `501 NOT_IMPLEMENTED` 반환 `#137`, `#144`.)*
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `14`)
* **Response Body (`200 OK`)**: `items[]` (`mrs_log_id`, `recorded_at`, `mrs_01`~`mrs_11`, `is_complete`, `total_score`, `created_at`), `total`, `page`, `size` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `501 Not Implemented` (`NOT_IMPLEMENTED`)
* **관련 테이블 · 요구사항**: `mrs_logs` · `REQ-LOG-007`, `IN-066`, `SR-003`, `SR-037`, `TBD-032`

---

### 40. 현재 지질강하제 복용 여부 조회 · P0 (최소 범위)
* **Method / Endpoint**: `GET /api/v1/medication-status`
* **Description**: 사용자의 현재 지질강하제 복용 여부(`questionnaires.lipid_lowering_med`, `IN-027`: `YES` / `NO` / `UNKNOWN`)를 조회한다(`REQ-LOG-008`). 별도의 기간별 복용 변경 이력(`IN-068`, `medication_status_logs` 삭제) 및 약물명·용량·처방전 상세 이력(`IN-069`)은 수집·제공하지 않는다(`SR-043`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "lipid_lowering_med": "NO",
  "updated_at": "2026-12-08T14:10:00+09:00",
  "disclaimer": "처방약·호르몬제·영양제의 복용 시작, 중단 또는 용량 변경은 반드시 담당 의료진과 상의하세요."
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (초기 건강 평가 미완료)
* **관련 테이블 · 요구사항**: `questionnaires` · `REQ-LOG-008`, `IN-027`, `SR-003`, `SR-037`, `SR-043`

---

### 41. 현재 지질강하제 복용 여부 갱신 · P0 (최소 범위)
* **Method / Endpoint**: `PATCH /api/v1/medication-status`
* **Description**: 사용자의 현재 지질강하제 복용 여부(`questionnaires.lipid_lowering_med`, `IN-027`: `YES` / `NO` / `UNKNOWN`)를 갱신하고, 통합 모델(`UNIFIED`, `DR-030`) 적용 조건을 자동 재판정(`trigger_type = PROFILE_UPDATE`, `REQ-PRED-005`)한다. 갱신 결과 `branch == "B"`가 되면 최신 입력 기준으로 예측·SHAP을 새 이력으로 재산출한다(`REQ-DASH-004`). 복용 여부는 챌린지 달성률 및 구슬 보상에 일절 반영하지 않는다(`REQ-GAME-004`, `SR-026`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "lipid_lowering_med": "YES"
}
```
* **Response Body (`200 OK`)**:
```json
{
  "lipid_lowering_med": "YES",
  "branch_recheck_triggered": true,
  "determination": {
    "status": "DONE",
    "branch": "C",
    "applied_model": null,
    "reason_codes": ["EXISTING_HIGH_LDL"]
  },
  "disclaimer": "처방약·호르몬제·영양제의 복용 시작, 중단 또는 용량 변경은 반드시 담당 의료진과 상의하세요.",
  "updated_at": "2026-12-08T16:00:00+09:00"
}
```
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `questionnaires`, `model_determinations`, `determination_reasons`, `risk_predictions` · `REQ-LOG-008`, `IN-027`, `REQ-PRED-005`, `REQ-DASH-004`, `SR-026`, `SR-043`

---

### 43. 연속 실천 기록(Streak) 및 주간 생활통지표 요약 조회 · P1
* **Method / Endpoint**: `GET /api/v1/gamification/summary`
* **Description**: 서비스 전체 연속 달성 주수(`user_streaks.current_weeks`, `best_weeks` — 전체 주간 달성률 60% 이상 주 연속 횟수, MVP는 연속 주 표시 우선 `REQ-GAME-001`)와 이번 주 생활통지표 판정 현황(`Weekly_result` 도장 및 누적 모은 구슬 수, `REQ-GAME-002`)을 조회한다. (`earned_king_marbles`는 배지 기능 미구현으로 현재 빈 배열 `[]`을 반환한다.)
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "challenge_streak": {
    "current_weeks": 4,
    "best_weeks": 5,
    "current_days": 4,
    "best_days": 12
  },
  "current_week_report_card": {
    "week_start": "2026-12-07",
    "overall_rate": 68,
    "result": "ALMOST",
    "stamp_label": "잘했어요",
    "continuous_week_threshold": 60,
    "is_threshold_met": true
  },
  "total_collected_marbles": 48,
  "earned_king_marbles": []
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `user_streaks`, `weekly_summaries`, `exercise_logs`, `challenge_logs` · `REQ-GAME-001~004`, `REQ-CHAL-006`, `SR-034`, `SR-037`

---

### 43-1. 구슬 주머니 조회 (일별 획득 구슬 수 및 누적 구슬 집계) · P0/P1 (챌린지 v0.3 신설)
* **Method / Endpoint**: `GET /api/v1/marbles`
* **Description**: MVP에서는 별도 테이블을 두지 않고 기존 실천 기록(`exercise_logs`, `challenge_logs`, `user_challenges`)에서 실시간 계산하여 구슬 현황(유리구슬·초록 사이다 구슬·호박색 구슬 **누적 획득 구슬 수** `by_type`, 기간 내 일별 구슬 획득 내역, 당일 유리구슬 상한 현황)을 반환한다. **본 API가 반환하는 `total_collected_marbles`와 `by_type` 각 개수는 모두 누적 획득 구슬(줄지 않음)이며, 화면의 구슬 주머니(`#181`)는 이 누적 획득 구슬에서 구슬치기에 사용한 구슬(현재 브라우저 `localStorage` 계정별 저장)을 뺀 `사용 가능 구슬`을 표시하므로 API 응답 숫자와 화면 주머니 숫자가 다를 수 있다(사용 가능 구슬의 서버 저장·조회는 P2 확장 대상 `REQ-GAME-005`).** 구슬은 돈·경품으로 교환하지 않는 기념 표시이며, 누적 획득 구슬 수는 구슬치기 추가 던지기에 쓰거나 쉬어 간 날이 있어도 줄어들지 않는다(단, 당일·전날 수정 허용 기간 내 기록 삭제·취소 시 해당 구슬 차감). `by_type.king_marbles_p2`(왕구슬)는 일반 구슬과 따로 세며 `total_collected_marbles` 합계에 포함하지 않는다(`REQ-GAME-005`).
  * **구슬 종류별 산정 규칙 (`REQ-GAME-005`, `REQ-GAME-003~004`)**:
    1. **유리구슬 (`GLASS`)**: 그날 집 운동 휴대폰 움직임 센서 게임(`exercise_logs.source == "TIMER"`, `ACT-11~13`)의 1분을 채운 판 수(`rounds`) 합계. **하루 상한 = 현재 `ACT-11` 단계 주간 목표 ÷ 5일**(1단계 12개 · 2단계 20개 · 3단계 30개, `ACT-11` 미참여 시 12개). 운동 기록 직접 입력(`MANUAL`)은 구슬 미지급.
    2. **초록 사이다 구슬 (`CIDER_GREEN`)**: 식단(`DIT-10`) 「오늘 확인 마치기」(`challenge_logs.checklist_closed_at != null`)를 완료한 날 하루 1개(지킨 항목 수 무관).
    3. **호박색 구슬 (`AMBER`)**: 금연(`SMK-10`) 개근(연속 일수) `5·10·15…`일째마다 1개 + 정근(누적 일수) `100·200·300…`일째마다 1개(같은 날 둘 다 해당 시 2개; 재흡연으로 개근이 0이 되어도 기존 구슬 유지).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택, 기본 최근 7일 시작일), `to_date` (`YYYY-MM-DD`, 선택, 기본 오늘)
* **Response Body (`200 OK`)**:
```json
{
  "total_collected_marbles": 48,
  "by_type": {
    "glass": 34,
    "cider_green": 12,
    "amber": 2,
    "king_marbles_p2": 0
  },
  "today_glass_status": {
    "date": "2026-12-08",
    "earned_today": 5,
    "daily_limit": 12
  },
  "daily_history": [
    { "date": "2026-12-08", "total_count": 6, "glass": 5, "cider_green": 1, "amber": 0 },
    { "date": "2026-12-07", "total_count": 4, "glass": 3, "cider_green": 1, "amber": 0 }
  ],
  "notice": "모은 구슬은 실천을 기념하는 표시이며 금전이나 경품으로 교환되지 않습니다."
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `exercise_logs`, `challenge_logs`, `user_challenges` · `REQ-GAME-005`, `REQ-GAME-003~006`, `SR-034`, `SR-037`
* **비고 (P2 구슬치기 게임 규칙 확정 — `REQ-GAME-005~006`, `TBD-016`, `#154`, `#160`, `#167`, `#175`, `#181`)**:
  * **대결 방식 및 한 판 승부 (`#175`)**: 챌린지 탭의 구슬치기(`MarbleGame.tsx`)는 흙바닥 동그라미 안 구슬을 내 구슬을 끌었다 놓아 밖으로 쳐내는 컴퓨터 번갈아 쏘기 게임이다(친구 구슬 걸기·따먹기 없음). 나와 컴퓨터가 쳐서 **동그라미 안 구슬이 모두 밖으로 나가면 한 판**이 끝나며(점수 `0:0` 초기화 및 동그라미 새로 채움, 진행 중인 판은 저장 후 이어하기), 그 판에서 **컴퓨터보다 많이 내보내 이기면 보너스 구슬(승리구슬) 1개**를 얻어 한 번 더 던질 수 있다.
  * **던지는 순서 및 공정성 (`REQ-GAME-004`, `#175`)**: **`무료 던지기(하루 3번·주 21번, 흰 구슬)` → `보너스 구슬(승리구슬)` → `사용 가능 구슬(= 누적 획득 구슬 − 추가 던지기에 쓴 구슬, 1개로 1번)`** 순서로 소진한다. 보너스 구슬(승리구슬)은 게임 내 보너스 던지기 횟수일 뿐 **누적 획득 구슬·사용 가능 구슬 수에 포함하지 않으며**, 추가 던지기·보너스 구슬을 써도 누적 획득 구슬 수는 줄지 않는다. 모든 구슬 종류(흰·보너스·유리·사이다·호박색)는 색·겉모양만 다르고 크기·무게 물리 효과는 동일하다.
  * **순위 기준 및 저장소**: 순위는 **무료 던지기로 동그라미 밖으로 보낸 구슬 수 합계**(주간 월요일 0시·월간 1일 0시 KST 초기화)로만 매기며 **보너스 구슬(승리구슬) 및 사용 가능 구슬로 던진 결과는 모두 순위에서 제외**한다. 서로 수락한 친구 안에서만(공개 선택) 주간 `"이번 주 구슬 왕"`·월간 왕구슬/상장(앱 내 보상만)을 부여한다. 사용 가능 구슬·보너스 구슬·던지기 기록의 서버 API 신설(P2) 전까지 현재 프로토타입은 단말(`localStorage`)에 계정별로 분리 저장한다.

---

### 📋 04 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
| :--- | :--- | :--- | :--- |
| 1 | 챌린지 v0.3 범위 · 운동 기록 단순화(`#114`, `기타` 종목 `#137`) · 복약 상태 단순화(`IN-068` 폐기) · 금연 의향 이동(`#112`, `#117`) | `TBD-011~012`, `REQ-CHAL-002`, `REQ-CHAL-006`, `REQ-LOG-001`, `REQ-LOG-008` | MVP 3개 영역 5종, 동시 진행 제한 없음, `PAUSE`·`RESUME` 액션 및 `log_type` 구분(`#137`), `기타`(`id=19`) 종목 `custom_name` 필수, `questionnaires.lipid_lowering_med` 갱신 및 `SMK-10` 전용 필드 반영 완료 |
| 2 | 근력 운동 시간 집계 분리 · 최소 1% 달성률 · 유리구슬 일일 상한 | `TBD-013`, `REQ-GAME-005`, `#101`, `#137` | 근력 운동 시간의 유산소 집계 제외, 실적 `> 0` 시 최소 `1%`(`STARTED`) 처리 및 유리구슬 일일 상한(`ACT-11 목표 ÷ 5일`, `MANUAL` 미지급) 반영 완료 |
| 3 | P2 신규 챌린지(`ACT-14·15`) 및 P2 구슬치기(`#154`·`#175` 방식)·사용 가능 구슬 서버 API | 설계서 §5.2, §6.6, `TBD-016`, `REQ-GAME-005~006`, `#154`, `#160`, `#167`, `#175`, `#181` | 구슬치기 방식(동그라미 밖 쳐내기, 한 판 승리 시 보너스/승리구슬 +1, `무료 3번 → 보너스/승리구슬 → 사용 가능 구슬` 순서, 무료 던지기만 순위 집계) 반영 완료. 사용 가능 구슬 차감·던지기 기록·친구 상호 수락 서버 API는 P2 확장 시 추가 |
| 4 | `user_categories`·`mrs_logs` 서비스 연결 및 MRS 한국어판 이용 허락 | `TBD-032`, `REQ-CHAL-001`, `REQ-LOG-007`, `#144` | `#144`로 DB 테이블 생성 및 `#146` 탈퇴 파기 대상 반영 완료. `30·31번` 서비스 구현 및 공개 배포 전 ZEG Berlin 한국어판 이용 허락 확인 후 `38·39번` 활성화 |
<!-- 04 END -->