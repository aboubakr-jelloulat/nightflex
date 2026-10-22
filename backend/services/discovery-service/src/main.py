from contextlib import asynccontextmanager
from fastapi import FastAPI
from src.api.routes.movies import router as movies_router
from src.infrastructure.cache.cache import init_redis, close_redis


"""
    A context manager is a Python object that sets up something before a block of code runs, 
    and cleans it up afterward.
"""

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis()
    yield
    await close_redis()

app = FastAPI(
    title="Movie Discovery Service",
    description="Discover movies from TMDB & GET torrent links from YTS & The Pirate Bay.",
    version="1.0.0",
    lifespan=lifespan
)

app.include_router(movies_router, prefix="/api/v1")

@app.get("/livez", include_in_schema=False)
async def livez():
    return {"status": "alive"}
@app.get("/readyz", include_in_schema=False)
async def readyz():
    try:
        if cache_backend.redis is None:
            raise RuntimeError("Redis is not initialized")
        await asyncio.wait_for(cache_backend.redis.ping(), timeout=2.0)
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}
install_monitoring(app)