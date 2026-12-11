from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.models.community import CommunityTopic, ReportReason


class NicknameRequest(BaseModel):
    nickname: str = Field(..., min_length=2, max_length=12, pattern=r"^[0-9A-Za-z가-힣_]+$")


class CommunityMeResponse(BaseModel):
    nickname: str | None


class _PostBody(BaseModel):
    title: str | None = Field(None, max_length=40, description="제목 한 줄. 없으면 본문만 있는 글")
    content: str = Field("", max_length=2000)
    confirm: bool = Field(False, description="금칙어 재확인 뒤 그대로 올린다 (REQ-COMM-004)")

    @model_validator(mode="after")
    def _not_blank(self) -> Self:
        if self.title is not None:  # 대입하면 model_fields_set에 들어가 "제목 안 보냄"과 구분이 안 된다
            self.title = self.title.strip() or None
        self.content = self.content.strip()
        if not self.title and not self.content:
            raise ValueError("제목이나 본문 중 하나는 적어 주세요.")
        return self


class PostCreateRequest(_PostBody):
    topic: CommunityTopic


class PostUpdateRequest(_PostBody):
    topic: CommunityTopic | None = None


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
    title: str | None  # 제목 칸이 생기기 전 글·삭제된 글은 None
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
