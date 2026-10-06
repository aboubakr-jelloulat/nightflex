from fastapi import FastAPI, Request, Response
from src.api.routes.history import router as history_router
from src.api.routes.comments import router as comments_router
from src.api.routes.saved_movie import router as saved_movie_router
app = FastAPI(
    title="Social Service",
    description="Manages social : comments and watch history.",
    version="1.0.0",
    debug=False,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > 32_768:
        return Response(status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


app.include_router(history_router, prefix="/api/v1")
app.include_router(comments_router, prefix="/api/v1")
app.include_router(saved_movie_router, prefix="/api/v1")
