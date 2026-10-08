from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
import logging

from src.routes import auth, oauth, account_deletion, health, internal, profile, users, two_factor
from src.core.oauth_logging import RedactOAuthCallback, RedactOAuthHTTP

app = FastAPI(title="auth-service")


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Pydantic errors can echo credentials through the default "input" field.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]} for error in exc.errors()]})


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    body = {"detail": exc.detail}
    if request.url.path.startswith("/api/v1/auth/2fa/"):
        body["code"] = {400: "verification_failed", 401: "authentication_required", 403: "request_rejected",
            409: "invalid_state", 429: "rate_limited", 503: "temporarily_unavailable"}.get(exc.status_code, "request_failed")
    return JSONResponse(status_code=exc.status_code, content=body, headers=exc.headers)
logging.getLogger("uvicorn.access").addFilter(RedactOAuthCallback())
logging.getLogger("httpx").addFilter(RedactOAuthHTTP())


@app.middleware("http")
async def private_oauth_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/v1/auth/", "/api/v1/profile")):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/")
async def root() -> dict:
    return {"status": "ok", "service": "auth-service"}


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(two_factor.router)
app.include_router(oauth.router)
app.include_router(account_deletion.router)
app.include_router(internal.router)
app.include_router(profile.router)
app.include_router(users.router)
