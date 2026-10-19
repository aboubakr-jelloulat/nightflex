"""Transport committed sessions without exposing refresh credentials to JavaScript."""
from fastapi import HTTPException
from src.core.browser import browser_security as security
from src.core.shared.clock import now, utc
from src.core.browser.browser_security import allowed_origin

COOKIE = "nightflex_refresh_token"
PATH = "/api/v1/auth"


def check_origin(request):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid authentication request.")


def check_cookie_request(request):
    check_origin(request)
    if request.headers.get("x-nightflex-auth") != "1":
        raise HTTPException(403, "Invalid authentication request.")


def clear_cookie(response):
    response.delete_cookie(COOKIE, path=PATH, httponly=True,
                          secure=security.frontend_origin().startswith("https:"), samesite="lax")


def session_response(response, issued):
    response.set_cookie(COOKIE, issued.refresh_token, path=PATH, httponly=True,
                        secure=security.frontend_origin().startswith("https:"), samesite="lax",
                        max_age=max(0, int((utc(issued.absolute_expires_at) - now()).total_seconds())),
                        expires=utc(issued.absolute_expires_at))
    response.headers["Cache-Control"] = "no-store"
    return issued.public_response()
