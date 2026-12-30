# WELLOOP API 명세서 v0.2 — 영역 01 (인증·회원·동의·알림)

## 공통 규칙

| 항목 | 규칙 |
|---|---|
| Base URL | `/api/v1` |
| 형식 | 기본 JSON (`Content-Type: application/json`), 파일 업로드(검진 결과지 사진·PDF, 식단 사진)만 `multipart/form-data` |
| 네이밍 | 모든 필드는 **`snake_case`**, ERD v3.0 컬럼명과 일치 |
| 인증 | `Authorization: Bearer {access_token}` (JWT). `GET /api/v1/auth/token/refresh`는 `httpOnly` 쿠키의 `refresh_token`만 허용하며, 그 외 모든 인증 필요 API는 `access_token`만 허용(토큰 종류 불일치 시 `401`). 관리자 API는 관리자 권한(`ADMIN`) 필요 |
| 날짜·시간 | 기준 시간대 `Asia/Seoul` (KST). 날짜·일시: ISO 8601 (`2026-12-08T09:00:00+09:00`), 날짜: `YYYY-MM-DD`, 시각(`time`): `HH:MM:SS` (`09:00:00`) |
| 보안·로그 원칙 | 비밀번호(로그인·암호화 PDF)·토큰·민감 건강정보는 쿼리스트링 전달을 금지하고 요청 본문(또는 `httpOnly` 쿠키)으로만 전달하며, 서버 요청·오류 로그 노출을 차단 (`SR-004`, `NFR-105`, `SR-039`) |
| 의료 안전 원칙 | 비의료 건강관리 서비스 명시 및 진단·처방·예방 효과 오인 표현 금지 (`SR-011`, `SR-013`, `REQ-CHAL-009`) |

### 공통 에러 응답 형식

```json
{
  "detail": "입력값을 다시 확인해 주세요.",
  "code": "VALIDATION_ERROR",
  "fields": ["birth_date"]
}
```

| HTTP Status | 에러 코드 예시 | 의미 및 발생 상황 |
|---|---|---|
| `400 Bad Request` | `VALIDATION_ERROR` / `UNDERAGE_RESTRICTED` / `CONFIRM_REQUIRED` | 필수값·필수 약관 동의 누락, 요청 형식 오류(Pydantic 기본 `422` 대신 `400`으로 변환), 허용되지 않은 Enum 값, 만 19세 미만 가입 시도, 경계 수치 오타 재확인 또는 커뮤니티 금칙어 재확인 필요 |
| `401 Unauthorized` | `UNAUTHORIZED` | 토큰 없음·만료·서명 오류·폐기·토큰 종류 불일치(`refresh` 토큰으로 일반 API 호출 등), 이메일·비밀번호 불일치 |
| `401 Unauthorized` | `ACCOUNT_NOT_FOUND` | **서명이 유효한 토큰이나 회원 탈퇴(`status = WITHDRAWN`)·파기로 DB에 활성 사용자가 존재하지 않을 때 반환** (클라이언트 세션·로컬 캐시 정리 트리거용) |
| `403 Forbidden` | `FORBIDDEN` / `CONSENT_REQUIRED` / `USER_RESTRICTED` / `COMMUNITY_DISABLED` | 역할 권한 없음, 필수 민감정보·이미지 동의 미확보, 미성년 확인 계정(`status = RESTRICTED`)의 건강·커뮤니티 기능 중지 (`REQ-AUTH-004`), 출시 조건(`SR-042`) 충족 전 운영 환경(`ENV=prod`) 커뮤니티 비활성화 |
| `404 Not Found` | `NOT_FOUND` | 존재하지 않는 리소스 ID 또는 타인 소유 리소스 접근(존재 여부 노출 방지 `SR-003`) |
| `409 Conflict` | `EMAIL_DUPLICATED` / `NICKNAME_TAKEN` / `ALREADY_REPORTED` | 이미 가입된 이메일, 중복된 커뮤니티 닉네임, 동일 게시물·댓글 중복 신고 |
| `413 Payload Too Large` | `FILE_TOO_LARGE` | 업로드 파일(검진 PDF·이미지, 식단 사진) 크기 상한(10MB) 초과 (`NFR-101`) |
| `422 Unprocessable Entity` | `PDF_PASSWORD_REQUIRED` / `PDF_INVALID_PASSWORD` / `OCR_RECOGNITION_FAILED` | 암호화 PDF 비밀번호 미입력·불일치(`REQ-ASMT-008`) 또는 결과지·음식 이미지 인식 실패(직접 입력 전환용) |
| `423 Locked` | `ACCOUNT_LOCKED` | 로그인 연속 5회 실패로 계정 일시 잠금 (`locked_until` 함께 반환, `SR-008`) |
| `429 Too Many Requests` | `RATE_LIMIT_EXCEEDED` | 단시간 반복 로그인 시도(무작위 대입 방지) 또는 일일 외부 AI 호출 상한 초과 (`SR-008`, `NFR-108`) |
| `500 Internal Server Error` | `INTERNAL_ERROR` | 서버 내부 처리 오류 (단, 외부 AI 장애 시 핵심 기능은 정상 유지 `NFR-102`) |
| `501 Not Implemented` | `NOT_IMPLEMENTED` / `OCR_UNAVAILABLE` | 준비 중이거나 이용 허락·외부 연동 검토 전으로 제한된 기능 (`checkups/parse`, `diet-analyses/photo-recognize`, `symptom-logs`, `users/me/categories`, `reports/{id}/pdf`) |

---

<!-- 01 START · 인증·회원·동의·알림 · 담당: 엄태은 -->
## 01. 인증 · 회원 · 동의 · 알림 설정

- **관련 테이블**: `users`(`sex`, `nickname`, `last_login_at` 포함), `consents`, `notification_settings`, `notifications`, `message_templates`(후속 · 현재 코드 상수) *(로그인 요청 제한 및 리프레시 토큰 블랙리스트 확장 시 Redis 사용)*
- **관련 요구사항**: `REQ-AUTH-001~007`, `REQ-ASMT-001`, `REQ-NOTI-001~007`, `REQ-COMM-001`, `REQ-COMM-005`, `SR-001~004`, `SR-008`, `SR-034`, `SR-036~039`, `SR-041`
- **공통 Enum 정의**:
  - `Sex` *(ERD v3.0 `users.sex` · 12/2 가입 필수 결정 반영)*: `FEMALE` (여성) / `MALE` (남성 — 모델 적용 제외 `MALE` 사유 코드로 C 분기 안내 `REQ-PRED-001`)
  - `Role` *(ERD v3.0)*: `USER` / `ADMIN`
  - `User_status` *(ERD v3.0)*: `ACTIVE` (이용 중) / `RESTRICTED` (생년월일 정정 결과 미성년 확인으로 건강·커뮤니티 기능 중지 — 정보주체 권리 행사만 허용 `REQ-AUTH-004`) / `WITHDRAWN` (탈퇴 처리 완료 `REQ-AUTH-005`)
  - `Consent_type` *(ERD v3.0 통일)*: `PRIVACY_GENERAL` (일반 개인정보 수집·이용 필수 동의 `IN-003`) / `HEALTH_DATA` (건강정보 별도 선택 동의 — 건강 기능 이용 시 필수 `IN-004`) / `IMAGE_PROCESSING` (검진 결과지 사진·**PDF** 처리 동의 `IN-005`) / `FOOD_PHOTO` (음식 사진을 국외 외부 AI로 보내 음식명을 찾는 데 대한 별도 동의 `IN-008`, `photo-recognize` 이용 시 필수) / `PUSH_NOTIFICATION` (외부 Push 알림 선택 동의 `IN-006`, P2 — 웹 내부 알림 켜기·끄기는 `notification_settings`에서 별도 관리) / `EXTERNAL_AI` (외부 LLM·OCR 처리 고지·동의 후보 `SR-041`, `TBD-030`)
  - `Notification_type` *(ERD v3.0 · `REQ-NOTI` 6종)*: `CHALLENGE_REMINDER` (챌린지 실천 독려 — 진행 중 챌린지를 묶어 하루 1건만 발송) / `HEALTH_RECORD` (건강 기록 안내 — 사용자가 켠 가정혈압·체중 알림용; 허리둘레 주 1회 측정 독려 알림 `MSG-065`는 12/10 정책 `#141`에 따라 기능에서 영구 제외) / `WEEKLY_SUMMARY` (주간 요약·생활통지표 — 월요일) / `CHECKUP` (검진 시기 안내 — 마지막 LDL 검사일 + 12개월) / `ACHIEVEMENT` (연속 기록·왕구슬/배지 성취) / `SERVICE_NOTICE` (서비스 공지 — 비활성화 불가, `notification_settings` 행 미생성)

### 01 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 1 | `POST` | `/api/v1/auth/signup` | 회원가입 (만 19세 이상 성인 제한, 성별 `sex` 필수, `PRIVACY_GENERAL` 동의 동시 저장) | P0 | REQ-AUTH-001, REQ-AUTH-003, REQ-ASMT-001, SR-002 |
| 2 | `POST` | `/api/v1/auth/login` | 로그인 (`access_token` + `httpOnly` `refresh_token` 쿠키 발급 · 5회 실패 잠금 · `last_login_at` 갱신) | P0 | REQ-AUTH-002, REQ-AUTH-005, SR-008 |
| 3 | `GET` | `/api/v1/auth/token/refresh` | 액세스 토큰 재발급 (`httpOnly` `refresh_token` 쿠키 검증) | P0 | REQ-AUTH-002, REQ-AUTH-005, SR-008 |
| 4 | `POST` | `/api/v1/auth/logout` | 로그아웃 (`httpOnly` `refresh_token` 쿠키 삭제) | P0 | REQ-AUTH-002 |
| 4-3 | `POST` | `/api/v1/auth/oauth/{provider}` | 소셜 로그인 (카카오·네이버, 성인·성별 미확인 시 직접 입력) | P2 | REQ-AUTH-007, REQ-AUTH-001 |
| 4-4 | `GET` | `/api/v1/auth/oauth/{provider}/start` | 소셜 로그인 시작 (로그인 주소·서명한 state 발급) | P2 | REQ-AUTH-007 |
| 5 | `GET` | `/api/v1/users/me` | 내 회원정보 조회 (`user_id`, `sex`, `status`, `font_size`, `updated_at` 포함) | P0 | REQ-AUTH-004, SR-003 |
| 6 | `PATCH` | `/api/v1/users/me` | 내 회원정보 수정 (이메일 수정 불가, 미성년 정정 시 `status = RESTRICTED` 전환, 글자 크기 `font_size`) | P0 | REQ-AUTH-004, REQ-PRED-005, SR-037 |
| 7 | `DELETE` | `/api/v1/users/me` | 회원 탈퇴 및 건강·커뮤니티 데이터 파기 (`WITHDRAWN` 전환·이메일 비식별화·쿠키 삭제) | P0 | REQ-AUTH-005, REQ-COMM-005, SR-037, TBD-030 |
| 8 | `POST` | `/api/v1/consents` | 일반·민감정보·이미지(PDF 포함)·Push·외부AI 동의/철회 이력 추가 저장 | P0 | REQ-AUTH-003, SR-001, SR-036, SR-039, SR-041 |
| 9 | `GET` | `/api/v1/consents` | 내 동의 내역 종류별 최신 상태 조회 | P0 | REQ-AUTH-003, SR-001, SR-036 |
| 10 | `GET` | `/api/v1/users/me/notification-settings` | 내 알림 설정 목록 조회 (6종 안내, `SERVICE_NOTICE` 비활성 불가) | P1 | REQ-NOTI-002, REQ-NOTI-006 |
| 11 | `PUT` | `/api/v1/users/me/notification-settings` | 알림 여부·시각·요일 설정 저장 (`SERVICE_NOTICE` 비활성 불가) | P1 | REQ-NOTI-002, SR-034 |
| 12 | `GET` | `/api/v1/notifications` | 웹 내부 알림 목록 조회 (`template_code` 기반 문구 · `link_target` · `show_banner`) | P1 | REQ-NOTI-001, REQ-NOTI-003~004, REQ-NOTI-006~007 |
| 13 | `PATCH` | `/api/v1/notifications/{notification_id}/read` | 웹 내부 알림 읽음 처리 | P1 | REQ-NOTI-001 |

---

### 1. 회원가입 · P0
- **Method / Endpoint**: `POST /api/v1/auth/signup`
- **Description**: 이메일 기반으로 서비스 계정을 생성한다. 만 19세 이상 성인만 가입할 수 있으며(`birth_date` 기준 미성년자 가입 차단), 12/2 결정 사항 및 ERD `users.sex` 컬럼에 따라 **성별(`sex`: `FEMALE` | `MALE`)을 회원가입 시 필수로 선택**받는다(`REQ-AUTH-001`, `REQ-ASMT-001`, `SR-002` — 이름·전화번호는 수집하지 않으며, 가입 시 저장된 `users.sex`는 초기 건강 평가 및 모델 적용 조건 판정에서 그대로 재사용). `privacy_agreed: true`인 경우 **동일 트랜잭션 내에서 `consents` 테이블에 `PRIVACY_GENERAL` 동의 이력 행을 함께 저장**하며, 건강정보 동의(`HEALTH_DATA`) 없이도 가입을 완료할 수 있다(`REQ-AUTH-003`).
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "Welloop!2345",
    "birth_date": "1976-05-14",
    "sex": "FEMALE",
    "terms_agreed": true,
    "privacy_agreed": true,
    "privacy_document_version": "v3.0"
  }
  ```
- **Response Body (`201 Created`)**:
  ```json
  {
    "user_id": 1,
    "email": "user@example.com",
    "birth_date": "1976-05-14",
    "sex": "FEMALE",
    "role": "USER",
    "status": "ACTIVE",
    "created_at": "2026-12-08T10:00:00+09:00"
  }
  ```
- **Status Code**:
  - `201 Created`: 회원가입 및 일반 개인정보 동의 이력 생성 성공
  - `400 Bad Request`:
    - 필수값(`email`, `password`, `birth_date`, `sex`, `privacy_document_version` 등) 누락, 허용되지 않은 `sex` 값(`FEMALE` | `MALE` 외 입력), 이메일 형식 오류, 비밀번호 규칙 미충족(영문·숫자·특수문자 포함 8자 이상), 필수 약관(`terms_agreed`, `privacy_agreed`) 미동의 (`VALIDATION_ERROR`)
    - 만 19세 미만 미성년자 생년월일 (`UNDERAGE_RESTRICTED` — Pydantic 기본 `422`가 아닌 `400` 커스텀 에러 형식으로 반환)
  - `409 Conflict`: 이미 가입된 이메일 (`EMAIL_DUPLICATED`)
- **관련 테이블 · 요구사항**: `users`, `consents` · `REQ-AUTH-001`, `REQ-AUTH-003`, `REQ-ASMT-001`, `SR-002`, `SR-008`, `SR-036`
- **비고**:
  - 비밀번호는 복원 불가능한 단방향 해시(`bcrypt` 등)로 암호화하여 저장한다(`SR-008`).
  - 성별(`sex`: `FEMALE` | `MALE`)에 따른 일반 가입 제한은 없으며, 남성(`MALE`) 가입자는 이후 모델 적용 판정에서 사유 코드 `MALE`(C 분기 일반 건강관리)로 안내된다(`REQ-PRED-001`).
  - 가입 시 `privacy_agreed: true`는 같은 트랜잭션에서 `consents` 테이블에 `consent_type = 'PRIVACY_GENERAL'`, `document_version = privacy_document_version`, `agreed = true`, `agreed_at = 현재 시각`으로 이력 행을 기록한다.

---

### 2. 로그인 (JWT 발급) · P0
- **Method / Endpoint**: `POST /api/v1/auth/login`
- **Description**: 이메일과 비밀번호를 검증하고 응답 본문으로 `access_token`을, `httpOnly` 쿠키(`refresh_token`, `max_age = REFRESH_TOKEN_EXPIRE_MINUTES * 60`, `secure` 운영 환경 적용)로 리프레시 토큰을 발급한다(`#137`). 연속 5회 실패 시 10분간 로그인을 잠그며(`locked_until`), 로그인 성공 시 `failed_login_count`를 `0`으로 초기화하고 2년 미접속 계정 삭제 기산일인 `last_login_at`을 현재 시각으로 갱신한다(`REQ-AUTH-002`, `REQ-AUTH-005`).
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "Welloop!2345"
  }
  ```
- **Response Header**: `Set-Cookie: refresh_token=eyJ...; HttpOnly; Max-Age=...; Path=/` (운영 환경 `Secure`)
- **Response Body (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs..."
  }
  ```
- **Status Code**:
  - `200 OK`: 로그인 성공 (`failed_login_count = 0` 초기화, `last_login_at` 갱신; `status == "RESTRICTED"`인 계정도 정보주체 권리 행사를 위해 로그인은 허용하되 `GET /api/v1/users/me`의 `status`로 안내 화면 분기)
  - `400 Bad Request`: 이메일 또는 비밀번호 누락 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 이메일·비밀번호 불일치 또는 탈퇴 처리된(`status == "WITHDRAWN"`) 계정 (`UNAUTHORIZED` — 계정 존재 여부 노출 방지를 위해 로그인 시에는 `UNAUTHORIZED`로 통일하며, `ACCOUNT_NOT_FOUND`는 서명이 유효한 본인 토큰 검증 시에만 반환)
  - `423 Locked`: 비밀번호 5회 연속 오류로 계정 일시 잠금 (`ACCOUNT_LOCKED`, 응답 본문에 `"locked_until": "2026-12-08T10:15:00+09:00"` 포함)
  - `429 Too Many Requests`: 동일 IP·계정 대상 단시간 반복 로그인 시도 차단 (`RATE_LIMIT_EXCEEDED`)
- **관련 테이블 · 요구사항**: `users`, Redis(Rate Limit) · `REQ-AUTH-002`, `REQ-AUTH-005`, `SR-004`, `SR-008`, `NFR-105`
- **비고**:
  - 토큰 만료 시각(`exp`) 산출 시 aware datetime의 `timestamp()`를 사용하여 시간대 오차 없이 정확한 만료 시간을 설정한다(`#137`).
  - 운영 및 오류 로그에 평문 비밀번호나 민감 토큰 전체가 기록되지 않도록 마스킹한다(`SR-004`, `NFR-105`).

---

### 3. 액세스 토큰 재발급 · P0
- **Method / Endpoint**: `GET /api/v1/auth/token/refresh`
- **Description**: 만료된 `access_token`을 `httpOnly` 쿠키로 전달된 유효한 `refresh_token`을 이용해 재발급한다(`#137`, `#138`). 토큰 종류(`type == "refresh"`)와 DB 계정 활성 상태(`status != "WITHDRAWN"`)를 함께 검증한다.
- **인증**: 불필요 (`httpOnly` 쿠키 `refresh_token` 전용 검증)
- **Request Header**: `Cookie: refresh_token={refresh_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs..."
  }
  ```
- **Status Code**:
  - `200 OK`: 재발급 성공
  - `401 Unauthorized`:
    - `refresh_token` 쿠키 누락, 유효하지 않거나 만료된 토큰, 또는 `access_token`을 전달한 경우 (`UNAUTHORIZED`)
    - **서명이 유효한 토큰이나 회원 탈퇴·파기가 완료되어 `users` 행이 존재하지 않거나 `status = WITHDRAWN`인 경우 (`ACCOUNT_NOT_FOUND` — 클라이언트 세션 정리용)**
- **관련 테이블 · 요구사항**: `users` *(Redis 블랙리스트 확장 가능)* · `REQ-AUTH-002`, `REQ-AUTH-005`, `SR-008`
- **비고**:
  - **토큰 종류(`type` 클레임) 엄격 분리 검증 필수**: 본 `token/refresh` 엔드포인트는 `refresh` 토큰만 허용하며, 그 외 모든 일반·관리자 API(`get_request_user`)는 `access` 토큰만 허용하고 `refresh` 토큰으로 호출 시 `401 Unauthorized`(`UNAUTHORIZED`)로 차단한다.
  - **탈퇴 계정 토큰 에러 코드 구분 (`ACCOUNT_NOT_FOUND`)**: 모든 인증 필요 API(`get_request_user`) 및 `token/refresh` API에서 JWT 서명은 유효하지만 DB에 해당 `user_id`가 없거나 `status == "WITHDRAWN"`일 때는 `401` + `"code": "ACCOUNT_NOT_FOUND"`를 반환하여 남은 토큰이 통과하지 않도록 차단한다.

---

### 4. 로그아웃 · P0
- **Method / Endpoint**: `POST /api/v1/auth/logout`
- **Description**: 현재 로그인 세션을 종료하고 브라우저의 `httpOnly` `refresh_token` 쿠키를 즉시 삭제한다(`#137`, 클라이언트는 보유한 `access_token`을 폐기; Redis 블랙리스트 연동 시 잔여 TTL 등록 병행).
- **인증**: 불필요 (세션·토큰 만료 상태에서도 쿠키 정리 호출 허용)
- **Request Header**: -
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "detail": "로그아웃되었어요."
  }
  ```
- **Status Code**:
  - `200 OK`: 로그아웃 및 `refresh_token` 쿠키 삭제 완료
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-002`

---

### 4-3. 소셜 로그인 (카카오·네이버) · P2
- **Method / Endpoint**: `POST /api/v1/auth/oauth/{provider}`
- **Description**: 카카오(`kakao`) 또는 네이버(`naver`) 인가 코드로 로그인한다. 서버는 인가 코드를 토큰으로 바꿔 **회원번호만** 받고, 이름·이메일·전화번호·생년월일은 받지 않는다(최소 수집). 처음 오는 사람이면 `202`와 가입 토큰을 주고, 화면이 성별(`sex`: `FEMALE` | `MALE`)과 생년월일을 받아 같은 주소로 다시 보내면 계정을 만든다. 만 19세 미만이면 가입을 막는다(`REQ-AUTH-007`, `REQ-AUTH-001`). 동의(`IN-003`·`IN-004`)는 이메일 가입과 같이 다음 화면에서 8번 API로 받는다.
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter (Path)**: `provider` (`kakao` | `naver`)
- **Request Body (① 인가 코드)**:
  ```json
  {
    "authorization_code": "4/0AeaYSH...",
    "state": "4-4번에서 받은 값",
    "redirect_uri": "https://welloop.example.com/oauth/callback"
  }
  ```
- **Request Body (② 202를 받은 뒤 가입 마치기)**:
  ```json
  {
    "oauth_signup_token": "202 응답의 값",
    "sex": "FEMALE",
    "birth_date": "1976-05-14"
  }
  ```
- **Response Body**:
  - `200 OK`: 2번 로그인과 같은 `{ "access_token": "..." }` + `httpOnly` `refresh_token` 쿠키
  - `202 Accepted`: `{ "requires_additional_info": true, "missing_fields": ["birth_date", "sex"], "oauth_signup_token": "...", "expires_in": 600 }`
- **Status Code**:
  - `200 OK`: 가입한 계정 로그인 또는 ② 가입 완료
  - `202 Accepted`: 처음 오는 사람 — 성별·생년월일 직접 입력 필요(이때는 계정을 만들지 않음)
  - `400 Bad Request` (`VALIDATION_ERROR`): `state` 위조·만료·다른 제공자 것, 허용 목록에 없는 `redirect_uri`, 만료되었거나 이미 쓴 `oauth_signup_token`, 만 19세 미만 생년월일, 빠진 값
  - `404 Not Found`: 지원하지 않는 `provider`
  - `501 Not Implemented` (`NOT_CONFIGURED`): 서버에 그 제공자 키가 없음 → 화면은 "준비 중"
  - `502 Bad Gateway` (`OAUTH_FAILED`): 카카오·네이버가 인가 코드를 받아 주지 않음(만료·재사용 등)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-007`, `REQ-AUTH-001`, `SR-008`
- **비고**:
  - 소셜 계정 연동 테이블을 따로 두지 않는다. `users.email`에 예약 도메인 주소(`k_…@social.invalid`, `n_…@social.invalid`, 회원번호의 해시)를 넣어 찾는다. `.invalid` 주소는 이메일 가입·로그인 형식 검사를 통과하지 못해 비밀번호 로그인과 섞이지 않고, 비밀번호 칸에는 아무도 모르는 임의 값의 해시를 넣는다.
  - `state`와 가입 토큰은 서버가 `SECRET_KEY`로 서명한 10분짜리 값이다. 화면도 보낸 `state`를 기억해 두었다가 돌아온 값과 같을 때만 보낸다(CSRF). 가입 토큰은 한 번만 쓸 수 있다. PKCE는 네이버가 지원하지 않아 쓰지 않고, 두 제공자 모두 Client Secret을 쓴다(카카오는 새 REST API 키에 기본으로 켜져 있다).
  - 서버 설정: `KAKAO_CLIENT_ID`·`KAKAO_CLIENT_SECRET`, `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`, `OAUTH_REDIRECT_URIS`(쉼표로 구분, 각 개발자 콘솔에 등록한 주소와 같아야 함). 운영 값은 **배포하는 PC의 `envs/.prod.env`**에 넣고 배포한다(`scripts/deployment.sh`가 서버 `.env`를 이 파일로 덮어써서, 서버에만 넣으면 다음 배포 때 지워진다). 로컬은 `envs/.local.env`. 레포에는 넣지 않는다. `OAUTH_REDIRECT_URIS`를 빠뜨리면 기본값(localhost)만 남아 `400`이 난다.
  - 반복 요청 제한(`429`)은 2번 로그인과 함께 나중에 둔다.

---

### 4-4. 소셜 로그인 시작 · P2
- **Method / Endpoint**: `GET /api/v1/auth/oauth/{provider}/start?redirect_uri=...`
- **Description**: 카카오·네이버 로그인 주소와 서버가 서명한 `state`(10분)를 준다. 화면은 `state`를 기억하고 `authorize_url`로 이동한다(`REQ-AUTH-007`).
- **인증**: 불필요
- **Response Body (`200 OK`)**: `{ "authorize_url": "https://kauth.kakao.com/oauth/authorize?...", "state": "..." }`
- **Status Code**: `200 OK` · `400 Bad Request`(허용 목록에 없는 `redirect_uri`) · `404 Not Found`(지원하지 않는 `provider`) · `501 Not Implemented`(`NOT_CONFIGURED`, 키 없음)

---

### 5. 내 회원정보 조회 · P0
- **Method / Endpoint**: `GET /api/v1/users/me`
- **Description**: 로그인한 사용자 본인의 기본 계정 정보(`users` 테이블 기준: `user_id`, `email`, `birth_date`, 가입 시 선택한 필수 성별 `sex`, `role`, `status`, 글자 크기 `font_size`, `created_at`, `updated_at`)를 조회한다. `font_size`(`NORMAL`·`LARGE`·`XLARGE`, 기본 `LARGE`)는 프론트가 로그인할 때 화면 글자 배율(1·1.15·1.3)로 적용한다. 타인의 정보는 조회할 수 없으며(`SR-003`), `users.sex`는 초기 건강 평가(02 구역)에서 중복 수집하지 않고 그대로 재사용하며 모델 적용 조건 판정(03 구역)의 기준값으로 활용한다(`REQ-ASMT-001`). *(커뮤니티 표시용 `users.nickname`은 `07 구역` `GET /api/v1/community/me`에서 별도 조회한다.)*
- **인증**: 필요 (`WITHDRAWN` 계정은 `401 ACCOUNT_NOT_FOUND` 차단)
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "user_id": 1,
    "email": "user@example.com",
    "birth_date": "1976-05-14",
    "sex": "FEMALE",
    "role": "USER",
    "status": "ACTIVE",
    "font_size": "LARGE",
    "created_at": "2026-12-08T10:00:00+09:00",
    "updated_at": "2026-12-08T10:00:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공 (`status == "RESTRICTED"`인 계정이라도 본인 열람 권리 보장으로 정상 반환 `REQ-AUTH-004`)
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴·파기 완료된 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-004`, `REQ-ASMT-001`, `SR-003`, `SR-037`

---

### 6. 내 회원정보 수정 · P0
- **Method / Endpoint**: `PATCH /api/v1/users/me`
- **Description**: 본인의 비밀번호 변경(`current_password` + `new_password`) 또는 오입력된 생년월일(`birth_date`)·성별(`sex`) 정정, 설정 > 글자 크기(`font_size`: `NORMAL`·`LARGE`·`XLARGE`) 등 허용된 계정 정보만 수정한다. `font_size`만 바꾸면 재판정하지 않는다. **토큰 탈취 시 계정 탈취 경로를 차단하기 위해 이메일(`email`) 변경은 허용하지 않는다.** `birth_date` 또는 `sex` 변경 시 만 19세 이상 여부를 먼저 재검증하며, 성인인 경우에만 모델 적용 조건 재판정(`trigger_type = PROFILE_UPDATE`, `REQ-PRED-005`)을 수행한다(`REQ-AUTH-004`).
- **인증**: 필요 (`WITHDRAWN` 차단)
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "birth_date": "1976-05-14",
    "sex": "FEMALE",
    "font_size": "LARGE",
    "current_password": "Welloop!2345",
    "new_password": "NewPassword!987"
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "user_id": 1,
    "birth_date": "1976-05-14",
    "sex": "FEMALE",
    "status": "ACTIVE",
    "font_size": "LARGE",
    "restriction_notice": null,
    "updated_at": "2026-12-08T11:20:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 수정 성공 (**가입용 연령 검증기로 거절하지 않고**, `birth_date` 정정 결과 만 19세 미만으로 확인된 경우 `users.status = "RESTRICTED"`로 전환 및 탈퇴 안내 문구를 `restriction_notice`로 함께 반환; 다시 성인 생년월일로 정정 시 `ACTIVE` 복구 — 확인 절차 `TBD-027`)
  - `400 Bad Request`: 수정할 값 없음, 미래 날짜 등 유효하지 않은 날짜 형식, 허용되지 않은 `sex` 값, 새 비밀번호 형식 오류 또는 `new_password` 요청 시 `current_password` 누락 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 만료·비밀번호 변경 시 `current_password` 불일치 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `users`, `model_determinations` · `REQ-AUTH-004`, `REQ-PRED-005`, `SR-037`, `TBD-027~028`
- **비고**:
  - **생년월일 정정으로 미성년 확인 시 처리 규칙 (`REQ-AUTH-004`, ERD `User_status.RESTRICTED`)**: `birth_date` 수정으로 만 19세 미만임이 확인되면 `users.status = 'RESTRICTED'`로 전환하여 건강정보 추가 수집·이용, 개인 기능(대시보드 등) 및 커뮤니티(읽기·쓰기 전체) 이용을 즉시 중지(`403 USER_RESTRICTED`)하고 **AI 재판정 및 예측을 수행하지 않으며** 탈퇴를 안내한다. **단, 정보주체 권리 보장을 위해 본인 정보·기록 열람(`GET`), 정정(`PATCH`), 삭제(`DELETE`), 동의 철회(`POST /api/v1/consents`), 회원 탈퇴(`DELETE /api/v1/users/me`) API 호출은 차단하지 않고 계속 허용한다(`SR-037`).**

---

### 7. 회원 탈퇴 및 건강·커뮤니티 정보 파기 · P0
- **Method / Endpoint**: `DELETE /api/v1/users/me`
- **Description**: 비밀번호를 재확인한 뒤 서비스에서 탈퇴하고 관련 법령 및 확정된 개인정보 처리 방침(`TBD-030`)에 따라 민감 건강정보·파생정보·동의 이력·알림 설정 및 커뮤니티 데이터를 즉시 파기하며, 계정 상태를 `status = 'WITHDRAWN'`(`withdrawn_at` 기록)으로 전환하고 `httpOnly` `refresh_token` 쿠키를 삭제하여 세션을 종료한다(`REQ-AUTH-005`, `REQ-COMM-005`, `#137`, `#146`).
  - **즉시 파기 및 비식별화 처리 항목 (`#137`, `#144`, `#146`)**:
    1. **건강정보·파생정보·설정 전면 삭제**: `questionnaires`, `checkup_records`, `model_determinations`, `determination_reasons`, `risk_predictions`, `health_logs`, `blood_pressure_logs`, `safety_alerts`, `sleep_logs`, `mrs_logs`, `user_categories`, `user_challenges`, `challenge_logs`, `challenge_log_items`, `exercise_logs`, `meal_logs`, `meal_items`, `weekly_challenge_results`, `weekly_summaries`, `user_streaks`, `health_reports`, `notifications`, `notification_settings`, `consents`, `record_change_logs` 삭제
    2. **커뮤니티 정리 (`REQ-COMM-005`)**: 본인의 댓글(`community_comments`), 공감(`community_likes`), 신고(`community_reports`), 양방향 차단(`user_blocks`)을 삭제한다. 게시글(`community_posts`) 중 **다른 사용자의 댓글이 남아 있는 글은 `is_deleted = true`, `content = ""`("삭제된 글")로 전환**하고, 단독 글은 물리 삭제한다. `users.nickname`은 `null`로 비워 다른 사용자가 재사용할 수 있게 한다.
    3. **계정 비식별화**: `users.email`을 비식별 도메인(`user_{id}@withdrawn.invalid` 등)으로 치환하고 비밀번호 해시를 무작위 값으로 덮어써 동일 이메일 재가입을 허용한다(물리 행 완전 삭제 시점은 `TBD-030` 기준 적용).
- **인증**: 필요 (`ACTIVE` 및 `RESTRICTED` 허용)
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "password": "Welloop!2345"
  }
  ```
- **Response Header**: `Set-Cookie: refresh_token=""; Max-Age=0` (쿠키 삭제)
- **Response Body (`204 No Content`)**: (본문 없음)
- **Status Code**:
  - `204 No Content`: 탈퇴 및 데이터 파기 완료 (이후 남아 있던 토큰으로 재발급·일반 API 호출 시 `401 ACCOUNT_NOT_FOUND`, 로그인 시 `401 UNAUTHORIZED` 반환)
  - `400 Bad Request`: 비밀번호 누락 (`VALIDATION_ERROR`, 일반 이메일 가입 계정 기준. 소셜 계정은 비밀번호가 없어 로그인 상태(access 토큰)로 확인하고 `password`를 보내지 않는다, 4-3번)
  - `401 Unauthorized`: 토큰 만료·비밀번호 불일치 (`UNAUTHORIZED`) 또는 이미 탈퇴 완료된 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `users` 및 전 건강정보·커뮤니티 관련 테이블 · `REQ-AUTH-005`, `REQ-COMM-005`, `SR-037`, `TBD-030`
- **비고**: `status = 'RESTRICTED'` 계정이라도 탈퇴 API는 정상 호출 가능하다(`REQ-AUTH-004`). 법정 접속기록 보존 대상인 `admin_logs`(`subject_user_id` FK 없음)는 탈퇴 후에도 `expires_at`까지 유지한다(`REQ-ADMIN-006`).

---

### 8. 일반·민감정보·이미지(PDF 포함)·Push·외부AI 동의/철회 이력 저장 · P0
- **Method / Endpoint**: `POST /api/v1/consents`
- **Description**: ERD v3.0 `consents` 테이블 기준에 맞춰 동의 종류(`consent_type`), 동의 문서 버전(`document_version`), 동의·철회 여부(`agreed`) 및 일시(`agreed_at`)를 **기존 행 덮어쓰기 없이 새 이력 행으로 추가(Insert)** 한다(`REQ-AUTH-003`, `SR-001`, `SR-036`, `SR-039`, `SR-041`). `IMAGE_PROCESSING` 동의 범위는 검진 결과지 사진·**PDF** 인식 처리이고(`IN-005`), 음식 사진 외부 인식은 `FOOD_PHOTO`로 따로 받으며(`IN-008`), 화면에서 편의용 "전체 동의" 버튼을 제공하더라도 서버에는 각 `consent_type`별로 분리된 배열로 전달·기록한다(`#147`, `#153`).
- **인증**: 필요 (`RESTRICTED` 계정은 동의 철회 `agreed: false` 허용)
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "consents": [
      {
        "consent_type": "PRIVACY_GENERAL",
        "document_version": "v3.0",
        "agreed": true
      },
      {
        "consent_type": "HEALTH_DATA",
        "document_version": "v3.0",
        "agreed": true
      },
      {
        "consent_type": "IMAGE_PROCESSING",
        "document_version": "v3.0",
        "agreed": true
      },
      {
        "consent_type": "PUSH_NOTIFICATION",
        "document_version": "v3.0",
        "agreed": false
      },
      {
        "consent_type": "EXTERNAL_AI",
        "document_version": "v3.0",
        "agreed": false
      }
    ]
  }
  ```
- **Response Body (`201 Created`)**:
  ```json
  {
    "items": [
      {
        "id": 10,
        "consent_type": "PRIVACY_GENERAL",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 11,
        "consent_type": "HEALTH_DATA",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 12,
        "consent_type": "IMAGE_PROCESSING",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 13,
        "consent_type": "PUSH_NOTIFICATION",
        "document_version": "v3.0",
        "agreed": false,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 14,
        "consent_type": "EXTERNAL_AI",
        "document_version": "v3.0",
        "agreed": false,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      }
    ]
  }
  ```
- **Status Code**:
  - `201 Created`: 동의·철회 이력 저장 성공 (`HEALTH_DATA` 철회 시 문진·검진·판정/예측·신체계측·혈압·수면·MRS·카테고리·챌린지·식단·리포트·알림 기록·`record_change_logs` 등 건강정보 및 파생정보를 지체 없이 파기하고 건강 기능과 건강정보 기반 알림을 즉시 중단하되 **계정·동의/철회 이력(`consents`)·알림 설정(`notification_settings`)은 유지**하며, 재동의 시 신규 입력으로 처리 `REQ-AUTH-005`, `#151`)
  - `400 Bad Request`: 빈 배열, 허용되지 않은 `consent_type`, `document_version` 누락, 또는 회원 탈퇴 없이 필수 `PRIVACY_GENERAL` 단독 철회 시도 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  - `403 Forbidden`: `RESTRICTED` 계정의 신규 동의(`agreed: true`) 시도 (`USER_RESTRICTED`)
- **관련 테이블 · 요구사항**: `consents`, `record_change_logs` 및 건강정보 테이블 · `REQ-AUTH-003`, `REQ-AUTH-005`, `IN-003~006`, `SR-001`, `SR-036~037`, `SR-039`, `SR-041`, `TBD-030`
- **비고**:
  - 같은 문서 버전에 대해서도 `동의 → 철회 → 재동의`가 발생할 수 있으므로 `consents`는 PK `id` 기반 이력으로 쌓고 `(user_id, consent_type, agreed_at)` 인덱스를 이용해 종류별 최신 행을 현재 상태로 판정한다.
  - **동의와 알림 설정의 분리 (`#62`)**: `consents`에서는 외부 Push 발송 선택 동의(`PUSH_NOTIFICATION`)만 관리하며, 웹 내부 알림 켜기·끄기는 10~11번 서비스 설정 API(`notification_settings`)에서 관리한다.

---

### 9. 내 동의 내역 최신 상태 조회 · P0
- **Method / Endpoint**: `GET /api/v1/consents`
- **Description**: `(user_id, consent_type, agreed_at)` 인덱스를 기준으로 동의 종류(`consent_type`)별 가장 최근(`agreed_at` 기준 최신 행) 동의 상태와 문서 버전(`document_version`)을 조회한다.
- **인증**: 필요 (`ACTIVE` 및 `RESTRICTED` 허용)
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "id": 10,
        "consent_type": "PRIVACY_GENERAL",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 11,
        "consent_type": "HEALTH_DATA",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 12,
        "consent_type": "IMAGE_PROCESSING",
        "document_version": "v3.0",
        "agreed": true,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 13,
        "consent_type": "PUSH_NOTIFICATION",
        "document_version": "v3.0",
        "agreed": false,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      },
      {
        "id": 14,
        "consent_type": "EXTERNAL_AI",
        "document_version": "v3.0",
        "agreed": false,
        "agreed_at": "2026-12-08T10:02:00+09:00"
      }
    ]
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `consents` · `REQ-AUTH-003`, `SR-001`, `SR-036`

---

### 10. 내 알림 설정 목록 조회 · P1
- **Method / Endpoint**: `GET /api/v1/users/me/notification-settings`
- **Description**: ERD v3.0 `notification_settings` 기준 알림 종류(`ntf_type`)별 켜기·끄기(`ntf_enabled`), 표시 시각(`ntf_time` — 챌린지별 개별 시각은 두지 않으며 진행 중 챌린지를 하루 1건으로 묶은 `CHALLENGE_REMINDER`에만 사용), 요일 플래그를 조회한다(`REQ-NOTI-002`). `SERVICE_NOTICE`는 끌 수 없는 필수 공지이므로 DB에 행을 두지 않더라도 설정 화면 표시 편의를 위해 고정 활성 항목(`can_disable: false`)으로 함께 내려준다.
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "ntf_type": "CHALLENGE_REMINDER",
        "ntf_enabled": true,
        "can_disable": true,
        "ntf_time": "09:00:00",
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": false,
        "ntf_flg_sun": false
      },
      {
        "ntf_type": "HEALTH_RECORD",
        "ntf_enabled": true,
        "can_disable": true,
        "ntf_time": null,
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": true,
        "ntf_flg_sun": true
      },
      {
        "ntf_type": "WEEKLY_SUMMARY",
        "ntf_enabled": true,
        "can_disable": true,
        "ntf_time": null,
        "ntf_flg_mon": true,
        "ntf_flg_tue": false,
        "ntf_flg_wed": false,
        "ntf_flg_thu": false,
        "ntf_flg_fri": false,
        "ntf_flg_sat": false,
        "ntf_flg_sun": false
      },
      {
        "ntf_type": "CHECKUP",
        "ntf_enabled": true,
        "can_disable": true,
        "ntf_time": null,
        "ntf_flg_mon": true,
        "ntf_flg_tue": false,
        "ntf_flg_wed": false,
        "ntf_flg_thu": false,
        "ntf_flg_fri": false,
        "ntf_flg_sat": false,
        "ntf_flg_sun": false
      },
      {
        "ntf_type": "ACHIEVEMENT",
        "ntf_enabled": true,
        "can_disable": true,
        "ntf_time": null,
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": true,
        "ntf_flg_sun": true
      },
      {
        "ntf_type": "SERVICE_NOTICE",
        "ntf_enabled": true,
        "can_disable": false,
        "ntf_time": null,
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": true,
        "ntf_flg_sun": true
      }
    ]
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `notification_settings` · `REQ-NOTI-002`, `REQ-NOTI-006`
- **비고**: ERD v3.0의 `notification_settings` 컬럼명(`ntf_type`, `ntf_enabled`, `ntf_time`, `ntf_flg_mon` ~ `ntf_flg_sun`)과 1:1 일치한다. 12/10 허리둘레 정책(`#141`, `#149`)에 따라 허리둘레 주 1회 측정 독려 알림(`MSG-065`)은 생성하지 않으며, `HEALTH_RECORD`는 사용자가 켠 가정혈압·체중 기록 알림용으로만 유지한다.

---

### 11. 알림 여부·시각·요일 설정 저장 · P1
- **Method / Endpoint**: `PUT /api/v1/users/me/notification-settings`
- **Description**: 사용자가 과도한 실천 압박 없이 원하는 시간과 요일 조합으로만 알림을 받을 수 있도록 알림 설정을 변경한다(`REQ-NOTI-002`, `SR-034`). `SERVICE_NOTICE`는 비활성화할 수 없다.
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "settings": [
      {
        "ntf_type": "CHALLENGE_REMINDER",
        "ntf_enabled": true,
        "ntf_time": "09:00:00",
        "ntf_flg_mon": true,
        "ntf_flg_tue": false,
        "ntf_flg_wed": true,
        "ntf_flg_thu": false,
        "ntf_flg_fri": true,
        "ntf_flg_sat": false,
        "ntf_flg_sun": false
      }
    ]
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "updated_count": 1,
    "updated_at": "2026-12-08T11:45:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 설정 저장 성공
  - `400 Bad Request`: 시간 형식(`HH:MM:SS`) 오류, 허용되지 않은 `ntf_type`, **`SERVICE_NOTICE`에 대해 변경·비활성화(`ntf_enabled: false`)를 요청한 경우 (`CANNOT_DISABLE_SERVICE_NOTICE`)**, `ntf_enabled: true`인데 모든 요일이 `false`인 경우 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  - `403 Forbidden`: 미성년 제한 계정 (`USER_RESTRICTED`)
- **관련 테이블 · 요구사항**: `notification_settings` · `REQ-NOTI-002`, `SR-034`
- **비고**: 대리 키 `id` + 고유 제약 `(user_id, ntf_type)` 기준으로 Upsert 처리한다(`SERVICE_NOTICE` 행은 생성하지 않음).

---

### 12. 웹 내부 알림 목록 조회 · P1
- **Method / Endpoint**: `GET /api/v1/notifications`
- **Description**: 웹 서비스 내부에서 고정 문구 템플릿(`template_code`: `MSG-060`~`MSG-064` 등) 기반으로 생성된 알림 목록을 최신순으로 조회한다(`REQ-NOTI-001`, `REQ-NOTI-003~004`, `REQ-NOTI-006~007`). 안 읽은 알림 중 우선순위(`CHECKUP` > `WEEKLY_SUMMARY` > `CHALLENGE_REMINDER` > `HEALTH_RECORD` > `ACHIEVEMENT`) 상위 하루 최대 2건에는 접속 배너 노출용 `show_banner: true`를 표시한다(`#137`, `#138`). 검사 수치나 예측 결과는 알림에 저장·표시하지 않으며, `"실패"`, `"놓쳤어요"`, `"끊겼어요"` 및 타인 비교 문구를 사용하지 않는다(`SR-034`).
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter (Query)**:
  - `unread_only` (boolean, 선택, 기본 `false`): 읽지 않은 알림만 필터링
  - `ntf_type` (`Notification_type`, 선택): 특정 알림 종류 필터링
  - `page` (integer, 선택, 기본 `1`)
  - `size` (integer, 선택, 기본 `20`, 최대 `100`)
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "unread_count": 1,
    "items": [
      {
        "notification_id": 105,
        "ntf_type": "CHALLENGE_REMINDER",
        "template_code": "MSG-060",
        "content": "오늘 기록할 챌린지가 있어요. 1분이면 돼요.",
        "link_target": "/challenges",
        "is_read": false,
        "show_banner": true,
        "resolved_at": null,
        "created_at": "2026-12-08T09:00:00+09:00"
      },
      {
        "notification_id": 98,
        "ntf_type": "CHECKUP",
        "template_code": "MSG-063",
        "content": "다음 지질검사 시기는 2027년 11월쯤이에요(마지막 LDL 검사일로부터 12개월). 의료진 권고가 있으면 그에 따르세요.",
        "link_target": "/checkup",
        "is_read": true,
        "show_banner": false,
        "resolved_at": null,
        "created_at": "2026-12-01T09:00:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 20
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
- **관련 테이블 · 요구사항**: `notifications`, `message_templates`(후속 · 현재 코드 상수) · `REQ-NOTI-001`, `REQ-NOTI-003~004`, `REQ-NOTI-006~007`, `SR-025`, `SR-034`, `SR-035`
- **비고**:
  - 건강정보 미동의(`HEALTH_DATA: false`) 사용자에게는 건강정보 기반 알림을 생성하지 않는다(`REQ-AUTH-003`).
  - 당일 기록을 이미 마쳤으면 실천 독려를 보내지 않으며, 미기록 7일 이상 시 주 1회, 28일 이상 시 발송을 중지한다(`REQ-NOTI-006`).
  - 혈압 안전 제한(`SAFETY_HOLD`) 중인 신체활동 챌린지는 독려에서 제외하고 응급 의심(`EMERGENCY_119`) 시에는 모든 챌린지 독려를 중단하며, **안전 제한이 해제된 당일에는 실천 독려를 보내지 않고 해제 다음 날부터 재개**한다(`REQ-NOTI-002`, `SR-035`, `#137`, `#148`).

---

### 13. 웹 내부 알림 읽음 처리 · P1
- **Method / Endpoint**: `PATCH /api/v1/notifications/{notification_id}/read`
- **Description**: 특정 웹 내부 알림을 읽음(`is_read: true`) 상태로 변경한다. (`notification_id` 대신 `all` 전달 또는 별도 일괄 읽음 엔드포인트 지원 가능)
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter (Path)**: `notification_id` (bigint)
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "notification_id": 105,
    "is_read": true
  }
  ```
- **Status Code**:
  - `200 OK`: 읽음 처리 성공
  - `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  - `404 Not Found`: 존재하지 않거나 본인의 알림이 아님 (존재 여부 노출 방지 `SR-003`)
- **관련 테이블 · 요구사항**: `notifications` · `REQ-NOTI-001`, `SR-003`

---

### 📋 01 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
|---|---|---|---|
| 1 | 리프레시 토큰 전달 방식 및 2년 미접속 파기 기산일 | `REQ-AUTH-002`, `REQ-AUTH-005` | `users.last_login_at`(2년 미접속 파기 기산일) 및 `#137` 기준 `httpOnly` 쿠키(`GET /auth/token/refresh`, `POST /auth/logout` 쿠키 삭제) 구현 반영 완료. 운영 시 Redis 블랙리스트 추가 연동 여부 확인 |
| 2 | 이메일 인증 및 소셜 로그인 도입 | `TBD-027`, `REQ-AUTH-007` | 12/2 결정 및 ERD `users.sex`(`not null`, `FEMALE \| MALE`) 일치 반영 완료. 이메일 인증·성인 재확인 절차(`TBD-027`) 및 P2 소셜 로그인(`4-3번`) 도입 시점 확인 필요 *(비밀번호 재설정 `4-1`·`4-2번`은 후속 이동)* |
| 3 | 동의 문서 분리 여부 및 외부 AI 고지 | `TBD-030`, `TBD-035`, `REQ-AUTH-003`, `IN-005`, `SR-036`, `SR-041` | ERD v3.0 6종(`PRIVACY_GENERAL`, `HEALTH_DATA`, `IMAGE_PROCESSING`[검진 PDF 포함], `FOOD_PHOTO`, `PUSH_NOTIFICATION`, `EXTERNAL_AI`) 및 편의용 전체 동의 허용 조건(`#147`, `#153`) 반영 완료 |
| 4 | 탈퇴 시 데이터 파기 및 알림 보관 만료 기간 | `TBD-030`, `REQ-AUTH-005`, `REQ-COMM-005`, `REQ-NOTI-001` | `#137`·`#146` 기준 건강정보·커뮤니티 즉시 파기 및 이메일 비식별화 반영 완료. `users` 행 물리 삭제 시점(`TBD-030`) 및 `notifications.expires_at`(기준안 30일) 최종 확정 필요 |

## 부록. 후속(미구현) API — 영역 01

> **안내 (`2026-12-22` dev 기준)**: 아래 항목은 현재 백엔드에 경로가 구현되어 있지 않아, 명세서와 실제 서비스가 어긋나지 않도록 본문에서 분리해 후속(미구현) 부록으로 이동했습니다. 관련 테이블은 ERD의 "후속" 구역(또는 별도 관리) 기준으로 맞춥니다.

- **관련 테이블**: `password_reset_tokens`
- **관련 요구사항**: `REQ-AUTH-006`, `SR-008`

### 부록 API 목록 요약

| No | Method | Endpoint | 설명 | 기존 우선순위 | 상태 | 비고 |
|---|---|---|---|---|---|---|
| 4-1 | `POST` | `/api/v1/auth/password-reset/request` | 비밀번호 재설정 요청 (계정 존재 여부 미노출) | P1 | 후속(미구현) | 로그인 화면 `"준비 중이에요"` 안내만 존재 |
| 4-2 | `POST` | `/api/v1/auth/password-reset/confirm` | 비밀번호 재설정 확인 (1회용·만료 토큰 해시 검증) | P1 | 후속(미구현) | `4-1`과 동일 테이블(`password_reset_tokens`) 사용 — 동반 이동 시 유지 |

### 4-1. 비밀번호 재설정 요청 · P1
- **Method / Endpoint**: `POST /api/v1/auth/password-reset/request`
- **Description**: 가입된 이메일로 만료 시간이 설정된 1회용 비밀번호 재설정 링크(토큰)를 발송하고 `password_reset_tokens`에는 토큰 원문 대신 해시(`token_hash`)만 저장한다. **계정 존재 여부가 외부에 노출되지 않도록 미가입 이메일을 입력하더라도 동일한 `200 OK` 응답과 안내 문구를 반환**한다(`REQ-AUTH-006`, `SR-008`).
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "email": "user@example.com"
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "message": "입력하신 이메일로 가입된 계정이 있는 경우 비밀번호 재설정 안내 메일이 발송되었습니다."
  }
  ```
- **Status Code**:
  - `200 OK`: 요청 접수 완료 (가입 여부와 무관하게 동일 응답)
  - `400 Bad Request`: 이메일 형식 오류 (`VALIDATION_ERROR`)
  - `429 Too Many Requests`: 단시간 반복 재설정 요청 제한 (`RATE_LIMIT_EXCEEDED`)
- **관련 테이블 · 요구사항**: `users`, `password_reset_tokens` · `REQ-AUTH-006`, `SR-008`

---

### 4-2. 비밀번호 재설정 확인 · P1
- **Method / Endpoint**: `POST /api/v1/auth/password-reset/confirm`
- **Description**: 이메일로 발급된 1회용·만료 제한 재설정 토큰의 해시(`token_hash`, `expires_at`, `used_at == null`)를 검증하고 새 비밀번호로 변경한 뒤 `used_at`을 기록하고 기존 활성 리프레시 세션을 즉시 폐기한다(`REQ-AUTH-006`, `SR-008`).
- **인증**: 불필요 (재설정 토큰 검증)
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "reset_token": "rst_8f3d9a1c...",
    "new_password": "NewPassword!987"
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "message": "비밀번호가 재설정되었습니다. 새 비밀번호로 다시 로그인해 주세요."
  }
  ```
- **Status Code**:
  - `200 OK`: 비밀번호 재설정 완료 및 토큰 즉시 사용 완료(`used_at` 기록) 처리
  - `400 Bad Request`: 새 비밀번호 규칙 미충족, 만료되었거나 이미 사용된 `reset_token` (`INVALID_OR_EXPIRED_TOKEN`)
  - `429 Too Many Requests`: 반복 토큰 대입 시도 차단 (`RATE_LIMIT_EXCEEDED`)
- **관련 테이블 · 요구사항**: `users`, `password_reset_tokens` · `REQ-AUTH-006`, `SR-008`

<!-- 01 END -->