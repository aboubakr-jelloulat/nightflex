from fastapi import FastAPI
from src.api.routes.movies import router as movies_router

app = FastAPI(
    title="Movie Discovery Service",
    description="Discover movies from TMDB & GET torrent links from YTS & The Pirate Bay.",
    version="1.0.0"
)

app.include_router(movies_router, prefix="/api/v1")
