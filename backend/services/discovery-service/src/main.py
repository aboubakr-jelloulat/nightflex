from fastapi import FastAPI
from src.api.routes.movies import router as movies_router

app = FastAPI(
    title="Movie Discovery Service",
    description="Discover movies from TMDB",
    version="1.0.0"
)

# Include routes
app.include_router(movies_router, prefix="/api/v1")

