import asyncio
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from src.api.routes.movies import internal_router, router as movies_router
from src.infrastructure.cache import cache as cache_backend
from src.infrastructure.cache.cache import init_redis, close_redis
from src.infrastructure.external_apis.http_client import close_http_client, init_http_client
from src.monitoring import install_monitoring

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_http_client()
    await init_redis()
    try:
        yield
    finally:
        await close_redis()
        await close_http_client()


app = FastAPI(
    title="Movie Discovery Service",
    description="Discover movies from TMDB and resolve approved torrent sources when playback starts.",
    version="1.0.0",
    lifespan=lifespan,
    debug=False,
    docs_url=None,# disable docs url for security reasons
    redoc_url=None, # disable redoc url for security reasons
    openapi_url=None, # disable openapi url for security reasons
)

app.include_router(movies_router, prefix="/api/v1")
app.include_router(internal_router)


@app.get("/livez", include_in_schema=False)
async def livez():
    return {"status": "alive"}
    
install_monitoring(app)
