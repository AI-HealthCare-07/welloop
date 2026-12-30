from fastapi import APIRouter

from app.apis.v1.assessment_routers import assessment_router
from app.apis.v1.auth_routers import auth_router
from app.apis.v1.challenge_routers import challenge_router
from app.apis.v1.community_routers import community_router
from app.apis.v1.engagement_routers import engagement_router
from app.apis.v1.health_log_routers import health_log_router
from app.apis.v1.user_routers import user_router

v1_routers = APIRouter(prefix="/api/v1")
v1_routers.include_router(auth_router)
v1_routers.include_router(user_router)
v1_routers.include_router(assessment_router)
v1_routers.include_router(health_log_router)
v1_routers.include_router(challenge_router)
v1_routers.include_router(engagement_router)
v1_routers.include_router(community_router)
