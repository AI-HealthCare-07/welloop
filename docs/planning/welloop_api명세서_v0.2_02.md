<!-- 02 START -->
# WELLOOP API 명세서 v0.2 — 영역 02 (초기 건강 평가·혈중 지질검사 입력)

## 02. 초기 건강 평가 및 혈중 지질검사 입력

* **관련 테이블**: `users`(`sex`, `birth_date` 재사용), `questionnaires`, `checkup_records`(`pressure_diastolic` 포함), `record_change_logs`, `safety_alerts`, `model_determinations`, `determination_reasons`
* **관련 요구사항**: `REQ-ASMT-001~010`, `REQ-LOG-002~006`, `REQ-PRED-001~002`, `REQ-PRED-004~005`, `REQ-PRED-007`, `IN-031~034`, `IN-041~042`, `IN-048~049`, `IN-064`, `DR-014`, `DR-021~023`, `DR-030`, `NFR-101~103`, `NFR-105`, `SR-014`, `SR-020`, `SR-035`, `SR-037`, `SR-039`, `SR-041~043`
* **공통 Enum 정의 (ERD v3.0 정합)**:
  * `Yes_no_unknown`: `YES` (예 / 해당 / 현재 사용) / `NO` (아니오 / 미해당 / 미사용) / `UNKNOWN` (모름 — 미해당으로 처리하지 않음)
  * `Menopause_status` *(현재 Q0~Q2 산출 4단계 + 불가, `IN-013`)*: `PRE` (폐경 전) / `EARLY_PERI` (폐경 이행기 초기) / `LATE_PERI` (폐경 이행기 후기) / `POST` (폐경 후) / `UNDETERMINED` (판정 불가 — 여성은 C 분기 `MENOPAUSE_UNKNOWN`, 남성은 `MALE`로 제외)
  * `Smoking_status` *(`IN-016`, 금연 챌린지 추천용)*: `NEVER` (비흡연) / `FORMER` (과거 흡연) / `CURRENT` (현재 흡연)
  * `Exercise_restriction` *(`IN-048`, `SR-020` 의료진 운동 허용 범위)*: `NONE` (제한 없음) / `LIGHT_WALK_OK` (가벼운 걷기 가능 → `ACT-11`·`13`만) / `SEATED_ONLY` (앉아서만 가능 → `ACT-13`만) / `PROHIBITED` (운동하지 말라고 함) / `UNKNOWN` (잘 모름)
  * `Tg_status` *(`IN-032`, `DR-021` 동일 검사 시점 중성지방 상태 — 원시 수치 미저장)*: `UNDER_400` (400 mg/dL 미만) / `OVER_400` (400 mg/dL 이상 — 유효기간 2년 이내 LDL-C 보유 시 모델 적용 제외 `LDL_TG_OVER_400` 및 만료 무관 진료 상담 안내 `SR-014`) / `UNKNOWN` (미확인 — 400 미만으로 간주 금지, 유효기간 2년 이내 LDL-C 보유 시 C(`TG_UNKNOWN`) · LDL-C 없음/유효기간 2년 경과 시 다른 C 사유가 없는 한 A)
  * `Checkup_input_source` *(`REQ-ASMT-008~009`)*: `DIRECT` (직접 수치 입력 후 확인) / `OCR_CONFIRMED` (검진 결과지 사진·PDF 인식 후 사용자 확인)
  * `Extraction_status` *(`16-1번` 인식 상태)*: `extracted` (추출 성공) / `not_applicable` (비해당) / `not_performed` (미실시) / `not_found` (패턴 미발견) / `invalid_value` (형식 오류)

### 02 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 14 | `POST` | `/api/v1/questionnaires` | 초기 건강 평가 저장 (최종 제출 및 중간 저장 · 남성 Q0~Q2 생략 허용) | P0 (중간저장 P1) | `REQ-ASMT-001~007`, `DR-030` |
| 15 | `GET` | `/api/v1/questionnaires/draft` | 작성 중인 초기 건강 평가(임시 저장본) 조회 | P1 | `REQ-ASMT-007` |
| 16 | `GET` | `/api/v1/questionnaires/latest` | 가장 최근 완료된 초기 건강 평가 조회 | P0 | `REQ-ASMT-001~006`, `SR-037` |
| 16-1 | `POST` | `/api/v1/checkups/parse` | 검진 결과지(사진·암호화 PDF) 자동 인식 (미저장 · 6개 항목 추출) | P0 | `REQ-ASMT-008~009`, `IN-064`, `SR-039`, `NFR-105` |
| 17 | `POST` | `/api/v1/checkups` | 혈중 지질검사 및 검진 수치(수축기·이완기 혈압 포함) 최종 확인·저장 | P0 | `REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-002~004`, `IN-064`, `NFR-103` |
| 18 | `PATCH` | `/api/v1/checkups/{record_id}` | 입력한 검사 결과 수정 및 적용 조건 재판정 | P0 | `REQ-LOG-005`, `REQ-PRED-005` |
| 18-1 | `DELETE` | `/api/v1/checkups/{record_id}` | 입력한 검사 결과 삭제 및 적용 조건 재판정 | P0 | `REQ-LOG-005`, `REQ-PRED-005`, `SR-037` |
| 19 | `GET` | `/api/v1/checkups` | 내 혈중 지질검사 결과 이력 목록 조회 | P0 | `REQ-LOG-006`, `REQ-DASH-001`, `SR-037` |

---

### 14. 초기 건강 평가 저장 (최종 제출 및 중간 저장) · P0 (중간저장 P1)

* **Method / Endpoint**: `POST /api/v1/questionnaires`
* **Description**: ERD v3.0 `questionnaires` 테이블 기준에 맞춰 초기 건강 평가에 필요한 최소 항목(키·체중, 현재 Q0~Q2 산출 폐경 단계, 고LDL 진단 및 현재 지질강하제 복용 여부, 현재 흡연 여부, 의료진 운동·식이 제한)을 저장한다(`REQ-ASMT-001~007`). 성별(`users.sex`)과 생년월일(`users.birth_date`)은 회원가입 정보를 재사용하며 중복 수집하지 않는다. 최종 제출(`is_completed: true`) 시 통합 모델 적용 조건 판정(`determination`)을 함께 실행한다(`#137`).
* **인증**: 필요 (`HEALTH_DATA` 별도 동의 필수 — 미동의 시 `403 CONSENT_REQUIRED`, 미성년 제한 계정 `status = RESTRICTED`는 `403 USER_RESTRICTED`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "questionnaire_id": null,
  "is_completed": true,
  "height": 160.5,
  "weight": 58.0,
  "menstrual_confounder": "NO",
  "menopause_status": "EARLY_PERI",
  "high_ldl_diagnosed": "NO",
  "lipid_lowering_med": "NO",
  "smoking_status": "NEVER",
  "exercise_restriction": "NONE",
  "diet_restriction": "NO",
  "has_emergency_symptom": false,
  "confirm_extreme_value": false
}
```
* **Response Body (`201 Created` / 기존 임시저장 갱신 시 `200 OK`)**:
```json
{
  "questionnaire_id": 105,
  "is_completed": true,
  "height": 160.5,
  "weight": 58.0,
  "bmi": 22.5,
  "menstrual_confounder": "NO",
  "menopause_status": "EARLY_PERI",
  "high_ldl_diagnosed": "NO",
  "lipid_lowering_med": "NO",
  "smoking_status": "NEVER",
  "exercise_restriction": "NONE",
  "diet_restriction": "NO",
  "branch_recheck_triggered": true,
  "determination": {
    "status": "DONE",
    "branch": "A",
    "applied_model": null,
    "reason_codes": ["LDL_MISSING"]
  },
  "safety_alert": null,
  "completed_at": "2026-12-08T14:10:00+09:00",
  "created_at": "2026-12-08T14:05:00+09:00",
  "updated_at": "2026-12-08T14:10:00+09:00"
}
```
* **Status Code**:
  * `201 Created` / `200 OK`: 초기 건강 평가(또는 임시 저장본) 저장 성공
  * `400 Bad Request`:
    * `is_completed: true`인데 필수 항목 누락 또는 `menstrual_confounder`·`menopause_status` 조합 불일치 (`VALIDATION_ERROR`)
    * 입력 거부 범위 이탈: `height` < 50 또는 > 250 cm, `weight` < 20 또는 > 300 kg, 소수 첫째 자리 초과, 비수치·0·음수 (`VALIDATION_ERROR`)
    * 오타 재확인 범위(`height` 50~129.9 / 210.1~250, `weight` 20~34.9 / 150.1~300, 교차검증 BMI < 13 또는 > 50)인데 `confirm_extreme_value: false`인 경우 (`CONFIRM_REQUIRED`)
  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: 건강정보 별도 동의 미확보 (`CONSENT_REQUIRED`) 또는 미성년 확인 계정 기능 중지 (`USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `questionnaires`, `model_determinations`, `determination_reasons`, `safety_alerts` · `REQ-ASMT-001~007`, `REQ-PRED-005`, `DR-030`, `NFR-103`, `SR-020`, `SR-035~036`, `SR-043`
* **비고**:
  * **Q0~Q2 최소 저장 및 남성 생략 조합 허용 (`REQ-ASMT-002`, `005`, `SR-043`, `#140`)**:
    * 여성(`users.sex == "FEMALE"`)은 `menstrual_confounder`(Q0)가 `YES` 또는 `UNKNOWN`이면 `menopause_status`를 `UNDETERMINED`로 저장한다.
    * 남성(`users.sex == "MALE"`)은 온보딩에서 월경·폐경 문항(`Q0~Q2`)을 묻지 않고 건너뛰며, `menstrual_confounder: "NO"` + `menopause_status: "UNDETERMINED"` 조합을 정상 완료 입력으로 허용한다(모델 적용 판정은 `users.sex == "MALE"` 기준 사유 코드 `MALE`로 C 분기 처리).
    * 개별 수술명·호르몬제 종류·정확한 월경 날짜·검사 당시 단계(`Q3`)는 수집 및 저장하지 않는다.
  * **제외된 초기 문진 항목 (`#104`, `#117`)**: `quit_intention`(금연 의향)은 금연 출석부(`SMK-10`) 시작 시 `user_challenges`에 수집하며, `exercise_days_per_week`·`exercise_minutes`·`exercise_intensity`(`IN-044~046`)는 초기 문진에서 제외(필요 시 챌린지에서 수집)한다.
  * **응급 의심 증상 최우선 (`SR-035`)**: `has_emergency_symptom: true`인 경우 증상 원문은 저장하지 않고 `safety_alerts`(`source = QUESTIONNAIRE`, `alert_type = EMERGENCY_119`)에 이력을 남기며 119 안내를 최우선 반환한다.
  * **임시저장 파기 (`REQ-ASMT-007`)**: `is_completed: false` 초안은 마지막 수정일로부터 **30일간 미완료 시 자동 파기**하며, 원본 이미지나 미확인 OCR 값은 초안에 저장하지 않는다.

---

### 15. 작성 중인 초기 건강 평가(임시 저장본) 조회 · P1

* **Method / Endpoint**: `GET /api/v1/questionnaires/draft`
* **Description**: 사용자가 초기 평가 도중 중간 저장(`is_completed: false`)한 뒤 30일 이내 재진입했을 때 미완료 초안을 복원한다(`REQ-ASMT-007`).
* **인증**: 필요 (`HEALTH_DATA` 동의 필수)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**: 작성 중인 초안이 있으면 14번 Request Body 필드 + `questionnaire_id`, `updated_at` 반환, 없을 경우 `{ "draft": null }` 반환
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `questionnaires` · `REQ-ASMT-007`

---

### 16. 가장 최근 완료된 초기 건강 평가 조회 · P0

* **Method / Endpoint**: `GET /api/v1/questionnaires/latest`
* **Description**: 본인의 완료된(`is_completed: true`) 가장 최신 초기 건강 평가 데이터를 조회한다. 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Response Body (`200 OK`)**:
```json
{
  "questionnaire_id": 105,
  "is_completed": true,
  "height": 160.5,
  "weight": 58.0,
  "bmi": 22.5,
  "menstrual_confounder": "NO",
  "menopause_status": "EARLY_PERI",
  "high_ldl_diagnosed": "NO",
  "lipid_lowering_med": "NO",
  "smoking_status": "NEVER",
  "exercise_restriction": "NONE",
  "diet_restriction": "NO",
  "completed_at": "2026-12-08T14:10:00+09:00",
  "created_at": "2026-12-08T14:05:00+09:00",
  "updated_at": "2026-12-08T14:10:00+09:00"
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found`
* **관련 테이블 · 요구사항**: `questionnaires` · `REQ-ASMT-001~006`, `SR-003`, `SR-037`

---

### 16-1. 검진 결과지(사진·PDF) 자동 인식 (미저장) · P0

* **Method / Endpoint**: `POST /api/v1/checkups/parse`
* **Description**: 사용자가 업로드한 건강검진 결과지(사진 또는 국민건강보험공단 홈페이지·건강보험25시 앱 발급 PDF)에서 **최소 6개 항목(검진일·허리둘레·수축기 혈압·이완기 혈압·LDL-C·TG 상태)**만 추출하여 반환한다(`REQ-ASMT-008`, `IN-064`, `#155`, `#157`, `#165`). **이 단계에서는 DB에 저장하거나 판정·분석에 사용하지 않으며**, 사용자는 반환된 값을 확인·수정한 뒤 `17번(POST /api/v1/checkups)`으로 최종 저장해야 한다(`REQ-ASMT-009`).
* **인증**: 필요 (`HEALTH_DATA` 및 `IMAGE_PROCESSING`(`IN-005`, PDF 포함) 동의 필수)
* **Request Header**: `Content-Type: multipart/form-data`, `Authorization: Bearer {access_token}`
* **Request Body (`multipart/form-data`)**:
  * `file` (file, 필수): 이미지(`jpg`, `jpeg`, `png`, `webp`) 또는 PDF(`application/pdf`) — 매직 바이트 검증, 최대 **10MB**
  * `password` (string, 선택): 암호화된 PDF 인증용 비밀번호 (쿼리스트링 전달 금지, 인증 완료·실패·취소 시 메모리에서 즉시 폐기, DB·파일·캐시·로그 저장 금지 `SR-039`, `NFR-105`)
* **Response Body (`200 OK`)**:
```json
{
  "input_source": "OCR_CONFIRMED",
  "extracted": {
    "checkup_date": "2026-11-15",
    "ldl_cholesterol": 142,
    "tg_status": "UNDER_400",
    "waist_size": 81.0,
    "pressure_systolic": 124,
    "pressure_diastolic": 80
  },
  "extraction_statuses": {
    "checkup_date": "extracted",
    "ldl_cholesterol": "extracted",
    "tg_status": "extracted",
    "waist_size": "extracted",
    "pressure_systolic": "extracted",
    "pressure_diastolic": "extracted"
  },
  "tg_confirm_recommended": false,
  "notice": "사진·PDF에서 읽은 값이에요. 결과지와 같은지 꼭 확인해 주세요."
}
```
* **Status Code**:
  * `200 OK`: 인식 처리 완료 (부분 인식 성공 포함 — 한쪽 혈압만 인식된 경우 사용자 확인 화면에서 두 값을 함께 채우거나 비우도록 안내)
  * `400 Bad Request`: 지원하지 않는 파일 형식 또는 손상된 파일 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: `HEALTH_DATA` 또는 `IMAGE_PROCESSING` 동의 미확보 (`CONSENT_REQUIRED`), 미성년 제한 계정 (`USER_RESTRICTED`)
  * `413 Payload Too Large`: 파일 크기 상한(10MB) 초과 (`FILE_TOO_LARGE`)
  * `422 Unprocessable Entity`:
    * `PDF_PASSWORD_REQUIRED`: 암호화 PDF이나 `password` 미입력
    * `PDF_INVALID_PASSWORD`: 암호화 PDF 비밀번호 인증 실패 (재입력 또는 직접 입력 전환 안내)
    * `OCR_RECOGNITION_FAILED`: 텍스트 추출 및 인식 전면 실패 (직접 입력 전환 안내)
  * `501 Not Implemented` / `503 Service Unavailable`: 외부 OCR 연동 전(`501 OCR_UNAVAILABLE`, `#137`) 또는 외부 OCR 일시 장애(`503 OCR_UNAVAILABLE`) — 직접 입력(`17번`) 전환 안내 (`NFR-102`)
* **관련 테이블 · 요구사항**: (DB 미저장) · `REQ-ASMT-008~009`, `IN-064`, `DR-021`, `NFR-101~102`, `NFR-105`, `SR-039`, `SR-041~042`
* **비고**: 성명·주민등록번호·주소·의료기관명 및 총콜레스테롤(TC)·HDL-C·공복혈당·키·체중·BMI는 자동 매핑 및 저장에서 제외한다(`#165`). TG는 상태(`UNDER_400` / `OVER_400` / `UNKNOWN`)로 변환한 직후 원시 수치를 즉시 폐기한다. PDF는 업로드 본문을 메모리로만 수신하고 pypdf로 요청별 격리 자식 프로세스에서 메모리 스트림(`PdfReader(io.BytesIO(...))`)으로 처리하며(애플리케이션 수신·처리 단계에서 디스크 임시 파일 미생성) 원본·전체 텍스트·임시 파일은 처리 종료·실패·취소 시 즉시 파기(비정상 종료 시 최대 30분 이내 파기)한다.
* **외부 OCR 제한 및 출시 조건 (`SR-041`, `SR-042`)**: 외부 OCR 서비스의 개인정보 처리(처리위탁·국외 이전·원본 미보관·학습 미사용) 검토가 완료되기 전에는 실제 사용자 건강정보를 외부로 전송하지 않으며 합성 데이터만 사용한다. 실제 사용자 검진 결과지 처리 전 `SR-042`(동의·접근통제·파기·처리방침 등) 출시 조건을 충족해야 한다.

---

### 17. 혈중 지질검사 및 검진 수치 최종 확인·저장 · P0

* **Method / Endpoint**: `POST /api/v1/checkups`
* **Description**: 사용자가 직접 입력(`DIRECT`)하거나 `16-1번` 인식 결과를 최종 확인·수정한(`OCR_CONFIRMED`) 검진 결과(`checkup_date`, `ldl_cholesterol`, `tg_status`, 검진 당시 실측 `waist_size`, 검진 당시 `pressure_systolic`·`pressure_diastolic`, `input_source`, 확인 시각 `confirmed_at`)를 ERD v3.0 `checkup_records`에 저장한다(`REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-002~004`, `IN-064`, `#155`, `#157`). 검진 허리둘레·혈압은 일반 건강기록 및 추이 확인용(검진일 `checkup_date`를 혈압 측정일로 보며 `blood_pressure_logs` 가정혈압과 테이블로 출처를 구분)이며 통합 모델(`DR-030`) 입력이나 재판정에는 사용하지 않는다. 저장 후 통합 모델 적용 조건을 재판정한다(`trigger_type = CHECKUP_UPDATE`, `REQ-PRED-005`).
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
  "pressure_diastolic": 80,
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
  "lipid_unit": "mg/dL",
  "tg_status": "UNDER_400",
  "tg_confirm_recommended": false,
  "waist_size": 81.0,
  "pressure_systolic": 124,
  "pressure_diastolic": 80,
  "confirmed_at": "2026-12-08T14:15:00+09:00",
  "branch_recheck_triggered": true,
  "determination": {
    "status": "DONE",
    "branch": "B",
    "applied_model": "UNIFIED",
    "reason_codes": []
  },
  "safety_alert": null,
  "disclaimer": "내가 입력한 검사 결과이며 의학적 진단을 대체하지 않아요.",
  "created_at": "2026-12-08T14:15:00+09:00",
  "updated_at": "2026-12-08T14:15:00+09:00"
}
```
* **Status Code**:
  * `201 Created`: 검사 결과 저장 및 적용 조건 판정 완료
  * `400 Bad Request`:
    * `is_user_confirmed`가 `true`가 아닌 경우 (`REQ-ASMT-009`), `ldl_cholesterol` 또는 검진 혈압 입력 시 `checkup_date` 누락(`IN-033`, `#164`), 미래 `checkup_date`, 신규 과거 입력 제한(최근 2년 초과, `§3.6`) 위반 (`VALIDATION_ERROR`)
    * **검진 혈압 쌍 검증 위반 (`IN-064`, `NFR-103`, `#155`, `#157`, `#164`)**: 혈압 입력은 선택이나 **기록할 때는 `pressure_systolic`과 `pressure_diastolic`을 모두 입력해야 함**(한쪽만 있고 다른 쪽이 `null`이면 거부, 누락 수치를 정상으로 추정·대치 금지) 및 `pressure_systolic <= pressure_diastolic`(칸 바뀜 안내) 거부 (`VALIDATION_ERROR`)
    * 입력 거부 범위 이탈: `ldl_cholesterol` ≤ 0 또는 > 1000(정수), `waist_size` < 40 또는 > 200, `pressure_systolic` < 50 또는 > 300(정수), `pressure_diastolic` < 20 또는 > 200(정수) (`VALIDATION_ERROR`)
    * 오타 재확인 범위(`ldl_cholesterol` 1~19 / 301~1000, `waist_size` 40~54.9 / 130.1~200, `pressure_systolic` 50~69 / 251~300, `pressure_diastolic` 20~29 / 171~200, 맥압 `pressure_systolic - pressure_diastolic < 10`, 허리둘레 > 키×80%)인데 `confirm_extreme_value: false`인 경우 (`CONFIRM_REQUIRED`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`CONSENT_REQUIRED` | `USER_RESTRICTED`)
* **관련 테이블 · 요구사항**: `checkup_records`, `model_determinations`, `determination_reasons`, `safety_alerts` · `REQ-ASMT-004`, `REQ-ASMT-009`, `REQ-LOG-002~004`, `REQ-PRED-001~002`, `REQ-PRED-005`, `REQ-PRED-007`, `IN-033`, `IN-064`, `DR-014`, `DR-021~023`, `DR-030`, `NFR-103`, `SR-014`, `SR-035`
* **비고**:
  * **수집 제외 항목 (`REQ-ASMT-004`, `DR-021~022`)**: `total_cholesterol`, `hdl_cholesterol`, `triglycerides`(원시 수치), `fasting_glucose`, LDL 측정 방법은 수집·저장하지 않으며 Friedewald 자동 계산도 수행하지 않는다. (`pressure_diastolic`은 12/10 정책 `#155`·`#157`에 따라 재추가됨)
  * **검진 혈압 안전 대응 및 평균 제외 (`IN-064`, `SR-035`, `TBD-015`, `#155`, `#157`, `#158`, `#179`)**:
    * 검진 혈압은 과거 값이므로 검진일(`checkup_date`)과 관계없이 **검진 혈압 수치만으로는 응급 판정이나 신규 신체활동 챌린지 안전 제한(`restricts_challenge = false`)을 적용하지 않는다**(기존에 걸려 있던 안전 제한은 유지). 일반 범위를 벗어나거나 고·저혈압 동시 충족에 해당하는 검진 혈압은 수축기·이완기를 모두 고려하여 현재 혈압을 다시 재서 가정혈압으로 기록해 보고 필요시 의료진 상담을 받도록 안내(`safety_alert`, `source = CHECKUP`)하며, 실제 제한·응급 대응은 현재 재측정한 가정혈압(`28-1번`) 결과에 따라 적용한다. **단, 공통 응급 의심 증상에 대한 즉시 119 대응(`EMERGENCY_119`) 및 기존 안전 제한 유지 정책은 검진 혈압 수치·측정 시점·입력 검증 여부와 독립적으로 동일하게 적용한다.**
    * 검진 혈압은 건강기록 및 혈압 추이에는 출처(`checkup_records` = 검진기관)를 구분해 반영하되, 가정혈압 주간 평균(`29번` 대시보드) 산출에서는 제외한다.
  * **TG 상태 · 유효기간 2년 · 이상 소견 상담 분리 (`DR-021`, `DR-030`, `TBD-005`, `SR-014`, `#129`·`#133`·`#143`)**:
    * **통합 모델 LDL 유효기간 (`REQ-PRED-007`)**: 검사일(`checkup_date`)로부터 **2년**이 경과한 검사는 해당 검사의 TG 상태(`OVER_400` 또는 `UNKNOWN`)나 LDL 수치와 관계없이 **모델 적용 판정에서는 LDL-C 미보유와 동일하게 제외**하며, 다른 C 사유(성별·나이·폐경 단계·진단·복약 등)가 없으면 `branch = "A"`, `reason_codes = ["LDL_EXPIRED"]`로 판정한다(`#143`).
    * **유효기간(2년) 이내의 유효한 LDL-C가 있을 때**: `tg_status == "OVER_400"`이면 `branch = "C"`, `reason_codes = ["LDL_TG_OVER_400"]`으로 판정하고, `tg_status == "UNKNOWN"`이면 `tg_confirm_recommended = true`와 함께 `branch = "C"`, `reason_codes = ["TG_UNKNOWN"]`을 부여한다(이상 소견·재검사 권고 아님). `ldl_cholesterol >= 190`이면 `LDL_OVER_190`, `160 <= ldl_cholesterol < 190`이면 `LDL_OVER_160`, `ldl_cholesterol < 25`이면 `INPUT_OUT_OF_RANGE`(`branch = "C"`)로 판정하되 **기록 저장 자체는 거부하지 않는다**.
    * **이상 소견 상담 안내 유지 (`SR-014`, `#143`)**: 모델 적용 판정과 별개로, 검진 저장 경로의 이상 소견 상담 안내(`tg_status == "OVER_400"`, `ldl_cholesterol >= 160`·`190`에 따른 `safety_alert`: `CONSULT`)는 검사일 유효기간 만료 여부와 관계없이 동일하게 반환한다.

---

### 18. 입력한 검사 결과 수정 및 변경 관리 · P0

* **Method / Endpoint**: `PATCH /api/v1/checkups/{record_id}`
* **Description**: 사용자가 기존에 입력한 검사 수치·검진 혈압(`pressure_systolic`, `pressure_diastolic`)·TG 상태·검사일을 **기간 제한 없이** 수정하고, 변경된 컬럼명(`changed_fields`, 이전 원시값 미보존)과 시각을 `record_change_logs`(`changed_at + 30일` 만료 파기)에 기록한 뒤 통합 모델 적용 조건을 재판정(`trigger_type = CHECKUP_UPDATE`)한다(`REQ-LOG-005`, `REQ-PRED-005`). B 분기이고 모델 입력값이 바뀌었으면 예측·SHAP을 새 이력으로 재산출한다(`REQ-DASH-004`). 단, 미성년 확인 등으로 이용이 제한된 계정(`status = RESTRICTED`)의 정보주체 권리 행사(정정)인 경우에는 건강기록만 수정하며 **AI 적용 조건 재판정 및 예측은 실행하지 않는다**(`REQ-AUTH-004`, `branch_recheck_triggered: false`).
* **인증**: 필요 (본인 기록만 수정 가능 `SR-003`)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `record_id` (bigint)
* **Request Body**:
```json
{
  "ldl_cholesterol": 136,
  "tg_status": "UNDER_400",
  "pressure_systolic": 122,
  "pressure_diastolic": 78,
  "is_user_confirmed": true,
  "confirm_extreme_value": false
}
```
* **Response Body (`200 OK`)**:
```json
{
  "record_id": 52,
  "input_source": "OCR_CONFIRMED",
  "checkup_date": "2026-11-15",
  "ldl_cholesterol": 136,
  "lipid_unit": "mg/dL",
  "tg_status": "UNDER_400",
  "tg_confirm_recommended": false,
  "waist_size": 81.0,
  "pressure_systolic": 122,
  "pressure_diastolic": 78,
  "confirmed_at": "2026-12-08T15:00:00+09:00",
  "branch_recheck_triggered": true,
  "determination": {
    "status": "DONE",
    "branch": "B",
    "applied_model": "UNIFIED",
    "reason_codes": []
  },
  "safety_alert": null,
  "disclaimer": "내가 입력한 검사 결과이며 의학적 진단을 대체하지 않아요.",
  "created_at": "2026-12-08T14:15:00+09:00",
  "updated_at": "2026-12-08T15:00:00+09:00"
}
```
* **Status Code**:
  * `200 OK`: 수정 및 재판정 완료
  * `400 Bad Request`: `17번`과 동일한 범위·혈압 쌍(`pressure_systolic`·`pressure_diastolic` 동시 존재 또는 동시 `null`, `SBP <= DBP` 거부) 검증 위반 (`VALIDATION_ERROR` | `CONFIRM_REQUIRED`) — 예전에 수축기만 저장된 기록을 수정할 때도 이완기를 함께 채우거나 두 혈압을 모두 `null`로 비워야 저장됨(`#164`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (단, 본인 오입력 정정 권리 보장 `SR-037`)
  * `404 Not Found` (존재하지 않거나 타인 소유의 `record_id` 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `checkup_records`, `record_change_logs`, `model_determinations`, `determination_reasons` · `REQ-LOG-005`, `REQ-PRED-005`, `REQ-DASH-004`, `IN-064`, `NFR-103`, `SR-037`

---

### 18-1. 입력한 검사 결과 삭제 · P0

* **Method / Endpoint**: `DELETE /api/v1/checkups/{record_id}`
* **Description**: 사용자가 기존에 입력한 검사 기록 1건을 **기간 제한 없이** 삭제하고 `record_change_logs`에 삭제 메타데이터(`change_type = 'DELETE'`, 30일 보관 후 파기, 원시값 미보존)를 남긴 뒤 남은 최신 검사 기록 기준으로 통합 모델 적용 조건을 재판정한다(`REQ-LOG-005`, `REQ-PRED-005`, `SR-037`). 단, 이용 제한 계정(`status = RESTRICTED`)의 정보주체 권리 행사(삭제)인 경우에는 기록 파기만 수행하며 **AI 적용 조건 재판정 및 예측은 실행하지 않는다**(`REQ-AUTH-004`).
* **인증**: 필요 (본인 기록만 삭제 가능 `SR-003`)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `record_id` (bigint)
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `checkup_records`, `record_change_logs`, `model_determinations` · `REQ-LOG-005`, `REQ-PRED-005`, `SR-003`, `SR-037`, `TBD-018`

---

### 19. 내 혈중 지질검사 결과 이력 목록 조회 · P0

* **Method / Endpoint**: `GET /api/v1/checkups`
* **Description**: 사용자가 입력·확인한 실제 혈중 지질검사 및 검진 수치 기록(`checkup_records`) 목록을 검사일(`checkup_date`) 최신순으로 조회한다(`REQ-LOG-006`). 동의 철회·미성년 제한(`status = RESTRICTED`) 계정이라도 본인 열람 권리 행사로 조회할 수 있다(`SR-037`).
* **인증**: 필요
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**: `from_date` (`YYYY-MM-DD`, 선택), `to_date` (`YYYY-MM-DD`, 선택), `page` (기본 `1`), `size` (기본 `10`, 최대 `100`)
* **Response Body (`200 OK`)**:
```json
{
  "items": [
    {
      "record_id": 52,
      "input_source": "OCR_CONFIRMED",
      "checkup_date": "2026-11-15",
      "ldl_cholesterol": 136,
      "lipid_unit": "mg/dL",
      "tg_status": "UNDER_400",
      "waist_size": 81.0,
      "pressure_systolic": 122,
      "pressure_diastolic": 78,
      "confirmed_at": "2026-12-08T15:00:00+09:00",
      "created_at": "2026-12-08T14:15:00+09:00"
    }
  ],
  "total": 1,
  "page": 1,
  "size": 10
}
```
* **Status Code**: `200 OK` / `400 Bad Request` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
* **관련 테이블 · 요구사항**: `checkup_records` · `REQ-LOG-006`, `REQ-DASH-001`, `IN-064`, `DR-021`, `SR-003`, `SR-037`
<!-- 02 END -->