"""Browser binding for shared login challenges."""
import hmac
from fastapi import HTTPException
from src.app.oauth import security
from src.core.config import settings

COOKIE = "nightflex_2fa_flow"
PATH = "/api/v1/auth/2fa"


def csrf(browser):
    return security.csrf_token("two-factor", browser)


def allowed_origin(request):
    return any(security.allowed_request_origin(request.headers.get("origin"), proxy) for proxy in (
        "", settings.GOOGLE_PROXY_ORIGIN, settings.FACEBOOK_PROXY_ORIGIN, settings.INTRA42_PROXY_ORIGIN))


def set_browser(response, browser):
    response.set_cookie(COOKIE, browser, max_age=max(settings.TWO_FACTOR_TTL_SECONDS, settings.EMAIL_CHALLENGE_TTL_SECONDS), path=PATH,
                        httponly=True, secure=security.frontend_origin().startswith("https:"), samesite="lax")


def clear_browser(response):
    response.delete_cookie(COOKIE, path=PATH, httponly=True,
                          secure=security.frontend_origin().startswith("https:"), samesite="lax")


def verify_browser(request):
    browser = request.cookies.get(COOKIE, "")
    supplied = request.headers.get("x-2fa-csrf", "")
    if (not allowed_origin(request) or not 32 <= len(browser) <= 128 or not supplied.isascii()
            or not hmac.compare_digest(csrf(browser), supplied)):
        raise HTTPException(403, "Invalid sign-in request.")
    return browser
