from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, Response

from src.api.routes.movies import router as movies_router
from src.infrastructure.cache.cache import init_redis, close_redis
from src.infrastructure.external_apis.http_client import close_http_client, init_http_client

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
    description="Discover movies from TMDB & GET torrent links from YTS & The Pirate Bay.",
    version="1.0.0",
    lifespan=lifespan,
    debug=False,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Registers this function as a middleware that runs on every HTTP request
@app.middleware("http")
async def security_headers(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > 16_384: # reject requests larger than 16KB to prevent potential DoS attacks
        return Response(status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

app.include_router(movies_router, prefix="/api/v1")
