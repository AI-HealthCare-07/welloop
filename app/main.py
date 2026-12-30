from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

from app.apis.v1 import v1_routers
from app.core import config
from app.core.config import Env
from app.core.db.databases import initialize_tortoise
from app.core.errors import register_error_handlers
from app.services.draft_retention import draft_retention_lifespan

# 운영(prod)에서는 API 문서(/api/docs·/api/redoc·/api/openapi.json)를 열지 않아요. API 구조가 밖에 드러나지 않게요.
_docs_on = config.ENV != Env.PROD
app = FastAPI(
    default_response_class=ORJSONResponse,
    docs_url="/api/docs" if _docs_on else None,
    redoc_url="/api/redoc" if _docs_on else None,
    openapi_url="/api/openapi.json" if _docs_on else None,
    lifespan=draft_retention_lifespan,
)
initialize_tortoise(app)
register_error_handlers(app)

app.include_router(v1_routers)
