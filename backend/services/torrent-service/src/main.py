import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from infrastructure.db.database import engine, Base
from src.api.routes.torrent import router as torrent_router
from src.api.routes.stream import router as stream_router
from src.services.torrent_service import cleanup_stale_movies

CLEANUP_INTERVAL_SECONDS = 24 * 60 * 60  # once a day


async def _cleanup_loop():
	while True:
		try:
			await cleanup_stale_movies()
		except Exception as exc:
			print(f"cleanup loop: failed - {exc}")
		await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
	async with engine.begin() as conn:
		await conn.execute(text("CREATE SCHEMA IF NOT EXISTS torrent"))
		await conn.run_sync(Base.metadata.create_all)
	print("Database schema created (or already exists).")

	cleanup_task = asyncio.create_task(_cleanup_loop())

	yield

	cleanup_task.cancel()
	await engine.dispose()


app = FastAPI(
	title="Torrent Service",
	description="A microservice for downloading and streaming movies",
	version="1.0.0",
	lifespan=lifespan,
)

app.include_router(torrent_router, prefix="/api/v1", tags=["torrent"])
app.include_router(stream_router, prefix="/api/v1")
