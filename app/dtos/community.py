from datetime import datetime

from pydantic import BaseModel, Field

from app.models.community import CommunityTopic, ReportReason


class NicknameRequest(BaseModel):
    nickname: str = Field(..., min_length=2, max_length=12, pattern=r"^[0-9A-Za-z가-힣_]+$")


class CommunityMeResponse(BaseModel):
    nickname: str | None


class PostCreateRequest(BaseModel):
    topic: CommunityTopic
    content: str = Field(..., min_length=1, max_length=2000)
    confirm: bool = Field(False, description="금칙어 재확인 뒤 그대로 올린다 (REQ-COMM-004)")


class PostUpdateRequest(BaseModel):
    topic: CommunityTopic | None = None
    content: str = Field(..., min_length=1, max_length=2000)
    confirm: bool = False


class CommentCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=500)
    confirm: bool = False


class CommentResponse(BaseModel):
    comment_id: int
    nickname: str | None
    content: str
    is_mine: bool
    is_hidden: bool  # 신고로 숨겨짐 — 작성자 본인에게만 내려간다
    created_at: datetime
    edited: bool


class PostResponse(BaseModel):
    post_id: int
    topic: CommunityTopic
    nickname: str | None  # 삭제된 글은 None
    content: str
    is_mine: bool
    is_deleted: bool
    is_hidden: bool  # 신고로 숨겨짐 — 작성자 본인에게만 내려간다
    like_count: int
    liked_by_me: bool
    comment_count: int
    created_at: datetime
    edited: bool


class PostDetailResponse(PostResponse):
    comments: list[CommentResponse]


class PostListResponse(BaseModel):
    items: list[PostResponse]
    total: int
    page: int
    size: int


class LikeResponse(BaseModel):
    like_count: int
    liked_by_me: bool


class ReportRequest(BaseModel):
    post_id: int | None = Field(None, ge=1)
    comment_id: int | None = Field(None, ge=1)
    reason: ReportReason


class BlockRequest(BaseModel):
    """글이나 댓글을 가리켜 그 작성자를 차단한다. 화면에 사용자 id를 내보내지 않기 위해서다."""

    post_id: int | None = Field(None, ge=1)
    comment_id: int | None = Field(None, ge=1)


class BlockResponse(BaseModel):
    block_id: int
    nickname: str | None
    created_at: datetime


class BlockListResponse(BaseModel):
    items: list[BlockResponse]
