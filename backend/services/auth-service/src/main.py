from fastapi import FastAPI
import logging

from src.routes import auth, oauth, account_deletion, health, internal, profile, users
from src.core.oauth_logging import RedactOAuthCallback, RedactOAuthHTTP

app = FastAPI(title="auth-service")
logging.getLogger("uvicorn.access").addFilter(RedactOAuthCallback())
logging.getLogger("httpx").addFilter(RedactOAuthHTTP())


@app.middleware("http")
async def private_oauth_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/v1/auth/google/", "/api/v1/auth/42/", "/api/v1/auth/facebook/", "/api/v1/profile/deletion")):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/")
async def root() -> dict:
    return {"status": "ok", "service": "auth-service"}


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(oauth.router)
app.include_router(account_deletion.router)
app.include_router(internal.router)
app.include_router(profile.router)
app.include_router(users.router)
