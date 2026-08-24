from fastapi import FastAPI
from src.api.routes.history import router as history_router
from src.api.routes.comments import router as comments_router
from src.database_health import router as health_router

app = FastAPI(
    title="Social Service",
    description="Manages social : comments and watch history.",
    version="1.0.0"
)


app.include_router(history_router)
app.include_router(comments_router)
app.include_router(health_router)
