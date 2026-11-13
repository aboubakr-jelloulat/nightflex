from fastapi import FastAPI
from src.api.routes.account_deletion import router as account_deletion_router
from src.api.routes.history import router as history_router
from src.api.routes.comments import router as comments_router
from src.api.routes.saved_movie import router as saved_movie_router
from src.monitoring import install_monitoring

app = FastAPI(
    title="Social Service",
    description="Manages comments and watch history and saved movies",
    version="1.0.0",
    debug=False,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)



app.include_router(history_router, prefix="/api/v1")
app.include_router(comments_router, prefix="/api/v1")
app.include_router(saved_movie_router, prefix="/api/v1")

app.include_router(account_deletion_router)


@app.get("/livez", include_in_schema=False)
async def livez():
    return {"status": "alive"}


install_monitoring(app)
