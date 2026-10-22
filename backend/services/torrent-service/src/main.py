from contextlib import asynccontextmanager
import asyncio
import os
import tempfile

from contextlib import asynccontextmanage

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from infrastructure.db.database import engine, Base
from src.api.routes.torrent import router as torrent_router
from src.api.routes.stream import router as stream_router
from src.core.config import DOWNLOAD_PATH
from src.monitoring import install_monitoring

@asynccontextmanager
async def lifespan(app: FastAPI):
	async with engine.begin() as conn:
		await conn.execute(text("CREATE SCHEMA IF NOT EXISTS torrent"))
		await conn.run_sync(Base.metadata.create_all)
	print("Database schema created (or already exists).")

	yield

	await engine.dispose()


app = FastAPI(
	title="Torrent Service",
	description="A microservice for downloading and streaming movies",
	version="1.0.0",
	lifespan=lifespan,
)

app.include_router(torrent_router, prefix="/api/v1", tags=["torrent"])
app.include_router(stream_router, prefix="/api/v1")

def check_download_storage():
    # Use the same directory and Unix user as actual movie downloads.
    with tempfile.TemporaryFile(prefix=".readiness-", dir=DOWNLOAD_PATH) as probe:
        probe.write(b"ready")
        probe.flush()
        os.fsync(probe.fileno())

async def check_dependencies():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await asyncio.to_thread(check_download_storage)@app.get("/livez", include_in_schema=False)
async def livez():
    return {"status": "alive"}
@app.get("/readyz", include_in_schema=False)
async def readyz():
    try:
        await asyncio.wait_for(check_dependencies(), timeout=3.0)
    except Exception:
        return JSONResponse(status_code3, content={"status": "not_ready"})
    return {"status": "ready"}


install_monitoring(app)