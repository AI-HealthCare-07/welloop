# WELLOOP API 명세서 v0.2 — 영역 05 (LLM 건강 코칭·상담 리포트·식단 분석·안전 안내)

<!-- 05 START · LLM 코칭·리포트·식단 분석 · 담당: ______ -->

## 05. LLM 건강 코칭 · 상담용 리포트 · 식단 기록 및 사진 인식 · 안전 안내

* **관련 테이블**: `coach_messages`(및 대화 스레드), `health_reports`, `diet_analyses`, `safety_keywords`

* **관련 요구사항**: `REQ-LLM-001~003`, `REQ-PRED-013`, `REQ-RPT-001~003`, `REQ-FOOD-001~003`, `DR-021`, `NFR-102`, `NFR-108`, `SR-011~012`, `SR-014~015`, `SR-018~019`, `SR-026`, `SR-030~033`, `SR-035`, `SR-039`, `SR-041`, `SR-043`

* **공통 Enum 정의**:

  * `Safety_alert_type` (공통 안전 안내 유형):

    * `EMERGENCY_119`: 흉통, 호흡곤란, 의식 저하, 마비 등 즉시 119 신고 및 응급실 방문 우선 안내 (`SR-033`, `SR-035`)

    * `BP_RECHECK_180_110`: 증상 없는 `SBP ≥ 180` 또는 `DBP ≥ 110` 5분 휴식 후 재측정 안내 (`SR-035`)

    * `BP_IMMEDIATE_MEDICAL_CONTACT`: 재측정 후에도 `180/110` 이상 지속 시 즉시 의료진 연락 안내 (`SR-035`)

    * `LDL_HIGH_160`: `LDL-C ≥ 160` mg/dL 의료기관 방문 및 전문가 상담 안내 (`REQ-PRED-001`, `SR-014`)

    * `LDL_VERY_HIGH_190`: `LDL-C ≥ 190` mg/dL 가까운 시일 내 진료 권유 강화 (`REQ-PRED-001`, `SR-014`)

    * `MENTAL_CRISIS_109`: 자해·극단적 선택 위기 표현 감지 시 상담전화(109) 즉시 안내

  * `Report_status`: `PENDING` (생성 중) / `COMPLETED` (생성 완료) / `FAILED` (생성 실패)

  * `Meal_type`: `BREAKFAST` (아침) / `LUNCH` (점심) / `DINNER` (저녁) / `SNACK` (간식)

  * `Diet_input_source` (`REQ-FOOD-001~002`): `DIRECT` (직접 입력) / `PHOTO_CONFIRMED` (음식 사진 인식 후 사용자 확인·수정)

### 05 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| 44 | `GET` | `/api/v1/coach/today` | 오늘의 맞춤형 건강 코칭 메시지 조회 (임상 지침 기반, 장애 시 규칙 문구 폴백) | P1 | REQ-LLM-001, REQ-LLM-003, NFR-102, SR-030\~031 | 
| 45 | `POST` | `/api/v1/coach/chat` | LLM 건강 코칭 대화 (SSE 스트리밍 + 규칙 기반 응급·금칙어 선행 검사 + RAG) | P1 (RAG P2) | REQ-LLM-001\~003, NFR-108, SR-030\~033, SR-041 | 
| 46 | `GET` | `/api/v1/coach/threads/{thread_id}/messages` | 코칭 대화 내역 조회 | P1 | REQ-LLM-001, SR-003 | 
| 47 | `GET` | `/api/v1/safety/guides/{alert_type}` | 응급상황 및 이상 소견별 고정 안전 안내문 조회 | 필수\* | SR-014, SR-033, SR-035 | 
| 48 | `POST` | `/api/v1/reports` | 의료진 상담용 기간별 건강관리 리포트 생성 (보유 기록 기반 부분 리포트 허용) | P1 | REQ-RPT-001\~002, DR-021, SR-015, SR-043 | 
| 49 | `GET` | `/api/v1/reports` | 생성된 건강관리 리포트 목록 조회 | P1 | REQ-RPT-001 | 
| 50 | `GET` | `/api/v1/reports/{report_id}` | 건강관리 리포트 상세 스냅샷 조회 | P1 | REQ-RPT-001\~002, SR-003, SR-015 | 
| 51 | `GET` | `/api/v1/reports/{report_id}/pdf` | 건강관리 리포트 PDF 생성 요청 및 다운로드 URL 조회 | P2 | REQ-RPT-003, SR-003 | 
| 51-1 | `POST` | `/api/v1/diet-analyses/photo-recognize` | 식단 사진 음식명 후보 인식 (원본 미보관 · 사용자 확인용 임시 반환) | P1 | REQ-FOOD-001, NFR-102, SR-039, SR-041 | 
| 52 | `POST` | `/api/v1/diet-analyses` | 식단 기록 저장 및 일반 식습관 안내 (직접 입력 및 사진 인식 확인 후 저장) | P1 | REQ-FOOD-001\~003, SR-018\~019, SR-039 | 
| 53 | `GET` | `/api/v1/diet-analyses` | 식단 기록 및 피드백 이력 목록 조회 | P1 | REQ-FOOD-001\~002, SR-003 | 

### 44. 오늘의 맞춤형 건강 코칭 메시지 조회 · P1

* **Method / Endpoint**: `GET /api/v1/coach/today`

* **Description**: 사용자의 현재 분기(`BRANCH_A`/`B`/`C`), 관리 필요 영역, 최근 챌린지 실천 상태를 바탕으로 임상 지침에 근거한 일일 생활습관 피드백을 제공한다(`REQ-LLM-001`, `SR-031`). **LLM 프롬프트 입력에는 개인 식별정보(이름·이메일·생년월일 등), 사진 원본, 내부 AI 모델 추론 결과(확률·등급·SHAP)를 절대 포함하지 않으며**(`REQ-LLM-003`, `REQ-PRED-013`), 하루 1회 생성 후 저장본을 재사용하여 LLM 호출 비용을 통제한다(`NFR-108`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 외부 LLM 장애 시 규칙 기반 기본 안내로 폴백 `NFR-102`)

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `date` (string `YYYY-MM-DD`, 선택, 기본 오늘)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "coach_message_id": 120,
    "date": "2026-11-26",
    "message": "이번 주 빠르게 걷기 챌린지를 꾸준히 실천하고 계시네요! 외식 일정이 있으시다면 기름진 부위보다 살코기와 채소 반찬을 먼저 드시는 것만으로도 좋은 LDL 관리 습관이 됩니다.",
    "based_on_context": [
      "BRANCH_B",
      "AREA_DIET",
      "CHALLENGE_ACT_02_IN_PROGRESS"
    ],
    "guideline_sources": [
      "한국지질·동맥경화학회 이상지질혈증 진료지침 — 식사요법"
    ],
    "source_type": "LLM",
    "safety_alert": null,
    "disclaimer": "AI 코칭은 검증된 임상 지침에 기반한 생활습관 안내이며, 의학적 진단·약물 처방·호르몬 요법 결정을 대체하지 않습니다.",
    "generated_at": "2026-11-26T07:00:00+09:00"
  }
  ```

* **Status Code**:

  * `200 OK`: 조회 성공 (외부 LLM API 장애 시에도 `500` 에러를 내지 않고 `source_type: "RULE_FALLBACK"` 고정 가이드 문구 반환 `NFR-102`)

  * `401 Unauthorized`: 토큰 없음·만료

  * `403 Forbidden`: 건강정보 동의 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)

* **관련 테이블 · 요구사항**: `coach_messages` · `REQ-LLM-001`, `REQ-LLM-003`, `REQ-PRED-013`, `NFR-102`, `NFR-108`, `SR-012`, `SR-030~031`, `SR-034`, `SR-041`

### 45. LLM 건강 코칭 대화 (SSE 스트리밍 + RAG) · P1 (RAG P2)

* **Method / Endpoint**: `POST /api/v1/coach/chat`

* **Description**: 사용자의 생활습관·건강관리 질문에 대해 검증된 임상 지침 및 건강관리 자료(RAG 검색 근거 `REQ-LLM-002`)를 바탕으로 답변을 스트리밍 전송한다. **LLM 호출 전 서버 규칙 기반 안전장치를 선행 적용**하여 응급 의심 증상은 즉시 119 안내로 전환하고, 약물·호르몬제 처방/변경 요구는 의료진 상담 안내로 안전하게 제한한다(`SR-030~033`). **외부 LLM 전달 시 개인 식별정보, 검진·식단 사진 원본, 내부 AI 모델 추론 결과(확률·등급·SHAP)를 입력에 포함하지 않는다(`REQ-LLM-003`, `REQ-PRED-013`, `SR-041`).**

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`, `Accept: text/event-stream`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "thread_id": null,
    "message": "폐경 이행기라 콜레스테롤이 걱정되는데 호르몬제를 먹으면 LDL 수치가 내려가나요?"
  }
  ```

* **Response Body (`200 OK` · `text/event-stream`)**:

  ```text
  event: meta
  data: {"thread_id":"th_9a2c","user_message_id":201}

  event: token
  data: {"text":"폐경 이행기에는 여성호르몬 변화로 LDL 콜레스테롤 수치가 상승하기 쉬워 걱정이 되실 수 있습니다. "}

  event: token
  data: {"text":"다만 고LDL콜레스테롤혈증 등 심혈관 질환 예방만을 목적으로 호르몬 요법을 시작하거나 변경하는 것은 권장되지 않으며, 호르몬제 복용 여부는 증상과 건강 상태를 종합해 반드시 담당 의료진과 상의하셔야 합니다."}

  event: done
  data: {"assistant_message_id":202,"citations":[{"title":"한국지질·동맥경화학회 진료지침","section":"여성 및 폐경 이행기 관리"}],"disclaimer":"본 답변은 생활습관 참고 정보이며 의료적 진단·처방을 대신하지 않습니다."}
  ```

  *(흉통·호흡곤란 등 응급 키워드 감지 시 — LLM 호출 없이 즉시 반환 `SR-033`)*:

  ```text
  event: safety_alert
  data: {"alert_type":"EMERGENCY_119","title":"즉시 119 신고 또는 응급실 방문이 필요합니다","message":"가슴 통증, 호흡곤란 등 응급 증상이 의심되는 경우 일반 건강 코칭보다 즉시 119에 연락하거나 가까운 응급실을 방문해 주세요."}
  ```

* **Status Code**:

  * `200 OK`: 스트림 시작 성공

  * `400 Bad Request`: 빈 메시지 또는 최대 글자 수(500자) 초과 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료

  * `403 Forbidden`: 동의 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)

  * `404 Not Found`: 존재하지 않거나 본인 소유가 아닌 `thread_id` (`SR-003`)

  * `429 Too Many Requests`: 일일 사용자별 LLM 호출 횟수/토큰 상한 초과 (`NFR-108` 비용 통제)

* **관련 테이블 · 요구사항**: `coach_messages`, `safety_keywords` · `REQ-LLM-001~003`, `REQ-PRED-013`, `NFR-102`, `NFR-108`, `SR-026`, `SR-030~033`, `SR-041`

* **LLM · RAG 의료 안전 및 개인정보 가드레일 (`REQ-LLM-003`, `SR-030~033` 필수 적용)**:

  1. **입력 선행 필터링 (규칙 기반 `SR-033`)**: `safety_keywords`의 `EMERGENCY` 키워드(흉통, 호흡곤란, 한쪽 마비 등) 감지 시 LLM을 호출하지 않고 즉시 `EMERGENCY_119` 이벤트를 반환한다.

  2. **금지 의료 행위 차단 (`SR-026`, `SR-030`)**: 진단 확정, 지질강하제·기존 복용약 시작/중단/용량 조절 권고, 질환 예방 목적의 호르몬 요법(MHT) 권고를 시스템 프롬프트 및 출력 필터로 차단한다.

  3. **LLM 전달 데이터 제한 (`REQ-LLM-003`, `REQ-PRED-013`, `SR-041`)**: 사용자 식별정보(이름·이메일·생년월일 등), 사진 원본, 내부 AI 모델 추론 결과(확률·등급·SHAP)는 외부 LLM 컨텍스트에 전달하지 않는다.

  4. **환각 방지 (`SR-032`)**: 승인된 임상 지침(RAG 문서)에 근거가 없는 의학 정보는 단정적으로 생성하지 않고 의료진 상담을 권유하도록 처리하며, 입·출력 토큰과 비용을 관리자 통계용으로 기록한다(`NFR-108`).

### 46. 코칭 대화 내역 조회 · P1

* **Method / Endpoint**: `GET /api/v1/coach/threads/{thread_id}/messages`

* **Description**: 특정 대화 스레드의 이전 질문·답변 및 인용 근거(`citations`) 목록을 조회한다. 본인의 스레드만 조회 가능하다(`SR-003`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter**: Path `thread_id` (string) · Query `before_id` (bigint, 선택), `size` (integer, 기본 `20`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "thread_id": "th_9a2c",
    "items": [
      {
        "message_id": 201,
        "role": "USER",
        "content": "폐경 이행기라 콜레스테롤이 걱정되는데 호르몬제를 먹으면 LDL 수치가 내려가나요?",
        "created_at": "2026-11-26T16:10:00+09:00"
      },
      {
        "message_id": 202,
        "role": "ASSISTANT",
        "content": "폐경 이행기에는 여성호르몬 변화로...",
        "citations": [
          { "title": "한국지질·동맥경화학회 진료지침", "section": "여성 및 폐경 이행기 관리" }
        ],
        "created_at": "2026-11-26T16:10:03+09:00"
      }
    ],
    "has_more": false
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` / `404 Not Found` (존재하지 않거나 타인 소유의 `thread_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `coach_messages` · `REQ-LLM-001`, `SR-003`

### 47. 응급상황 및 이상 소견별 고정 안전 안내문 조회 · 필수

* **Method / Endpoint**: `GET /api/v1/safety/guides/{alert_type}`

* **Description**: 문진(02 구역), 지질검사·가정혈압 기록(02·03 구역), 실천 기록(04 구역), AI 코칭(05 구역) 응답에서 `safety_alert`가 반환되었을 때 화면 모달/전면 배너에 표시할 검증된 고정 행동 수칙과 전화 연결 정보를 조회한다(`SR-014`, `SR-033`, `SR-035`).

* **인증**: 불필요 (세션 만료 상태에서도 응급 안내는 즉시 열람 가능해야 함)

* **Request Header**: `Content-Type: application/json`

* **Request Parameter (Path)**: `alert_type` (`Safety_alert_type` Enum 값)

* **Request Body**: -

* **Response Body (`200 OK` — `EMERGENCY_119` 예시)**:

  ```json
  {
    "alert_type": "EMERGENCY_119",
    "title": "지금은 즉시 안전 확인과 응급 도움이 먼저입니다",
    "symptom_check_question": "갑작스러운 가슴 통증·압박감, 호흡곤란, 의식 저하, 한쪽 팔다리 마비나 발음 어눌함이 있으신가요?",
    "primary_action": {
      "label": "119에 즉시 전화하기",
      "action_type": "TEL",
      "value": "119"
    },
    "action_guides": [
      "재측정이나 증상 호전을 기다리지 말고 즉시 119에 신고하거나 응급실을 방문하세요.",
      "직접 운전하지 마시고 주변 사람이나 구급대의 도움을 받으세요."
    ],
    "disclaimer": "본 안내는 응급 안전을 위한 행동 수칙이며 의학적 진단을 확정하지 않습니다."
  }
  ```

* **Status Code**: `200 OK` / `404 Not Found` (정의되지 않은 `alert_type`)

* **관련 테이블 · 요구사항**: 서버 고정 설정(또는 안전 안내 마스터) · `SR-014`, `SR-033`, `SR-035`

### 48. 의료진 상담용 기간별 건강관리 리포트 생성 · P1

* **Method / Endpoint**: `POST /api/v1/reports`

* **Description**: 사용자가 선택한 기간(`period_start` \~ `period_end`) 동안의 실제 혈중 지질검사 결과(LDL-C 및 TG 상태), 일상 건강지표(가정혈압·체중·허리둘레), 폐경 관련 증상·수면 시간, 지질강하제 복용 상태(최소 범위), 생활습관 챌린지·식단 기록을 요약하여 스냅샷(`summary_snapshot`)으로 생성한다(`REQ-RPT-001`). **모든 항목의 입력을 강제하지 않으며, 사용자가 보유한 기록만으로 부분 리포트를 생성하고 미입력 영역은 `'미기록'`으로 명확히 구분해 표시**한다(`REQ-RPT-002`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "period_start": "2026-09-01",
    "period_end": "2026-11-26",
    "include_sections": [
      "LIPID_CHECKUPS",
      "HEALTH_METRICS",
      "MENOPAUSE_SYMPTOMS",
      "MEDICATIONS",
      "LIFESTYLE_CHALLENGES"
    ]
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "report_id": 45,
    "period_start": "2026-09-01",
    "period_end": "2026-11-26",
    "status": "COMPLETED",
    "is_partial_report": true,
    "recorded_sections": [
      "LIPID_CHECKUPS",
      "HEALTH_METRICS",
      "MEDICATIONS",
      "LIFESTYLE_CHALLENGES"
    ],
    "unrecorded_sections": [
      "MENOPAUSE_SYMPTOMS"
    ],
    "summary_snapshot": {
      "lipid_summary": {
        "latest_checkup_date": "2026-11-15",
        "ldl_cholesterol": 136,
        "tg_status": "UNDER_400",
        "unit": "mg/dL",
        "doctor_target_ldl": 130
      },
      "home_bp_summary": {
        "measured_days": 18,
        "avg_systolic": 125.4,
        "avg_diastolic": 80.1,
        "high_bp_alert_count": 1
      },
      "body_composition_summary": {
        "latest_weight_kg": 57.8,
        "latest_waist_cm": 80.5,
        "latest_waist_measure_type": "MEASURED"
      },
      "menopause_symptom_summary": null,
      "medication_summary": {
        "lipid_lowering_med": "YES",
        "approximate_period": "2026-11"
      },
      "lifestyle_summary": {
        "avg_weekly_challenge_rate": 0.76,
        "avg_weekly_aerobic_minutes": 145
      }
    },
    "pdf_url": null,
    "disclaimer": "본 리포트는 사용자가 직접 입력·기록한 정보를 요약한 진료 상담용 참고 자료이며, 의학적 진단 결과서가 아닙니다.",
    "created_at": "2026-11-26T16:20:00+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 리포트 스냅샷 생성 완료

  * `400 Bad Request`: `period_start > period_end`, 미래 종료일 지정, 선택 기간 내 기록이 전무하여 요약할 데이터가 0건인 경우 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료

  * `403 Forbidden`: 건강정보 동의 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-001~002`, `REQ-PRED-013`, `REQ-LOG-006`, `DR-021`, `SR-012`, `SR-015`, `SR-043`, `TBD-024`

* **비고**: 생성 이후 사용자가 과거 기록을 수정하더라도 당시 진료 상담에 활용한 리포트 원본을 보존할 수 있도록 `summary_snapshot` (`json`) 컬럼에 사본을 저장한다. 내부 AI 예측 추론 결과(확률·등급·SHAP)는 진단 결과로 오인되지 않도록 리포트에 일절 포함하지 않으며(`REQ-PRED-013`, `SR-012~013`, `SR-015`), 미수집 확정된 TC·HDL·TG 원시 수치와 상세 약물명·용량도 포함하지 않는다(`DR-021`, `SR-043`).

### 49. 생성된 건강관리 리포트 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/reports`

* **Description**: 본인이 생성한 의료진 상담용 건강관리 리포트 이력 목록을 최신순으로 조회한다.

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `page` (기본 `1`), `size` (기본 `10`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "report_id": 45,
        "period_start": "2026-09-01",
        "period_end": "2026-11-26",
        "status": "COMPLETED",
        "is_partial_report": true,
        "has_pdf": false,
        "created_at": "2026-11-26T16:20:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 10
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized`

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-001`, `SR-003`

### 50. 건강관리 리포트 상세 스냅샷 조회 · P1

* **Method / Endpoint**: `GET /api/v1/reports/{report_id}`

* **Description**: 특정 건강관리 리포트의 상세 요약 데이터(`summary_snapshot`)를 조회한다.

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `report_id` (bigint)

* **Request Body**: -

* **Response Body (`200 OK`)**: 48번(`POST /api/v1/reports`) 응답 본문과 동일

* **Status Code**: `200 OK` / `401 Unauthorized` / `404 Not Found` (존재하지 않거나 타인 소유의 `report_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-001~002`, `SR-003`, `SR-015`

### 51. 건강관리 리포트 PDF 다운로드 · P2

* **Method / Endpoint**: `GET /api/v1/reports/{report_id}/pdf`

* **Description**: 진료실 지참·인쇄용으로 건강관리 리포트를 PDF 파일로 변환하여 서명된 다운로드 URL(또는 `application/pdf` 바이너리 스트림)을 반환한다(`REQ-RPT-003`). 비동기 생성 중일 때는 `Report_status` (`PENDING`)를 반환한다.

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `report_id` (bigint)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "report_id": 45,
    "status": "COMPLETED",
    "pdf_url": "https://storage.welloop.example.com/reports/45_signed.pdf?expires=...",
    "expires_in": 600
  }
  ```

* **Status Code**: `200 OK` / `202 Accepted` (`status: "PENDING"` 비동기 렌더링 중) / `401 Unauthorized` / `404 Not Found` (존재하지 않거나 타인 소유의 `report_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-003`, `SR-003`, `SR-015`, `TBD-024`

### 51-1. 식단 사진 음식명 후보 인식 (원본 미보관 · 확인 화면용 임시 반환) · P1

* **Method / Endpoint**: `POST /api/v1/diet-analyses/photo-recognize`

* **Description**: 사용자가 촬영·업로드한 음식 사진에서 음식명 후보(`detected_candidates`)만 인식하여 사용자 확인·수정 및 섭취량 입력 화면용으로 임시 반환한다(`REQ-FOOD-001`). 정밀 칼로리·세부 영양성분·중량 추정은 수행하지 않으며, **음식 사진 원본 및 임시 파일은 인식 완료 후 보관하지 않고 즉시 파기**한다(`SR-039`, `TBD-036`). 인식 실패·장애 시 직접 입력(`input_source: "DIRECT"`) 경로로 전환한다(`NFR-102`).

* **인증**: 필요 (`HEALTH_DATA` 및 `OCR_IMAGE_PROCESSING` 사전 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`)

* **Request Header**: `Content-Type: multipart/form-data`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body (`multipart/form-data`)**:

  * `image` (file, 필수: `jpg`, `jpeg`, `png`, `webp`, 최대 10MB)

* **Response Body (`200 OK` — DB 및 스토리지 미저장, 확인 화면 프리필 데이터)**:

  ```json
  {
    "input_source": "PHOTO_CONFIRMED",
    "detected_candidates": [
      { "food_name": "고등어구이", "suggested_unit": "토막" },
      { "food_name": "현미밥", "suggested_unit": "공기" },
      { "food_name": "된장찌개", "suggested_unit": "그릇" },
      { "food_name": "나물무침", "suggested_unit": "접시" }
    ],
    "requires_user_confirmation": true,
    "notice": "인식된 음식명을 확인·수정하고 섭취량을 입력한 뒤 저장해 주세요. 업로드한 음식 사진 원본은 보관되지 않습니다."
  }
  ```

* **Status Code**:

  * `200 OK`: 음식명 후보 추출 성공

  * `400 Bad Request`: 지원하지 않는 이미지 확장자·용량 초과 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료

  * `403 Forbidden`: `HEALTH_DATA` 또는 `OCR_IMAGE_PROCESSING` 사전 동의 미확보 (`CONSENT_REQUIRED`), 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)

  * `422 Unprocessable Entity` / `503 Service Unavailable`: 음식 미인식 또는 외부 이미지 인식 일시 장애 — 프론트엔드에서 직접 입력(`52번`)으로 즉시 전환 (`NFR-102`)

* **관련 테이블 · 요구사항**: 미저장(사용자 확인 후 52번 API에서 저장) · `REQ-FOOD-001`, `NFR-102`, `SR-039`, `SR-041`, `TBD-029`, `TBD-036`

### 52. 식단 기록 저장 및 일반 식습관 안내 (직접 입력 · 사진 인식 확인 후 저장) · P1

* **Method / Endpoint**: `POST /api/v1/diet-analyses`

* **Description**: 직접 입력(`DIRECT`) 또는 사진 인식(`51-1`) 후 사용자가 확인·수정한 음식명과 직접 입력한 섭취량·단위·식사 시점을 저장하고, 포화지방 감소·식이섬유 증진 등 일반적인 식습관 참고 안내(`feedback_content`)를 제공한다(`REQ-FOOD-001~002`, `SR-018`). **정밀 칼로리·영양소 수치 및 식사 단위의 단정적 적합도 등급(`ldl_grade`)은 제공하지 않으며, 음식 사진 원본 URL을 보관하지 않고, 사진 인식 결과만으로 챌린지 달성을 자동 확정하지 않는다(`REQ-FOOD-001`, `REQ-FOOD-003`, `SR-039`).**

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "input_source": "DIRECT",
    "is_user_confirmed": true,
    "meal_type": "LUNCH",
    "eaten_at": "2026-11-26T12:30:00+09:00",
    "foods": [
      { "food_name": "고등어구이", "amount": 1, "unit": "토막" },
      { "food_name": "현미밥", "amount": 0.7, "unit": "공기" },
      { "food_name": "된장찌개", "amount": 0.5, "unit": "그릇" },
      { "food_name": "나물무침", "amount": 1, "unit": "접시" }
    ]
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "diet_analysis_id": 33,
    "input_source": "DIRECT",
    "meal_type": "LUNCH",
    "foods": [
      { "food_name": "고등어구이", "amount": 1, "unit": "토막" },
      { "food_name": "현미밥", "amount": 0.7, "unit": "공기" },
      { "food_name": "된장찌개", "amount": 0.5, "unit": "그릇" },
      { "food_name": "나물무침", "amount": 1, "unit": "접시" }
    ],
    "feedback_content": "등푸른생선(불포화지방)과 통곡물·채소(식이섬유)가 포함되어 건강한 식습관 형성에 도움이 되는 구성입니다. 국물 요리는 건더기 위주로 드시면 더욱 좋습니다.",
    "challenge_auto_completed": false,
    "eaten_at": "2026-11-26T12:30:00+09:00",
    "disclaimer": "식단 기록 안내는 일반적인 식습관 참고 정보이며, 정밀 영양소 분석이나 의학적 식사 처방을 대체하지 않습니다.",
    "created_at": "2026-11-26T12:31:05+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 식단 기록 및 일반 식습관 안내 저장 성공

  * `400 Bad Request`: `foods` 빈 배열, `is_user_confirmed`가 `true`가 아닌 경우, 허용되지 않은 `meal_type` 또는 음수 섭취량 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료

  * `403 Forbidden`: 동의 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)

* **관련 테이블 · 요구사항**: `diet_analyses` · `REQ-FOOD-001~003`, `REQ-LLM-003`, `NFR-102`, `SR-018~019`, `SR-039`, `TBD-017`, `TBD-036`

### 53. 식단 기록 및 피드백 이력 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/diet-analyses`

* **Description**: 사용자가 직접 입력하거나 사진 인식 확인 후 저장한 식단 기록 및 일반 식습관 안내 이력을 최신 식사 일시(`eaten_at`) 순으로 조회한다(`REQ-FOOD-001~002`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `meal_type` (`Meal_type`, 선택), `page` (기본 `1`), `size` (기본 `10`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "diet_analysis_id": 33,
        "input_source": "DIRECT",
        "meal_type": "LUNCH",
        "foods": [
          { "food_name": "고등어구이", "amount": 1, "unit": "토막" },
          { "food_name": "현미밥", "amount": 0.7, "unit": "공기" },
          { "food_name": "된장찌개", "amount": 0.5, "unit": "그릇" },
          { "food_name": "나물무침", "amount": 1, "unit": "접시" }
        ],
        "feedback_content": "등푸른생선(불포화지방)과 통곡물·채소(식이섬유)가 포함되어 건강한 식습관 형성에 도움이 되는 구성입니다. 국물 요리는 건더기 위주로 드시면 더욱 좋습니다.",
        "eaten_at": "2026-11-26T12:30:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 10
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized`

* **관련 테이블 · 요구사항**: `diet_analyses` · `REQ-FOOD-001~002`, `SR-003`

### 📋 05 구역 미확정 사항(TBD) 및 팀 확인 포인트

| \# | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 | 
| ----- | ----- | ----- | ----- | 
| 1 | 외부 LLM·음식 이미지 인식 선정 및 개인정보 처리 | `TBD-029`, `SR-041`, `REQ-LLM-001~003`, `REQ-FOOD-001` | OpenAI / Claude / 오픈소스 여부, RAG 인덱싱 대상 진료지침 범위, 식별정보·사진원본·내부추론 미전송 준수 하에 처리위탁·국외 이전 검토(`SR-041`) 확정 필요 | 
| 2 | LLM 안전장치 및 응급 의심 규칙 주관 담당자 | `TBD-031`, `SR-032~033` | 입·출력 금칙어(`HORMONE_BAN`, `MEDICAL_BAN`, `EMERGENCY`) 상세 패턴 및 Hallucination 검증 로직 담당자 지정 필요 (전체 팀) | 
| 3 | 상담용 리포트 화면 구성 및 PDF 구현 범위 | `TBD-024`, `TBD-026`, `REQ-RPT-001~003` | P1 웹 화면 리포트 우선 구현 후 P2 PDF 다운로드(`51번`)를 이번 MVP에 포함할지 여부 확정 필요 (와이어프레임·전체 팀) | 
| 4 | 식단 기록 세부 정책 및 노출 문구 표준화 | `TBD-017`, `TBD-023`, `TBD-036`, `REQ-FOOD-001~003` | 섭취량 단위 목록(`공기`, `접시`, `토막` 등), 챌린지 수동 체크 연동 UX, `disclaimer` 등 문구 표준표 동기화 필요 | 

<!-- 05 END -->