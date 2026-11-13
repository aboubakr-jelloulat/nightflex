from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
import logging
import asyncio
from contextlib import asynccontextmanager, suppress
from src.core.config import settings
from src.core.infra.maintenance import maintenance_loop

from src.routes.auth import auth, internal, register as registration
from src.routes import oauth
from src.routes.profile import delete_account as account_deletion, profile, users
from src.routes import health
from src.routes import two_factor
from src.core.log_redaction import RedactOAuthCallback, RedactOAuthHTTP
from src.monitoring import install_monitoring


@asynccontextmanager
async def lifespan(app):
    settings.validate_runtime()
    cleanup = asyncio.create_task(maintenance_loop(), name="auth-expiry-cleanup")
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup


app = FastAPI(title="auth-service", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]} for error in exc.errors()
            ]
        },
    )


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    body = {"detail": exc.detail}
    if request.url.path.startswith(("/api/v1/auth/google/", "/api/v1/auth/facebook/", "/api/v1/auth/42/")):
        body["code"] = {
            400: "invalid_input",
            403: "request_rejected",
            409: "restart_required",
            410: "attempt_expired",
            429: "rate_limited" if (exc.headers or {}).get("Retry-After") else "attempt_exhausted",
            503: "temporarily_unavailable",
        }.get(exc.status_code, "request_failed")
    if request.url.path.startswith(("/api/v1/auth/2fa/", "/api/v1/profile/email-change/", "/api/v1/profile/deletion/")):
        body["code"] = {
            400: "verification_failed",
            401: "authentication_required",
            403: "request_rejected",
            409: "invalid_state",
            410: "challenge_expired",
            408: "code_expired",
            429: "rate_limited" if (exc.headers or {}).get("Retry-After") else "attempt_exhausted",
            503: "temporarily_unavailable",
        }.get(exc.status_code, "request_failed")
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
app.include_router(registration.router)
app.include_router(auth.router)
app.include_router(two_factor.router)
app.include_router(oauth.router)
app.include_router(account_deletion.router)
app.include_router(internal.router)
app.include_router(profile.router)
app.include_router(users.router)

install_monitoring(app)
