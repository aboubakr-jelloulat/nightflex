from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from infrastructure.db.database import engine, Base
from src.api.routes.torrent import router as torrent_router
from src.api.routes.stream import router as stream_router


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
