"""커뮤니티 게시판 API (요구사항 4.13 REQ-COMM-001~005, P2 제안 — API 명세서에는 아직 없음)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi import Response as EmptyResponse
from fastapi.responses import ORJSONResponse as Response

from app.dependencies.security import get_request_user
from app.dtos.community import (
    BlockListResponse,
    BlockRequest,
    BlockResponse,
    CommentCreateRequest,
    CommunityMeResponse,
    LikeResponse,
    NicknameRequest,
    PostCreateRequest,
    PostDetailResponse,
    PostListResponse,
    PostUpdateRequest,
    ReportRequest,
)
from app.models.community import CommunityTopic
from app.models.users import User
from app.services.community import CommunityService, PostSort, ensure_community_enabled

community_router = APIRouter(prefix="/community", tags=["community"], dependencies=[Depends(ensure_community_enabled)])

UserDep = Annotated[User, Depends(get_request_user)]
ServiceDep = Annotated[CommunityService, Depends(CommunityService)]
Id = Annotated[int, Path(ge=1)]


def _ok(model, code: int = status.HTTP_200_OK) -> Response:  # type: ignore[no-untyped-def]
    return Response(model.model_dump(mode="json"), status_code=code)


@community_router.get("/me", response_model=CommunityMeResponse)
async def get_community_me(user: UserDep, service: ServiceDep) -> Response:
    service.ensure_allowed(user)
    return _ok(CommunityMeResponse(nickname=user.nickname))


@community_router.put("/me/nickname", response_model=CommunityMeResponse)
async def put_nickname(data: NicknameRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(CommunityMeResponse(nickname=await service.set_nickname(user, data.nickname)))


@community_router.get("/posts", response_model=PostListResponse)
async def list_posts(
    user: UserDep,
    service: ServiceDep,
    topic: CommunityTopic | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 20,
    sort: PostSort = "latest",
    mine: bool = False,  # true면 내가 쓴 글만 (일기장 '내가 쓴 글', #253 리뷰)
) -> Response:
    return _ok(await service.list_posts(user, topic, page, size, sort, mine))


@community_router.post("/posts", response_model=PostDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_post(data: PostCreateRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.create_post(user, data), status.HTTP_201_CREATED)


@community_router.get("/posts/{post_id}", response_model=PostDetailResponse)
async def get_post(post_id: Id, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.get_post(user, post_id))


@community_router.patch("/posts/{post_id}", response_model=PostDetailResponse)
async def update_post(post_id: Id, data: PostUpdateRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.update_post(user, post_id, data))


@community_router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: Id, user: UserDep, service: ServiceDep) -> EmptyResponse:
    await service.delete_post(user, post_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


@community_router.put("/posts/{post_id}/like", response_model=LikeResponse)
async def like_post(post_id: Id, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.set_like(user, post_id, True))


@community_router.delete("/posts/{post_id}/like", response_model=LikeResponse)
async def unlike_post(post_id: Id, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.set_like(user, post_id, False))


@community_router.post(
    "/posts/{post_id}/comments", response_model=PostDetailResponse, status_code=status.HTTP_201_CREATED
)
async def create_comment(post_id: Id, data: CommentCreateRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.create_comment(user, post_id, data), status.HTTP_201_CREATED)


@community_router.patch("/comments/{comment_id}", response_model=PostDetailResponse)
async def update_comment(comment_id: Id, data: CommentCreateRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.update_comment(user, comment_id, data))


@community_router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(comment_id: Id, user: UserDep, service: ServiceDep) -> EmptyResponse:
    await service.delete_comment(user, comment_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)


@community_router.post("/reports", status_code=status.HTTP_201_CREATED)
async def report(data: ReportRequest, user: UserDep, service: ServiceDep) -> Response:
    await service.report(user, data)
    return Response({"reported": True}, status_code=status.HTTP_201_CREATED)


@community_router.get("/blocks", response_model=BlockListResponse)
async def list_blocks(user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.list_blocks(user))


@community_router.post("/blocks", response_model=BlockResponse, status_code=status.HTTP_201_CREATED)
async def block(data: BlockRequest, user: UserDep, service: ServiceDep) -> Response:
    return _ok(await service.block(user, data), status.HTTP_201_CREATED)


@community_router.delete("/blocks/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unblock(block_id: Id, user: UserDep, service: ServiceDep) -> EmptyResponse:
    await service.unblock(user, block_id)
    return EmptyResponse(status_code=status.HTTP_204_NO_CONTENT)
