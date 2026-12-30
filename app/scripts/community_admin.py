"""커뮤니티 운영 스크립트 (관리자 화면 REQ-ADMIN·COMM-004 전까지 대신 쓰는 최소 도구).

서버에서 실행한다 (docs/ops/community_moderation.md):
    docker exec -it fastapi .venv/bin/python -m app.scripts.community_admin reports
    ... unhide post 12      # 숨김 해제 + 그 대상 신고를 처리됨으로
    ... delete comment 34   # 글·댓글 삭제 (신고 행은 함께 지워진다)
    ... seed-demo a@x.com b@x.com   # 시연용 글 넣기. 닉네임이 있는 계정만, 같은 제목은 다시 넣지 않는다
"""

import argparse
import asyncio
from datetime import datetime
from typing import Literal

from tortoise import Tortoise

from app.core import config
from app.core.db.databases import TORTOISE_ORM
from app.models.community import CommunityComment, CommunityPost, CommunityReport, CommunityTopic
from app.models.users import User

Kind = Literal["post", "comment"]

DEMO_POSTS: list[tuple[CommunityTopic, str, str]] = [
    (
        CommunityTopic.CHALLENGE_REVIEW,
        "걷기 5주째예요",
        "저녁 먹고 20분씩 걸었더니 이번 주는 처음으로 다 채웠어요. 비 오는 날은 집 운동으로 바꿔서 했어요.",
    ),
    (
        CommunityTopic.TIP,
        "등푸른 생선 쉽게 먹는 법",
        "고등어 통조림을 김치랑 같이 졸이면 비린내가 덜해요. 일주일에 두 번은 챙겨 먹게 되더라고요.",
    ),
    (
        CommunityTopic.SYMPTOM,
        "새벽에 자꾸 깨요",
        "요즘 새벽 3시쯤 덥고 깨는 날이 많아요. 다들 어떻게 지내시는지 궁금해요. 다음 진료 때 여쭤보려고요.",
    ),
    (
        CommunityTopic.FREE,
        "오늘 혈압 기록 남겼어요",
        "아침에 재는 걸 잊어서 저녁에 쟀어요. 그래도 2주 넘게 이어서 기록하니 뿌듯하네요.",
    ),
    (
        CommunityTopic.CHALLENGE_REVIEW,
        "식단 체크 후기",
        "국물 반만 먹기가 제일 어려웠는데, 건더기 위주로 먹으니 할 만했어요.",
    ),
]
DEMO_COMMENTS = ["저도 같이 해 볼게요!", "좋은 방법이네요, 감사해요.", "응원해요 :)"]


async def list_reports() -> list[dict[str, object]]:
    """처리 안 된 신고를 대상별로 묶는다."""
    rows = await CommunityReport.filter(resolved_at=None).order_by("created_at")
    grouped: dict[tuple[Kind, int], list[str]] = {}
    for r in rows:
        key: tuple[Kind, int] = ("post", r.post_id) if r.post_id else ("comment", r.comment_id)  # type: ignore[attr-defined]
        grouped.setdefault(key, []).append(r.reason.value)
    out: list[dict[str, object]] = []
    for (kind, target_id), reasons in grouped.items():
        model = CommunityPost if kind == "post" else CommunityComment
        target = await model.get_or_none(id=target_id)
        out.append(
            {
                "kind": kind,
                "id": target_id,
                "reports": len(reasons),
                "reasons": ",".join(sorted(set(reasons))),
                "hidden": bool(target and target.is_hidden),
                "content": (target.content[:60] if target else "(없음)"),
            }
        )
    return out


async def unhide(kind: Kind, target_id: int) -> bool:
    """숨김을 풀고 그 대상의 신고를 처리됨으로 둔다 (안 그러면 다음 신고 한 건에 바로 다시 숨겨진다)."""
    model = CommunityPost if kind == "post" else CommunityComment
    # update() 반환값은 MySQL에서 실제로 바뀐 행 수라, 이미 안 숨겨진 대상(신고 1~2건)이면 0이 된다
    if not await model.exists(id=target_id):
        return False
    await model.filter(id=target_id).update(is_hidden=False)
    await CommunityReport.filter(resolved_at=None, **{f"{kind}_id": target_id}).update(
        resolved_at=datetime.now(config.TIMEZONE)
    )
    return True


async def delete(kind: Kind, target_id: int) -> bool:
    model = CommunityPost if kind == "post" else CommunityComment
    return bool(await model.filter(id=target_id).delete())


async def seed_demo(emails: list[str]) -> list[str]:
    """시연용 글을 계정들에 돌아가며 넣고, 다른 계정이 댓글을 하나씩 단다. 결과 줄을 돌려준다."""
    users = []
    log = []
    for email in emails:
        u = await User.get_or_none(email=email)
        if not u or not u.nickname:
            log.append(f"건너뜀: {email} (계정이 없거나 닉네임이 없어요. 앱에서 닉네임을 먼저 정해 주세요)")
            continue
        users.append(u)
    if not users:
        return log
    for i, (topic, title, content) in enumerate(DEMO_POSTS):
        author = users[i % len(users)]
        if await CommunityPost.filter(user_id=author.id, title=title).exists():
            log.append(f"이미 있음: {title}")
            continue
        post = await CommunityPost.create(user=author, topic=topic, title=title, content=content)
        log.append(f"글 {post.id}: {title} ({author.nickname})")
        if len(users) > 1:
            commenter = users[(i + 1) % len(users)]
            await CommunityComment.create(post=post, user=commenter, content=DEMO_COMMENTS[i % len(DEMO_COMMENTS)])
    return log


async def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="community_admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("reports")
    for name in ("unhide", "delete"):
        sp = sub.add_parser(name)
        sp.add_argument("kind", choices=["post", "comment"])
        sp.add_argument("id", type=int)
    sp = sub.add_parser("seed-demo")
    sp.add_argument("emails", nargs="+")
    args = p.parse_args(argv)

    await Tortoise.init(config=TORTOISE_ORM)
    try:
        if args.cmd == "reports":
            rows = await list_reports()
            print("처리할 신고가 없어요." if not rows else "\n".join(str(r) for r in rows))
        elif args.cmd == "unhide":
            print("숨김 해제했어요." if await unhide(args.kind, args.id) else "대상을 찾지 못했어요.")
        elif args.cmd == "delete":
            print("지웠어요." if await delete(args.kind, args.id) else "대상을 찾지 못했어요.")
        else:
            print("\n".join(await seed_demo(args.emails)))
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    asyncio.run(main())
