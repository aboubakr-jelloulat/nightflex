from fastapi import HTTPException
from datetime import timedelta
from src.core.browser import browser_security as security
from src.core.shared.clock import now, utc
from src.core.browser.browser_security import allowed_origin
from src.core.config import settings

COOKIE = "nightflex_refresh_token"
PATH = "/api/v1/auth"
HINT_COOKIE = "session_hint"
HINT_PATH = "/"
STREAM_COOKIE = "__Secure-nightflex-stream"
STREAM_PATH = "/api/v1/stream"


def check_origin(request):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid authentication request.")


def check_cookie_request(request):
    check_origin(request)
    if request.headers.get("x-nightflex-auth") != "1":
        raise HTTPException(403, "Invalid authentication request.")


def clear_cookie(response):
    secure = security.frontend_origin().startswith("https:")
    response.delete_cookie(
        COOKIE, path=PATH, httponly=True, secure=secure, samesite="lax"
    )
    response.delete_cookie(
        HINT_COOKIE, path=HINT_PATH, httponly=False, secure=secure, samesite="lax"
    )
    clear_stream_cookie(response)


def clear_stream_cookie(response):
    response.delete_cookie(
        STREAM_COOKIE, path=STREAM_PATH, httponly=True, secure=True, samesite="strict"
    )


def set_stream_cookie(response, token: str):
    expires = now() + timedelta(minutes=settings.STREAM_TOKEN_EXPIRE_MINUTES)
    response.set_cookie(
        STREAM_COOKIE,
        token,
        path=STREAM_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
        max_age=settings.STREAM_TOKEN_EXPIRE_MINUTES * 60,
        expires=expires,
    )
    response.headers["Cache-Control"] = "no-store"


def session_response(response, issued, *, preserve_stream: bool = False):
    if not preserve_stream:
        clear_stream_cookie(response)
    secure = security.frontend_origin().startswith("https:")
    expires = utc(issued.absolute_expires_at)
    max_age = max(0, int((expires - now()).total_seconds()))
    response.set_cookie(
        COOKIE,
        issued.refresh_token,
        path=PATH,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        expires=expires,
    )
    # Readable startup hint only; authentication always validates the refresh token.
    response.set_cookie(
        HINT_COOKIE,
        "1",
        path=HINT_PATH,
        httponly=False,
        secure=secure,
        samesite="lax",
        max_age=max_age,
        expires=expires,
    )
    response.headers["Cache-Control"] = "no-store"
    return issued.public_response()
