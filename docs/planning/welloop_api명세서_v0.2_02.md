# WELLOOP API 명세서 v0.2 — 영역 02 (초기 건강 평가·혈중 지질검사 입력)

## 02. 초기 건강 평가 및 혈중 지질검사 입력

* **관련 테이블**: `questionnaires`, `checkup_records`, `users`(`gender` 갱신)
* **관련 요구사항**: `REQ-ASMT-001~009`, `REQ-LOG-003~006`, `DR-014`, `DR-021~023`, `NFR-103`, `SR-014`, `SR-020`, `SR-035`, `SR-039`, `SR-043`
* **공통 Enum 정의**:
  * `Gender`: `MALE` (남성 — C 분기 안내 대상) / `FEMALE` (여성)
  * `Waist_measure_type` *(기록용 구분 유지 · 모델 입력은 실측만 허용)*: `MEASURED` (줄자 직접 측정·실측 — LDL 검사일 기준 2년 이내만 모델 입력 허용) / `ESTIMATED` (바지 사이즈 등 어림·추정 입력 — 기록용으로만 저장하며 모델 입력에서 제외)
  * `Menopause_status`: `PRE` (폐경 전) / `EARLY_PERI` (폐경 이행 초기) / `LATE_PERI` (폐경 이행 후기) / `EARLY_POST` (폐경 후 초기) / `LATE_POST` (폐경 후 후기) / `UNKNOWN` (판단 불가 — C 분기)
  * `Hormone_therapy_status`: `NONE` (복용 경험 없음) / `FORMER` (과거 복용·현재 중단) / `CURRENT` (현재 복용 중) / `UNKNOWN` (모름)
  * `Tri_state_answer`: `NO` (아니오) / `YES` (예) / `UNKNOWN` (모름 — 미해당으로 간주하지 않음)
  * `Swan_symptom_freq` (모델 입력용 지난 2주 발생 일수 5구간): `NONE` (없음) / `DAYS_1_TO_5` (1~5일) / `DAYS_6_TO_8` (6~8일) / `DAYS_9_TO_13` (9~13일) / `DAILY` (매일)
  * `Smoking_status`: `NON_SMOKER` (비흡연) / `FORMER_SMOKER` (과거 흡연) / `CURRENT_SMOKER` (현재 흡연)
  * `Activity_limit_level` (`SR-020` 의료진 허용 활동 범위): `NONE` (제한 없음) / `LIGHT_WALK_ONLY` (가벼운 걷기만 허용) / `SEATED_ONLY` (앉아서 하는 활동만 가능) / `PROHIBITED` (운동 금지) / `UNKNOWN` (확인 필요·모름)
  * `Bp_source` (`DR-014` 혈압 측정 출처 구분): `CLINIC` (병원·검진기관 측정) / `HOME` (가정혈압 측정)
  * `Tg_status` (`DR-021` 동일 검사 시점 중성지방 상태 — 원시 수치 미저장): `UNDER_400` (400 mg/dL 미만) / `OVER_400` (400 mg/dL 이상 — C 분기 및 진료 상담 안내) / `UNKNOWN` (미확인 — 확인 권장)
  * `Checkup_input_source` (`PR #50`, `REQ-ASMT-004`, `REQ-ASMT-008~009`): `DIRECT` (직접 수치 입력 후 확인) / `OCR_CONFIRMED` (검진 결과지 업로드·추출 후 사용자 확인)

### 02 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 14 | `POST` | `/api/v1/questionnaires` | 초기 건강 평가 저장 (최종 제출 및 중간 저장, 허리·혈압 측정일 포함) | P0 (중간저장 P1) | REQ-ASMT-001~007, DR-014, DR-023, SR-043 |
| 15 | `GET` | `/api/v1/questionnaires/draft` | 작성 중인 초기 건강 평가(임시 저장본) 조회 | P1 | REQ-ASMT-007 |
| 16 | `GET` | `/api/v1/questionnaires/latest` | 가장 최근 완료된 초기 건강 평가 조회 | P0 | REQ-ASMT-001~006 |
| 16-1 | `POST` | `/api/v1/checkups/ocr-extract` | 검진 결과지 업로드·항목 추출 (원본·전체 텍스트 미보관, 확인 화면용) | P0 | REQ-ASMT-008~009, SR-039, SR-041 |
| 17 | `POST` | `/api/v1/checkups` | 혈중 지질검사 및 검진 수치 확인 후 저장 (`input_source`, 유효기간 검증) | P0 | REQ-ASMT-004, REQ-ASMT-009, REQ-LOG-003~004, DR-021~022, NFR-103 |
| 18 | `PATCH` | `/api/v1/checkups/{record_id}` | 입력한 검사 결과 수정 및 변경 관리 | P0 | REQ-LOG-005, REQ-PRED-005, TBD-018 |
| 19 | `GET` | `/api/v1/checkups` | 내 혈중 지질검사 결과 이력 목록 조회 | P0 | REQ-LOG-006, REQ-DASH-001 |

### 14. 초기 건강 평가 저장 (최종 제출 및 중간 저장) · P0

* **Method / Endpoint**: `POST /api/v1/questionnaires`
* **Description**: 초기 건강 평가에 필요한 성별(`IN-021`), 신체계측(허리둘레 실측/추정 구분 및 측정일 `waist_measured_date`, 혈압 측정일 `bp_measured_date` 포함), 폐경 단계, 수술·호르몬 요법 조건(3상태 최소 수집 `SR-043`), 고LDL 진단·지질강하제 복용 여부, 모델 입력용 증상 빈도 및 챌린지 추천용 생활습관 정보를 수집한다(`REQ-ASMT-001~006`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`, 미성년 확인 계정은 `403 MINOR_RESTRICTED`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body**:

  ```json
  {
    "questionnaire_id": null,
    "is_completed": true,
    "gender": "FEMALE",
    "height": 160.5,
    "weight": 58.0,
    "waist_size": 81.0,
    "waist_measure_type": "MEASURED",
    "waist_measured_date": "2026-11-15",
    "systolic_bp": 122,
    "diastolic_bp": 78,
    "bp_measured_date": "2026-11-15",
    "bp_source": "CLINIC",
    "menopause_status": "EARLY_PERI",
    "hysterectomy_status": "NO",
    "oophorectomy_status": "NO",
    "hormone_therapy_status": "NONE",
    "high_ldl_diagnosed": "NO",
    "lipid_lowering_med": "NO",
    "lipid_med_change_period": null,
    "hot_flash_swan_freq": "DAYS_1_TO_5",
    "night_sweat_swan_freq": "NONE",
    "symptom_discomfort_level": 2,
    "smoking_status": "NON_SMOKER",
    "quit_smoking_intent": null,
    "secondhand_smoke": false,
    "fatty_meat_freq": 2,
    "fried_fastfood_freq": 1,
    "milk_butter_freq": 2,
    "fiber_freq": 5,
    "fish_freq": 2,
    "activity_days_per_week": 3,
    "activity_minutes_per_day": 30,
    "sedentary_hours_per_day": 7,
    "medical_activity_limit": "NONE",
    "outdoor_activity_freq": 3,
    "sleep_hours": 6.5,
    "has_emergency_symptom": false
  }
  ```

* **Response Body (`201 Created` / 기존 임시저장 갱신 시 `200 OK`)**:

  ```json
  {
    "questionnaire_id": 105,
    "is_completed": true,
    "gender": "FEMALE",
    "bmi": 22.5,
    "waist_size": 81.0,
    "waist_measure_type": "MEASURED",
    "waist_measured_date": "2026-11-15",
    "bp_measured_date": "2026-11-15",
    "safety_alert": null,
    "created_at": "2026-11-26T14:10:00+09:00"
  }
  ```

* **Status Code**:
  * `201 Created` / `200 OK`: 초기 건강 평가(또는 임시 저장본) 저장 성공
  * `400 Bad Request`: `is_completed: true`인데 필수 항목 누락, **`waist_size` 값이 존재하는데 `waist_measure_type` 또는 `waist_measured_date`가 누락(`null`)되었거나 반대로 `waist_size`가 `null`인데 측정 구분·측정일만 전달된 경우**, 혈압 입력 시 `bp_measured_date` 누락, 물리적 허용 범위 밖 수치 (`VALIDATION_ERROR`)
  * `401 Unauthorized`: 토큰 없음·만료
  * `403 Forbidden`: 건강정보 수집·활용 동의(`HEALTH_DATA`) 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`MINOR_RESTRICTED`)
* **관련 테이블 · 요구사항**: `questionnaires`, `users` · `REQ-ASMT-001~007`, `DR-014`, `DR-023`, `NFR-103`, `SR-001`, `SR-020`, `SR-035`, `SR-043`
* **비고**:
  * **허리둘레·혈압 측정일 및 추정치 처리 규칙 (`DR-014`, `DR-023`)**: 어림·추정 허리둘레(`ESTIMATED`)는 개인 기록용으로만 저장을 허용하며 AI 모델 입력에서는 제외한다(`REQUIRED_INPUT_MISSING`, C 분기). 모델 입력에는 **LDL 검사일(`checkup_date`)로부터 허리둘레는 2년 이내, 수축기 혈압은 1년 이내에 측정한 실측값(`MEASURED`)**만 사용할 수 있다.
  * **수술·진단·복약 최소 수집 (`REQ-ASMT-005~006`, `SR-043`)**: 상세 수술명·정확한 수술일·진단명·약물명·용량은 수집하지 않으며 해당/미해당/모름(`Tri_state_answer`)으로만 확인한다. 절주 항목은 MVP에서 제외한다.
  * **미응답과 실제값 구분 (`DR-014`)**: 응답하지 않은 선택 문항은 임의의 `0`이나 평균값으로 대치해 저장하지 않고 반드시 `null`로 저장한다.

### 15. 작성 중인 초기 건강 평가(임시 저장본) 조회 · P1

* **Method / Endpoint**: `GET /api/v1/questionnaires/draft`
* **Description**: 사용자가 초기 평가 도중 '저장하고 나중에 계속'(`is_completed: false`)을 선택한 뒤 재진입했을 때 작성 중이던 내용을 복원한다(`REQ-ASMT-007`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**: 작성 중인 임시 저장본이 있을 경우 14번 Request Body와 동일한 필드(`waist_measure_type`, `waist_measured_date`, `bp_measured_date` 포함) + `updated_at` 반환, 없을 경우 `{ "draft": null }` 반환
* **Status Code**: `200 OK` / `401 Unauthorized`
* **관련 테이블 · 요구사항**: `questionnaires` · `REQ-ASMT-007`

### 16. 가장 최근 완료된 초기 건강 평가 조회 · P0

* **Method / Endpoint**: `GET /api/v1/questionnaires/latest`
* **Description**: 본인(`user_id`)의 완료된(`is_completed: true`) 가장 최신 초기 건강 평가 데이터를 조회한다.
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:

  ```json
  {
    "questionnaire_id": 105,
    "is_completed": true,
    "gender": "FEMALE",
    "height": 160.5,
    "weight": 58.0,
    "waist_size": 81.0,
    "waist_measure_type": "MEASURED",
    "waist_measured_date": "2026-11-15",
    "bp_measured_date": "2026-11-15",
    "menopause_status": "EARLY_PERI",
    "high_ldl_diagnosed": "NO",
    "lipid_lowering_med": "NO",
    "medical_activity_limit": "NONE",
    "created_at": "2026-11-26T14:10:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `401 Unauthorized` / `404 Not Found`
* **관련 테이블 · 요구사항**: `questionnaires` · `REQ-ASMT-001~006`, `SR-003`

### 16-1. 검진 결과지 업로드 및 항목 추출 (원본 미보관 · 확인 화면용 임시 반환) · P0

* **Method / Endpoint**: `POST /api/v1/checkups/ocr-extract`
* **Description**: 사용자가 업로드한 검진 결과지 이미지 또는 PDF에서 **LDL-C, 동일 시점 TG 상태(`UNDER_400` / `OVER_400` / `UNKNOWN`), 검사일(`checkup_date`) 및 결과지에 함께 기재된 허리둘레, 수축기·이완기 혈압, 검진 당시 만 나이(`age_at_checkup`, 생년월일 대조·검토용)**를 추출하여 사용자 확인·수정 화면(`REQ-ASMT-009`)으로 임시 반환한다(`REQ-ASMT-008`). 성명·주민등록번호·주소·의료기관명 및 TC·HDL-C·TG 원시 수치는 저장하지 않으며, **결과지 원본 파일·전체 OCR 텍스트·임시 캐시는 확인 절차 후 보관하지 않고 즉시 파기**한다(`DR-021`, `SR-039`).
* **인증**: 필요 (`HEALTH_DATA` 및 `OCR_IMAGE_PROCESSING` 사전 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`)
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
      "pressure_systolic": 124,
      "pressure_diastolic": 80
    },
    "unrecognized_fields": [],
    "is_tg_over_400_ineligible": false,
    "tg_confirmation_recommended": false,
    "is_checkup_expired_for_model1": false,
    "is_checkup_expired_for_model2": false,
    "requires_user_confirmation": true,
    "notice": "자동 인식된 수치가 실제 결과지와 일치하는지 확인·수정한 뒤 저장해 주세요. 결과지 원본 이미지와 전체 텍스트는 보관되지 않습니다."
  }
  ```

* **Status Code**:
  * `200 OK`: 항목 추출 성공 (`tg_status == "OVER_400"`이면 `is_tg_over_400_ineligible: true`와 모델 미적용·진료 상담 안내 반환, `tg_status == "UNKNOWN"`이면 `tg_confirmation_recommended: true` 반환, 검사일 경과 시 유효기간 초과 플래그 함께 안내)
  * `400 Bad Request`: 지원하지 않는 파일 형식 또는 파일 용량 초과 (`VALIDATION_ERROR`)
  * `401 Unauthorized`: 토큰 없음·만료
  * `403 Forbidden`: `HEALTH_DATA` 또는 `OCR_IMAGE_PROCESSING` 사전 동의 미확보 (`CONSENT_REQUIRED`)
  * `422 Unprocessable Entity`: 이미지 흐림 등으로 인식 실패 — 프론트엔드에서 직접 입력(`input_source: "DIRECT"`)으로 전환 (`OCR_RECOGNITION_FAILED`, `REQ-ASMT-008`, `NFR-102`)
* **관련 테이블 · 요구사항**: 미저장(사용자 확인 후 17번 API에서 저장) · `REQ-ASMT-008~009`, `DR-021`, `NFR-102`, `SR-004`, `SR-039`, `SR-041`, `TBD-035`

### 17. 혈중 지질검사 및 검진 수치 입력 · P0

* **Method / Endpoint**: `POST /api/v1/checkups`
* **Description**: 직접 입력(`DIRECT`) 또는 결과지 추출 후 사용자 확인(`OCR_CONFIRMED`)을 거친 혈중 지질검사 결과(LDL-C, 동일 검사 시점 TG 상태 3구분, 검사일, 입력 경로 `input_source`)와 검진 시점 실측 허리둘레·혈압을 저장한다(`REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-003~004`). TC·HDL-C·LDL 측정 방법·공복혈당 및 TG 원시 수치는 저장하지 않는다(`DR-021~022`).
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
    "lipid_unit": "mg/dL",
    "waist_size": 81.0,
    "pressure_systolic": 124,
    "pressure_diastolic": 80,
    "doctor_target_ldl": null,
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
    "pressure_diastolic": 80,
    "is_ldl_usable_for_model": true,
    "ldl_unusable_reason": null,
    "branch_recheck_triggered": true,
    "current_branch": "BRANCH_B",
    "current_reason_code": "MODEL_APPROVAL_PENDING",
    "safety_alert": null,
    "disclaimer": "입력된 검사 수치는 건강관리 참고용이며 의학적 진단을 대체하지 않습니다.",
    "created_at": "2026-11-26T14:15:00+09:00"
  }
  ```

* **Status Code**: `201 Created` / `400 Bad Request` (`is_user_confirmed`가 `true`가 아니거나 필수값 누락·단위 오류 시 저장 거부 `REQ-ASMT-009`) / `401 Unauthorized` / `403 Forbidden`
* **관련 테이블 · 요구사항**: `checkup_records` · `REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-003~004`, `REQ-PRED-001`, `REQ-PRED-005`, `DR-021~022`, `NFR-103`, `SR-014`
* **비고**:
  * **TG 400 이상 및 결과지 유효기간 규칙 (`DR-021`, `REQ-PRED-001~002`)**:
    1. `tg_status == "OVER_400"`이면 `is_ldl_usable_for_model: false`, `ldl_unusable_reason: "LDL_TG_OVER_400"`으로 저장하며 **A 분기가 아닌 `BRANCH_C`(모델 미적용 + 진료 상담 안내)**로 판정한다.
    2. 검사일(`checkup_date`) 유효기간은 **모델 1은 최근 2년 이내, 모델 2는 최근 1년 이내** 검사값만 인정한다. 유효기간 초과 시 기록 자체는 보존하되 `is_ldl_usable_for_model: false`, `ldl_unusable_reason: "LDL_EXPIRED"`로 처리하여 다른 적용 조건 충족 시 `BRANCH_A`(`LDL_EXPIRED`)로 분기한다(단, C 분기 사유가 함께 있으면 C 분기 우선).
    3. 사용자 노출 문구(`disclaimer` 등)는 추후 확정되는 문구 표준표(`TBD-023`, `TBD-025`) 기준으로 동기화한다.

### 18. 입력한 검사 결과 수정 및 변경 관리 · P0

* **Method / Endpoint**: `PATCH /api/v1/checkups/{record_id}`
* **Description**: 사용자가 오입력한 검사 수치나 검사일을 수정하고 최신 검사값이 바뀌면 모델 적용 조건을 재판정한다(`REQ-LOG-005`, `REQ-PRED-005`).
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
    "is_ldl_usable_for_model": true,
    "branch_recheck_triggered": true,
    "current_branch": "BRANCH_B",
    "current_reason_code": "MODEL_APPROVAL_PENDING",
    "safety_alert": null,
    "updated_at": "2026-11-26T15:00:00+09:00"
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` / `403 Forbidden` (동의 미확보·미성년 제한 전용) / `404 Not Found` (존재하지 않거나 타인 소유의 `record_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `checkup_records` · `REQ-LOG-005`, `REQ-PRED-005`, `DR-021`, `SR-003`, `TBD-018`

### 19. 내 혈중 지질검사 결과 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/checkups`
* **Description**: 사용자가 입력한 실제 혈중 지질검사 기록 목록을 검사일(`checkup_date`) 최신순으로 조회한다(`REQ-LOG-006`).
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
        "doctor_target_ldl": 130,
        "is_ldl_usable_for_model": true,
        "created_at": "2026-11-26T14:15:00+09:00"
      }
    ],
    "total": 1,
    "page": 1,
    "size": 10
  }
  ```

* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized`
* **관련 테이블 · 요구사항**: `checkup_records` · `REQ-LOG-006`, `REQ-DASH-001`, `DR-021`, `SR-003`