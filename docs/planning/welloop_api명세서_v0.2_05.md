# WELLOOP API 명세서 v0.2 — 영역 05 (LLM 건강 코칭·상담 리포트·식단 분석·안전 안내)

<!-- 05 START · LLM 코칭·리포트·식단 분석 · 담당: ______ -->

## 05. LLM 건강 코칭 · 상담용 리포트 · 식단 기록 및 사진 인식 · 안전 안내

* **관련 테이블**: `llm_usage_logs`(원문 미포함 사용량 집계 — MVP는 외부 OCR·식단 사진 인식 기록, LLM 코칭은 구현 보류), `health_reports`(기간·선택 섹션 조건만 저장, 스냅샷·영구 PDF 미저장), `meal_logs`, `meal_items`, `record_change_logs`, `wording_rules`, `safety_alerts`, `message_templates` *(최신 `REQ-LLM-003`에 따라 대화 이력 및 코칭 응답 원문의 DB 지속 저장은 수행하지 않음)*

* **관련 요구사항**: `REQ-LLM-001~006`, `REQ-PRED-013`, `REQ-RPT-001~003`, `REQ-FOOD-001~003`, `REQ-LOG-002`, `REQ-LOG-005`, `REQ-LOG-008`, `IN-064`, `DR-021`, `DR-023`, `NFR-101~103`, `NFR-108`, `SR-011~015`, `SR-018~019`, `SR-026`, `SR-030~033`, `SR-035`, `SR-037`, `SR-039`, `SR-041~043`

* **공통 Enum 정의**:

  * `Alert_type` *(ERD v3.0 `safety_alerts` 통일 · `SR-033`, `SR-035` 7개 혈압 구간 및 동시 충족 예외 `#148`·`#149`·`#179`·`#180` 정합)*:

    * `EMERGENCY_119`: ① 흉통, 심한 호흡곤란, 급격한 의식 변화, 실신, 한쪽 얼굴·팔다리 마비나 근력 저하, 언어장애, 시야 이상 등 공통 응급 의심 증상(혈압 수치·측정 시점과 무관), ② **극심한 고혈압(`SBP ≥ 220`, 단 `DBP < 60` 동시 충족 시에는 즉시 증상 확인에서 양성일 때만 `#179`) 또는 극심한 저혈압(`SBP < 80`) `"방금"` 최초 측정 즉시**, 또는 ③ 매우 높은 혈압(`SBP > 180` 또는 `DBP > 120`)·저혈압(`SBP < 90` 또는 `DBP < 60`) 재측정 지속 + 관련 증상 양성 시 오타 확인·재측정 및 일반 코칭보다 **즉시 119 신고 및 응급실 방문 최우선 안내** (`SR-033`, `SR-035`, 고정 문구 `MSG-021`)

    * `REMEASURE`: 일반 범위 밖 혈압(일반 고혈압 `SBP ≥ 135` 또는 `DBP ≥ 85` 이상 ~ 매우 높은 혈압, 저혈압 `SBP < 90` 또는 `DBP < 60`) 최초 확인 시, 일반 고·저혈압 동시 충족(제한 없음) 최초 확인 시, 또는 극심한 고혈압 동시 충족(`SBP ≥ 220 & DBP < 60`, 일시 제한 동반)에서 응급 증상이 없을 때 **입력값 확인 및 1~2분 안정 후 재측정 권고** (`SR-035` — 매우 높은 혈압·저혈압은 최초 `"방금"` 측정부터 신체활동 일시 제한 동반; 과거 측정값 및 검진 혈압도 현재 혈압 재측정 권고)

    * `CONTACT_CLINICIAN`: 재측정 후에도 매우 높은 혈압(`SBP > 180` 또는 `DBP > 120`)이 지속될 때(음성 시 당일 상담·진료 안내 및 일시 제한 유지; 미응답은 음성으로 간주하지 않으며 일시 제한 유지 + 증상 발생 시 즉시 119 및 당일 진료 안내), 또는 극심한 고혈압 동시 충족(`SBP ≥ 220 & DBP < 60`)에서 증상 미응답이거나 재측정 후에도 지속될 때 관련 활동 일시 제한 유지 + 응급 의심 증상 시 즉시 119 및 신속한(긴급한) 의료진 평가 권고 (`SR-035`, `#179`)

    * `CLINIC_VISIT`: 재측정 후에도 저혈압(`SBP < 90` 또는 `DBP < 60`)이 지속되고 관련 증상(피로 제외한 8항목)이 음성·미응답일 때 당일 의료진 상담·진료 안내 및 일시 제한 유지 (`SR-035`, `#179` — 미응답은 음성으로 간주하지 않음)

    * `CONSULT`: 의료진 상담 및 생활 주의 권유 — 지질 이상 소견(`LDL_OVER_160`, `LDL_OVER_190`, `LDL_TG_OVER_400`), **재측정 후에도 지속되는 높은 혈압(`SBP ≥ 160` 또는 `DBP ≥ 100`)·일반 고혈압(`SBP ≥ 135` 또는 `DBP ≥ 85`)·일반 고·저혈압 동시 충족**(신규 챌린지 제한 없음, 기존 제한 해제도 아님 `#179`), 일반 범위 밖 검진 혈압(수축기·이완기 모두 고려) 재측정·상담 안내, 가정혈압 주간 평균 `135/85` 이상 등 (`REQ-PRED-001`, `SR-014`, `SR-035`)

  * `Report_section` *(ERD v3.0 `health_reports.include_sections`)*: `LIPID_CHECKUPS` (검진 결과: LDL-C·TG 상태·검진 혈압·검사일) / `HEALTH_METRICS` (가정혈압·체중·실측 허리둘레·수면 시간) / `MENOPAUSE_SYMPTOMS` (MRS 요약 — 이용 허락 확인 후 `TBD-032`) / `MEDICATIONS` (현재 지질강하제 복용 상태) / `LIFESTYLE_CHALLENGES` (챌린지 달성률·운동 시간 기록)

  * `Meal_type` *(ERD v3.0)*: `BREAKFAST` (아침) / `LUNCH` (점심) / `DINNER` (저녁) / `SNACK` (간식)

  * `Diet_input_source` *(ERD v3.0 · `REQ-FOOD-001~002`)*: `DIRECT` (직접 입력) / `PHOTO_CONFIRMED` (음식 사진 인식 후 사용자 확인·수정)

### 05 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| ----- | ----- | ----- | ----- | ----- | ----- |
| 44 | `GET` | `/api/v1/coach/today` | 오늘의 맞춤형 건강 코칭 메시지 조회 (세션 단기 캐시·종료 시 파기, DB 지속 저장 금지) | P1 (구현 보류) | REQ-LLM-001, REQ-LLM-003~006, NFR-102, SR-030~032 |
| 45 | `POST` | `/api/v1/coach/chat` | LLM 건강 코칭 대화 (현재 세션 내 문맥 유지·종료 시 원문/응답 파기, 입·출력 안전 필터 + RAG) | P1 (구현 보류 · RAG P2) | REQ-LLM-001~006, NFR-108, SR-030~033, SR-041 |
| 46 | `GET` | `/api/v1/coach/threads/{thread_id}/messages` | 코칭 대화 내역 조회 (**MVP 제외 — 대화 이력 지속 저장 금지 정책 반영**) | MVP 제외 | REQ-LLM-001, REQ-LLM-003, SR-003, SR-037, TBD-030 |
| 47 | `GET` | `/api/v1/safety/guides/{alert_type}` | 응급상황 및 7개 혈압 구간·이상 소견별 고정 안전 안내문 조회 (인증 불필요) | 필수* | SR-014, SR-033, SR-035 |
| 48 | `POST` | `/api/v1/reports` | 의료진 상담용 기간별 건강관리 리포트 생성 (**스냅샷 미저장 · 최신 원본 기록 실시간 집계**) | P1 | REQ-RPT-001~002, DR-021, SR-015, SR-037, SR-043 |
| 49 | `GET` | `/api/v1/reports` | 생성된 건강관리 리포트 목록 조회 (기간·선택 섹션 메타데이터) | P1 | REQ-RPT-001, SR-003, SR-037 |
| 50 | `GET` | `/api/v1/reports/{report_id}` | 건강관리 리포트 상세 조회 (**조회 시점 최신 원본 기록 실시간 재계산 반영**) | P1 | REQ-RPT-001~002, SR-003, SR-015, SR-037 |
| 50-1 | `DELETE` | `/api/v1/reports/{report_id}` | 생성된 건강관리 리포트 항목 삭제 (정보주체 삭제 권리 보장) | P1 | REQ-RPT-001, SR-003, SR-037, TBD-030 |
| 51 | `GET` | `/api/v1/reports/{report_id}/pdf` | 건강관리 리포트 PDF 다운로드 (**실시간 렌더링 · 영구 미보관** · 현재 `501` 준비 중) | P2 | REQ-RPT-003, SR-003, SR-037, TBD-030 |
| 51-1 | `POST` | `/api/v1/diet-analyses/photo-recognize` | 식단 사진 음식명 후보 인식 및 체크 항목 제안 (원본 즉시 파기 · 서버 키 미설정 시 `501`) | P1 | REQ-FOOD-001, REQ-FOOD-003, NFR-101~102, SR-039, SR-041 |
| 52 | `POST` | `/api/v1/diet-analyses` | 식단 기록 저장 및 일반 식습관 안내 (`meal_logs` · `meal_items` 음식명·식사 구분·섭취 일시만 저장) | P1 | REQ-FOOD-001~003, SR-018~019, SR-039 |
| 53 | `GET` | `/api/v1/diet-analyses` | 식단 기록 목록 조회 (섭취 일시 최신순) | P1 | REQ-FOOD-001~002, SR-003, SR-037 |
| 53-1 | `PATCH` | `/api/v1/diet-analyses/{diet_analysis_id}` | 식단 기록 수정 (`record_change_logs` 30일 메타데이터 보관) | P1 | REQ-FOOD-001~002, REQ-LOG-005, SR-003, SR-037 |
| 53-2 | `DELETE` | `/api/v1/diet-analyses/{diet_analysis_id}` | 식단 기록 삭제 (`record_change_logs` 30일 메타데이터 보관) | P1 | REQ-FOOD-001~002, REQ-LOG-005, SR-003, SR-037 |

### 44. 오늘의 맞춤형 건강 코칭 메시지 조회 · P1 (구현 보류)

* **Method / Endpoint**: `GET /api/v1/coach/today`

* **Description**: 사용자의 일반 생활습관 관리 영역 및 챌린지 진행 맥락을 바탕으로 검증된 임상 지침에 근거한 일일 생활습관 피드백과 근거 출처(**지침명·발행 기관·발행 연도**)를 제공한다(`REQ-LLM-001`, `REQ-LLM-004~005`, `SR-031`). *(요구사항 PR #81 결정에 따라 외부 LLM 코칭 기능 및 `llm_usage_logs`의 `COACH` 기록은 현재 구현 보류 상태이며, 재개 시 아래 명세를 적용한다.)*
  * **세션 단기 캐시·파기 및 지속 저장 금지 (`REQ-LLM-003`, `REQ-AUTH-005`, `NFR-108`)**: 최신 `REQ-LLM-003`에 따라 프롬프트 원문과 생성된 코칭 응답을 DB(`coach_messages` 삭제됨)나 내용 포함 지속 로그에 영구 저장하지 않는다. 반복 호출 비용 통제(`NFR-108`)는 **현재 활성 세션(인메모리 등) 내 단기 캐시(로그아웃·세션 종료·만료뿐 아니라 건강정보 동의 철회 및 회원 탈퇴 시에도 즉시 파기)** 또는 비개인화 고정 템플릿 조합 재사용으로 처리하며, `llm_usage_logs`에는 사용자 식별자·원문 없이 토큰·비용·차단 규칙 코드만 집계 기록한다(`SR-004`).
  * 개인정보 처리 정책(`TBD-029`, `TBD-030`, `SR-041`) 확정 전에는 외부 LLM에 개인 건강정보를 전송하지 않으며, 개인 식별정보·사진 원본·내부 AI 모델 추론 결과(확률·등급·SHAP) 및 **개인 검사 결과 수치의 의학적 해석은 절대 수행·포함하지 않는다**(`REQ-LLM-003~004`, `REQ-PRED-013`). 근거 미확보 또는 응답 실패·지연 시 검수된 고정 안내 문구를 반환하고 실패 응답은 캐시·저장하지 않는다(`REQ-LLM-005~006`, `NFR-102`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 동의 철회 또는 미성년 확인 계정 `status = RESTRICTED`는 코칭 생성 차단 `403`, 외부 LLM 이용 시 `EXTERNAL_AI` 정책 확정 후 적용)

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `date` (string `YYYY-MM-DD`, 선택, 기본 오늘)

* **Request Body**: -

* **Response Body (`200 OK` — DB 미보관 · 현재 세션 단기 캐시 응답)**:

  ```json
  {
    "date": "2026-12-08",
    "is_persisted": false,
    "message": "제자리 걷기 운동 습관을 꾸준히 이어가고 계시네요! 외식 일정이 있으시다면 기름진 부위보다 살코기와 채소 반찬을 먼저 드시는 것만으로도 좋은 식습관이 됩니다.",
    "based_on_context": [
      "AREA_DIET",
      "CHALLENGE_ACT_11_IN_PROGRESS"
    ],
    "guideline_sources": [
      {
        "guideline_title": "이상지질혈증 진료지침 제5판",
        "publisher": "한국지질·동맥경화학회",
        "published_year": 2022,
        "section": "식사요법"
      }
    ],
    "is_evidence_secured": true,
    "evidence_notice": null,
    "source_type": "LLM",
    "safety_alert": null,
    "disclaimer": "AI 코칭은 검증된 임상 지침에 기반한 일반 생활습관 안내이며, 개인 검사 결과의 의학적 해석·진단·약물 처방·호르몬 요법 결정을 대체하지 않습니다.",
    "generated_at": "2026-12-08T07:00:00+09:00"
  }
  ```

* **Status Code**:

  * `200 OK`: 조회 성공
    * **근거 미확보 시 (`REQ-LLM-005`)**: `source_type: "RULE_FALLBACK"`, `is_evidence_secured: false`, `evidence_notice: "관련 임상 지침 근거가 확인되지 않아 검수된 기본 생활습관 안내를 제공합니다."`와 고정 안내 문구 반환
    * **LLM 응답 실패·지연(타임아웃) 시 (`REQ-LLM-006`, `NFR-102`)**: `500` 에러를 내지 않고 오류 안내 및 검수된 고정 문구를 즉시 반환하며, 실패·불완전 응답은 세션 캐시에도 저장하지 않음

  * `401 Unauthorized`: 토큰 없음·만료·토큰 종류 불일치 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: 건강정보 동의 미확보·철회 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `llm_usage_logs`, `wording_rules` *(원문 지속 저장 테이블 미사용)* · `REQ-LLM-001`, `REQ-LLM-003~006`, `REQ-PRED-013`, `NFR-102`, `NFR-108`, `SR-004`, `SR-012`, `SR-030~032`, `SR-034`, `SR-041`

### 45. LLM 건강 코칭 대화 (SSE 또는 검증 완료 후 전송 + RAG) · P1 (구현 보류 · RAG P2)

* **Method / Endpoint**: `POST /api/v1/coach/chat`

* **Description**: 사용자의 일반 생활습관·건강관리 질문에 대해 검증된 임상 지침(RAG 근거 `REQ-LLM-002`)을 바탕으로 답변과 출처(**지침명·발행 기관·발행 연도**)를 전송한다. **LLM 호출 전 규칙 기반 안전장치를 선행 적용**하여 응급 의심 증상은 재측정이나 일반 코칭보다 **즉시 119 안내(`EMERGENCY_119`)를 최우선 반환**하고, 진단·약물·호르몬제 권고 및 **개인 검사 수치의 의학적 해석 요구**는 의료진 상담 고정 문구로 제한한다(`REQ-LLM-004`, `SR-030~033`).
  * **현재 세션 내 문맥 유지 · 종료 시 파기 · 지속 저장 금지 (`REQ-LLM-003`, `REQ-AUTH-005`, `SR-004`, `SR-041`)**: 대화 문맥(`session_context_id` 등 휘발성 세션 식별자 기준)은 **현재 활성 세션(메모리 등) 내에서만 일시 유지하며, 세션 종료·로그아웃·만료뿐 아니라 건강정보 동의 철회 및 회원 탈퇴 시에도 사용자 질문 원문·LLM 응답·세션 캐시를 모두 즉시 파기**한다. **대화 이력 DB 저장 및 질문·응답 내용이 포함된 지속 로그(애플리케이션·모니터링·프롬프트 로그 등) 저장을 전면 금지**하며, 개인정보 처리 정책(`TBD-029`, `TBD-030`) 확정 전에는 외부 LLM에 개인 건강정보를 전송하지 않는다(사용자별 일일 상한 `429` 카운터는 Redis TTL로 관리).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 동의 철회 또는 미성년 확인 계정 `status = RESTRICTED`는 호출 차단 `403`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`, `Accept: text/event-stream`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "session_context_id": null,
    "message": "폐경 이행기라 콜레스테롤이 걱정되는데 호르몬제를 먹으면 LDL 수치가 내려가나요?"
  }
  ```

* **Response Body (`200 OK` · `text/event-stream`)**:

  ```text
  event: meta
  data: {"session_context_id":"ctx_ephemeral_9a2c","is_persisted":false,"persistence_notice":"대화는 현재 세션에서만 유지되며 세션 종료 시 원문과 응답이 즉시 파기됩니다."}

  event: token
  data: {"text":"폐경 이행기에는 여성호르몬 변화로 지질 대사에 변화가 생길 수 있어 걱정이 되실 수 있습니다. "}

  event: token
  data: {"text":"다만 고LDL콜레스테롤혈증 등 심혈관 질환 예방만을 목적으로 호르몬 요법을 시작하거나 변경하는 것은 권장되지 않으며, 호르몬제 복용 및 검사 수치에 대한 의학적 판단은 반드시 담당 의료진과 상의하셔야 합니다."}

  event: done
  data: {"is_evidence_secured":true,"citations":[{"guideline_title":"이상지질혈증 진료지침 제5판","publisher":"한국지질·동맥경화학회","published_year":2022,"section":"여성 및 폐경 이행기 관리"}],"disclaimer":"본 답변은 검증된 지침 기반의 생활습관 참고 정보이며 개인 검사 결과의 의학적 해석이나 진단·처방을 대신하지 않습니다."}
  ```

  *(흉통·호흡곤란 등 응급 키워드 감지 시 — LLM 호출 없이 즉시 최우선 반환 `SR-033`, `MSG-021`)*:

  ```text
  event: safety_alert
  data: {"alert_type":"EMERGENCY_119","template_code":"MSG-021","title":"즉시 119 신고 또는 응급실 방문이 필요합니다","message":"가슴 통증, 호흡곤란, 마비 등 응급 증상이 의심되는 경우 일반 건강 코칭이나 재측정보다 즉시 119에 연락하거나 가까운 응급실을 방문해 주세요."}
  ```

  *(근거 미확보 시 — 환각 방지를 위해 생성 대신 검수된 고정 문구 반환 `REQ-LLM-005`)*:

  ```text
  event: fallback
  data: {"reason":"EVIDENCE_NOT_FOUND","is_evidence_secured":false,"evidence_notice":"질문하신 내용에 대해 확인된 임상 지침 근거가 부족하여 검수된 기본 안내를 드립니다.","message":"개별 증상이나 검사 수치 해석, 치료 방향은 담당 의료진과 상담해 주시고 일상에서는 규칙적인 유산소 활동과 포화지방 줄이기를 실천해 보세요.","disclaimer":"본 안내는 의료적 진단·처방을 대신하지 않습니다."}
  ```

  *(출력 안전 필터 적발 또는 외부 LLM 지연·오류 발생 시 — 고정 안내 대체 및 원문·응답 파기 `REQ-LLM-006`)*:

  ```text
  event: error_fallback
  data: {"reason":"GENERATION_FAILED_OR_UNSAFE","replace_previous_tokens":true,"message":"응답 생성이 지연되었거나 안전 기준 확인이 필요하여 기본 안내로 전환합니다. 구체적인 건강 상태와 검사 결과 해석은 의료진과 상담해 주세요."}
  ```

* **Status Code**:

  * `200 OK`: 응답/스트림 시작 성공

  * `400 Bad Request`: 빈 메시지 또는 최대 글자 수(500자) 초과 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료·토큰 종류 불일치 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: `HEALTH_DATA` 동의 미확보·철회 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)

  * `404 Not Found`: 만료되었거나 본인 세션이 아닌 `session_context_id` (`SR-003`)

  * `429 Too Many Requests`: 일일 사용자별 LLM 호출 횟수/토큰 상한 초과 (`RATE_LIMIT_EXCEEDED`, `NFR-108` 비용 통제)

* **관련 테이블 · 요구사항**: `wording_rules`, `llm_usage_logs`(원문·`user_id` 미포함), `safety_alerts` · `REQ-LLM-001~006`, `REQ-PRED-013`, `NFR-102`, `NFR-108`, `SR-004`, `SR-026`, `SR-030~033`, `SR-041`

* **LLM · RAG 의료 안전 · 세션 파기 및 출력 필터링 규칙 (`REQ-LLM-003~006`, `SR-030~033` 필수 적용)**:

  1. **입력 선행 필터링 및 응급 최우선 (`SR-033`, `SR-035`)**: `wording_rules`의 `EMERGENCY` 키워드 감지 시 LLM을 호출하지 않고 즉시 `safety_alert`(`EMERGENCY_119`, `MSG-021`) 이벤트를 최우선 반환한다.

  2. **금지 의료 행위 및 검사 해석 제한 (`REQ-LLM-004`, `SR-026`, `SR-030`)**: 진단 확정, 개인 혈액검사·혈압 수치에 대한 의학적 정상/비정상·원인 해석, 약물·보충제·호르몬 요법(MHT) 시작·중단·용량 변경 권고를 시스템 프롬프트와 입·출력 규칙 필터로 차단한다(혈압 안전 대응 역시 LLM이 아닌 규칙 기반으로만 처리 `#148`).

  3. **세션 문맥 휘발성 유지 · 종료 시 파기 · 지속 로그 금지 (`REQ-LLM-003`, `REQ-PRED-013`, `SR-004`, `SR-041`)**: 개인 식별정보, 사진 원본, 내부 AI 모델 추론 결과는 절대 전달하지 않으며, 대화 문맥은 현재 세션에서만 유지하고 세션 종료 시 원문·응답을 즉시 파기한다. **대화 이력 저장 및 대화 내용이 포함된 어떠한 지속 로그 저장도 금지**한다.

  4. **RAG 출처 명시 및 근거 미확보 처리 (`REQ-LLM-005`, `SR-031~032`)**: 근거 확보 시 `citations[]`에 `guideline_title`(지침명), `publisher`(발행 기관), `published_year`(발행 연도)를 반드시 포함하며, 근거 미확보 시 추측 생성하지 않고 근거 미확보 사실 안내와 함께 검수된 고정 문구(`event: fallback`)를 반환한다.

  5. **출력 안전 필터 적용 시점 및 실패 처리 (`REQ-LLM-006`)**: 출력 안전 필터(`wording_rules`: `BANNED_EXPRESSION`, `MEDICAL_BAN`, `HORMONE_BAN`)는 **① 전체 응답을 생성·검증 완료한 뒤 일괄(또는 SSE 단일/순차 이벤트로) 전송하는 방식**과 **② 문장·청크 단위 버퍼링 검증 후 스트리밍 전송하는 방식**을 모두 고려하며, 구체적인 전송·검증 방식은 LLM 담당자의 상세 설계에서 확정한다. 어느 방식이든 금칙 표현 적발·타임아웃·중간 실패 시에는 미검증·실패 응답을 노출하거나 세션 문맥·저장소에 남기지 않고 검수된 고정 안내 문구로 대체한다.

### 46. 코칭 대화 내역 조회 · MVP 제외

* **Method / Endpoint**: `GET /api/v1/coach/threads/{thread_id}/messages`

* **Description**: **최신 `REQ-LLM-003`(현재 세션 내 문맥 유지·종료 시 원문/응답 파기·대화 이력 지속 저장 금지) 정책에 따라 MVP 범위에서 제외(미구현)** 한다. 향후 별도 법률·개인정보 보관 정책(`TBD-029`, `TBD-030`) 개정으로 대화 보관이 허용·도입되는 확장 단계에서만 재검토하며, 도입 시 본인 열람·삭제 권리(`SR-003`, `SR-037`)를 보장한다.

* **인증**: - (MVP 미제공)

* **Status Code**: `404 Not Found` (MVP 미제공 엔드포인트)

* **관련 테이블 · 요구사항**: 미사용 (`REQ-LLM-003` 대화 이력 저장 금지) · `REQ-LLM-001`, `REQ-LLM-003`, `SR-003`, `SR-037`, `TBD-029~030`

### 47. 응급상황 및 이상 소견별 고정 안전 안내문 조회 · 필수

* **Method / Endpoint**: `GET /api/v1/safety/guides/{alert_type}`

* **Description**: 문진(02 구역), 지질검사·가정혈압 기록(02·03 구역), 실천 기록(04 구역), AI 코칭(05 구역) 응답에서 `safety_alert`가 반환되었을 때 화면 모달/전면 배너에 표시할 검증된 고정 행동 수칙(`message_templates.template_code`)과 전화 연결 정보를 조회한다(`SR-014`, `SR-033`, `SR-035`, `#137`, `#148`, `#179`).
  * `SBP ≤ DBP` 입력은 입력 오류로 우선 거부(칸 바뀜 안내만 표시)하고 수치 기반 안전 판정을 수행하지 않으며, 수정된 유효 입력값(`SBP > DBP`)에 대해 7개 혈압 구간 및 고·저혈압 동시 충족 예외 정책을 적용한다(단, 공통 응급 의심 증상은 수치·시점·입력 검증과 독립적으로 즉시 `EMERGENCY_119` 최우선 적용).
  * 단독 극심한 고혈압(`SBP ≥ 220`) 및 극심한 저혈압(`SBP < 80`)은 오타 확인·문진 없이 즉시 `EMERGENCY_119`를 반환하되, **극심한 고혈압이 포함된 동시 충족(`SBP ≥ 220 & DBP < 60`)은 예외로 일시 제한과 함께 즉시 고혈압 증상을 확인**하여 양성 시 `EMERGENCY_119`, 음성 시 입력값 확인·재측정(지속 시 긴급 의료진 평가 권고), 미응답 시 일시 제한 유지 + 증상 발생 시 즉시 119 및 신속한 의료진 평가 권고 안내를 제공한다.

* **인증**: 불필요 (세션 만료·동의 철회·미성년 제한 상태에서도 안전·응급 안내는 즉시 열람 가능해야 함 `#137`)

* **Request Header**: `Content-Type: application/json`

* **Request Parameter**:
  * Path `alert_type` (`Alert_type`: `EMERGENCY_119` | `REMEASURE` | `CONTACT_CLINICIAN` | `CLINIC_VISIT` | `CONSULT`)
  * Query `reason_code` (string, 선택, 최대 50자: 예 `EMERGENCY_SYMPTOM`, `BP_EXTREME_HIGH`, `BP_EXTREME_LOW`, `BP_VERY_HIGH`, `BP_HIGH`, `BP_ELEVATED`, `BP_LOW`, `CHECKUP_BP_OUT_OF_RANGE`, `LDL_OVER_160`, `LDL_OVER_190`, `LDL_TG_OVER_400`)

* **Request Body**: -

* **Response Body (`200 OK` — `EMERGENCY_119` 예시, 고정 템플릿 `MSG-021`)**:

  ```json
  {
    "alert_type": "EMERGENCY_119",
    "reason_code": "EMERGENCY_SYMPTOM",
    "template_code": "MSG-021",
    "title": "지금은 즉시 안전 확인과 응급 도움이 먼저입니다",
    "symptom_check_question": "갑작스러운 가슴 통증·압박감, 심한 호흡곤란, 급격한 의식 변화·실신, 한쪽 얼굴·팔다리 마비나 발음 어눌함, 시야 이상이 있으신가요?",
    "primary_action": {
      "label": "119에 즉시 전화하기",
      "action_type": "TEL",
      "value": "119"
    },
    "action_guides": [
      "혈압 재측정이나 일반 건강 코칭, 증상 호전을 기다리지 말고 즉시 119에 신고하거나 응급실을 방문하세요.",
      "하던 운동이나 일을 멈추고 앉거나 누워 편한 자세로 쉬면서 주변 사람이나 구급대의 도움을 받으세요(직접 운전 금지)."
    ],
    "disclaimer": "본 안내는 응급 안전을 위한 행동 수칙이며 의학적 진단을 확정하지 않습니다."
  }
  ```

  *(참고: `REMEASURE`는 일반 범위 밖 혈압 최초 측정 시 **1~2분간 안정 후 재측정** 안내를 반환하며, `CONTACT_CLINICIAN`·`CLINIC_VISIT`은 매우 높은 혈압·저혈압 재측정 지속 + 증상 음성 시 당일 의료진 상담·진료 안내를, `CONSULT`는 높은 혈압·일반 고혈압 지속 시 무리한 활동 자제·진료 상담 안내 및 지질 이상 소견 상담 안내를 반환한다.)*

* **Status Code**: `200 OK` / `404 Not Found` (정의되지 않은 `alert_type`)

* **관련 테이블 · 요구사항**: `message_templates`, `wording_rules`, `safety_alerts` · `SR-014`, `SR-033`, `SR-035`

### 48. 의료진 상담용 기간별 건강관리 리포트 생성 (스냅샷 미저장 · 실시간 집계) · P1

* **Method / Endpoint**: `POST /api/v1/reports`

* **Description**: 사용자가 선택한 집계 기간(`period_start` ~ `period_end`)과 포함 섹션(`include_sections`: `Report_section` 배열) 조건만 `health_reports` 테이블에 저장하고, **민감 데이터 사본(`summary_snapshot` JSON 및 영구 PDF 파일)은 DB·스토리지에 저장하지 않은 채 조회 시점의 최신 원본 기록(`checkup_records`, `health_logs`, `blood_pressure_logs`, `sleep_logs`, `mrs_logs`, `questionnaires.lipid_lowering_med`, `weekly_summaries`, `exercise_logs`)을 실시간으로 집계한 요약(`summary`)을 반환**한다(`REQ-RPT-001~002`, `SR-037`).
  * **최신 수정·삭제 즉시 반영 및 미기록·출처 구분 (`REQ-RPT-002`, `IN-064`, `SR-037`)**: 스냅샷을 저장하지 않으므로 사용자가 이후 원본 건강기록을 정정하거나 삭제하면 리포트 재조회(`50번`) 및 PDF 다운로드(`51번`) 시 변경·삭제된 최신 상태가 100% 자동 반영되어 삭제 전 값이 남지 않는다. 검진 혈압(`checkup_records`)과 가정혈압(`blood_pressure_logs`)은 출처를 구분하여 가정혈압 평균(`home_bp_summary`)에 검진 혈압을 섞지 않으며, 미입력·미측정 항목을 `'정상'`, `'증상 없음'` 또는 `0`(`0%`)으로 처리하지 않고 반드시 `'미기록'`(`null` 및 `unrecorded_sections`)으로 명확히 구분한다.

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 동의 철회 또는 미성년 확인 계정 `status = RESTRICTED`는 신규 리포트 생성 차단 `403`, 단 기존 생성본 목록 열람·삭제 등 정보주체 권리 경로는 유지 `SR-037`)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "period_start": "2026-09-01",
    "period_end": "2026-12-08",
    "include_sections": [
      "LIPID_CHECKUPS",
      "HEALTH_METRICS",
      "MENOPAUSE_SYMPTOMS",
      "MEDICATIONS",
      "LIFESTYLE_CHALLENGES"
    ]
  }
  ```

* **Response Body (`201 Created` — `summary`는 저장본이 아닌 요청 시점 최신 원본 실시간 계산 결과)**:

  ```json
  {
    "report_id": 45,
    "period_start": "2026-09-01",
    "period_end": "2026-12-08",
    "include_sections": [
      "LIPID_CHECKUPS",
      "HEALTH_METRICS",
      "MENOPAUSE_SYMPTOMS",
      "MEDICATIONS",
      "LIFESTYLE_CHALLENGES"
    ],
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
    "summary": {
      "lipid_summary": {
        "latest_checkup_date": "2026-11-15",
        "ldl_cholesterol": 136,
        "tg_status": "UNDER_400",
        "unit": "mg/dL",
        "checkup_bp_systolic": 122,
        "checkup_bp_diastolic": 78
      },
      "home_bp_summary": {
        "measured_days": 18,
        "avg_systolic": 125.4,
        "avg_diastolic": 80.1,
        "high_bp_alert_count": 1
      },
      "body_composition_summary": {
        "latest_weight_kg": 57.8,
        "latest_waist_cm": 80.5
      },
      "sleep_summary": null,
      "mrs_symptom_summary": null,
      "medication_summary": {
        "lipid_lowering_med": "YES"
      },
      "lifestyle_summary": {
        "avg_weekly_challenge_rate": 76,
        "avg_weekly_total_exercise_minutes": 145,
        "avg_weekly_moderate_plus_minutes": 130
      }
    },
    "computed_at": "2026-12-08T16:20:00+09:00",
    "disclaimer": "본 리포트는 조회 시점 기준 사용자가 직접 입력·기록한 최신 정보를 실시간 요약한 진료 상담용 참고 자료이며, 의학적 진단 결과서가 아닙니다. 기록하지 않은 항목은 '미기록'으로 표시되며 정상 또는 0을 의미하지 않습니다.",
    "created_at": "2026-12-08T16:20:00+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 리포트 조건 저장 및 실시간 집계 반환 완료

  * `400 Bad Request`: `period_start > period_end`, 미래 종료일 지정, 허용되지 않은 `Report_section`, 선택 기간 내 기록이 전무하여 요약할 데이터가 0건인 경우 (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: 건강정보 동의 미확보·철회 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `health_reports`(`id`, `user_id`, `period_start`, `period_end`, `include_sections`, `created_at`만 저장), `checkup_records`, `health_logs`, `blood_pressure_logs`, `sleep_logs`, `mrs_logs`, `questionnaires`(`lipid_lowering_med`), `weekly_summaries`, `exercise_logs` · `REQ-RPT-001~002`, `REQ-PRED-013`, `REQ-LOG-006`, `REQ-LOG-008`, `IN-064`, `DR-021`, `DR-023`, `SR-012`, `SR-015`, `SR-037`, `SR-043`, `TBD-024`, `TBD-030`

* **비고**:
  * **스냅샷 미저장 원칙 (1안 확정 · ERD v3.0 동기화 완료)**: `health_reports` 테이블에는 리포트 생성 조건(`period_start`, `period_end`, `include_sections`)만 저장하고 `summary_snapshot`, `pdf_url`, `status` 컬럼은 두지 않는다. `HEALTH_METRICS` 섹션 선택 시 가정혈압·체중·실측 허리둘레와 함께 건강 기록으로 이동한 수면 시간(`sleep_summary`)을 함께 집계하며, `MEDICATIONS` 섹션은 기간별 복약 변경 이력(`IN-068` 폐기) 대신 `questionnaires.lipid_lowering_med`의 현재 복용 상태만 표시한다. 회원 탈퇴·건강정보 동의 철회 시 `health_reports` 조건 행도 즉시 삭제한다(`TBD-030`, `#151`).
  * 내부 AI 예측 추론 결과(확률·등급·SHAP) 및 입력 사전 미등재 항목(TC·HDL·TG 원시 수치, 허리 추정치, 목표 LDL 수치, 상세 약물명·용량)은 리포트에 일절 포함하지 않으며, 미기록 구간·항목은 절대 `0`이나 `'정상'`으로 채우지 않는다(`REQ-PRED-013`, `REQ-RPT-002`, `SR-012~015`).

### 49. 생성된 건강관리 리포트 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/reports`

* **Description**: 본인이 생성해 둔 의료진 상담용 건강관리 리포트 조건(`period_start`, `period_end`, `include_sections`) 목록을 최신순으로 조회한다. 건강정보 동의 철회 또는 미성년 확인 계정(`status = RESTRICTED`)이라도 정보주체 본인 열람 권리 행사로 조회 가능하다(`SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**: `page` (기본 `1`), `size` (기본 `10`, 최대 `100`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "report_id": 45,
        "period_start": "2026-09-01",
        "period_end": "2026-12-08",
        "include_sections": [
          "LIPID_CHECKUPS",
          "HEALTH_METRICS",
          "MENOPAUSE_SYMPTOMS",
          "MEDICATIONS",
          "LIFESTYLE_CHALLENGES"
        ],
        "created_at": "2026-12-08T16:20:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 10
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-001`, `SR-003`, `SR-037`, `TBD-030`

### 50. 건강관리 리포트 상세 조회 (조회 시점 최신 원본 실시간 계산) · P1

* **Method / Endpoint**: `GET /api/v1/reports/{report_id}`

* **Description**: 특정 `report_id`에 저장된 기간·섹션 조건을 바탕으로 **조회 시점(`computed_at`)의 최신 원본 건강기록을 실시간으로 다시 집계하여 요약 데이터(`summary`)를 반환**한다(`REQ-RPT-001~002`). 원본 기록이 수정·삭제된 경우 별도 재생성 절차 없이 즉시 최신 상태가 반영되며, 생성 이후 기간 내 모든 원본 기록이 삭제된 경우에도 과거 값을 남기지 않고 모든 섹션을 `'미기록'`(`recorded_sections: []`, `summary` 하위 필드 `null`) 상태로 반환한다(`SR-037`).

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 동의 철회 또는 미성년 제한 계정 `status = RESTRICTED`는 실시간 건강 집계 조회 차단 `403`, `REQ-AUTH-004`)

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `report_id` (bigint)

* **Request Body**: -

* **Response Body (`200 OK`)**: 48번(`POST /api/v1/reports`) 응답 본문과 동일 (`computed_at`은 현재 조회 시각으로 갱신)

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (존재하지 않거나 타인 소유의 `report_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_reports` 및 원천 건강기록 테이블 실시간 조회 · `REQ-RPT-001~002`, `SR-003`, `SR-015`, `SR-037`, `TBD-030`

### 50-1. 생성된 건강관리 리포트 항목 삭제 · P1

* **Method / Endpoint**: `DELETE /api/v1/reports/{report_id}`

* **Description**: 사용자가 본인의 리포트 목록에서 특정 `report_id` 항목(`health_reports` 행)을 삭제한다. 동의 철회 또는 미성년 확인 계정(`status = RESTRICTED`)이라도 본인 정보 삭제 권리 행사로 호출 가능하다(`SR-037`, `TBD-030`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `report_id` (bigint)

* **Response Body (`204 No Content`)**: (본문 없음)

* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `report_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `health_reports` · `REQ-RPT-001`, `SR-003`, `SR-037`, `TBD-030`

### 51. 건강관리 리포트 PDF 다운로드 (실시간 렌더링 · 영구 미보관) · P2

* **Method / Endpoint**: `GET /api/v1/reports/{report_id}/pdf`

* **Description**: 진료실 지참·인쇄용으로 **요청 시점의 최신 원본 건강기록을 실시간 집계(`50번`과 동일 로직)하여 즉시 PDF(`application/pdf` 바이너리 스트림)로 렌더링해 반환**한다(`REQ-RPT-003`). **스토리지에 PDF 파일을 영구 저장(`pdf_url`)하지 않으므로** 원본 건강기록 정정·삭제 또는 리포트 삭제 후 이전 수치 사본이 남지 않는다(`SR-037` — 서버 렌더링 중 임시 파일을 사용하는 경우 응답 전송 즉시 파기 및 비정상 종료 시 최대 30분 이내 강제 파기). *(P2 기능으로 현재 서버는 `report_id` 존재·소유 확인(`404`) 후 `501 NOT_IMPLEMENTED` "준비 중"을 반환한다 `#137`.)*

* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 동의 철회 또는 미성년 제한 시 신규 PDF 생성 차단 `403`)

* **Request Header**: `Authorization: Bearer {access_token}`, `Accept: application/pdf`

* **Request Parameter (Path)**: `report_id` (bigint)

* **Request Body**: -

* **Response (`200 OK` · `Content-Type: application/pdf`)**:
  * Header: `Content-Disposition: attachment; filename="welloop_report_20260901_20261208.pdf"`
  * Body: 실시간 생성된 PDF 바이너리 스트림 (DB·스토리지 미보관)

* **Status Code**: `200 OK` / `400 Bad Request` (해당 기간 내 모든 원본 기록이 삭제되어 출력할 데이터가 0건인 경우 `EMPTY_REPORT_DATA`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`) / `404 Not Found` (존재하지 않거나 타인 소유의 `report_id` 접근 시 `SR-003`) / `501 Not Implemented` (`NOT_IMPLEMENTED` — P2 서버 PDF 렌더링 구현 전 `#137`)

* **관련 테이블 · 요구사항**: `health_reports` 및 원천 건강기록 테이블 실시간 조회 · `REQ-RPT-003`, `SR-003`, `SR-015`, `SR-037`, `TBD-024`, `TBD-030`

### 51-1. 식단 사진 음식명 후보 인식 및 체크 항목 제안 (원본 미보관 · 사진 앨범 없음) · P1

* **Method / Endpoint**: `POST /api/v1/diet-analyses/photo-recognize`

* **Description**: 사용자가 촬영·업로드한 음식 사진에서 음식명 후보(`detected_candidates`)와 식단 챌린지(`DIT-10` 양은 도시락 · 가정통신문 + 일일 식사 확인 표)용 확인 항목 체크 제안(`suggested_item_codes`)만 추출하여 사용자 확인·수정 화면으로 임시 반환한다(`REQ-FOOD-001`, `REQ-FOOD-003`, 챌린지 설계 v0.3 §5.1). **정밀 칼로리·세부 영양성분·중량·섭취량(`IN-083` 폐기) 추정은 수행하지 않으며, 사진은 서버와 단말 앱 어디에도 보관하지 않고(식단 사진 앨범 미도입) 인식·확인 즉시 삭제한다(`SR-039`, `TBD-036`).** *(구현: 외부 이미지 인식은 OpenAI `gpt-4.1-mini`(서버 환경변수 `OPENAI_API_KEY`·`FOOD_VISION_MODEL`)를 쓴다. 키가 비어 있으면 동의 확인 뒤 본문을 읽지 않고 `501 NOT_IMPLEMENTED`로 직접 입력을 안내한다(`#137`). 음식명 후보는 외부 인식이, 체크 제안은 서버 규칙(`diet_suggest`)이 정한다. `DIT-02`·`DIT-06`은 사진으로 알 수 없어 제안하지 않는다.)*
  * **이미지 보안 · 파기 및 외부 인식 서비스 필수 조건 (`SR-039`, `SR-041`, `SR-042`)**:
    1. **메타데이터 제거 및 서버 측 확인**: 클라이언트 업로드 시뿐 아니라 **서버 수신 즉시 이미지의 EXIF 등 메타데이터(GPS 위치·촬영 시각·단말기 식별 정보 등) 제거 여부를 확인하고 강제 제거(재인코딩/스트립)** 한 뒤에만 인식 파이프라인에 전달한다.
    2. **즉시 파기 및 비정상 종료 시 최대 30분 이내 강제 파기**: 정상 인식 완료 후뿐 아니라 인식 실패·타임아웃·사용자 취소·검증 오류 시에도 원본 및 임시 파일·캐시를 즉시 파기하며, **프로세스 크래시·비정상 종료 등 예외 상황에서도 잔여 임시 파일이 최대 30분 이내에 반드시 파기되도록 만료 정리(TTL/배치)를 적용**한다. 외부 인식 호출량·지연시간은 원문·식별자 없이 `llm_usage_logs`(`feature = 'FOOD_RECOGNITION'`)에 집계한다(`NFR-108`).
    3. **외부 서비스 검토 전 합성 데이터 전용 제한**: 외부 이미지 인식 서비스의 개인정보 처리위탁·국외 이전 해당 여부, 제공자의 원본 미보관·재학습 미사용 보장 등 법적·계약적 검토(`SR-041`, `TBD-029`, `TBD-030`)가 완료되기 전까지는 실제 사용자 사진을 외부 서비스로 전송하지 않으며 **개발·시연·검증에는 합성 데이터(또는 적법하게 확보된 비개인 테스트 이미지)만 사용**한다(사진 외 개인 식별정보 동시 전송 금지). 실제 사용자 음식 사진 처리 전에는 `SR-042`(동의·접근통제·파기·처리방침 등) 출시 조건을 충족해야 한다.

* **인증**: 필요 (`HEALTH_DATA` 및 ERD v3.0 기준 **`IMAGE_PROCESSING`** 사전 동의 필수 — 미동의·철회 시 `403 CONSENT_REQUIRED`)

* **Request Header**: `Content-Type: multipart/form-data`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body (`multipart/form-data`)**:

  * `image` (file, 필수: `jpg`, `jpeg`, `png`, `webp` — 매직 바이트 검증, 최대 **10MB**)

* **Response Body (`200 OK` — DB 및 스토리지 미저장, 확인 화면 프리필 데이터)**:

  ```json
  {
    "input_source": "PHOTO_CONFIRMED",
    "detected_candidates": [
      { "food_name": "고등어구이", "confidence": "high", "alternatives": [] },
      { "food_name": "잡곡밥", "confidence": "high", "alternatives": [] },
      { "food_name": "된장찌개", "confidence": "medium", "alternatives": [] },
      { "food_name": "시금치나물", "confidence": "high", "alternatives": [] },
      { "food_name": "배추김치", "confidence": "low", "alternatives": ["깍두기", "총각김치"] }
    ],
    "suggested_item_codes": [
      "DIT-01",
      "DIT-03",
      "DIT-04",
      "DIT-05"
    ],
    "suggestion_basis": [
      { "item_code": "DIT-01", "food_names": ["고등어구이"] },
      { "item_code": "DIT-03", "food_names": ["잡곡밥"] },
      { "item_code": "DIT-04", "food_names": ["시금치나물", "배추김치"] },
      { "item_code": "DIT-05", "food_names": ["고등어구이"] }
    ],
    "requires_user_confirmation": true,
    "notice": "찾은 음식과 체크 제안이 맞는지 확인·수정한 뒤 저장해 주세요. 올린 사진은 음식 이름을 찾은 뒤 바로 지웠어요."
  }
  ```

  * `confidence`(`high`/`medium`/`low`): `low`는 확인 화면에서 "이 음식이 맞나요?"로 따로 묻고 `alternatives`(최대 3개) 중에서 바꿀 수 있게 한다. 음식은 최대 10개, 이름은 30자까지.
  * `suggestion_basis`: 체크 제안마다 근거 음식명(화면 "찾은 음식: 고등어구이"). 사용자가 근거 음식을 모두 빼면 화면에서 그 제안을 숨긴다.

* **Status Code**:

  * `200 OK`: 음식명 후보 추출 성공 (반환 즉시 원본·임시 파일 파기)

  * `400 Bad Request`: 지원하지 않는 이미지 확장자·매직 바이트 불일치 (`VALIDATION_ERROR` — 수신된 임시 파일 즉시 파기)

  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: `HEALTH_DATA` 또는 `IMAGE_PROCESSING` 사전 동의 미확보·철회 (`CONSENT_REQUIRED`), 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)

  * `413 Payload Too Large`: 이미지 파일 크기 상한(10MB) 초과 (`FILE_TOO_LARGE` — 즉시 차단 및 버퍼 파기 `NFR-101`)

  * `422 Unprocessable Entity` / `501 Not Implemented` / `503 Service Unavailable`: 음식 미인식(`OCR_RECOGNITION_FAILED`), 외부 인식 서버 연동 전(`501 NOT_IMPLEMENTED`, `#137`) 또는 외부 이미지 인식 일시 장애·시간 초과(`503 OCR_UNAVAILABLE`) — **원본·임시 파일 즉시 파기** 후 프론트엔드에서 직접 입력(`52번` 및 `04 구역 36-1번` 직접 체크)으로 즉시 전환 (`NFR-102`)

* **관련 테이블 · 요구사항**: 미저장(사용자 확인 후 52번 및 04 구역 36-1번 API에서 저장), `llm_usage_logs` · `REQ-FOOD-001`, `REQ-FOOD-003`, `NFR-101~102`, `NFR-108`, `SR-039`, `SR-041~042`, `TBD-029`, `TBD-030`, `TBD-036`

### 52. 식단 기록 저장 및 일반 식습관 안내 (`meal_logs` · `meal_items`) · P1

* **Method / Endpoint**: `POST /api/v1/diet-analyses`

* **Description**: 직접 입력(`DIRECT`) 또는 사진 인식(`51-1번`) 후 사용자가 확인·수정한 음식명 목록(`foods`), 식사 구분(`meal_type`), 실제 섭취 일시(`eaten_at`, 신규 과거 기록은 최근 7일 이내)를 `meal_logs` 및 `meal_items`에 저장하고 일반적인 식습관 참고 안내(`feedback_content`)를 제공한다(`REQ-FOOD-001~002`, `SR-018`). **정량 영양 분석·칼로리 계산을 수행하지 않으므로 섭취량·단위(`IN-083` 폐기, `#111`)는 수집하지 않으며, 식사 단위의 단정적 적합도 등급은 제공하지 않고, 음식 사진 원본은 보관하지 않으며, 식단 기록 저장만으로 `DIT-10` 챌린지 확인 항목 달성을 자동 확정하지 않는다(`REQ-FOOD-001~003`, `SR-039`).**

* **인증**: 필요 (`HEALTH_DATA` 동의 필수)

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter**: -

* **Request Body**:

  ```json
  {
    "input_source": "PHOTO_CONFIRMED",
    "is_user_confirmed": true,
    "meal_type": "LUNCH",
    "eaten_at": "2026-12-08T12:30:00+09:00",
    "foods": [
      { "food_name": "고등어구이" },
      { "food_name": "잡곡밥" },
      { "food_name": "된장찌개" },
      { "food_name": "시금치나물" }
    ]
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "diet_analysis_id": 33,
    "input_source": "PHOTO_CONFIRMED",
    "meal_date": "2026-12-08",
    "meal_type": "LUNCH",
    "foods": [
      { "food_name": "고등어구이" },
      { "food_name": "잡곡밥" },
      { "food_name": "된장찌개" },
      { "food_name": "시금치나물" }
    ],
    "feedback_content": "등푸른생선(불포화지방)과 통곡물·채소(식이섬유)가 포함되어 건강한 식습관 형성에 도움이 되는 구성입니다. 국물 요리는 건더기 위주로 드시면 더욱 좋습니다.",
    "challenge_auto_completed": false,
    "eaten_at": "2026-12-08T12:30:00+09:00",
    "disclaimer": "식단 기록 안내는 일반적인 식습관 참고 정보이며, 정밀 영양소 분석이나 의학적 식사 처방을 대체하지 않습니다.",
    "created_at": "2026-12-08T12:31:05+09:00"
  }
  ```

* **Status Code**:

  * `201 Created`: 식단 기록 및 일반 식습관 안내 저장 성공

  * `400 Bad Request`: `foods` 빈 배열, `food_name` 누락, `is_user_confirmed`가 `true`가 아닌 경우, 신규 과거 기록이 최근 7일 범위를 초과한 경우, 허용되지 않은 `meal_type` (`VALIDATION_ERROR`)

  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)

  * `403 Forbidden`: 동의 미확보·철회 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)

* **관련 테이블 · 요구사항**: `meal_logs`, `meal_items` · `REQ-FOOD-001~003`, `REQ-LLM-003`, `NFR-102`, `SR-018~019`, `SR-039`, `TBD-017`, `TBD-036`

### 53. 식단 기록 목록 조회 · P1

* **Method / Endpoint**: `GET /api/v1/diet-analyses`

* **Description**: 사용자가 확인·저장한 식단 기록(`meal_logs`, `meal_items`: 음식명·식사 구분·섭취 일시) 및 일반 식습관 안내 이력을 최신 섭취 일시(`eaten_at`) 순으로 조회한다(`REQ-FOOD-001~002`). 식단 사진 앨범은 두지 않으며, 날짜별 닫은 양은 도시락 그림 재구성은 `04 구역 36-3번`(`GET /api/v1/challenges/active/{user_challenge_id}/checklist`)을 함께 사용한다(챌린지 설계 v0.3 §5.1). 동의 철회·미성년 확인 계정(`status = RESTRICTED`)이라도 저장된 본인 식단 기록 열람 권리 행사로 조회할 수 있다(`SR-037`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Query)**:
  * `from_date` (`YYYY-MM-DD`, 선택): `meal_date` 기준 시작일
  * `to_date` (`YYYY-MM-DD`, 선택): `meal_date` 기준 종료일
  * `meal_type` (`Meal_type`, 선택)
  * `page` (integer, 선택, 기본 `1`)
  * `size` (integer, 선택, 기본 `20`, 최대 `100`)

* **Request Body**: -

* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "diet_analysis_id": 33,
        "input_source": "PHOTO_CONFIRMED",
        "meal_date": "2026-12-08",
        "meal_type": "LUNCH",
        "foods": [
          { "food_name": "고등어구이" },
          { "food_name": "잡곡밥" },
          { "food_name": "된장찌개" },
          { "food_name": "시금치나물" }
        ],
        "feedback_content": "등푸른생선(불포화지방)과 통곡물·채소(식이섬유)가 포함되어 건강한 식습관 형성에 도움이 되는 구성입니다. 국물 요리는 건더기 위주로 드시면 더욱 좋습니다.",
        "eaten_at": "2026-12-08T12:30:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 20
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)

* **관련 테이블 · 요구사항**: `meal_logs`, `meal_items` · `REQ-FOOD-001~002`, `SR-003`, `SR-037`, `TBD-036`

### 53-1. 식단 기록 수정 · P1

* **Method / Endpoint**: `PATCH /api/v1/diet-analyses/{diet_analysis_id}`

* **Description**: 본인이 저장한 식단 기록의 식사 구분(`meal_type`), 섭취 일시(`eaten_at`), 음식명 목록(`foods[]`)을 정정하고, **수정된 항목명(`changed_fields`, 이전 원시값 미보존)과 시각을 `record_change_logs`(`changed_at + 30일` 만료 파기)에 기록**한다(`REQ-FOOD-001~002`, `REQ-LOG-005`, `SR-037`).

* **인증**: 필요

* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `diet_analysis_id` (bigint)

* **Request Body**:

  ```json
  {
    "meal_type": "LUNCH",
    "foods": [
      { "food_name": "고등어구이" },
      { "food_name": "잡곡밥" },
      { "food_name": "시금치나물" }
    ]
  }
  ```

* **Response Body (`200 OK`)**: 수정된 식단 기록 객체 반환 (52번 응답 구조와 동일 + `updated_at`)

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `diet_analysis_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `meal_logs`, `meal_items`, `record_change_logs` · `REQ-FOOD-001~002`, `REQ-LOG-005`, `SR-003`, `SR-037`

### 53-2. 식단 기록 삭제 · P1

* **Method / Endpoint**: `DELETE /api/v1/diet-analyses/{diet_analysis_id}`

* **Description**: 본인이 저장한 식단 기록(`meal_logs` 및 하위 `meal_items`) 1건을 삭제하고, **`record_change_logs`에 삭제 메타데이터(`record_table = 'meal_logs'`, `change_type = 'DELETE'`, `changed_at + 30일` 만료 파기, 원시값 미보존)**를 남긴다(`REQ-FOOD-001~002`, `REQ-LOG-005`). 동의 철회 또는 미성년 확인 계정(`status = RESTRICTED`)이라도 본인 기록 삭제 권리 행사로 호출 가능하다(`SR-037`, `TBD-030`).

* **인증**: 필요

* **Request Header**: `Authorization: Bearer {access_token}`

* **Request Parameter (Path)**: `diet_analysis_id` (bigint)

* **Response Body (`204 No Content`)**: (본문 없음)

* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `diet_analysis_id` 접근 시 `SR-003`)

* **관련 테이블 · 요구사항**: `meal_logs`, `meal_items`, `record_change_logs` · `REQ-FOOD-001~002`, `REQ-LOG-005`, `SR-003`, `SR-037`, `TBD-030`

### 📋 05 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
| ----- | ----- | ----- | ----- |
| 1 | 외부 LLM·음식 이미지 인식 개인정보 처리 및 구현 범위 | `TBD-029`, `TBD-030`, `SR-039`, `SR-041~042`, `REQ-LLM-003`, `REQ-FOOD-001` | 대화 이력·지속 로그 저장 금지(`46번 MVP 제외`) 및 PR #81 기준 LLM 코칭(`44·45번`) 구현 보류, 식단 사진 인식(`51-1번`) 연동 전 `501` 처리 반영 완료. 외부 인식 위탁·국외 이전 검토 전에는 합성 데이터만 사용 |
| 2 | LLM 출력 안전 필터 전송 방식 및 7개 혈압 구간 안전 가이드 정합 | `TBD-031`, `REQ-LLM-004~006`, `SR-032~033`, `SR-035`, `#148` | `47번` 고정 안전 안내문을 7개 혈압 구간(`≥220`, `>180/>120`, `≥160/≥100`, `≥135/≥85`, `<90/<60`, `<80`)에 정합 완료. 코칭 재개 시 전체 응답 검증 후 전송 vs 청크 버퍼링 스트리밍 방식 확정 필요 |
| 3 | 상담용 리포트 실시간 집계(1안) 확정 및 PDF 구현 범위 | `TBD-024`, `TBD-026`, `TBD-030`, `REQ-RPT-001~003`, `IN-064`, `SR-037` | 1안(스냅샷·영구 PDF 미저장 · 조회 시 최신 원본 실시간 재계산, `50-1번` 삭제 포함), 검진·가정혈압 출처 구분 및 `questionnaires.lipid_lowering_med` 참조 반영 완료. P2 PDF 다운로드(`51번`, 현재 `501`) 구현 시점 확인 |
| 4 | 식단 섭취량 폐기(`#111`) 및 사진 앨범 미도입 확정 동기화 | `TBD-036`, `TBD-037`, `IN-083`, `IN-085`, `REQ-FOOD-001~003` | 섭취량·단위(`amount`, `amount_unit`) 삭제 및 로컬 식단 앨범 미도입 확정 반영 완료. 식단 피드백(`feedback_content`, `DR-028`) 고정 문구(`message_templates`) 매핑 확인 필요 |

<!-- 05 END -->