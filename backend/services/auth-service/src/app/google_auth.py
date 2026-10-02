"""Google protocol operations. Never retain provider access/refresh tokens."""
import asyncio
import base64
import hashlib
import hmac
from functools import partial
from urllib.parse import urlencode, urlsplit

import httpx
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from pydantic import EmailStr, TypeAdapter

from src.core.config import settings
from src.core.security import hash_token

CALLBACK_PATH = "/api/v1/auth/google/callback"
AUTHORIZATION_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FLOW_TTL_SECONDS = 600


def frontend_origin() -> str:
    url = urlsplit(settings.FRONTEND_URL)
    local = url.hostname in {"localhost", "127.0.0.1", "[::1]", "::1"}
    if (
        not url.netloc or url.username or url.password or url.query or url.fragment
        or url.path not in {"", "/"}
        or (url.scheme != "https" and not (url.scheme == "http" and local))
    ):
        raise ValueError("Invalid frontend origin")
    return f"{url.scheme}://{url.netloc}"


def configured() -> bool:
    try:
        return bool(
            settings.GOOGLE_CLIENT_ID.strip() and settings.GOOGLE_CLIENT_SECRET.strip()
            and settings.GOOGLE_REDIRECT_URI == frontend_origin() + CALLBACK_PATH
        )
    except ValueError:
        return False


def authorization_url(state: str, nonce: str, verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return AUTHORIZATION_URL + "?" + urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "prompt": "select_account",
    })


def csrf_token(browser_token: str) -> str:
    return hmac.new(settings.JWT_SECRET_KEY.encode(), ("google-csrf:" + browser_token).encode(), hashlib.sha256).hexdigest()


def _verify_id_token(token: str) -> dict:
    # Run Google's signature/audience/issuer/expiry verification off the event loop.
    request = partial(GoogleRequest(), timeout=10)
    return id_token.verify_oauth2_token(token, request, settings.GOOGLE_CLIENT_ID)


async def exchange_identity(code: str, verifier: str, nonce_hash: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(TOKEN_URL, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        })
        response.raise_for_status()
        data = response.json()
        token = data.get("id_token") if isinstance(data, dict) else None
    if not isinstance(token, str):
        raise ValueError("Missing ID token")
    claims = await asyncio.to_thread(_verify_id_token, token)
    nonce = claims.get("nonce")
    sub = claims.get("sub")
    if not isinstance(nonce, str) or not hmac.compare_digest(hash_token(nonce), nonce_hash):
        raise ValueError("Invalid nonce")
    if not isinstance(sub, str) or not 1 <= len(sub) <= 255:
        raise ValueError("Missing subject")
    if claims.get("azp", settings.GOOGLE_CLIENT_ID) != settings.GOOGLE_CLIENT_ID:
        raise ValueError("Invalid authorized party")
    if claims.get("email_verified") is not True:
        raise ValueError("Email not verified")
    email = str(TypeAdapter(EmailStr).validate_python(claims.get("email")))
    if len(email) > 255:
        raise ValueError("Email too long")

    def name(key: str) -> str:
        value = claims.get(key)
        if not isinstance(value, str):
            return ""
        return "".join(c for c in value if ord(c) >= 32 and ord(c) != 127).strip()[:50]

    return {"google_sub": sub, "email": email, "first_name": name("given_name"), "last_name": name("family_name")}
