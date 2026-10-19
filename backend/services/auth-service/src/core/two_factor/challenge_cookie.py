"""Browser binding for shared login challenges.

Only challenge creation writes this cookie. Older completion/cancellation responses
must never clear a binding installed by a newer login.
"""
import hmac
from fastapi import HTTPException
from src.core.browser import browser_security as security
from src.core.config import settings
from src.core.browser.browser_security import allowed_origin

COOKIE = "nightflex_2fa_flow"
PATH = "/api/v1/auth/2fa"


def csrf(browser):
    return security.csrf_token("two-factor", browser)


def set_browser(response, browser):
    response.set_cookie(COOKIE, browser, max_age=max(settings.TWO_FACTOR_TTL_SECONDS, settings.EMAIL_CHALLENGE_TTL_SECONDS), path=PATH,
                        httponly=True, secure=security.frontend_origin().startswith("https:"), samesite="lax")


def verify_browser(request):
    browser = request.cookies.get(COOKIE, "")
    supplied = request.headers.get("x-2fa-csrf", "")
    if (not allowed_origin(request) or not 32 <= len(browser) <= 128 or not supplied.isascii()
            or not hmac.compare_digest(csrf(browser), supplied)):
        raise HTTPException(403, "Invalid sign-in request.")
    return browser
