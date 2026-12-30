# 커뮤니티 운영 절차 (발표·시연 서버)

관리자 화면(REQ-ADMIN, REQ-COMM-004)이 생기기 전까지, 시연 서버에서 커뮤니티를 열고 관리하는 방법이에요.
실제 공개는 관리자 기능과 SR-042 출시 조건을 갖춘 뒤로 미뤄요.

## 1. 켜고 끄기

커뮤니티 API는 `COMMUNITY_ENABLED`가 `true`인 서버에서만 열려요. 기본값은 `false`(닫힘, `403 COMMUNITY_DISABLED`)예요.

```bash
# 서버에 SSH로 들어가서
cd ~/project
grep COMMUNITY_ENABLED .env || echo "COMMUNITY_ENABLED=true" >> .env   # 이미 있으면 값만 true로 고치기
docker compose up -d fastapi    # env_file은 컨테이너를 다시 만들어야 읽혀요 (restart로는 안 바뀜)
```

발표가 끝나면 `COMMUNITY_ENABLED=false`로 바꾸고 같은 명령으로 다시 띄워요. 써 둔 글은 DB에 남고, API만 닫혀요.

## 2. 시연 서버에서 쓰는 보호 기능 (이미 있음)

- 본인 글·댓글은 언제든 고치거나 지울 수 있어요 (REQ-COMM-001·005).
- 탈퇴하면 그 사람의 글·댓글·공감·신고·차단을 정리해요 (REQ-COMM-005).
- 차단하면 서로의 글이 양쪽에서 안 보여요.
- 금칙어(약 중단 권유, 판매, 연락처 등)가 있으면 쓰기 전에 다시 확인해요 (REQ-COMM-003).
- 신고가 3건 쌓이면 관리자 확인 전까지 자동으로 숨겨요. 숨겨진 글은 작성자 본인에게만 보여요.

## 3. 신고 확인·숨김 해제·삭제

관리자 화면 대신 서버에서 스크립트(`app/scripts/community_admin.py`)를 돌려요.

```bash
# 처리 안 된 신고 (대상별: 종류, id, 신고 수, 사유, 숨김 여부, 내용 앞부분)
docker exec -it fastapi .venv/bin/python -m app.scripts.community_admin reports

# 문제없으면 숨김 해제 (그 대상의 신고는 처리됨으로 바뀌어요)
docker exec -it fastapi .venv/bin/python -m app.scripts.community_admin unhide post 12

# 지워야 하면 삭제 (댓글·공감·신고도 함께 지워져요)
docker exec -it fastapi .venv/bin/python -m app.scripts.community_admin delete comment 34
```

- 발표 전과 발표 다음 날 한 번씩 `reports`를 확인해요.
- 숨긴 채로 두려면 아무것도 하지 않으면 돼요.
- 누가 언제 무엇을 처리했는지는 팀 채널에 한 줄 남겨요 (처리 이력 테이블은 관리자 기능에서 만들어요).

## 4. 시연용 글 넣기

빈 게시판이 보이지 않게, 팀 시연 계정으로 글 5개와 댓글을 미리 넣어요.

```bash
docker exec -it fastapi .venv/bin/python -m app.scripts.community_admin seed-demo 계정1@example.com 계정2@example.com
```

- 닉네임이 있는 계정만 써요. 닉네임이 없으면 건너뛰니, 앱의 설정 › 닉네임에서 먼저 정해 주세요.
- 글은 계정들에 돌아가며 넣고, 계정이 둘 이상이면 다른 계정이 댓글을 하나씩 달아요.
- 같은 계정에 같은 제목의 글이 이미 있으면 다시 넣지 않아요. 여러 번 돌려도 괜찮아요.
- 실제 사용자 계정으로는 넣지 않아요.
