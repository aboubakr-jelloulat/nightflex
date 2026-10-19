"""Shared origin checks and purpose-bound browser CSRF digests."""
import hashlib
import hmac
from urllib.parse import urlsplit
from src.core.config import settings
from src.core.browser.origins import validate_frontend_origin

def frontend_origin() -> str:
    return validate_frontend_origin(settings.FRONTEND_URL, allow_http_loopback=settings.ENVIRONMENT != "production")


def allowed_request_origin(origin: str | None, proxy: str = "") -> bool:
    if origin == frontend_origin():
        return True
    if not proxy or origin != proxy:
        return False
    try:
        url = urlsplit(proxy)
        return (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
                and url.port is not None and not url.username and not url.password
                and not url.path and not url.query and not url.fragment)
    except ValueError:
        return False


def csrf_token(provider: str, browser_token: str) -> str:
    # Preserve existing Google/42 browser contracts and isolate each provider.
    return hmac.new(settings.JWT_SECRET_KEY.encode(),
                    (provider + "-csrf:" + browser_token).encode(), hashlib.sha256).hexdigest()


def allowed_origin(request) -> bool:
    return any(allowed_request_origin(request.headers.get("origin"), proxy) for proxy in (
        "", settings.GOOGLE_PROXY_ORIGIN, settings.FACEBOOK_PROXY_ORIGIN, settings.INTRA42_PROXY_ORIGIN))
