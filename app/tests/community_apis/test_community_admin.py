"""커뮤니티 운영 스크립트 (app/scripts/community_admin.py)."""

from datetime import date

from tortoise.contrib.test import TestCase

from app.models.community import CommunityComment, CommunityPost, CommunityReport, CommunityTopic, ReportReason
from app.models.users import Sex, User
from app.scripts import community_admin as admin


async def user(email: str, nickname: str | None) -> User:
    return await User.create(
        email=email, hashed_password="x", birth_date=date(1975, 3, 3), sex=Sex.FEMALE, nickname=nickname
    )


class TestCommunityAdmin(TestCase):
    async def test_reports_unhide_delete(self):
        a = await user("adm_a@example.com", "해바라기")
        post = await CommunityPost.create(user=a, topic=CommunityTopic.FREE, title="t", content="본문", is_hidden=True)
        for i in range(3):
            r = await user(f"adm_r{i}@example.com", None)
            await CommunityReport.create(reporter=r, post=post, reason=ReportReason.AD)

        [row] = await admin.list_reports()
        assert (row["kind"], row["id"], row["reports"], row["hidden"]) == ("post", post.id, 3, True)

        # 숨김을 풀면 신고도 처리됨 → 목록에서 빠지고, 새 신고 한 건으로 다시 숨겨지지 않는다
        assert await admin.unhide("post", post.id)
        assert not (await CommunityPost.get(id=post.id)).is_hidden
        assert await admin.list_reports() == []
        assert await CommunityReport.filter(post_id=post.id, resolved_at=None).count() == 0

        assert await admin.delete("post", post.id)
        assert not await CommunityPost.exists(id=post.id)
        assert not await admin.unhide("post", post.id)

    async def test_unhide_not_hidden_resolves_reports(self):
        # 신고 1~2건으로 아직 안 숨겨진 글도 "문제없음"으로 신고를 처리할 수 있어야 한다
        a = await user("adm_n@example.com", "코스모스")
        post = await CommunityPost.create(user=a, topic=CommunityTopic.FREE, title="t", content="본문")
        r = await user("adm_nr@example.com", None)
        await CommunityReport.create(reporter=r, post=post, reason=ReportReason.AD)

        assert await admin.unhide("post", post.id)
        assert await CommunityReport.filter(post_id=post.id, resolved_at=None).count() == 0

    async def test_seed_demo_skips_no_nickname_and_is_idempotent(self):
        await user("seed_a@example.com", "민들레")
        await user("seed_b@example.com", "개나리")
        await user("seed_c@example.com", None)
        emails = ["seed_a@example.com", "seed_b@example.com", "seed_c@example.com", "nobody@example.com"]

        log = await admin.seed_demo(emails)
        assert sum(line.startswith("건너뜀") for line in log) == 2
        assert await CommunityPost.all().count() == len(admin.DEMO_POSTS)
        assert await CommunityComment.all().count() == len(admin.DEMO_POSTS)

        await admin.seed_demo(emails)  # 다시 돌려도 늘지 않는다
        assert await CommunityPost.all().count() == len(admin.DEMO_POSTS)
