"""42 authorization-code exchange; provider credentials never leave the backend."""
import hashlib
import hmac
from urllib.parse import urlencode, urlsplit

import httpx
from pydantic import EmailStr, TypeAdapter

from src.app.google_auth import frontend_origin
from src.core.config import settings

CALLBACK_PATH = "/api/v1/auth/42/callback"
AUTHORIZATION_URL = "https://api.intra.42.fr/oauth/authorize"
TOKEN_URL = "https://api.intra.42.fr/oauth/token"
PROFILE_URL = "https://api.intra.42.fr/v2/me"
FLOW_TTL_SECONDS = 600


def configured() -> bool:
    try:
        return bool(settings.INTRA42_CLIENT_ID.strip() and settings.INTRA42_CLIENT_SECRET.strip()
                    and settings.INTRA42_REDIRECT_URI == frontend_origin() + CALLBACK_PATH)
    except ValueError:
        return False


def allowed_request_origin(origin: str | None) -> bool:
    if origin == frontend_origin():
        return True
    proxy = settings.INTRA42_PROXY_ORIGIN
    if not proxy or origin != proxy:
        return False
    # Explicit local tunnel compatibility only; never accept arbitrary origins.
    try:
        url = urlsplit(proxy)
        return (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
                and url.port is not None and not url.username and not url.password
                and not url.path and not url.query and not url.fragment)
    except ValueError:
        return False


def authorization_url(state: str) -> str:
    return AUTHORIZATION_URL + "?" + urlencode({
        "client_id": settings.INTRA42_CLIENT_ID,
        "redirect_uri": settings.INTRA42_REDIRECT_URI,
        "response_type": "code", "scope": "public", "state": state,
    })


def csrf_token(browser_token: str) -> str:
    return hmac.new(settings.JWT_SECRET_KEY.encode(), ("42-csrf:" + browser_token).encode(), hashlib.sha256).hexdigest()


def allowed_picture_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.hostname == "cdn.intra.42.fr"
                and not url.username and not url.password and url.port in (None, 443)):
            return value
    except ValueError:
        pass
    return None


def normalize_identity(data: object) -> dict:
    if not isinstance(data, dict) or type(data.get("id")) is not int or data["id"] <= 0:
        raise ValueError("Missing 42 identity")
    subject = str(data["id"])
    login = data.get("login")
    if len(subject) > 255 or not isinstance(login, str) or not 1 <= len(login.strip()) <= 255:
        raise ValueError("Invalid 42 identity")
    email = str(TypeAdapter(EmailStr).validate_python(data.get("email")))
    if len(email) > 255:
        raise ValueError("Email too long")
    def name(key):
        value = data.get(key)
        return "".join(c for c in value if ord(c) >= 32 and ord(c) != 127).strip()[:50] if isinstance(value, str) else ""
    image = data.get("image")
    image = image if isinstance(image, dict) else {}
    versions = image.get("versions")
    versions = versions if isinstance(versions, dict) else {}
    return {"subject": subject, "login": login.strip(), "email": email,
            "first_name": name("first_name"), "last_name": name("last_name"),
            "picture_url": allowed_picture_url(versions.get("medium")) or allowed_picture_url(image.get("link"))}


async def exchange_identity(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
        response = await client.post(TOKEN_URL, data={
            "code": code, "client_id": settings.INTRA42_CLIENT_ID,
            "client_secret": settings.INTRA42_CLIENT_SECRET,
            "redirect_uri": settings.INTRA42_REDIRECT_URI, "grant_type": "authorization_code",
        })
        response.raise_for_status()
        data = response.json()
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not 1 <= len(token) <= 8192 or not token.isascii() or any(c.isspace() or ord(c) < 32 for c in token):
            raise ValueError("Missing or invalid 42 access token")
        response = await client.get(PROFILE_URL, headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        # No provider access or refresh tokens are persisted or returned.
        return normalize_identity(response.json())
