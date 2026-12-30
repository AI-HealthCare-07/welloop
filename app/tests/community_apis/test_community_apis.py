"""커뮤니티 게시판 (REQ-COMM-001~005) 통합 테스트."""

from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.models.community import CommunityPost
from app.models.users import User, UserStatus
from app.tests.health_log_apis.helpers import PASSWORD, signup_login

BASE = "http://test"
API = "/api/v1/community"


async def member(client: AsyncClient, email: str, nickname: str | None) -> dict[str, str]:
    h = await signup_login(client, email, consent=False)
    if nickname:
        res = await client.put(f"{API}/me/nickname", json={"nickname": nickname}, headers=h)
        assert res.status_code == status.HTTP_200_OK, res.text
    return h


class TestCommunityApis(TestCase):
    def setUp(self) -> None:
        super().setUp()
        # 기본은 닫혀 있다(COMMUNITY_ENABLED=False). 이 묶음은 켠 서버 기준으로 본다
        enabled = patch.object(config, "COMMUNITY_ENABLED", True)
        enabled.start()
        self.addCleanup(enabled.stop)

    async def test_post_comment_like_edit_delete(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as c:
            a = await member(c, "comm_a@example.com", "해바라기")
            b = await member(c, "comm_b@example.com", "민들레")
            none = await member(c, "comm_n@example.com", None)

            # 닉네임 없으면 못 쓴다, 같은 닉네임은 409
            res = await c.post(f"{API}/posts", json={"topic": "FREE", "content": "안녕"}, headers=none)
            assert res.json()["code"] == "NICKNAME_REQUIRED"
            res = await c.put(f"{API}/me/nickname", json={"nickname": "해바라기"}, headers=none)
            assert res.status_code == status.HTTP_409_CONFLICT

            res = await c.post(f"{API}/posts", json={"topic": "TIP", "content": "아침 산책 좋아요"}, headers=a)
            assert res.status_code == status.HTTP_201_CREATED, res.text
            post = res.json()
            assert post["nickname"] == "해바라기" and post["is_mine"] and "email" not in post
            pid = post["post_id"]

            # 금칙어는 확인 후 올린다
            res = await c.post(f"{API}/posts/{pid}/comments", json={"content": "카톡 주세요"}, headers=b)
            assert res.json()["code"] == "CONFIRM_REQUIRED" and res.json()["words"] == ["카톡"]
            res = await c.post(f"{API}/posts/{pid}/comments", json={"content": "저도 해볼게요"}, headers=b)
            assert res.status_code == status.HTTP_201_CREATED
            assert res.json()["comments"][0]["nickname"] == "민들레"

            res = await c.put(f"{API}/posts/{pid}/like", headers=b)
            assert res.json() == {"like_count": 1, "liked_by_me": True}
            res = await c.put(f"{API}/posts/{pid}/like", headers=b)  # 두 번 눌러도 1
            assert res.json()["like_count"] == 1

            listed = (await c.get(f"{API}/posts", params={"topic": "TIP"}, headers=b)).json()
            assert listed["total"] == 1
            item = listed["items"][0]
            assert (
                item["like_count"] == 1 and item["comment_count"] == 1 and item["liked_by_me"] and not item["is_mine"]
            )

            # 남의 글은 못 고친다
            res = await c.patch(f"{API}/posts/{pid}", json={"content": "x"}, headers=b)
            assert res.status_code == status.HTTP_404_NOT_FOUND
            res = await c.patch(f"{API}/posts/{pid}", json={"content": "저녁 산책도 좋아요"}, headers=a)
            assert res.json()["content"] == "저녁 산책도 좋아요"

            # 남의 댓글이 달린 글을 지우면 "삭제된 글"로 남는다
            assert (await c.delete(f"{API}/posts/{pid}", headers=a)).status_code == status.HTTP_204_NO_CONTENT
            detail = (await c.get(f"{API}/posts/{pid}", headers=b)).json()
            assert detail["is_deleted"] and detail["content"] == "" and detail["nickname"] is None
            assert len(detail["comments"]) == 1
            # 마지막 댓글이 지워지면 글 행도 사라진다
            cid = detail["comments"][0]["comment_id"]
            assert (await c.delete(f"{API}/comments/{cid}", headers=b)).status_code == status.HTTP_204_NO_CONTENT
            assert not await CommunityPost.filter(id=pid).exists()

    async def test_report_hides_and_block_hides_both_ways(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as c:
            author = await member(c, "comm_r0@example.com", "작성자")
            others = [await member(c, f"comm_r{i}@example.com", f"이웃{i}") for i in range(1, 4)]
            pid = (await c.post(f"{API}/posts", json={"topic": "FREE", "content": "광고"}, headers=author)).json()[
                "post_id"
            ]

            res = await c.post(f"{API}/reports", json={"post_id": pid, "reason": "AD"}, headers=author)
            assert res.status_code == status.HTTP_400_BAD_REQUEST  # 내 글은 신고 못 함
            for h in others:
                res = await c.post(f"{API}/reports", json={"post_id": pid, "reason": "AD"}, headers=h)
                assert res.status_code == status.HTTP_201_CREATED, res.text
            res = await c.post(f"{API}/reports", json={"post_id": pid, "reason": "AD"}, headers=others[0])
            assert res.status_code == status.HTTP_404_NOT_FOUND  # 3건 쌓여 숨겨짐
            assert (await c.get(f"{API}/posts", headers=others[0])).json()["total"] == 0
            # 작성자 본인에게는 숨김 표시와 함께 보이고, 지울 수 있다 (#146 리뷰)
            mine = (await c.get(f"{API}/posts", headers=author)).json()["items"]
            assert [(p["post_id"], p["is_hidden"]) for p in mine] == [(pid, True)]
            assert (await c.get(f"{API}/posts/{pid}", headers=author)).json()["is_hidden"] is True
            # 본인은 언제든 고칠 수 있고(REQ-COMM-001), 고쳐도 숨김은 유지된다
            res = await c.patch(f"{API}/posts/{pid}", json={"content": "고친 글"}, headers=author)
            assert res.status_code == status.HTTP_200_OK and res.json()["is_hidden"] is True, res.text
            assert (await c.get(f"{API}/posts", headers=others[0])).json()["total"] == 0
            assert (await c.delete(f"{API}/posts/{pid}", headers=author)).status_code == 204

            pid2 = (await c.post(f"{API}/posts", json={"topic": "FREE", "content": "안녕"}, headers=author)).json()[
                "post_id"
            ]
            res = await c.post(f"{API}/blocks", json={"post_id": pid2}, headers=others[0])
            assert res.status_code == status.HTTP_201_CREATED and res.json()["nickname"] == "작성자"
            assert (await c.get(f"{API}/posts", headers=others[0])).json()["total"] == 0
            # 차단당한 쪽에서도 차단한 사람 글이 안 보인다
            await c.post(f"{API}/posts", json={"topic": "FREE", "content": "이웃 글"}, headers=others[0])
            assert [p["nickname"] for p in (await c.get(f"{API}/posts", headers=author)).json()["items"]] == ["작성자"]

            block_id = res.json()["block_id"]
            assert (await c.delete(f"{API}/blocks/{block_id}", headers=others[0])).status_code == 204
            assert (await c.get(f"{API}/posts", headers=others[0])).json()["total"] == 2

    async def test_restricted_blocked_and_withdraw_purges(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as c:
            h = await member(c, "comm_w@example.com", "떠나요")
            other = await member(c, "comm_w2@example.com", "남아요")
            lone = (await c.post(f"{API}/posts", json={"topic": "FREE", "content": "혼자"}, headers=h)).json()[
                "post_id"
            ]
            kept = (await c.post(f"{API}/posts", json={"topic": "FREE", "content": "댓글"}, headers=h)).json()[
                "post_id"
            ]
            await c.post(f"{API}/posts/{kept}/comments", json={"content": "반가워요"}, headers=other)

            user = await User.get(email="comm_w@example.com")
            user.status = UserStatus.RESTRICTED
            await user.save()
            assert (await c.get(f"{API}/posts", headers=h)).json()["code"] == "USER_RESTRICTED"
            user.status = UserStatus.ACTIVE
            await user.save()

            res = await c.request("DELETE", "/api/v1/users/me", json={"password": PASSWORD}, headers=h)
            assert res.status_code == status.HTTP_204_NO_CONTENT, res.text
            assert not await CommunityPost.filter(id=lone).exists()
            assert (await CommunityPost.get(id=kept)).is_deleted
            assert (await User.get(id=user.id)).nickname is None

    async def test_title_and_popular_sort(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as c:
            a = await member(c, "comm_t1@example.com", "제목씨")
            b = await member(c, "comm_t2@example.com", "읽는이")
            # 제목만, 본문만 모두 된다. 둘 다 비면 400 VALIDATION_ERROR
            res = await c.post(f"{API}/posts", json={"topic": "FREE", "title": "  ", "content": " "}, headers=a)
            assert res.json()["code"] == "VALIDATION_ERROR"
            liked = (await c.post(f"{API}/posts", json={"topic": "FREE", "title": "산책 일기"}, headers=a)).json()
            assert liked["title"] == "산책 일기" and liked["content"] == ""
            newer = (await c.post(f"{API}/posts", json={"topic": "FREE", "content": "제목 없는 글"}, headers=a)).json()
            assert newer["title"] is None
            await c.put(f"{API}/posts/{liked['post_id']}/like", headers=b)

            ids = lambda r: [p["post_id"] for p in r.json()["items"]]  # noqa: E731
            assert ids(await c.get(f"{API}/posts", headers=b)) == [newer["post_id"], liked["post_id"]]
            res = await c.get(f"{API}/posts", params={"sort": "popular"}, headers=b)
            assert ids(res) == [liked["post_id"], newer["post_id"]]
            # mine=true면 내가 쓴 글만, total도 내 글 수 (#253 리뷰: 내가 쓴 글 전체 보기)
            mine_b = (await c.post(f"{API}/posts", json={"topic": "TIP", "content": "읽는이의 글"}, headers=b)).json()
            res = await c.get(f"{API}/posts", params={"mine": "true"}, headers=b)
            assert ids(res) == [mine_b["post_id"]] and res.json()["total"] == 1
            res = await c.get(f"{API}/posts", params={"mine": "true", "size": 1, "page": 2}, headers=a)
            assert ids(res) == [liked["post_id"]] and res.json()["total"] == 2
            await c.delete(f"{API}/posts/{mine_b['post_id']}", headers=b)

            # 고치면 제목도 바뀌고, 남의 댓글이 달린 글을 지우면 제목도 비운다
            res = await c.patch(
                f"{API}/posts/{liked['post_id']}", json={"title": "저녁 산책", "content": "좋았다"}, headers=a
            )
            assert res.json()["title"] == "저녁 산책"
            # title을 빼고 보내면 제목은 그대로 둔다
            res = await c.patch(f"{API}/posts/{liked['post_id']}", json={"content": "또 좋았다"}, headers=a)
            assert res.json()["title"] == "저녁 산책"
            await c.post(f"{API}/posts/{liked['post_id']}/comments", json={"content": "멋져요"}, headers=b)
            await c.delete(f"{API}/posts/{liked['post_id']}", headers=a)
            assert (await c.get(f"{API}/posts/{liked['post_id']}", headers=b)).json()["title"] is None

    async def test_disabled_by_default(self):
        # SR-042 출시 조건 충족 전까지 기본은 닫고, 시연 서버에서만 COMMUNITY_ENABLED로 연다 (REQ-COMM-002)
        async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE) as c:
            h = await member(c, "comm_p@example.com", None)
            with patch.object(config, "COMMUNITY_ENABLED", False):
                res = await c.get(f"{API}/posts", headers=h)
            assert res.status_code == status.HTTP_403_FORBIDDEN
            assert "COMMUNITY_DISABLED" in res.text
