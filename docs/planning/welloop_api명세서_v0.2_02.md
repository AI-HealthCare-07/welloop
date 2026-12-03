# WELLOOP API 명세서 v0.2 — 영역 02 (초기 건강 평가·혈중 지질검사 입력)

## 02. 초기 건강 평가 및 혈중 지질검사 입력

* **관련 테이블**: `users`(`gender` 재사용), `questionnaires`, `checkup_records`, `record_change_logs`, `safety_alerts`, `model_determinations`, `determination_reasons`
* **관련 요구사항**: `REQ-ASMT-001~009`, `REQ-LOG-003~006`, `DR-014`, `DR-021~023`, `DR-029`, `NFR-103`, `SR-014`, `SR-020`, `SR-035`, `SR-037`, `SR-039`, `SR-041`, `SR-043`
* **공통 Enum 정의**:
  * `Gender` *(12/2 결정 · 회원가입 시 필수 입력된 `users.gender` 재사용)*: `FEMALE` (여성) / `MALE` (남성 — C 분기 안내 대상)
  * `Menopause_status` *(ERD v3.0 · 요구사항 §3.2 5단계)*: `PRE` (폐경 전) / `EARLY_PERI` (폐경 이행기 초기) / `LATE_PERI` (폐경 이행기 후기) / `POST` (폐경 후) / `UNDETERMINED` (판정 불가 — B 분기로 가지 않음, `MENOPAUSE_UNKNOWN` C 분기)
  * `Yes_no_unknown` *(ERD v3.0 · 3.3)*: `YES` (예 / 해당 / 현재 사용) / `NO` (아니오 / 미해당 / 미사용) / `UNKNOWN` (모름 — 미해당으로 처리하지 않음)
  * `Symptom_days_2w` *(ERD v3.0 · `IN-014~015` SWAN 5구간, 구간 단순화 금지)*: `NONE` (지난 2주 전혀 없었다) / `DAYS_1_5` (1~5일) / `DAYS_6_8` (6~8일) / `DAYS_9_13` (9~13일) / `DAILY` (매일)
  * `Smoking_status` *(ERD v3.0 · `IN-016`)*: `NEVER` (비흡연) / `FORMER` (과거 흡연) / `CURRENT` (현재 흡연)
  * `Intensity` *(ERD v3.0 · `IN-046`)*: `LIGHT` (가벼움) / `MODERATE` (중강도) / `VIGOROUS` (고강도)
  * `Exercise_restriction` *(ERD v3.0 · `IN-048`, `SR-020`)*: `NONE` (제한 없음) / `LIGHT_WALK_OK` (가벼운 걷기 가능 → `LIGHT` 챌린지만) / `SEATED_ONLY` (앉아서만 가능 → `ACT-04`만) / `PROHIBITED` (운동하지 말라고 함 → 신체활동 추천·선택 차단) / `UNKNOWN` (잘 모름 → 신체활동 추천·선택 차단)
  * `Bp_source` *(ERD v3.0 · `DR-014`)*: `CLINIC` (병원·검진기관 측정 `checkup_records`) / `HOME` (가정 측정 `blood_pressure_logs`)
  * `Tg_status` *(ERD v3.0 · `DR-021` 동일 검사 시점 TG 상태 — 원시 수치 미저장)*: `UNDER_400` (400 mg/dL 미만) / `OVER_400` (400 mg/dL 이상 — C 분기 및 진료 상담 안내) / `UNKNOWN` (미확인 — 400 미만으로 간주하지 않음, 확인 권장)
  * `Checkup_input_source` *(ERD v3.0 · `REQ-ASMT-004`, `REQ-ASMT-008~009`)*: `DIRECT` (직접 수치 입력 후 확인) / `OCR_CONFIRMED` (검진 결과지 사진·PDF 인식 후 사용자 확인)

### 02 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 14 | `POST` | `/api/v1/questionnaires` | 초기 건강 평가 저장 (가입 시 입력한 `gender` 재사용 · Q0 통합 · ERD v3.0 컬럼 정합) | P0 (중간저장 P1) | REQ-ASMT-001~007, DR-014, DR-023, SR-043 |
| 15 | `GET` | `/api/v1/questionnaires/draft` | 작성 중인 초기 건강 평가(임시 저장본) 조회 (30일 보관 후 파기) | P1 | REQ-ASMT-007 |
| 16 | `GET` | `/api/v1/questionnaires/latest` | 가장 최근 완료된 초기 건강 평가 조회 | P0 | REQ-ASMT-001~006, SR-037 |
| 16-1 | `POST` | `/api/v1/checkups/ocr-extract` | 검진 결과지 업로드·항목 추출 (메타데이터 제거 · 즉시/최대 30분 내 파기) | P0 | REQ-ASMT-008~009, SR-039, SR-041 |
| 17 | `POST` | `/api/v1/checkups` | 혈중 지질검사 및 검진 수치 확인 후 저장 (`input_source`, `confirmed_at` 기록) | P0 | REQ-ASMT-004, REQ-ASMT-009, REQ-LOG-003~004, DR-021~022, NFR-103 |
| 18 | `PATCH` | `/api/v1/checkups/{record_id}` | 입력한 검사 결과 수정 (`record_change_logs` 30일 메타데이터 기록 및 재판정) | P0 | REQ-LOG-005, REQ-PRED-005, TBD-018 |
| 18-1 | `DELETE` | `/api/v1/checkups/{record_id}` | 입력한 검사 결과 삭제 (`record_change_logs` 30일 메타데이터 기록 및 재판정) | P0 | REQ-LOG-005, REQ-PRED-005, SR-037, TBD-018 |
| 19 | `GET` | `/api/v1/checkups` | 내 혈중 지질검사 결과 이력 목록 조회 | P0 | REQ-LOG-006, REQ-DASH-001, SR-037 |

### 14. 초기 건강 평가 저장 (최종 제출 및 중간 저장) · P0

* **Method / Endpoint**: `POST /api/v1/questionnaires`
* **Description**: 입력 사전(3장 `IN-013~016`, `IN-023~028`, `IN-041~052`) 및 ERD v3.0 `questionnaires` 테이블에 정의된 모델 적용 조건(폐경 단계 `menopause_status`, **Q0 월경 기반 분류 제한 조건 통합 문항 `menstrual_confounder`**, 고LDL 진단·현재 지질강하제 복용·모델 2 과거 지질 이력 `past_lipid_history`), SWAN 5구간 홍조·야간발한 빈도, 흡연, 키·체중, 식습관 5문항, 신체활동·운동 제한, 식이 제한, 간접흡연, 야외활동, 증상 불편도 3종을 수집한다(`REQ-ASMT-001~007`, `SR-043`).
  * **성별(`users.gender`) 재사용 (12/2 결정)**: 성별은 회원가입(`POST /api/v1/auth/signup`) 시 필수로 입력받은 `users.gender`(`FEMALE` | `MALE`)를 그대로 재사용하므로 초기 건강 평가 요청 본문에서 중복 수집하지 않는다(남성 가입자는 폐경·월경 관련 여성 전용 문항 없이 필요한 생활습관 문항만 작성 가능 `REQ-ASMT-001`).
  * *(참고: 모델 입력용 실측 허리둘레·수축기 혈압·LDL-C는 ERD v3.0 구조에 따라 `checkup_records`·`health_logs`·`blood_pressure_logs` 테이블에서 측정일·출처와 함께 관리하며, 초기 평가 흐름에서 현재 실측 허리둘레·혈압을 함께 입력받는 경우 해당 기록 API 또는 내부 트랜잭션으로 각각의 테이블에 분리 저장한다.)*
* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 미동의·철회 시 `403 CONSENT_REQUIRED`, 미성년 확인 계정 `status = RESTRICTED`는 `403 USER_RESTRICTED`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body**:

  ```json
  {
    "questionnaire_id": null,
    "is_completed": true,
    "menopause_status": "EARLY_PERI",
    "menstrual_confounder": "NO",
    "high_ldl_diagnosed": "NO",
    "lipid_lowering_med": "NO",
    "past_lipid_history": "NO",
    "hot_flash_days": "DAYS_1_5",
    "night_sweat_days": "NONE",
    "smoking_status": "NEVER",
    "height": 160.5,
    "weight": 58.0,
    "diet_fatty_meat_freq": 2,
    "diet_fried_snack_freq": 1,
    "diet_veg_grain_freq": 5,
    "diet_fish_freq": 2,
    "diet_soup_habit": 1,
    "exercise_days_per_week": 3,
    "exercise_minutes": 30,
    "exercise_intensity": "MODERATE",
    "sedentary_long": "YES",
    "exercise_restriction": "NONE",
    "diet_restriction": "NO",
    "quit_intention": null,
    "shs_home": false,
    "shs_work": false,
    "shs_other": false,
    "outdoor_activity_freq": 3,
    "hot_flash_discomfort": 2,
    "night_sweat_discomfort": 0,
    "sleep_disturbance_discomfort": 1,
    "has_emergency_symptom": false
  }
  ```

* **Response Body (`201 Created` / 기존 임시저장 갱신 시 `200 OK`)**:

  ```json
  {
    "questionnaire_id": 105,
    "is_completed": true,
    "gender": "FEMALE",
    "menopause_status": "EARLY_PERI",
    "menstrual_confounder": "NO",
    "bmi": 22.5,
    "safety_alert": null,
    "completed_at": "2026-11-26T14:10:00+09:00",
    "created_at": "2026-11-26T14:05:00+09:00",
    "updated_at": "2026-11-26T14:10:00+09:00"
  }
  ```

* **Status Code**:
  * `201 Created` / `200 OK`: 초기 건강 평가(또는 임시 저장본) 저장 성공
  * `400 Bad Request`: 허용되지 않은 Enum 값, 물리적 허용 범위(§3.6 신체계측 기준) 밖 수치, `smoking_status != "CURRENT"`인데 `quit_intention`이 전달된 경우 (`VALIDATION_ERROR`)
  * `401 Unauthorized`: 토큰 없음·만료·토큰 종류 불일치 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: 건강정보 별도 동의(`HEALTH_DATA`) 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `users`(`gender`), `questionnaires`, `safety_alerts` · `REQ-ASMT-001~007`, `DR-014`, `DR-023`, `DR-029`, `NFR-103`, `SR-001`, `SR-020`, `SR-035`, `SR-043`
* **비고**:
  * **가입 성별 재사용 및 정정 경로 (`REQ-ASMT-001`, `REQ-AUTH-004`)**: 성별은 `users.gender`를 자동으로 불러와 적용하며(응답의 `gender`는 `users.gender` 조회값), 성별 정정이 필요한 경우 `PATCH /api/v1/users/me`(6번 API)를 통해 수정한다.
  * **Q0 월경 기반 분류 제한 조건 통합 및 최소 수집 (`REQ-ASMT-005`, `IN-024~025`, `SR-043`)**: 자궁·난소 수술, 호르몬제 복용, 임신·수유 등 월경 기반 폐경 분류 제한 조건은 개별 사유나 수술일·약물명을 묻거나 저장하지 않고 **`menstrual_confounder` 통합 문항 하나(`YES` / `NO` / `UNKNOWN`)**로만 수집한다. `YES` 또는 `UNKNOWN`이면 판정 사유 코드 `MENSTRUAL_CONFOUNDER`(C 분기)로 처리한다. 또한 Q1·Q2 원본 응답이나 마지막 월경 날짜는 저장하지 않고 산출된 `menopause_status` 5단계만 저장한다(`IN-013`, `IN-023`).
  * **미응답·모름 처리 및 초안 파기 (`REQ-ASMT-007`, 3.3)**: 모든 문항은 `nullable`(미응답)을 허용하되 미응답이나 `UNKNOWN`을 임의로 `0`·평균값·미해당(`NO`)으로 대치하지 않는다. 미완료 임시 저장 초안(`is_completed = false`)은 마지막 수정일(`updated_at`)로부터 **30일 경과 시 자동 파기**한다.
  * **응급 의심 증상 최우선 (`SR-035`)**: `has_emergency_symptom: true`인 경우 즉시 `safety_alerts`에 이력을 남기고 `alert_type: "EMERGENCY_119"` 안내를 최우선 반환한다.

### 15. 작성 중인 초기 건강 평가(임시 저장본) 조회 · P1

* **Method / Endpoint**: `GET /api/v1/questionnaires/draft`
* **Description**: 사용자가 초기 평가 도중 중간 저장(`is_completed: false`)한 뒤 30일 이내 재진입했을 때 작성 중이던 내용을 복원한다(`REQ-ASMT-007`, 가입 시 입력한 `users.gender` 함께 반환).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**: 작성 중인 임시 저장본이 있을 경우 14번 Request Body와 동일한 ERD `questionnaires` 필드 + `gender`(`users.gender`) + `updated_at` 반환, 없을 경우 `{ "draft": null }` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `questionnaires`, `users` · `REQ-ASMT-007`

### 16. 가장 최근 완료된 초기 건강 평가 조회 · P0

* **Method / Endpoint**: `GET /api/v1/questionnaires/latest`
* **Description**: 본인(`user_id`)의 완료된(`is_completed: true`) 가장 최신 초기 건강 평가 데이터를 가입 성별(`users.gender`)과 함께 조회한다. 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 정보주체 본인 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:

  ```json
  {
    "questionnaire_id": 105,
    "is_completed": true,
    "gender": "FEMALE",
    "menopause_status": "EARLY_PERI",
    "menstrual_confounder": "NO",
    "high_ldl_diagnosed": "NO",
    "lipid_lowering_med": "NO",
    "past_lipid_history": "NO",
    "hot_flash_days": "DAYS_1_5",
    "night_sweat_days": "NONE",
    "smoking_status": "NEVER",
    "height": 160.5,
    "weight": 58.0,
    "exercise_restriction": "NONE",
    "diet_restriction": "NO",
    "completed_at": "2026-11-26T14:10:00+09:00",
    "created_at": "2026-11-26T14:05:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `questionnaires`, `users` · `REQ-ASMT-001~006`, `SR-003`, `SR-037`

### 16-1. 검진 결과지 업로드 및 항목 추출 (원본 미보관 · 확인 화면용 임시 반환) · P0

* **Method / Endpoint**: `POST /api/v1/checkups/ocr-extract`
* **Description**: 사용자가 업로드한 검진 결과지 이미지 또는 PDF에서 입력 사전(3장 `IN-012`, `IN-017~018`, `IN-031~033`) 및 ERD `checkup_records`에 정의된 **검사일(`checkup_date`), LDL-C(`ldl_cholesterol`), 동일 검사 시점 TG 상태(`tg_status`: `UNDER_400` / `OVER_400` / `UNKNOWN`), 검진 당시 실측 허리둘레(`waist_size`), 검진 당시 수축기 혈압(`pressure_systolic`), 검진 당시 만 나이(`age_at_checkup`, 생년월일 대조용 시스템 계산값)**만 추출하여 사용자 확인·수정 화면(`REQ-ASMT-009`)으로 임시 반환한다(`REQ-ASMT-008`). 성명·주민등록번호·주소·의료기관명 및 TC·HDL-C·TG 원시 수치·이완기 혈압은 추출·저장하지 않는다(`DR-021`, `SR-039`).
  * **이미지 보안 · 파기 및 외부 서비스 조건 (`SR-039`, `SR-041`)**:
    1. **메타데이터 제거 및 서버 검증**: 업로드 이미지의 EXIF 등 메타데이터(위치·촬영 기기 정보 등)를 제거하고 서버 측에서 메타데이터 제거 여부를 반드시 확인한다.
    2. **즉시 파기 및 비정상 종료 시 최대 30분 이내 파기**: 정상 추출 완료 시뿐 아니라 인식 실패·타임아웃·사용자 취소·검증 오류 시에도 결과지 원본·전체 OCR 텍스트·임시 파일을 즉시 파기하며, 프로세스 비정상 종료 등 예외 상황에서도 잔여 임시 데이터를 **최대 30분 이내에 강제 파기**한다.
    3. **외부 OCR 서비스 제한**: 외부 서비스의 개인정보 처리·국외 이전·원본 미보관·재학습 미사용 검토(`SR-041`, `TBD-029`, `TBD-030`)가 완료되기 전까지는 실제 사용자 결과지를 외부 API로 전송하지 않고 **합성 데이터(테스트용 가상 결과지)만 사용**한다.
* **인증**: 필요 (`HEALTH_DATA` 및 `IMAGE_PROCESSING` 사전 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`)
* **Request Header**: `Content-Type: multipart/form-data`, `Authorization: Bearer {access_token}`
* **Request Body (`multipart/form-data`)**:
  * `file` (file, 필수: `jpg`, `jpeg`, `png`, `webp`, `pdf`)
* **Response Body (`200 OK` — DB 미저장, 확인 화면 프리필 데이터)**:

  ```json
  {
    "input_source": "OCR_CONFIRMED",
    "extracted": {
      "checkup_date": "2026-11-15",
      "age_at_checkup": 50,
      "ldl_cholesterol": 142,
      "tg_status": "UNDER_400",
      "lipid_unit": "mg/dL",
      "waist_size": 81.0,
      "pressure_systolic": 124
    },
    "unrecognized_fields": [],
    "is_tg_over_400_ineligible": false,
    "tg_confirmation_recommended": false,
    "is_checkup_expired_for_model1": false,
    "is_checkup_expired_for_model2": false,
    "requires_user_confirmation": true,
    "notice": "자동 인식된 수치가 실제 결과지와 일치하는지 확인·수정한 뒤 저장해 주세요. 결과지 원본 이미지와 전체 인식 텍스트는 보관되지 않습니다."
  }
  ```

* **Status Code**:
  * `200 OK`: 항목 추출 성공 (`tg_status == "OVER_400"`이면 `is_tg_over_400_ineligible: true`와 모델 미적용·진료 상담 안내 반환, `tg_status == "UNKNOWN"`이면 `tg_confirmation_recommended: true` 반환)
  * `400 Bad Request`: 지원하지 않는 파일 형식 또는 파일 용량 초과 (`VALIDATION_ERROR` — 수신된 임시 파일 즉시 파기)
  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: `HEALTH_DATA` 또는 `IMAGE_PROCESSING` 사전 동의 미확보 (`CONSENT_REQUIRED`), 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)
  * `422 Unprocessable Entity`: 이미지 흐림 등으로 인식 실패 — 원본·임시 파일 즉시 파기 후 프론트엔드에서 직접 입력(`input_source: "DIRECT"`)으로 전환 (`OCR_RECOGNITION_FAILED`, `REQ-ASMT-008`, `NFR-102`)
* **관련 테이블 · 요구사항**: 미저장(사용자 확인 후 17번 API에서 저장) · `REQ-ASMT-008~009`, `DR-021`, `NFR-102`, `SR-004`, `SR-039`, `SR-041`, `TBD-029`, `TBD-035`

### 17. 혈중 지질검사 및 검진 수치 입력 · P0

* **Method / Endpoint**: `POST /api/v1/checkups`
* **Description**: 직접 입력(`DIRECT`) 또는 결과지 인식 후 사용자 확인(`OCR_CONFIRMED`)을 거친 검진 결과(`checkup_date`, `ldl_cholesterol`, `tg_status`, 검진 당시 실측 `waist_size`, 검진 당시 `pressure_systolic`, `input_source`, 사용자 최종 확인 시각 `confirmed_at`)를 ERD v3.0 `checkup_records`에 저장하고 적용 조건 재판정(`trigger_type = CHECKUP_UPDATE`)을 수행한다(`REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-003~004`). 입력 사전에 없는 TC·HDL-C·TG 원시 수치·검진 이완기 혈압·LDL 측정 방법·목표 LDL 수치(`doctor_target_ldl`)는 수집·저장하지 않는다(`DR-021~022`, `SR-002`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:

  ```json
  {
    "input_source": "OCR_CONFIRMED",
    "is_user_confirmed": true,
    "checkup_date": "2026-11-15",
    "ldl_cholesterol": 142,
    "tg_status": "UNDER_400",
    "waist_size": 81.0,
    "pressure_systolic": 124,
    "confirm_extreme_value": false
  }
  ```

* **Response Body (`201 Created`)**:

  ```json
  {
    "record_id": 52,
    "input_source": "OCR_CONFIRMED",
    "checkup_date": "2026-11-15",
    "ldl_cholesterol": 142,
    "tg_status": "UNDER_400",
    "lipid_unit": "mg/dL",
    "waist_size": 81.0,
    "pressure_systolic": 124,
    "confirmed_at": "2026-11-26T14:15:00+09:00",
    "branch_recheck_triggered": true,
    "determination": {
      "status": "DONE",
      "branch": "B",
      "applied_model": "MODEL_1",
      "provision_status": "NOT_APPROVED",
      "reason_codes": []
    },
    "safety_alert": null,
    "disclaimer": "입력된 검사 수치는 건강관리 참고용이며 의학적 진단을 대체하지 않습니다.",
    "created_at": "2026-11-26T14:15:00+09:00"
  }
  ```

* **Status Code**:
  * `201 Created`: 저장 및 조건 판정 성공
  * `400 Bad Request`: `is_user_confirmed`가 `true`가 아닌 경우(확인 전 저장 금지 `REQ-ASMT-009`), 신규 과거 입력이 최근 2년 범위를 벗어난 경우(§3.6), LDL-C 허용 범위 위반(`20~300` 정상 허용, `1~19`·`301~1000`은 `confirm_extreme_value: true` 오타 재확인 필요, `0 이하`·`1000 초과` 거부 `NFR-103`, `TBD-021`) (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `checkup_records`, `model_determinations`, `determination_reasons`, `safety_alerts` · `REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-003~004`, `REQ-PRED-001~002`, `REQ-PRED-005`, `DR-021~023`, `NFR-103`, `SR-014`, `SR-035`
* **비고**:
  * **TG 400 이상 · 이상 소견 · 유효기간 판정 (`DR-021`, `DR-029`, `REQ-PRED-001~002`, `SR-014`, `SR-035`)**:
    1. `tg_status == "OVER_400"`이면 판정 사유 `LDL_TG_OVER_400`(`branch = "C"`) 및 `safety_alert`(`alert_type = "CONSULT"`, 진료 상담 안내)를 반환한다.
    2. `ldl_cholesterol >= 190`이면 `LDL_OVER_190`(진료 권유 강화), `160 <= ldl_cholesterol < 190`이면 `LDL_OVER_160`(상담 안내·예측 보류 `care_track = "PENDING_VISIT"`)을 `reason_codes[]`에 담아 `branch = "C"`로 판정한다. 검진 당시 `pressure_systolic > 180` 또는 `< 90` 확인 시 검사 시점(`checkup_date`)에 따라 `safety_alerts` 기준(`SR-035`)을 적용한다.
    3. 검사일(`checkup_date`) 유효기간(모델 1 2년, 모델 2 1년) 초과 시 `LDL_EXPIRED`, 모델 2에서 이행기 후기 진입 전 검사·검사 시점 확인 불가 시 `LDL_MISSING`으로 판정하되 다른 C 사유가 없을 때만 `branch = "A"`로 분기한다. 사용자 제공 미승인 상태는 사유 코드가 아닌 `provision_status = "NOT_APPROVED"`로 별도 반환한다.

### 18. 입력한 검사 결과 수정 및 변경 관리 · P0

* **Method / Endpoint**: `PATCH /api/v1/checkups/{record_id}`
* **Description**: 사용자가 오입력한 검사 수치나 검사일을 확인 후 수정하고, **변경된 항목 이름(`changed_fields`, 이전 원시값 미보존)과 시각을 `record_change_logs`에 기록(`changed_at + 30일` 만료 파기)**한 뒤 모델 적용 조건을 재판정(`trigger_type = CHECKUP_UPDATE`)한다(`REQ-LOG-005`, `REQ-PRED-005`).
* **인증**: 필요
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `record_id` (bigint)
* **Request Body**:

  ```json
  {
    "ldl_cholesterol": 136,
    "tg_status": "UNDER_400",
    "is_user_confirmed": true
  }
  ```

* **Response Body (`200 OK`)**:

  ```json
  {
    "record_id": 52,
    "checkup_date": "2026-11-15",
    "ldl_cholesterol": 136,
    "tg_status": "UNDER_400",
    "confirmed_at": "2026-11-26T15:00:00+09:00",
    "branch_recheck_triggered": true,
    "determination": {
      "status": "DONE",
      "branch": "B",
      "applied_model": "MODEL_1",
      "provision_status": "NOT_APPROVED",
      "reason_codes": []
    },
    "safety_alert": null,
    "updated_at": "2026-11-26T15:00:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (필수 동의 미확보 시 — 단, 본인 오입력 정정 권리는 보장 `SR-037`) / `404 Not Found` (존재하지 않거나 타인 소유의 `record_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `checkup_records`, `record_change_logs`, `model_determinations`, `determination_reasons` · `REQ-LOG-005`, `REQ-PRED-005`, `DR-021`, `SR-003`, `SR-037`, `TBD-018`
* **비고**: `record_change_logs`에는 `record_table = 'checkup_records'`, `change_type = 'UPDATE'`, 바뀐 컬럼명(`changed_fields`, 예: `'ldl_cholesterol,tg_status'`)만 저장하고 수정 전 수치 원시값은 남기지 않으며, `expires_at`(`changed_at + 30일`) 경과 시 자동 파기(회원 탈퇴·건강정보 동의 철회 시에는 30일을 기다리지 않고 즉시 파기 `REQ-AUTH-005`)한다.

### 18-1. 입력한 검사 결과 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/checkups/{record_id}`
* **Description**: 본인이 입력한 검사 기록 1건을 삭제하고 `record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기, 원시값 미보존)를 남긴 뒤 남아 있는 최신 검사 기록 기준으로 모델 적용 조건을 재판정한다(`REQ-LOG-005`, `REQ-PRED-005`, `SR-037`). 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 기록 삭제 권리 행사로 호출 가능하다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `record_id` (bigint)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (존재하지 않거나 타인 소유의 `record_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `checkup_records`, `record_change_logs`, `model_determinations` · `REQ-LOG-005`, `REQ-PRED-005`, `SR-003`, `SR-037`, `TBD-018`

### 19. 내 혈중 지질검사 결과 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/checkups`
* **Description**: 사용자가 입력·확인한 실제 혈중 지질검사 기록(`checkup_records`) 목록을 검사일(`checkup_date`) 최신순으로 조회한다(`REQ-LOG-006`). 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 기록 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `10`)
* **Response Body (`200 OK`)**:

  ```json
  {
    "items": [
      {
        "record_id": 52,
        "input_source": "OCR_CONFIRMED",
        "checkup_date": "2026-11-15",
        "ldl_cholesterol": 136,
        "tg_status": "UNDER_400",
        "lipid_unit": "mg/dL",
        "waist_size": 81.0,
        "pressure_systolic": 124,
        "confirmed_at": "2026-11-26T15:00:00+09:00",
        "created_at": "2026-11-26T14:15:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 10
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `checkup_records` · `REQ-LOG-006`, `REQ-DASH-001`, `DR-021`, `SR-003`, `SR-037`