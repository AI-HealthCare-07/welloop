"""커뮤니티 게시판 (요구사항 4.13 REQ-COMM-001~005, P2 제안).

- 글·댓글은 텍스트만 저장한다(사진·파일 첨부 없음). 작성자는 users.nickname 으로만 보여 준다.
- 서비스는 건강 기록·검사값·구슬 수를 여기에 자동으로 올리지 않는다 (REQ-COMM-002).
- 탈퇴하면 그 사용자의 글·댓글·공감·신고·차단 행을 지운다(FK CASCADE, REQ-COMM-005).
"""

from enum import StrEnum

from tortoise import fields, models

from app.models.users import User


class CommunityTopic(StrEnum):
    SYMPTOM = "SYMPTOM"  # 폐경 증상 이야기 — 119 고정 안내 (SR-035)
    CHALLENGE_REVIEW = "CHALLENGE_REVIEW"  # 챌린지 후기
    TIP = "TIP"  # 생활 팁
    FREE = "FREE"  # 자유


class ReportReason(StrEnum):
    MEDICAL_MISINFO = "MEDICAL_MISINFO"  # 의료 오인 (약 복용 시작·중단 권유, 효과 주장)
    AD = "AD"  # 광고·판매
    PRIVACY = "PRIVACY"  # 개인정보 노출
    ABUSE = "ABUSE"  # 욕설·혐오
    ETC = "ETC"


class CommunityPost(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="post_id")
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="community_posts", source_field="user_id", on_delete=fields.CASCADE
    )
    topic = fields.CharEnumField(enum_type=CommunityTopic)
    title = fields.CharField(max_length=40, null=True)  # 제목 칸이 생기기 전 글은 NULL
    content = fields.TextField()
    is_hidden = fields.BooleanField(default=False)  # 신고 누적 임시 숨김 (관리자 확인 전)
    is_deleted = fields.BooleanField(default=False)  # 남의 댓글이 달린 글을 지우면 "삭제된 글"로 남긴다
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "community_posts"
        indexes = (("topic", "created_at"),)


class CommunityComment(models.Model):
    id = fields.BigIntField(primary_key=True, source_field="comment_id")
    post: fields.ForeignKeyRelation[CommunityPost] = fields.ForeignKeyField(
        "models.CommunityPost", related_name="comments", source_field="post_id", on_delete=fields.CASCADE
    )
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="community_comments", source_field="user_id", on_delete=fields.CASCADE
    )
    content = fields.CharField(max_length=500)
    is_hidden = fields.BooleanField(default=False)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "community_comments"


class CommunityLike(models.Model):
    """공감. ERD 복합 PK (post_id, user_id)는 대리 키 id + 고유 제약."""

    id = fields.BigIntField(primary_key=True)
    post: fields.ForeignKeyRelation[CommunityPost] = fields.ForeignKeyField(
        "models.CommunityPost", related_name="likes", source_field="post_id", on_delete=fields.CASCADE
    )
    user: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="community_likes", source_field="user_id", on_delete=fields.CASCADE
    )
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "community_likes"
        unique_together = (("post_id", "user_id"),)


class CommunityReport(models.Model):
    """글 또는 댓글 하나를 가리키는 신고. 처리(숨김 유지·복구·이용 제한)는 관리자 기능(4.12)에서 한다."""

    id = fields.BigIntField(primary_key=True, source_field="report_id")
    reporter: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="community_reports", source_field="reporter_id", on_delete=fields.CASCADE
    )
    post: fields.ForeignKeyNullableRelation[CommunityPost] = fields.ForeignKeyField(
        "models.CommunityPost", related_name="reports", source_field="post_id", null=True, on_delete=fields.CASCADE
    )
    comment: fields.ForeignKeyNullableRelation[CommunityComment] = fields.ForeignKeyField(
        "models.CommunityComment",
        related_name="reports",
        source_field="comment_id",
        null=True,
        on_delete=fields.CASCADE,
    )
    reason = fields.CharEnumField(enum_type=ReportReason)
    created_at = fields.DatetimeField(auto_now_add=True)
    resolved_at = fields.DatetimeField(null=True)

    class Meta:
        table = "community_reports"
        unique_together = (("reporter_id", "post_id"), ("reporter_id", "comment_id"))


class UserBlock(models.Model):
    """차단하면 서로의 글·댓글이 보이지 않는다 (REQ-COMM-004)."""

    id = fields.BigIntField(primary_key=True, source_field="block_id")
    blocker: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="blocks_made", source_field="blocker_id", on_delete=fields.CASCADE
    )
    blocked: fields.ForeignKeyRelation[User] = fields.ForeignKeyField(
        "models.User", related_name="blocks_received", source_field="blocked_id", on_delete=fields.CASCADE
    )
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta:
        table = "user_blocks"
        unique_together = (("blocker_id", "blocked_id"),)
