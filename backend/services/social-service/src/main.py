from contextlib import asynccontextmanager

from fastapi import FastAPI
from src.api.routes.account_deletion import router as account_deletion_router
from src.api.routes.history import router as history_router
from src.api.routes.comments import router as comments_router
from src.api.routes.saved_movie import router as saved_movie_router
from src.infrastructure.comment_rate_limit import (
    close_comment_rate_limiter,
    init_comment_rate_limiter,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_comment_rate_limiter()
    try:
        yield
    finally:
        await close_comment_rate_limiter()

app = FastAPI(
    title="Social Service",
    description="Manages social : comments and watch history.",
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(history_router, prefix="/api/v1")
app.include_router(comments_router, prefix="/api/v1")
app.include_router(saved_movie_router, prefix="/api/v1")

app.include_router(account_deletion_router)
