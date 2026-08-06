from fastapi import FastAPI
from src.api.routes.torrent import router as torrent_router

app = FastAPI(
    title="Torrent Service",
    description="A microservice for downloading and streaming movies",
    version="1.0.0"
)


app.include_router(torrent_router, prefix="/api/v1", tags=["torrent"])
