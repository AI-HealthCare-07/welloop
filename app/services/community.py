"""커뮤니티 게시판 (요구사항 4.13 REQ-COMM-001~005, P2 제안).

- 만 19세 미만 제한 계정(REQ-AUTH-004)은 읽기·쓰기 모두 막는다.
- 글·댓글을 쓰려면 닉네임이 있어야 한다. 화면에는 닉네임만 보여 주고 사용자 id·이메일은 내보내지 않는다.
- 차단은 양방향으로 숨긴다. 신고가 REPORT_HIDE_THRESHOLD건 쌓이면 관리자 확인 전까지 숨긴다.
  숨겨진 글·댓글은 작성자 본인에게만 보이고, 본인은 언제든 고치거나 지울 수 있다(REQ-COMM-001). 고쳐도 숨김은 유지된다.
- COMMUNITY_ENABLED가 켜진 서버(발표·시연)에서만 커뮤니티 API를 연다. 실제 공개는 SR-042·관리자 기능 뒤로(REQ-COMM-002).
- 커뮤니티 활동에는 구슬·배지·순위를 주지 않는다 (REQ-GAME-003·005).
"""

from datetime import timedelta
from typing import Any, Literal

from fastapi import HTTPException, status
from tortoise.exceptions import IntegrityError
from tortoise.expressions import Q
from tortoise.functions import Count

from app.core import config
from app.dtos.community import (
    BlockListResponse,
    BlockRequest,
    BlockResponse,
    CommentCreateRequest,
    CommentResponse,
    LikeResponse,
    PostCreateRequest,
    PostDetailResponse,
    PostListResponse,
    PostResponse,
    PostUpdateRequest,
    ReportRequest,
)
from app.models.community import (
    CommunityComment,
    CommunityLike,
    CommunityPost,
    CommunityReport,
    CommunityTopic,
    UserBlock,
)
from app.models.users import User, UserStatus

# shortcut: 기준은 도입 전 정함(REQ-COMM-004) — 운영 정책 확정 시 설정값으로 옮긴다
PostSort = Literal["latest", "popular"]
REPORT_HIDE_THRESHOLD = 3
# shortcut: 금칙어 목록은 도입 전 정함(REQ-COMM-003) — 확정되면 관리자 화면에서 고치는 테이블로 옮긴다
FORBIDDEN_WORDS = ("약 끊", "복용 중단", "약 그만", "완치", "판매", "구매 문의", "오픈채팅", "카톡", "텔레그램", "010-")


def _error(status_code: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})


def _not_found() -> HTTPException:
    return _error(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "글이나 댓글을 찾을 수 없어요.")


def _check_words(content: str, confirm: bool) -> None:
    hits = [w for w in FORBIDDEN_WORDS if w in content]
    if hits and not confirm:
        raise _error(
            status.HTTP_400_BAD_REQUEST,
            "CONFIRM_REQUIRED",
            "운영 정책에 맞지 않을 수 있는 표현이 있어요. 약 복용 권유·판매·연락처는 올릴 수 없어요. 다시 확인해 주세요.",
            words=hits,
        )


def _edited(obj: CommunityPost | CommunityComment) -> bool:
    return obj.updated_at - obj.created_at > timedelta(seconds=1)


def ensure_community_enabled() -> None:
    """실제 사용자 글은 SR-042 출시 조건 충족 전까지 받지 않는다 (REQ-COMM-002, #146 리뷰). 시연 서버에서만 켠다."""
    if not config.COMMUNITY_ENABLED:
        raise _error(status.HTTP_403_FORBIDDEN, "COMMUNITY_DISABLED", "커뮤니티는 아직 준비 중이에요.")


async def purge_user_community(user_id: int) -> None:
    """탈퇴 시 정리 (REQ-COMM-005). 남의 댓글이 달린 글은 "삭제된 글"로 남기고 나머지는 지운다."""
    await CommunityComment.filter(user_id=user_id).delete()
    await CommunityLike.filter(user_id=user_id).delete()
    await CommunityReport.filter(reporter_id=user_id).delete()
    await UserBlock.filter(blocker_id=user_id).delete()
    await UserBlock.filter(blocked_id=user_id).delete()
    kept = await CommunityComment.filter(post__user_id=user_id).values_list("post_id", flat=True)
    await CommunityPost.filter(user_id=user_id, id__in=list(kept)).update(is_deleted=True, title=None, content="")
    await CommunityPost.filter(user_id=user_id).exclude(id__in=list(kept)).delete()


class CommunityService:
    # ---------- 공통 ----------

    @staticmethod
    def ensure_allowed(user: User) -> None:
        if user.status == UserStatus.RESTRICTED:
            raise _error(
                status.HTTP_403_FORBIDDEN, "USER_RESTRICTED", "만 19세 이상 성인만 커뮤니티를 이용할 수 있어요."
            )

    @staticmethod
    def ensure_nickname(user: User) -> None:
        if not user.nickname:
            raise _error(status.HTTP_400_BAD_REQUEST, "NICKNAME_REQUIRED", "커뮤니티에서 쓸 닉네임을 먼저 정해 주세요.")

    @staticmethod
    async def hidden_user_ids(user_id: int) -> set[int]:
        """내가 차단했거나 나를 차단한 사용자"""
        mine = await UserBlock.filter(blocker_id=user_id).values_list("blocked_id", flat=True)
        theirs = await UserBlock.filter(blocked_id=user_id).values_list("blocker_id", flat=True)
        return {int(x) for x in [*mine, *theirs]}  # type: ignore[call-overload]

    @staticmethod
    def _shown(user: User) -> Q:
        """숨겨진 글·댓글은 작성자 본인에게만 보인다(지울 수 있게, #146 리뷰)."""
        return Q(is_hidden=False) | Q(user_id=user.id)

    async def _visible_post(self, user: User, post_id: int, *, own_hidden: bool = False) -> CommunityPost:
        cond = self._shown(user) if own_hidden else Q(is_hidden=False)
        post = await CommunityPost.filter(cond, id=post_id).select_related("user").first()
        if not post or post.user_id in await self.hidden_user_ids(user.id):  # type: ignore[attr-defined]
            raise _not_found()
        return post

    async def _post_responses(self, user: User, posts: list[CommunityPost], hidden: set[int]) -> list[PostResponse]:
        ids = [p.id for p in posts]
        comments = (
            await CommunityComment.filter(post_id__in=ids, is_hidden=False)
            .exclude(user_id__in=hidden or {0})
            .annotate(n=Count("id"))
            .group_by("post_id")
            .values("post_id", "n")
        )
        likes = (
            await CommunityLike.filter(post_id__in=ids)
            .annotate(n=Count("id"))
            .group_by("post_id")
            .values("post_id", "n")
        )
        mine = set(await CommunityLike.filter(post_id__in=ids, user_id=user.id).values_list("post_id", flat=True))
        c_n = {r["post_id"]: r["n"] for r in comments}
        l_n = {r["post_id"]: r["n"] for r in likes}
        return [
            PostResponse(
                post_id=p.id,
                topic=p.topic,
                nickname=None if p.is_deleted else p.user.nickname,
                title=None if p.is_deleted else p.title,
                content="" if p.is_deleted else p.content,
                is_mine=p.user_id == user.id,  # type: ignore[attr-defined]
                is_deleted=p.is_deleted,
                is_hidden=p.is_hidden,
                like_count=l_n.get(p.id, 0),
                liked_by_me=p.id in mine,
                comment_count=c_n.get(p.id, 0),
                created_at=p.created_at,
                edited=_edited(p),
            )
            for p in posts
        ]

    # ---------- 닉네임 ----------

    async def set_nickname(self, user: User, nickname: str) -> str:
        self.ensure_allowed(user)
        if await User.filter(nickname=nickname).exclude(id=user.id).exists():
            raise _error(status.HTTP_409_CONFLICT, "NICKNAME_TAKEN", "이미 쓰고 있는 닉네임이에요.")
        user.nickname = nickname
        try:
            await user.save(update_fields=["nickname", "updated_at"])
        except IntegrityError as e:  # 동시에 같은 닉네임을 정한 경우
            raise _error(status.HTTP_409_CONFLICT, "NICKNAME_TAKEN", "이미 쓰고 있는 닉네임이에요.") from e
        return nickname

    # ---------- 글 ----------

    async def list_posts(
        self,
        user: User,
        topic: CommunityTopic | None,
        page: int,
        size: int,
        sort: PostSort = "latest",
        mine: bool = False,
    ) -> PostListResponse:
        self.ensure_allowed(user)
        hidden = await self.hidden_user_ids(user.id)
        qs = CommunityPost.filter(self._shown(user)).exclude(user_id__in=hidden or {0})
        if topic:
            qs = qs.filter(topic=topic)
        if mine:  # 내가 쓴 글만 (숨김 글도 _shown으로 본인에게는 보인다)
            qs = qs.filter(user_id=user.id)
        total = await qs.count()
        if sort == "popular":  # 좋아요 많은 순, 같으면 최신순
            qs = qs.annotate(like_n=Count("likes")).order_by("-like_n", "-created_at", "-id")
        else:
            qs = qs.order_by("-created_at", "-id")
        posts = await qs.offset((page - 1) * size).limit(size).select_related("user")
        return PostListResponse(
            items=await self._post_responses(user, posts, hidden), total=total, page=page, size=size
        )

    async def get_post(self, user: User, post_id: int) -> PostDetailResponse:
        self.ensure_allowed(user)
        post = await self._visible_post(user, post_id, own_hidden=True)
        hidden = await self.hidden_user_ids(user.id)
        [base] = await self._post_responses(user, [post], hidden)
        comments = (
            await CommunityComment.filter(self._shown(user), post_id=post.id)
            .exclude(user_id__in=hidden or {0})
            .order_by("created_at", "id")
            .select_related("user")
        )
        return PostDetailResponse(
            **base.model_dump(),
            comments=[
                CommentResponse(
                    comment_id=c.id,
                    nickname=c.user.nickname,
                    content=c.content,
                    is_mine=c.user_id == user.id,  # type: ignore[attr-defined]
                    is_hidden=c.is_hidden,
                    created_at=c.created_at,
                    edited=_edited(c),
                )
                for c in comments
            ],
        )

    async def create_post(self, user: User, data: PostCreateRequest) -> PostDetailResponse:
        self.ensure_allowed(user)
        self.ensure_nickname(user)
        _check_words(f"{data.title or ''} {data.content}", data.confirm)
        post = await CommunityPost.create(user=user, topic=data.topic, title=data.title, content=data.content)
        return await self.get_post(user, post.id)

    async def _own_post(self, user: User, post_id: int) -> CommunityPost:
        self.ensure_allowed(user)
        post = await CommunityPost.get_or_none(id=post_id, user_id=user.id, is_deleted=False)
        if not post:
            raise _not_found()
        return post

    async def update_post(self, user: User, post_id: int, data: PostUpdateRequest) -> PostDetailResponse:
        post = await self._own_post(user, post_id)
        _check_words(f"{data.title or ''} {data.content}", data.confirm)
        if "title" in data.model_fields_set:  # title을 빼고 보내면 기존 제목을 그대로 둔다 (#174 리뷰)
            post.title = data.title  # type: ignore[assignment]
        post.content = data.content
        if data.topic:
            post.topic = data.topic
        await post.save(update_fields=["title", "content", "topic", "updated_at"])
        return await self.get_post(user, post.id)

    async def delete_post(self, user: User, post_id: int) -> None:
        """다른 사람 댓글이 달렸으면 "삭제된 글"로 남기고 본문은 바로 지운다 (REQ-COMM-005)."""
        post = await self._own_post(user, post_id)
        await CommunityComment.filter(post_id=post.id, user_id=user.id).delete()
        if await CommunityComment.filter(post_id=post.id).exists():
            post.is_deleted = True
            post.title = None  # type: ignore[assignment]
            post.content = ""
            await post.save(update_fields=["is_deleted", "title", "content", "updated_at"])
        else:
            await post.delete()

    # ---------- 댓글 ----------

    async def create_comment(self, user: User, post_id: int, data: CommentCreateRequest) -> PostDetailResponse:
        self.ensure_allowed(user)
        self.ensure_nickname(user)
        post = await self._visible_post(user, post_id)
        if post.is_deleted:
            raise _not_found()
        _check_words(data.content, data.confirm)
        await CommunityComment.create(post=post, user=user, content=data.content.strip())
        return await self.get_post(user, post.id)

    async def _own_comment(self, user: User, comment_id: int) -> CommunityComment:
        self.ensure_allowed(user)
        comment = await CommunityComment.get_or_none(id=comment_id, user_id=user.id)
        if not comment:
            raise _not_found()
        return comment

    async def update_comment(self, user: User, comment_id: int, data: CommentCreateRequest) -> PostDetailResponse:
        comment = await self._own_comment(user, comment_id)
        _check_words(data.content, data.confirm)
        comment.content = data.content.strip()
        await comment.save(update_fields=["content", "updated_at"])
        return await self.get_post(user, comment.post_id)  # type: ignore[attr-defined]

    async def delete_comment(self, user: User, comment_id: int) -> None:
        comment = await self._own_comment(user, comment_id)
        post_id = comment.post_id  # type: ignore[attr-defined]
        await comment.delete()
        # 삭제된 글에 남은 댓글이 없으면 글 행도 지운다
        if not await CommunityComment.filter(post_id=post_id).exists():
            await CommunityPost.filter(id=post_id, is_deleted=True).delete()

    # ---------- 공감 ----------

    async def set_like(self, user: User, post_id: int, liked: bool) -> LikeResponse:
        self.ensure_allowed(user)
        post = await self._visible_post(user, post_id)
        if post.is_deleted:
            raise _not_found()
        if liked:
            await CommunityLike.get_or_create(post_id=post.id, user_id=user.id)
        else:
            await CommunityLike.filter(post_id=post.id, user_id=user.id).delete()
        return LikeResponse(like_count=await CommunityLike.filter(post_id=post.id).count(), liked_by_me=liked)

    # ---------- 신고·차단 ----------

    async def _target(
        self, user: User, post_id: int | None, comment_id: int | None
    ) -> CommunityPost | CommunityComment:
        if (post_id is None) == (comment_id is None):
            raise _error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "글이나 댓글 중 하나를 골라 주세요.")
        if post_id is not None:
            post = await self._visible_post(user, post_id)
            if post.is_deleted:
                raise _not_found()
            return post
        comment = await CommunityComment.get_or_none(id=comment_id, is_hidden=False)
        if not comment:
            raise _not_found()
        await self._visible_post(user, comment.post_id)  # type: ignore[attr-defined]
        if comment.user_id in await self.hidden_user_ids(user.id):  # type: ignore[attr-defined]
            raise _not_found()
        return comment

    async def report(self, user: User, data: ReportRequest) -> None:
        self.ensure_allowed(user)
        target = await self._target(user, data.post_id, data.comment_id)
        if target.user_id == user.id:  # type: ignore[union-attr]
            raise _error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "내 글은 신고할 수 없어요.")
        key = {"post_id": target.id} if isinstance(target, CommunityPost) else {"comment_id": target.id}
        try:
            await CommunityReport.create(reporter_id=user.id, reason=data.reason, **key)  # type: ignore[arg-type]
        except IntegrityError as e:
            raise _error(status.HTTP_409_CONFLICT, "ALREADY_REPORTED", "이미 신고했어요.") from e
        if await CommunityReport.filter(resolved_at=None, **key).count() >= REPORT_HIDE_THRESHOLD:
            target.is_hidden = True
            await target.save(update_fields=["is_hidden"])

    async def block(self, user: User, data: BlockRequest) -> BlockResponse:
        self.ensure_allowed(user)
        target = await self._target(user, data.post_id, data.comment_id)
        author_id = target.user_id  # type: ignore[union-attr]
        if author_id == user.id:
            raise _error(status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR", "나는 차단할 수 없어요.")
        block, _ = await UserBlock.get_or_create(blocker_id=user.id, blocked_id=author_id)
        await block.fetch_related("blocked")
        return BlockResponse(block_id=block.id, nickname=block.blocked.nickname, created_at=block.created_at)

    async def list_blocks(self, user: User) -> BlockListResponse:
        self.ensure_allowed(user)
        rows = await UserBlock.filter(blocker_id=user.id).order_by("-created_at").select_related("blocked")
        return BlockListResponse(
            items=[BlockResponse(block_id=b.id, nickname=b.blocked.nickname, created_at=b.created_at) for b in rows]
        )

    async def unblock(self, user: User, block_id: int) -> None:
        self.ensure_allowed(user)
        if not await UserBlock.filter(id=block_id, blocker_id=user.id).delete():
            raise _not_found()
