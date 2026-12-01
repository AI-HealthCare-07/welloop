# WELLOOP API 명세서 v0.2 — 영역 01 (인증·회원·동의·알림)

## 공통 규칙

| 항목 | 규칙 |
|---|---|
| Base URL | `/api/v1` |
| 형식 | 요청·응답 모두 JSON (`Content-Type: application/json`) |
| 네이밍 | 모든 필드는 **`snake_case`**, ERD v0.2 컬럼명과 일치 |
| 인증 | `Authorization: Bearer {access_token}` (JWT). 관리자 API는 관리자 권한(`ADMIN`) 필요 |
| 날짜·시간 | 날짜·일시: ISO 8601 (`2026-11-26T09:00:00+09:00`), 시각(`time`): `HH:MM:SS` (`09:00:00`) |
| 의료 안전 원칙 | 비의료 건강관리 서비스 명시 및 진단·처방 오인 표현 금지 (`SR-011`, `SR-013`) |

### 공통 에러 응답 형식

```json
{
  "detail": "필수값 누락: birth_date",
  "code": "VALIDATION_ERROR"
}
```

| HTTP Status | 에러 코드 예시 | 의미 및 발생 상황 |
|---|---|---|
| `400 Bad Request` | `VALIDATION_ERROR` | 필수값 누락, 이메일·비밀번호 형식 오류, 허용되지 않은 Enum 값 |
| `401 Unauthorized` | `UNAUTHORIZED` | 토큰 없음·만료, 이메일·비밀번호 불일치 |
| `403 Forbidden` | `FORBIDDEN` / `CONSENT_REQUIRED` | 역할 권한 없음, 필수 민감정보·AI·이미지 동의 미확보, 미성년 확인 계정의 건강 기능 중지 (`REQ-AUTH-004`) |
| `404 Not Found` | `NOT_FOUND` | 존재하지 않는 리소스 ID 또는 타인 소유 리소스 접근(존재 여부 노출 방지 `SR-003`) |
| `409 Conflict` | `EMAIL_DUPLICATED` | 이미 가입된 이메일 |
| `423 Locked` | `ACCOUNT_LOCKED` | 로그인 연속 5회 실패로 계정 일시 잠금 (`SR-008`) |
| `429 Too Many Requests` | `RATE_LIMIT_EXCEEDED` | 단시간 반복 로그인 시도(무작위 대입 방지) 또는 일일 외부 AI 호출 상한 초과 (`SR-008`, `NFR-108`) |
| `500 Internal Server Error` | `INTERNAL_ERROR` | 서버 내부 처리 오류 (단, 외부 AI 장애 시 핵심 기능은 정상 유지 `NFR-102`) |

---

<!-- 01 START · 인증·회원·동의·알림 · 담당: 엄태은 -->
## 01. 인증 · 회원 · 동의 · 알림 설정

- **관련 테이블**: `users`, `consents`, `notification_settings`
- **관련 요구사항**: `REQ-AUTH-001~007`, `REQ-NOTI-001~002`, `SR-001~003`, `SR-008`, `SR-034`, `SR-036~039`
- **공통 Enum 정의**:
  - `Gender`: `MALE` (남성 — C 분기 안내 대상) / `FEMALE` (여성)
  - `User_role`: `USER` / `ADMIN`
  - `Consent_type`: `PRIVACY_REQUIRED` (일반 개인정보 처리 필수 동의 `IN-003`) / `HEALTH_DATA` (민감 건강정보 수집·활용 별도 동의 `IN-004`) / `OCR_IMAGE_PROCESSING` (검진 결과지·식단 이미지 인식 처리 동의 `IN-005`) / `PUSH_NOTIFICATION` (외부 Push 알림 수신 선택 동의 `IN-006` — 알림 켜기·끄기는 서비스 설정인 `notification_settings`에서 별도 관리)
  - `Notification_type`: `CHALLENGE` (챌린지 실천 독려) / `HEALTH_LOG` (건강 기록 안내) / `WEEKLY_REPORT` (주간 요약 리포트) / `CHECKUP` (정기검진 시기 안내)

### 01 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
|---|---|---|---|---|---|
| 1 | `POST` | `/api/v1/auth/signup` | 회원가입 (만 19세 이상 성인 제한, 최소 정보 수집) | P0 | REQ-AUTH-001, SR-002 |
| 2 | `POST` | `/api/v1/auth/login` | 로그인 (JWT 발급 · 429 요청 제한) | P0 | REQ-AUTH-002, SR-008 |
| 3 | `POST` | `/api/v1/auth/refresh` | 액세스 토큰 재발급 | P0 | REQ-AUTH-002 |
| 4 | `POST` | `/api/v1/auth/logout` | 로그아웃 (리프레시 토큰 폐기) | P0 | REQ-AUTH-002 |
| 4-1 | `POST` | `/api/v1/auth/password-reset/request` | 비밀번호 재설정 요청 (계정 존재 여부 미노출) | P1 | REQ-AUTH-006, SR-008 |
| 4-2 | `POST` | `/api/v1/auth/password-reset/confirm` | 비밀번호 재설정 확인 (1회용·만료 토큰 검증) | P1 | REQ-AUTH-006, SR-008 |
| 4-3 | `POST` | `/api/v1/auth/oauth/{provider}` | 소셜 로그인 (카카오·네이버, 성인 미확인 시 생년월일 직접 입력) | P2 | REQ-AUTH-007, REQ-AUTH-001 |
| 5 | `GET` | `/api/v1/users/me` | 내 회원정보 조회 | P0 | REQ-AUTH-004, SR-003 |
| 6 | `PATCH` | `/api/v1/users/me` | 내 회원정보 수정 (미성년 확인 시 건강 기능 중지 처리 포함) | P0 | REQ-AUTH-004, SR-037 |
| 7 | `DELETE` | `/api/v1/users/me` | 회원 탈퇴 및 건강정보 처리 | P0 | REQ-AUTH-005, SR-037, TBD-030 |
| 8 | `POST` | `/api/v1/consents` | 일반·민감정보·이미지·Push 선택 동의/철회 저장 | P0 | REQ-AUTH-003, SR-001, SR-036, SR-039 |
| 9 | `GET` | `/api/v1/consents` | 내 동의 내역 최신 상태 조회 | P0 | REQ-AUTH-003, SR-001, SR-036 |
| 10 | `GET` | `/api/v1/users/me/notification-settings` | 내 알림 설정 목록 조회 | P1 | REQ-NOTI-002 |
| 11 | `PUT` | `/api/v1/users/me/notification-settings` | 알림 여부·시간·요일 설정 저장 | P1 | REQ-NOTI-002, SR-034 |
| 12 | `GET` | `/api/v1/notifications` | 웹 내부 알림 목록 조회 | P1 | REQ-NOTI-001, REQ-NOTI-003~004 |
| 13 | `PATCH` | `/api/v1/notifications/{notification_id}/read` | 웹 내부 알림 읽음 처리 | P1 | REQ-NOTI-001 |

---

### 1. 회원가입 · P0
- **Method / Endpoint**: `POST /api/v1/auth/signup`
- **Description**: 이메일 기반으로 서비스 계정을 생성한다. 만 19세 이상 성인만 가입할 수 있으며(`birth_date` 기준 미성년자 가입 차단), 가입 단계에서는 최소 계정 정보만 수집하고 성별(`gender`)은 초기 건강 평가(`REQ-ASMT-001`, `IN-021`) 단계에서 수집한다(`REQ-AUTH-001`, `SR-002`).
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "Welloop!2345",
    "name": "김미영",
    "birth_date": "1976-05-14",
    "terms_agreed": true,
    "privacy_agreed": true
  }
  ```
- **Response Body (`201 Created`)**:
  ```json
  {
    "user_id": 1,
    "email": "user@example.com",
    "name": "김미영",
    "birth_date": "1976-05-14",
    "gender": null,
    "role": "USER",
    "created_at": "2026-11-26T10:00:00+09:00"
  }
  ```
- **Status Code**:
  - `201 Created`: 회원가입 성공
  - `400 Bad Request`: 필수값 누락, 이메일 형식 오류, 비밀번호 규칙 미충족(영문·숫자·특수문자 포함 8자 이상), 만 19세 미만 미성년자 생년월일(`UNDERAGE_RESTRICTED`), 필수 약관(`terms_agreed`, `privacy_agreed`) 미동의 (`VALIDATION_ERROR`)
  - `409 Conflict`: 이미 가입된 이메일 (`EMAIL_DUPLICATED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-001`, `SR-002`, `SR-008`, `SR-036`
- **비고**:
  - 비밀번호는 복원 불가능한 단방향 해시(`bcrypt` 등)로 암호화하여 저장한다(`SR-008`).
  - 만 19세 이상 성인 가입 제한 확정(`REQ-AUTH-001`)에 따라 미성년자 가입을 차단하며, 성별은 민감정보 별도 동의 확보 후 초기 건강 평가(`REQ-ASMT-001`)에서 수집한다.
  - 가입 직후 `notification_settings` 기본값(기본 비활성 또는 기본 시간) 행을 함께 초기화할지 백엔드 구현 시 결정한다.

---

### 2. 로그인 (JWT 발급) · P0
- **Method / Endpoint**: `POST /api/v1/auth/login`
- **Description**: 이메일과 비밀번호를 검증하고 `access_token`과 `refresh_token`을 발급한다. 연속 5회 실패 시 10분간 로그인을 잠근다.
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "Welloop!2345",
    "keep_login": true
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": {
      "user_id": 1,
      "name": "김미영",
      "gender": "FEMALE",
      "role": "USER"
    }
  }
  ```
- **Status Code**:
  - `200 OK`: 로그인 성공 (`failed_login_count` 0으로 초기화)
  - `400 Bad Request`: 이메일 또는 비밀번호 누락 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 이메일·비밀번호 불일치 또는 탈퇴한 계정 (`UNAUTHORIZED`)
  - `423 Locked`: 비밀번호 5회 연속 오류로 계정 잠금 (`ACCOUNT_LOCKED`, 해제 시각 `locked_until` 반환)
  - `429 Too Many Requests`: 동일 IP·계정 대상 단시간 반복 로그인 시도 차단 (`RATE_LIMIT_EXCEEDED`, 비밀번호 무작위 대입 방지)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-002`, `SR-008`
- **비고**: 운영 로그에 평문 비밀번호나 민감 토큰 전체가 기록되지 않도록 마스킹한다(`SR-004`).

---

### 3. 액세스 토큰 재발급 · P0
- **Method / Endpoint**: `POST /api/v1/auth/refresh`
- **Description**: 만료된 `access_token`을 유효한 `refresh_token`을 이용해 재발급한다.
- **인증**: 불필요 (`refresh_token` 검증)
- **Request Header**: `Content-Type: application/json`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "refresh_token": "eyJhbGciOiJIUzI1NiIs..."
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "expires_in": 3600
  }
  ```
- **Status Code**:
  - `200 OK`: 재발급 성공
  - `401 Unauthorized`: 유효하지 않거나 만료·폐기된 `refresh_token` (`UNAUTHORIZED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-002`, `SR-008`

---

### 4. 로그아웃 · P0
- **Method / Endpoint**: `POST /api/v1/auth/logout`
- **Description**: 현재 로그인 세션을 종료하고 서버 측 `refresh_token`을 무효화(폐기)한다.
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "refresh_token": "eyJhbGciOiJIUzI1NiIs..."
  }
  ```
- **Response Body (`204 No Content`)**: (본문 없음)
- **Status Code**:
  - `204 No Content`: 로그아웃 성공
  - `401 Unauthorized`: 인증 토큰 없음 또는 만료 (`UNAUTHORIZED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-002`

---

### 4-1. 비밀번호 재설정 요청 · P1
- **Method / Endpoint**: `POST /api/v1/auth/password-reset/request`
- **Description**: 가입된 이메일로 만료 시간이 설정된 1회용 비밀번호 재설정 링크(토큰)를 발송한다. **계정 존재 여부가 외부에 노출되지 않도록 미가입 이메일을 입력하더라도 동일한 `200 OK` 응답과 안내 문구를 반환**한다(`REQ-AUTH-006`, `SR-008`).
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
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-006`, `SR-008`

---

### 4-2. 비밀번호 재설정 확인 · P1
- **Method / Endpoint**: `POST /api/v1/auth/password-reset/confirm`
- **Description**: 이메일로 발급된 1회용·만료 제한 재설정 토큰을 검증하고 새 비밀번호로 변경한 뒤 기존 토큰과 활성 리프레시 세션을 즉시 폐기한다(`REQ-AUTH-006`, `SR-008`).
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
  - `200 OK`: 비밀번호 재설정 완료 및 토큰 즉시 만료(1회용 처리)
  - `400 Bad Request`: 새 비밀번호 규칙 미충족, 만료되었거나 이미 사용된 `reset_token` (`INVALID_OR_EXPIRED_TOKEN`)
  - `429 Too Many Requests`: 반복 토큰 대입 시도 차단 (`RATE_LIMIT_EXCEEDED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-006`, `SR-008`

---

### 4-3. 소셜 로그인 (카카오·네이버) · P2
- **Method / Endpoint**: `POST /api/v1/auth/oauth/{provider}`
- **Description**: 카카오(`kakao`) 또는 네이버(`naver`) 인가 코드를 통해 로그인·연동을 수행한다. 신규 가입 시 소셜 프로필에서 만 19세 이상 성인 여부가 확인되지 않으면 `birth_date` 직접 입력을 요구하며, 미성년으로 확인되면 가입을 차단한다(`REQ-AUTH-007`, `REQ-AUTH-001`).
- **인증**: 불필요
- **Request Header**: `Content-Type: application/json`
- **Request Parameter (Path)**: `provider` (`kakao` | `naver`)
- **Request Body**:
  ```json
  {
    "authorization_code": "4/0AeaYSH...",
    "redirect_uri": "https://welloop.example.com/oauth/callback",
    "birth_date": "1976-05-14",
    "terms_agreed": true,
    "privacy_agreed": true
  }
  ```
- **Response Body (`200 OK` — 성인 확인 완료 시 2번 로그인과 동일 JWT 발급 / 생년월일 미확인 시 `202 Accepted`)**:
  - 소셜 제공자에서 생년월일·성인 여부가 제공되지 않고 요청에 `birth_date`가 없는 경우 `{ "requires_birth_date": true, "oauth_signup_token": "tmp_..." }` 반환 후 생년월일 직접 입력 유도
- **Status Code**:
  - `200 OK`: 소셜 로그인(또는 신규 성인 가입) 성공
  - `202 Accepted`: 성인 여부 미확인 — 생년월일 직접 입력 및 필수 약관 동의 필요
  - `400 Bad Request`: 지원하지 않는 `provider`, 만 19세 미만 생년월일(`UNDERAGE_RESTRICTED`), 유효하지 않은 인가 코드
  - `429 Too Many Requests`: 반복 요청 제한 (`RATE_LIMIT_EXCEEDED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-007`, `REQ-AUTH-001`, `SR-008`

---

### 5. 내 회원정보 조회 · P0
- **Method / Endpoint**: `GET /api/v1/users/me`
- **Description**: 로그인한 사용자 본인의 기본 프로필 정보를 조회한다. 타인의 정보는 조회할 수 없다(`SR-003`). 초기 건강 평가 완료 전에는 `gender`가 `null`일 수 있다.
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "user_id": 1,
    "email": "user@example.com",
    "name": "김미영",
    "birth_date": "1976-05-14",
    "gender": "FEMALE",
    "is_minor_restricted": false,
    "role": "USER",
    "created_at": "2026-11-26T10:00:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-004`, `SR-003`

---

### 6. 내 회원정보 수정 · P0
- **Method / Endpoint**: `PATCH /api/v1/users/me`
- **Description**: 본인의 이름, 비밀번호 또는 오입력된 생년월일(`birth_date`) 정정 등 허용된 계정 정보를 수정한다. 변경할 필드만 전달한다(`REQ-AUTH-004`).
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "name": "김민정",
    "birth_date": "1976-05-14",
    "current_password": "Welloop!2345",
    "new_password": "NewPassword!987"
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "user_id": 1,
    "name": "김민정",
    "birth_date": "1976-05-14",
    "is_minor_restricted": false,
    "minor_restriction_notice": null,
    "updated_at": "2026-11-26T11:20:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 수정 성공 (`birth_date` 정정 결과 만 19세 미만으로 확인된 경우 `is_minor_restricted: true` 전환 및 탈퇴 안내 메시지 함께 반환)
  - `400 Bad Request`: 수정할 값 없음, 새 비밀번호 형식 오류 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 만료 또는 비밀번호 변경 시 `current_password` 불일치 (`UNAUTHORIZED`)
- **관련 테이블 · 요구사항**: `users` · `REQ-AUTH-004`, `SR-037`, `TBD-028`
- **비고**:
  - **생년월일 정정으로 미성년 확인 시 처리 규칙 (`REQ-AUTH-004`, PR #56)**: `birth_date` 수정으로 만 19세 미만임이 확인되면 `is_minor_restricted = true`로 전환하여 신규 문진·검사 입력·예측·챌린지·AI 코칭 등 건강 기능 이용을 즉시 중지(`403 MINOR_RESTRICTED`)하고 탈퇴를 안내한다. **단, 정보주체 권리 보장을 위해 본인 정보·기록 열람(`GET`), 정정(`PATCH`), 삭제(`DELETE`), 동의 철회(`POST /api/v1/consents`), 회원 탈퇴(`DELETE /api/v1/users/me`) API 호출은 차단하지 않고 계속 허용한다(`SR-037`).**

---

### 7. 회원 탈퇴 및 건강정보 처리 · P0
- **Method / Endpoint**: `DELETE /api/v1/users/me`
- **Description**: 서비스에서 탈퇴하고 관련 법령 및 확정된 개인정보 처리 방침에 따라 계정을 비활성화(`is_deleted=true`)하며 민감 건강정보를 즉시 파기(또는 분리 처리)한다(`REQ-AUTH-005`).
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "password": "Welloop!2345"
  }
  ```
- **Response Body (`204 No Content`)**: (본문 없음)
- **Status Code**:
  - `204 No Content`: 탈퇴 및 데이터 파기 완료
  - `400 Bad Request`: 비밀번호 누락 (일반 이메일 가입 계정인 경우)
  - `401 Unauthorized`: 토큰 만료 또는 비밀번호 불일치
- **관련 테이블 · 요구사항**: `users` 및 전 건강정보 관련 테이블 · `REQ-AUTH-005`, `SR-037`, `TBD-030`
- **비고**: 미성년 확인으로 건강 기능이 중지된 계정(`is_minor_restricted: true`)도 탈퇴 API는 정상 호출 가능하다(`REQ-AUTH-004`). 관리자 통계(`REQ-ADMIN-002`) 비식별 누적 집계 범위는 `TBD-030` 정책에 따른다.

---

### 8. 일반·민감정보·이미지·Push 선택 동의 저장 · P0
- **Method / Endpoint**: `POST /api/v1/consents`
- **Description**: 일반 개인정보 처리 동의와 구분하여 민감정보(건강정보) 별도 동의, 검진 결과지·식단 이미지 인식 처리 동의, 외부 Push 수신 선택 동의 여부·시점·약관 버전을 기록한다(`REQ-AUTH-003`, `SR-001`, `SR-036`, `SR-039`). 동의 철회 시에도 `agreed: false`로 기록하여 이력을 보존한다.
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "consents": [
      {
        "consent_type": "PRIVACY_REQUIRED",
        "version": "v0.2",
        "agreed": true
      },
      {
        "consent_type": "HEALTH_DATA",
        "version": "v0.2",
        "agreed": true
      },
      {
        "consent_type": "OCR_IMAGE_PROCESSING",
        "version": "v0.2",
        "agreed": true
      },
      {
        "consent_type": "PUSH_NOTIFICATION",
        "version": "v0.2",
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
        "consent_type": "PRIVACY_REQUIRED",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "HEALTH_DATA",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "OCR_IMAGE_PROCESSING",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "PUSH_NOTIFICATION",
        "version": "v0.2",
        "agreed": false,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      }
    ]
  }
  ```
- **Status Code**:
  - `201 Created`: 동의 이력 저장 성공
  - `400 Bad Request`: 허용되지 않은 `consent_type` 또는 `version` 누락 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `consents` · `REQ-AUTH-003`, `SR-001`, `SR-036`, `SR-039`, `TBD-030`
- **비고**:
  - `HEALTH_DATA` 동의 미확보 시 초기 건강 평가(02 구역) 및 건강 기록(04 구역) API는 `403 Forbidden`(`CONSENT_REQUIRED`)을 반환한다(`REQ-AUTH-003`). 결과지·식단 사진 인식 호출 전에는 `OCR_IMAGE_PROCESSING` 사전 동의를 확인한다(`IN-005`, `SR-039`).
  - **동의와 알림 설정의 분리 (`#62`)**: `consents`에서는 외부 Push 발송에 대한 선택 동의(`PUSH_NOTIFICATION`)만 관리하며(거부 시에도 기본 기능 불이익 없음 `SR-036`), 서비스 내 알림 유형별 켜기·끄기·시각·요일 제어는 10~11번 서비스 설정 API(`/api/v1/users/me/notification-settings`)에서 관리한다.

---

### 9. 내 동의 내역 최신 상태 조회 · P0
- **Method / Endpoint**: `GET /api/v1/consents`
- **Description**: 동의 유형(`consent_type`)별 가장 최근 동의 상태와 일시를 조회한다. 프론트엔드에서 초기 건강 평가 진입 가능 여부 및 설정 화면의 동의 철회 상태를 표시할 때 사용한다.
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "consent_type": "PRIVACY_REQUIRED",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "HEALTH_DATA",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "OCR_IMAGE_PROCESSING",
        "version": "v0.2",
        "agreed": true,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      },
      {
        "consent_type": "PUSH_NOTIFICATION",
        "version": "v0.2",
        "agreed": false,
        "agreed_at": "2026-11-26T10:02:00+09:00"
      }
    ]
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `consents` · `REQ-AUTH-003`, `SR-001`, `SR-036`

---

### 10. 내 알림 설정 목록 조회 · P1
- **Method / Endpoint**: `GET /api/v1/users/me/notification-settings`
- **Description**: 알림 유형(`CHALLENGE`, `HEALTH_LOG`, `WEEKLY_REPORT`, `CHECKUP`)별 활성화 여부, 지정 시각, 수신 요일 플래그를 조회한다(`REQ-NOTI-002`).
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "items": [
      {
        "notification_type": "CHALLENGE",
        "is_enabled": true,
        "notification_time": "09:00:00",
        "ntf_flg_sun": false,
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": false
      },
      {
        "notification_type": "HEALTH_LOG",
        "is_enabled": true,
        "notification_time": "20:00:00",
        "ntf_flg_sun": true,
        "ntf_flg_mon": true,
        "ntf_flg_tue": true,
        "ntf_flg_wed": true,
        "ntf_flg_thu": true,
        "ntf_flg_fri": true,
        "ntf_flg_sat": true
      }
    ]
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `notification_settings` · `REQ-NOTI-002`
- **비고**: ERD v0.2의 `notification_settings` 컬럼 구조(`ntf_time`, `ntf_flg_sun` ~ `ntf_flg_sat`)와 매핑된다.

---

### 11. 알림 여부·시간·요일 설정 저장 · P1
- **Method / Endpoint**: `PUT /api/v1/users/me/notification-settings`
- **Description**: 사용자가 과도한 실천 압박 없이 원하는 시간과 빈도(요일 조합)로만 알림을 받을 수 있도록 알림 설정을 변경한다(`REQ-NOTI-002`, `SR-034`).
- **인증**: 필요
- **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
- **Request Parameter**: -
- **Request Body**:
  ```json
  {
    "settings": [
      {
        "notification_type": "CHALLENGE",
        "is_enabled": true,
        "notification_time": "09:00:00",
        "ntf_flg_sun": false,
        "ntf_flg_mon": true,
        "ntf_flg_tue": false,
        "ntf_flg_wed": true,
        "ntf_flg_thu": false,
        "ntf_flg_fri": true,
        "ntf_flg_sat": false
      }
    ]
  }
  ```
- **Response Body (`200 OK`)**:
  ```json
  {
    "updated_count": 1,
    "updated_at": "2026-11-26T11:45:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 설정 저장 성공
  - `400 Bad Request`: 시간 형식(`HH:MM:SS`) 오류, 허용되지 않은 `notification_type`, `is_enabled: true`인데 모든 요일이 `false`인 경우 (`VALIDATION_ERROR`)
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `notification_settings` · `REQ-NOTI-002`, `SR-034`
- **비고**: 복합 PK `(user_id, notification_type)` 기준으로 Upsert(있으면 갱신, 없으면 생성) 처리한다.

---

### 12. 웹 내부 알림 목록 조회 · P1
- **Method / Endpoint**: `GET /api/v1/notifications`
- **Description**: 웹 서비스 내부에서 사용자에게 발송된 챌린지 독려, 건강 기록 안내, 정기검진 시기 안내, 주간 리포트 알림 목록을 최신순으로 조회한다(`REQ-NOTI-001`, `REQ-NOTI-003~004`).
- **인증**: 필요
- **Request Header**: `Authorization: Bearer {access_token}`
- **Request Parameter (Query)**:
  - `unread_only` (boolean, 선택, 기본 `false`): 읽지 않은 알림만 필터링
  - `page` (integer, 선택, 기본 `1`)
  - `size` (integer, 선택, 기본 `20`)
- **Request Body**: -
- **Response Body (`200 OK`)**:
  ```json
  {
    "unread_count": 1,
    "items": [
      {
        "notification_id": 105,
        "notification_type": "CHALLENGE",
        "title": "오늘의 걷기 습관을 가볍게 시작해 볼까요?",
        "body": "점심 식사 후 10분 산책만으로도 좋은 시작이 됩니다.",
        "target_path": "/challenges",
        "is_read": false,
        "created_at": "2026-11-26T09:00:00+09:00"
      },
      {
        "notification_id": 98,
        "notification_type": "CHECKUP",
        "title": "정기 혈중 지질검사 시기를 확인해 보세요",
        "body": "마지막 검사일로부터 6개월이 지났습니다. 의료진 권고 주기에 맞춰 검진을 챙겨보세요.",
        "target_path": "/lipid-records",
        "is_read": true,
        "created_at": "2026-11-20T09:00:00+09:00"
      }
    ],
    "total": 2,
    "page": 1,
    "size": 20
  }
  ```
- **Status Code**:
  - `200 OK`: 조회 성공
  - `401 Unauthorized`: 토큰 없음·만료
- **관련 테이블 · 요구사항**: `notifications`(신규/로그 테이블 확인 필요) · `REQ-NOTI-001`, `REQ-NOTI-003`, `REQ-NOTI-004`, `SR-025`, `SR-034`
- **비고**: 알림 문구는 죄책감이나 압박감을 유발하는 표현을 배제한다(`SR-034`).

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
    "is_read": true,
    "read_at": "2026-11-26T12:10:00+09:00"
  }
  ```
- **Status Code**:
  - `200 OK`: 읽음 처리 성공
  - `401 Unauthorized`: 토큰 없음·만료
  - `404 Not Found`: 존재하지 않거나 본인의 알림이 아님 (존재 여부 노출 방지 `SR-003`)
- **관련 테이블 · 요구사항**: `notifications` · `REQ-NOTI-001`, `SR-003`

---

### 📋 01 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
|---|---|---|---|
| 1 | 비밀번호 재설정 토큰 만료 및 소셜 로그인 범위 | `REQ-AUTH-006~007`, `TBD-029` | 1회용 비밀번호 재설정 토큰 만료 시간(예: 30분) 및 P2 소셜 로그인(`4-3번`)의 MVP 일정 포함 여부 백엔드 협의 필요 |
| 2 | 동의 항목(`Consent_type`) 및 외부 AI 고지 | `TBD-030`, `REQ-AUTH-003`, `SR-036`, `SR-041` | `PRIVACY_REQUIRED`, `HEALTH_DATA`, `OCR_IMAGE_PROCESSING`, `PUSH_NOTIFICATION` 분리 반영 완료. 외부 API 이용 시 위탁·국외 이전 별도 동의 추가 여부는 `SR-041` 검토 후 확정 |
| 3 | 탈퇴 시 데이터 파기 및 비식별 통계 보존 범위 | `TBD-030`, `REQ-AUTH-005`, `SR-037` | 탈퇴 시 민감 건강정보 즉시 물리 삭제(Hard Delete) 범위 및 관리자 누적 통계 보존 기준 확정 필요 |
| 4 | 웹 내부 알림 발송 내역 저장 테이블 | `REQ-NOTI-001` | ERD v0.2에 `notification_settings`(설정) 외에 실제 발송된 알림함을 담는 `notifications` 테이블 추가 여부 확인 필요 (ERD·백엔드) |

<!-- 01 END -->