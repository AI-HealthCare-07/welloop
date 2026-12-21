<!-- 07 START -->
# WELLOOP API 명세서 v0.2 — 영역 07 (커뮤니티 게시판)

## 07. 커뮤니티 (닉네임 · 그림일기장 게시판 · 좋아요 · 댓글 · 신고 · 차단)

* **관련 테이블**: `users`(`nickname` 컬럼 참조), `community_posts`(`title` 포함), `community_comments`, `community_likes`, `community_reports`, `user_blocks`
* **관련 요구사항**: `REQ-COMM-001~005`, `REQ-AUTH-004~005`, `REQ-GAME-003~006`, `REQ-PRED-013`, `SR-002~004`, `SR-011~013`, `SR-030`, `SR-034~035`, `SR-037`, `SR-042`, `TBD-016`, `TBD-030`
* **공통 Enum 정의 (ERD v3.0 · `PR #146`, `#174` 정합)**:
  * `Community_topic` *(`community_posts.topic`)*:
    * `SYMPTOM`: 폐경 증상 이야기 (화면 상단 119 응급 안내 고정 표시 `SR-035`)
    * `CHALLENGE_REVIEW`: 챌린지 후기
    * `TIP`: 생활 팁
    * `FREE`: 자유
  * `Report_reason` *(`community_reports.reason`, `REQ-COMM-004`)*:
    * `MEDICAL_MISINFO`: 의료 오인 (약 복용 시작·중단 권유, 치료·완치 효과 주장)
    * `AD`: 광고·판매
    * `PRIVACY`: 개인정보·연락처 노출
    * `ABUSE`: 욕설·혐오·비방
    * `ETC`: 기타 운영 원칙 위반

> **운영 환경 출시 제한 및 개인정보·의료 안전 원칙 (`SR-042`, `REQ-COMM-001~005`)**:
> 1. **운영 환경 비활성화 스위치 (`ENV=prod`)**: 출시 전 필수 안전·개인정보 조건(`SR-042`)과 관리자 신고 검토 체계가 완비되기 전까지 운영 환경(`ENV == "prod"`)에서는 `/api/v1/community/*` 전체 엔드포인트가 라우터 의존성에서 **`403 Forbidden` (`COMMUNITY_DISABLED`, `"커뮤니티는 아직 준비 중이에요."`)**을 반환한다(`dev`·로컬 시연 환경에서만 활성화 `#146`).
> 2. **미성년 확인 계정 전면 차단 (`REQ-AUTH-004`)**: 생년월일 정정으로 미성년임이 확인된 제한 계정(`users.status == "RESTRICTED"`)은 커뮤니티 조회(읽기)와 작성(쓰기) 모두 **`403 Forbidden` (`USER_RESTRICTED`)**으로 차단한다.
> 3. **비식별 노출 및 사진·건강수치 자동 첨부 금지 (`SR-002~003`, `REQ-COMM-002`, `REQ-GAME-003·005`, `REQ-PRED-013`)**: 모든 커뮤니티 응답에는 내부 식별자(`user_id`), 이메일, 생년월일, 성별, 건강 수치(LDL-C·혈압·체중·허리둘레), 구슬 수, AI 판정 분기·예측 확률·SHAP을 절대 포함하거나 자동 게시하지 않으며 **닉네임(`nickname`)과 본인 작성 여부(`is_mine`)만 반환**한다. 이미지·파일 첨부 및 1:1 쪽지(DM) 기능은 제공하지 않고(텍스트 전용), 커뮤니티 활동에는 구슬·배지·사용자 순위를 부여하지 않는다.

### 07 구역 API 목록 요약

| No | Method | Endpoint | 설명 | 우선순위 | 관련 요구사항 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 69 | `GET` | `/api/v1/community/me` | 내 커뮤니티 프로필(닉네임 설정 여부) 조회 | P2 | `REQ-COMM-001`, `SR-002` |
| 70 | `PUT` | `/api/v1/community/me/nickname` | 내 커뮤니티 닉네임 최초 설정·변경 (`2~12자`, 중복 시 `409`) | P2 | `REQ-COMM-001`, `SR-002` |
| 71 | `GET` | `/api/v1/community/posts` | 게시글(일기장) 목록 조회 (주제 필터 · `sort=latest\|popular` · `mine=true`면 내가 쓴 글만 · 차단 양방향 제외 · 숨김 글 본인만 표시) | P2 | `REQ-COMM-001~004` |
| 72 | `POST` | `/api/v1/community/posts` | 게시글 작성 (닉네임 필수 · `title` 0~40자 / `content` 0~2000자 중 하나 필수 · 주의어 재확인) | P2 | `REQ-COMM-001~004` |
| 73 | `GET` | `/api/v1/community/posts/{post_id}` | 게시글 상세 및 댓글 목록 조회 (차단·타인 숨김 제외) | P2 | `REQ-COMM-001`, `REQ-COMM-004~005` |
| 74 | `PATCH` | `/api/v1/community/posts/{post_id}` | 내 게시글 수정 (`title` 생략 시 기존 제목 유지 · 숨김 글 수정 시에도 `is_hidden` 유지) | P2 | `REQ-COMM-001`, `REQ-COMM-004` |
| 75 | `DELETE` | `/api/v1/community/posts/{post_id}` | 내 게시글 삭제 (타인 댓글 있으면 `title = null`·`content = ""` `"삭제된 글"` 전환, 없으면 물리 삭제) | P2 | `REQ-COMM-001`, `REQ-COMM-005` |
| 76 | `PUT` | `/api/v1/community/posts/{post_id}/like` | 게시글 공감(좋아요) 표시 (멱등 처리) | P2 | `REQ-COMM-001~002`, `SR-034` |
| 77 | `DELETE` | `/api/v1/community/posts/{post_id}/like` | 게시글 공감(좋아요) 취소 (멱등 처리) | P2 | `REQ-COMM-001~002` |
| 78 | `POST` | `/api/v1/community/posts/{post_id}/comments` | 댓글 작성 (`1~500자` · 닉네임 필수 · 주의어 재확인 · 갱신된 게시글 상세 반환) | P2 | `REQ-COMM-001~004`, `SR-030` |
| 79 | `PATCH` | `/api/v1/community/comments/{comment_id}` | 내 댓글 수정 (`1~500자` · 주의어 재확인 · 숨김 유지 · 갱신된 게시글 상세 반환) | P2 | `REQ-COMM-001`, `REQ-COMM-003~004`, `SR-037` |
| 80 | `DELETE` | `/api/v1/community/comments/{comment_id}` | 내 댓글 삭제 (물리 삭제 및 삭제된 원글의 마지막 댓글일 때 원글 행 정리) | P2 | `REQ-COMM-001`, `REQ-COMM-005`, `SR-037` |
| 81 | `POST` | `/api/v1/community/reports` | 게시글·댓글 신고 (`post_id` 또는 `comment_id` · 중복 `409` · 미처리 3건 누적 시 자동 숨김) | P2 | `REQ-COMM-004`, `SR-030` |
| 82 | `GET` | `/api/v1/community/blocks` | 내가 차단한 사용자 목록 조회 (`user_id` 미노출 · `block_id` 및 `nickname`만 표시) | P2 | `REQ-COMM-004`, `SR-003` |
| 83 | `POST` | `/api/v1/community/blocks` | 게시글·댓글 기준 작성자 양방향 차단 (`post_id` 또는 `comment_id` 전달) | P2 | `REQ-COMM-004`, `SR-003` |
| 84 | `DELETE` | `/api/v1/community/blocks/{block_id}` | 사용자 차단 해제 | P2 | `REQ-COMM-004` |

---

### 69. 내 커뮤니티 프로필(닉네임) 조회 · P2

* **Method / Endpoint**: `GET /api/v1/community/me`
* **Description**: 현재 로그인한 사용자의 커뮤니티 표시용 닉네임(`users.nickname`, 미설정 시 `null`)을 조회한다(`REQ-COMM-001`). 커뮤니티 글·댓글 읽기나 공감(좋아요)은 닉네임 설정 전에도 가능하나, 글·댓글을 작성하려면 먼저 `70번` API로 닉네임을 설정해야 한다. 건강정보 동의(`HEALTH_DATA`) 없이 일반 회원(`PRIVACY_GENERAL`)만으로도 이용할 수 있다.
* **인증**: 필요 (`ACTIVE`만 허용 — `RESTRICTED`는 `403 USER_RESTRICTED`, `WITHDRAWN`은 `401 ACCOUNT_NOT_FOUND`, `ENV=prod`는 `403 COMMUNITY_DISABLED`)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "nickname": "해바라기"
}
```
* **Status Code**:
  * `200 OK`: 조회 성공 (미설정 상태면 `{ "nickname": null }` 반환)
  * `401 Unauthorized`: 토큰 없음·만료 (`UNAUTHORIZED`) 또는 탈퇴 계정 (`ACCOUNT_NOT_FOUND`)
  * `403 Forbidden`: 미성년 제한 계정 (`USER_RESTRICTED`) 또는 운영 환경 커뮤니티 비활성화 (`COMMUNITY_DISABLED`)
* **관련 테이블 · 요구사항**: `users`(`nickname`) · `REQ-COMM-001`, `REQ-AUTH-004`, `SR-002`, `SR-042`

---

### 70. 내 커뮤니티 닉네임 설정·변경 · P2

* **Method / Endpoint**: `PUT /api/v1/community/me/nickname`
* **Description**: 커뮤니티에서 표시할 가명 닉네임(`users.nickname`)을 최초 등록하거나 변경한다(`REQ-COMM-001`, `SR-002`). 실명·전화번호·이메일 등 개인 식별정보 입력을 지양하도록 안내하며, 고유 제약(`unique`) 및 동시성 예외(`IntegrityError`) 처리로 중복을 허용하지 않는다.
  * **닉네임 형식 규칙**: **`2~12자`**, **숫자·영문·한글(완성형)·밑줄(`_`)**만 허용 (`^[0-9A-Za-z가-힣_]+$`).
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body**:
```json
{
  "nickname": "해바라기"
}
```
* **Response Body (`200 OK`)**:
```json
{
  "nickname": "해바라기"
}
```
* **Status Code**:
  * `200 OK`: 닉네임 저장 성공
  * `400 Bad Request`: 길이(`2~12자`) 또는 허용 문자 패턴 위반 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
  * `409 Conflict`: 이미 다른 사용자가 사용 중인 닉네임 (`NICKNAME_TAKEN`)
* **관련 테이블 · 요구사항**: `users`(`nickname`) · `REQ-COMM-001`, `SR-002`

---

### 71. 커뮤니티 게시글(일기장) 목록 조회 · P2

* **Method / Endpoint**: `GET /api/v1/community/posts`
* **Description**: 커뮤니티 게시판(그림일기장)의 게시글 목록을 기본 최신순(`sort=latest`: `-created_at`, `-id`) 또는 좋아요 많은 순(`sort=popular`: `-like_count`, 동점 시 최신순 `#174`)으로 페이지네이션 조회한다(`REQ-COMM-001~004`). `mine=true`로 요청하면 로그인한 본인이 작성한 글만 조회하며 `total`도 내 글 수로 반환한다(`#253`).
  * **노출 필터링 규칙 (`#146`, `#174`)**:
    1. **양방향 차단 제외**: 내가 차단한 작성자 또는 나를 차단한 작성자(`user_blocks`)의 글은 목록에서 완전히 제외하며, 댓글 수(`comment_count`) 집계에서도 양방향 차단 사용자의 댓글과 타인의 숨김 댓글을 제외한다.
    2. **삭제된 글 처리**: 단독 삭제된 글은 물리 삭제되어 존재하지 않으며, 타인 댓글이 남아 소프트 삭제(`is_deleted == true`)된 글은 `nickname: null`, `title: null`, `content: ""` 상태로 반환되어 작성자 닉네임과 제목·본문을 노출하지 않는다(`REQ-COMM-005`).
    3. **신고 누적 숨김글(`is_hidden == true`) 처리**: **다른 사용자에게는 목록에서 숨기되, 작성자 본인(`user_id == current_user.id`)에게는 `is_hidden: true` 표시와 함께 목록에 그대로 노출**하여 본인이 숨김 사실을 인지하고 수정·삭제할 수 있게 한다(`REQ-COMM-001`, `004`).
    4. **수정 여부(`edited`) 판정**: `updated_at - created_at > 1초`인 경우 `edited: true`로 반환한다.
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Query)**:
  * `topic` (`Community_topic`, 선택): `SYMPTOM` | `CHALLENGE_REVIEW` | `TIP` | `FREE` (미지정 시 전체 주제 조회)
  * `sort` (`"latest"` | `"popular"`, 선택, 기본 `"latest"`): 기본 정렬은 최신순(`latest`)이며 선택 시 좋아요순(`popular`) 정렬 (`#174`)
  * `mine` (boolean, 선택, 기본 `false`): `true`면 내가 쓴 글만 조회하며 `total`도 내 글 수로 반환 (숨김 글도 본인에게는 표시 `#253`)
  * `page` (integer, 선택, 기본 `1`, `1` 이상)
  * `size` (integer, 선택, 기본 `20`, `1~50`)
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "items": [
    {
      "post_id": 12,
      "topic": "TIP",
      "nickname": "해바라기",
      "title": "아침 산책 일기",
      "content": "아침 식후에 15분씩 동네 한 바퀴 산책하니 한결 개운해요.",
      "is_mine": true,
      "is_deleted": false,
      "is_hidden": false,
      "like_count": 4,
      "liked_by_me": false,
      "comment_count": 2,
      "created_at": "2026-12-10T09:10:00+09:00",
      "edited": false
    }
  ],
  "total": 1,
  "page": 1,
  "size": 20
}
```
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
* **관련 테이블 · 요구사항**: `community_posts`, `community_comments`, `community_likes`, `user_blocks`, `users` · `REQ-COMM-001~005`, `SR-003`, `SR-011`, `SR-034`

---

### 72. 게시글 작성 · P2

* **Method / Endpoint**: `POST /api/v1/community/posts`
* **Description**: 새 게시글(그림일기장 형식: 제목 `title` 최대 `40자` 선택 + 본문 `content` 최대 `2000자` 선택 — **앞뒤 공백 제거 후 제목과 본문 중 최소 하나는 필수** `#174`)을 작성한다(`REQ-COMM-001~004`). 닉네임이 설정되어 있어야 하며(`NICKNAME_REQUIRED`), **제목과 본문을 합친 문자열**에 운영 정책 주의 표현(`FORBIDDEN_WORDS`: `"약 끊"`, `"복용 중단"`, `"약 그만"`, `"완치"`, `"판매"`, `"구매 문의"`, `"오픈채팅"`, `"카톡"`, `"텔레그램"`, `"010-"` 등)이 포함되어 있고 `confirm: false`이면 `400 CONFIRM_REQUIRED`와 적발된 표현 목록(`words`)을 반환한다. 사용자가 재확인 후 `confirm: true`로 다시 요청하면 등록을 허용한다.
* **인증**: 필요 (`ACTIVE` 성인 계정 + 닉네임 설정 완료 필수)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Body**:
```json
{
  "topic": "TIP",
  "title": "아침 산책 일기",
  "content": "아침 식후에 15분씩 동네 한 바퀴 산책하니 한결 개운해요.",
  "confirm": false
}
```
* **Response Body (`201 Created`)**:
```json
{
  "post_id": 12,
  "topic": "TIP",
  "nickname": "해바라기",
  "title": "아침 산책 일기",
  "content": "아침 식후에 15분씩 동네 한 바퀴 산책하니 한결 개운해요.",
  "is_mine": true,
  "is_deleted": false,
  "is_hidden": false,
  "like_count": 0,
  "liked_by_me": false,
  "comment_count": 0,
  "created_at": "2026-12-10T09:10:00+09:00",
  "edited": false,
  "comments": []
}
```
* **Status Code**:
  * `201 Created`: 게시글 등록 성공
  * `400 Bad Request`:
    * 닉네임 미설정 (`NICKNAME_REQUIRED`)
    * 제목·본문에 주의 표현 포함 시 재확인 요청 (`CONFIRM_REQUIRED`, 본문에 `"words": ["카톡"]` 포함)
    * `title`과 `content`가 모두 공백이거나 `title` 40자 초과·`content` 2,000자 초과, 허용되지 않은 `topic` (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
* **관련 테이블 · 요구사항**: `community_posts`, `users` · `REQ-COMM-001~004`, `SR-011`, `SR-030`

---

### 73. 커뮤니티 게시글 상세 및 댓글 목록 조회 · P2

* **Method / Endpoint**: `GET /api/v1/community/posts/{post_id}`
* **Description**: 특정 게시글(`title`, `content`)과 해당 글에 달린 댓글(`comments[]`, 작성 시각 오름차순 `created_at ASC, id ASC`)을 함께 조회한다(`REQ-COMM-001~002`, `REQ-COMM-004~005`).
  * **접근 및 마스킹 규칙 (`#146`, `#174`)**:
    1. 원글 작성자와 양방향 차단(`user_blocks`) 관계이면 존재 여부를 노출하지 않고 `404 Not Found`를 반환한다(`SR-003`).
    2. 원글이 `is_hidden == true`인 경우 **작성자 본인에게만 `is_hidden: true` 상태로 반환**하고(화면에서 숨김 안내 표시), 타인이 조회하면 `404 Not Found`를 반환한다.
    3. 타인 댓글이 남아 있어 소프트 삭제(`is_deleted == true`)된 원글은 댓글 맥락 유지를 위해 조회를 허용하되 `nickname: null`, `title: null`, `content: ""`로 비워 반환한다(`REQ-COMM-005`, `#174`).
    4. 댓글 목록(`comments[]`)에서도 양방향 차단 사용자의 댓글과 타인의 숨김 댓글(`is_hidden == true` && `!is_mine`)은 제외한다(본인의 숨김 댓글만 `is_hidden: true`로 포함).
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "post_id": 103,
  "topic": "TIP",
  "nickname": "산책하는다람쥐",
  "title": "점심 도시락에 고등어구이랑 나물 챙겼어요",
  "content": "국물은 건더기 위주로 먹으려고 노력 중이에요.",
  "is_mine": false,
  "is_deleted": false,
  "is_hidden": false,
  "like_count": 2,
  "liked_by_me": true,
  "comment_count": 1,
  "created_at": "2026-12-10T19:25:00+09:00",
  "edited": false,
  "comments": [
    {
      "comment_id": 301,
      "nickname": "초록사이다",
      "content": "저도 오늘 저녁은 나물 반찬 위주로 챙겨 먹었어요!",
      "is_mine": true,
      "is_hidden": false,
      "created_at": "2026-12-10T19:30:00+09:00",
      "edited": false
    }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 양방향 차단·타인 숨김글 접근 시 `SR-003`)
* **관련 테이블 · 요구사항**: `community_posts`, `community_comments`, `community_likes`, `user_blocks`, `users` · `REQ-COMM-001~002`, `REQ-COMM-004~005`, `SR-003`

---

### 74. 내 게시글 수정 · P2

* **Method / Endpoint**: `PATCH /api/v1/community/posts/{post_id}`
* **Description**: 본인이 작성한(삭제되지 않은) 게시글의 제목(`title`, 최대 40자)·내용(`content`, 최대 2,000자)·주제(`topic`, 선택)를 수정한다(`REQ-COMM-001`, `#174`). 요청 JSON에서 **`title` 필드를 생략하고 보내면 기존 제목을 그대로 유지**하고(`model_fields_set` 구분), 빈 문자열(`""`)이나 `null`을 보내면 제목을 지운다(단, 요청 본문의 `title`·`content` 검증 및 저장 후 최소 하나는 비어 있지 않아야 함). `72번`과 동일한 주의 표현 재확인(`confirm`, 제목+본문 합산 검사) 절차를 거치며, **신고 누적으로 숨겨진 글(`is_hidden == true`)도 본인이 수정할 수 있으나 수정하더라도 관리자 확인 전까지 숨김 상태(`is_hidden = true`)는 그대로 유지**된다(`#146`).
* **인증**: 필요 (`ACTIVE` · 작성자 본인만 가능)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**:
```json
{
  "topic": "TIP",
  "title": "아침·저녁 산책 일기",
  "content": "아침·저녁으로 15분씩 동네 산책을 하니 한결 개운해요.",
  "confirm": false
}
```
* **Response Body (`200 OK`)**: 수정된 게시글 상세(`73번` `PostDetailResponse`와 동일, `edited: true`) 반환
* **Status Code**: `200 OK` / `400 Bad Request` (`CONFIRM_REQUIRED` | `VALIDATION_ERROR`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 타인의 글, 또는 이미 삭제된 글 `SR-003`)
* **관련 테이블 · 요구사항**: `community_posts` · `REQ-COMM-001`, `REQ-COMM-004`, `SR-003`, `SR-037`

---

### 75. 내 게시글 삭제 · P2

* **Method / Endpoint**: `DELETE /api/v1/community/posts/{post_id}`
* **Description**: 본인이 작성한 게시글을 삭제한다(`REQ-COMM-001`, `REQ-COMM-005`, `#146`, `#174`). 신고로 숨겨진 내 글(`is_hidden == true`)도 언제든 삭제할 수 있다.
  * **댓글 존재 여부에 따른 삭제 분기**:
    1. 먼저 해당 글에 달린 **본인의 댓글**을 모두 삭제한다.
    2. 그 후 **다른 사용자의 댓글이 1개 이상 남아 있는 경우**: 댓글 작성자의 맥락 보존을 위해 글 행은 유지하되 `is_deleted = true`, `title = null`, `content = ""`로 즉시 비우고, 조회 응답에서는 `nickname: null`, `title: null`, `content: ""`("삭제된 글")로 반환한다(이후 남은 타인 댓글이 모두 지워지면 `80번`에서 원글 행도 함께 물리 삭제).
    3. 남은 타인 댓글이 없는 경우: 게시글 행을 즉시 **물리 삭제(Hard Delete, FK `CASCADE`로 하위 공감·신고 동시 삭제)** 한다.
* **인증**: 필요 (`ACTIVE` · 작성자 본인만 가능)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 타인 소유·이미 삭제된 게시글 `SR-003`)
* **관련 테이블 · 요구사항**: `community_posts`, `community_comments`, `community_likes`, `community_reports` · `REQ-COMM-001`, `REQ-COMM-005`, `SR-003`, `SR-037`

---

### 76. 게시글 공감(좋아요) 표시 · P2

* **Method / Endpoint**: `PUT /api/v1/community/posts/{post_id}/like`
* **Description**: 특정 게시글(`is_deleted == false`, `is_hidden == false`, 양방향 차단 제외)에 공감(좋아요)을 표시한다(`REQ-COMM-001~002`). 이미 공감한 상태에서 다시 호출해도 오류 없이 현재 공감 수를 반환한다(멱등 처리 `get_or_create`). 좋아요에 따른 사용자 순위·구슬 보상은 부여하지 않으며, 화면의 상위 글 표시도 평가성 문구 없이 단순 `'좋아요'` 사실 표시로만 제한한다(`REQ-COMM-001`, `#174` 리뷰).
* **인증**: 필요 (`ACTIVE`만 허용, 닉네임 미설정 상태에서도 가능)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "like_count": 3,
  "liked_by_me": true
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 삭제·차단·숨김 게시글 `SR-003`)
* **관련 테이블 · 요구사항**: `community_likes`, `community_posts` · `REQ-COMM-001~002`, `SR-003`, `SR-034`

---

### 77. 게시글 공감(좋아요) 취소 · P2

* **Method / Endpoint**: `DELETE /api/v1/community/posts/{post_id}/like`
* **Description**: 게시글에 남긴 내 공감(`community_likes`)을 취소하고 갱신된 공감 수를 반환한다(멱등 처리).
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "like_count": 2,
  "liked_by_me": false
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (`SR-003`)
* **관련 테이블 · 요구사항**: `community_likes`, `community_posts` · `REQ-COMM-001~002`, `SR-003`

---

### 78. 댓글 작성 · P2

* **Method / Endpoint**: `POST /api/v1/community/posts/{post_id}/comments`
* **Description**: 삭제·숨김·차단되지 않은 게시글에 텍스트 댓글(`content`, 앞뒤 공백 제거 후 **`1~500자`**)을 작성하고, 댓글이 반영된 게시글 상세(`PostDetailResponse`)를 반환한다(`REQ-COMM-001~004`). `users.nickname` 설정이 필수이며(미설정 시 `400 NICKNAME_REQUIRED`), `72번`과 동일하게 주의 표현 감지 시 `confirm: false`이면 `400 CONFIRM_REQUIRED`(`words[]`)를 반환한다.
* **인증**: 필요 (`ACTIVE` 및 닉네임 설정 완료 사용자)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `post_id` (bigint, `1` 이상)
* **Request Body**:
```json
{
  "content": "저도 오늘 저녁은 나물 반찬 위주로 챙겨 먹었어요!",
  "confirm": false
}
```
* **Response Body (`201 Created`)**: 새 댓글이 포함된 게시글 상세(`73번` `PostDetailResponse`와 동일 구조) 반환
* **Status Code**: `201 Created` / `400 Bad Request` (`NICKNAME_REQUIRED` | `VALIDATION_ERROR` | `CONFIRM_REQUIRED`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 삭제·차단·숨김된 원글 `SR-003`)
* **관련 테이블 · 요구사항**: `community_comments`, `community_posts`, `users` · `REQ-COMM-001~004`, `SR-003`, `SR-030`

---

### 79. 내 댓글 수정 · P2

* **Method / Endpoint**: `PATCH /api/v1/community/comments/{comment_id}`
* **Description**: 본인이 작성한 댓글의 `content`(`1~500자`)를 수정하고 갱신된 원글 상세(`PostDetailResponse`)를 반환한다(`REQ-COMM-001`, `SR-037`). 주의어 확인(`confirm: false` 시 `400 CONFIRM_REQUIRED`)을 동일하게 적용하며, 이미 신고 누적으로 `is_hidden == true`인 댓글도 본인이 수정할 수 있으나 수정 후에도 숨김 상태(`is_hidden = true`)는 그대로 유지된다(`#146`).
* **인증**: 필요 (`ACTIVE` · 작성자 본인만 가능)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `comment_id` (bigint, `1` 이상)
* **Request Body**:
```json
{
  "content": "저도 오늘 저녁은 시금치나물 반찬 챙겨 먹었어요!",
  "confirm": false
}
```
* **Response Body (`200 OK`)**: 수정된 댓글이 반영된 게시글 상세(`73번` `PostDetailResponse`와 동일, 해당 댓글 `edited: true`) 반환
* **Status Code**: `200 OK` / `400 Bad Request` (`VALIDATION_ERROR` | `CONFIRM_REQUIRED`) / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 타인 소유 댓글, 또는 원글이 타인 숨김·차단 상태인 경우 `SR-003`)
* **관련 테이블 · 요구사항**: `community_comments`, `community_posts` · `REQ-COMM-001`, `REQ-COMM-003~004`, `SR-003`, `SR-037`

---

### 80. 내 댓글 삭제 · P2

* **Method / Endpoint**: `DELETE /api/v1/community/comments/{comment_id}`
* **Description**: 본인이 작성한 댓글을 즉시 물리 삭제(Hard Delete, FK `CASCADE`로 해당 댓글의 신고 동시 삭제)한다(`REQ-COMM-001`, `REQ-COMM-005`, `SR-037`). 원글이 소프트 삭제 플레이스홀더(`is_deleted == true`) 상태였고 이 댓글 삭제로 원글에 남은 댓글이 0개가 되면 원글 행(`community_posts`)도 함께 물리 삭제하여 잔여 데이터를 남기지 않는다(`#146`).
* **인증**: 필요 (`ACTIVE` · 작성자 본인만 가능)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `comment_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 타인 소유 댓글 `SR-003`)
* **관련 테이블 · 요구사항**: `community_comments`, `community_posts`, `community_reports` · `REQ-COMM-001`, `REQ-COMM-005`, `SR-003`, `SR-037`

---

### 81. 게시글·댓글 신고 (3건 누적 시 자동 숨김) · P2

* **Method / Endpoint**: `POST /api/v1/community/reports`
* **Description**: 다른 사용자가 작성한 게시글(`post_id`) 또는 댓글(`comment_id`) 중 하나를 가리켜 사유(`reason`: `MEDICAL_MISINFO` | `AD` | `PRIVACY` | `ABUSE` | `ETC`)와 함께 신고한다(`REQ-COMM-004`, `SR-030`, `#146`).
  * **중복 방지 및 3건 누적 자동 숨김 규칙**:
    1. `post_id`와 `comment_id` 중 **정확히 하나만** 전달해야 하며(둘 다 `null`이거나 둘 다 있으면 `400 VALIDATION_ERROR`), 본인 글·댓글은 신고할 수 없다(`400 VALIDATION_ERROR`).
    2. 동일 사용자가 동일 대상을 중복 신고하면 고유 제약 `(reporter_id, post_id)` / `(reporter_id, comment_id)`에 의해 **`409 Conflict` (`ALREADY_REPORTED`)**를 반환한다.
    3. 해당 대상에 대해 미처리(`resolved_at IS NULL`) 신고가 **`3건`(`REPORT_HIDE_THRESHOLD`) 이상 누적되면 즉시 `is_hidden = true`로 자동 숨김 전환**되어 작성자 본인 외 모든 사용자의 화면에서 노출이 중단된다.
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body (`post_id` 또는 `comment_id` 중 정확히 1개 전달)**:
```json
{
  "post_id": 108,
  "comment_id": null,
  "reason": "MEDICAL_MISINFO"
}
```
* **Response Body (`201 Created`)**:
```json
{
  "reported": true
}
```
* **Status Code**:
  * `201 Created`: 신고 접수 완료
  * `400 Bad Request`: `post_id`·`comment_id` 동시 전달 또는 동시 누락, 본인 게시물 신고 시도, 허용되지 않은 `reason` (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
  * `404 Not Found`: 존재하지 않거나 이미 삭제·숨김·양방향 차단된 대상 (`SR-003`)
  * `409 Conflict`: 이미 내가 신고한 게시글·댓글 (`ALREADY_REPORTED`)
* **관련 테이블 · 요구사항**: `community_reports`, `community_posts`, `community_comments` · `REQ-COMM-004`, `SR-003`, `SR-030`

---

### 82. 내가 차단한 사용자 목록 조회 · P2

* **Method / Endpoint**: `GET /api/v1/community/blocks`
* **Description**: 내가 차단한 사용자 목록(`user_blocks`)을 최근 차단순(`-created_at`)으로 조회한다(`REQ-COMM-004`). 상대방의 내부 `user_id`는 노출하지 않으며(`SR-003`), 차단 해제용 `block_id`와 현재 닉네임(`nickname`, 탈퇴·미설정 시 `null`)만 반환한다.
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body**: -
* **Response Body (`200 OK`)**:
```json
{
  "items": [
    {
      "block_id": 12,
      "nickname": "광고계정1",
      "created_at": "2026-12-10T19:42:00+09:00"
    }
  ]
}
```
* **Status Code**: `200 OK` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
* **관련 테이블 · 요구사항**: `user_blocks`, `users` · `REQ-COMM-004`, `SR-003`

---

### 83. 게시글·댓글 기준 작성자 양방향 차단 · P2

* **Method / Endpoint**: `POST /api/v1/community/blocks`
* **Description**: 클라이언트 화면에 상대방의 `user_id`를 내보내지 않기 위해 **게시글 ID(`post_id`) 또는 댓글 ID(`comment_id`) 중 하나를 전달**받아 서버가 해당 작성자를 조회하고 `user_blocks`에 등록한다(`REQ-COMM-004`, `SR-003`, `#146`). 차단 즉시 **양방향 숨김**이 적용되어 내 화면에서 상대방의 모든 글·댓글이 보이지 않을 뿐 아니라 상대방 화면에서도 내 글·댓글이 노출되지 않는다(이미 차단한 대상이면 `get_or_create`로 기존 `block_id`를 멱등 반환).
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Content-Type: application/json`, `Authorization: Bearer {access_token}`
* **Request Parameter**: -
* **Request Body (`post_id` 또는 `comment_id` 중 정확히 1개 전달)**:
```json
{
  "post_id": 108,
  "comment_id": null
}
```
* **Response Body (`201 Created`)**:
```json
{
  "block_id": 12,
  "nickname": "광고계정1",
  "created_at": "2026-12-10T19:42:00+09:00"
}
```
* **Status Code**:
  * `201 Created`: 양방향 차단 등록 완료
  * `400 Bad Request`: `post_id`와 `comment_id`를 둘 다 비웠거나 둘 다 보낸 경우, 또는 본인 글·댓글로 자기 자신을 차단하려 한 경우 (`VALIDATION_ERROR`)
  * `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`)
  * `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`)
  * `404 Not Found`: 존재하지 않거나 삭제·숨김·이미 양방향 차단된 게시물 (`SR-003`)
* **관련 테이블 · 요구사항**: `user_blocks`, `community_posts`, `community_comments`, `users` · `REQ-COMM-004`, `SR-003`

---

### 84. 사용자 차단 해제 · P2

* **Method / Endpoint**: `DELETE /api/v1/community/blocks/{block_id}`
* **Description**: 내가 등록한 특정 차단 항목(`user_blocks.id == block_id` && `blocker_id == current_user.id`)을 삭제해 차단을 해제한다(`REQ-COMM-004`). 상대방도 나를 차단해 둔 상태라면 상대방의 차단 행은 그대로 유지되므로 양방향 비노출은 계속 적용된다.
* **인증**: 필요 (`ACTIVE`만 허용)
* **Request Header**: `Authorization: Bearer {access_token}`
* **Request Parameter (Path)**: `block_id` (bigint, `1` 이상)
* **Request Body**: -
* **Response Body (`204 No Content`)**: (본문 없음)
* **Status Code**: `204 No Content` / `401 Unauthorized` (`UNAUTHORIZED` | `ACCOUNT_NOT_FOUND`) / `403 Forbidden` (`USER_RESTRICTED` | `COMMUNITY_DISABLED`) / `404 Not Found` (존재하지 않거나 본인의 차단 내역이 아닌 `block_id` `SR-003`)
* **관련 테이블 · 요구사항**: `user_blocks` · `REQ-COMM-004`, `SR-003`

---

### 📋 07 구역 미확정 사항(TBD) 및 팀 확인 포인트

| # | 항목 | 관련 TBD / REQ | 확인 대상 및 내용 |
| :--- | :--- | :--- | :--- |
| 1 | 운영 환경(`ENV=prod`) 커뮤니티 활성화 조건 및 관리자 신고 검토 API | `SR-042`, `REQ-COMM-002`, `REQ-COMM-004`, 요구사항 `4.12`, `#146` | 현재 `ENV=prod`에서는 `403 COMMUNITY_DISABLED`로 자동 차단됨. 상용 오픈 전 `SR-042` 출시 체크리스트 및 `06 구역` 관리자 신고 검토(숨김 유지·복구 `resolved_at`·위해 가능성 우선 처리·반복 위반 계정 제한) API 및 금칙어 관리 테이블 연동 필요 |
| 2 | 회원 탈퇴 시 커뮤니티 데이터 처리 정합 | `REQ-AUTH-005`, `REQ-COMM-005`, `TBD-030`, `#146`, `#174` | `01 구역 7번` 탈퇴 시 댓글·공감·신고·차단 즉시 삭제, 타인 댓글이 달린 원글만 제목·본문 비움(`is_deleted = true`, `title = null`, `content = ""`, `"삭제된 글"`) 유지 및 `users.nickname = null` 반환 구현 완료. 건강정보 동의 철회·장기 미접속 시 게시물 처리는 `TBD-030` 연계 미결 |
| 3 | P2 구슬치기 판 승부·보너스 구슬·친구 순위 서버 연동 | `REQ-GAME-005~006`, `TBD-016`, `#154`, `#160`, `#167`, `#175` | 커뮤니티 탭 내 구슬치기(`MarbleGame.tsx`)는 현재 브라우저 `localStorage`(계정별 분리: 무료 던지기 하루 3번 → 판 승리 시 보너스 구슬 +1 → 챌린지 구슬 1개 추가 던지기, 순위는 무료 던지기만 집계)로 동작하며, 상호 수락 친구 관계·순위·댓글/공감 알림 서버 API는 P2 확장 시 추가 |
<!-- 07 END -->