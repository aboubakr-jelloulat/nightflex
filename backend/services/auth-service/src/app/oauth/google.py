"""Google identity verification and server-only revocation credentials."""
import asyncio
import base64
import hashlib
import hmac
from functools import partial
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request as GoogleRequest
from google.auth.exceptions import GoogleAuthError
from google.oauth2 import id_token

from src.app.oauth import profile
from src.app.oauth.base import Provider, Exchange
from src.app.oauth import google_credentials
from src.core.config import settings
from src.core.shared.tokens import hash_token

AUTHORIZATION_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def authorization_url(state: str, nonce: str, verifier: str, *, consent: bool = False, login_hint: str | None = None) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "select_account consent" if consent else "select_account",
    }
    if login_hint is not None:
        params["login_hint"] = login_hint
        params["prompt"] = "consent"
    return AUTHORIZATION_URL + "?" + urlencode(params)


def _verify_id_token(token: str) -> dict:
    # Run Google's signature/audience/issuer/expiry verification off the event loop.
    request = partial(GoogleRequest(), timeout=10)
    return id_token.verify_oauth2_token(token, request, settings.GOOGLE_CLIENT_ID)


async def exchange_identity(code: str, verifier: str, nonce_hash: str) -> Exchange:
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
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
    email = profile.email(claims.get("email"))
    # A verified external mailbox may have changed owners since Google checked it.
    hosted_domain = claims.get("hd")
    authoritative = email.rsplit("@", 1)[1] == "gmail.com" or (
        isinstance(hosted_domain, str) and bool(hosted_domain.strip())
        and hosted_domain == hosted_domain.strip() and "." in hosted_domain
        and not any(c.isspace() or c in "/:@" for c in hosted_domain))
    identity = {"subject": sub, "email": email, "email_verified": authoritative, "username_seed": email,
                "first_name": profile.name(claims.get("given_name")), "last_name": profile.name(claims.get("family_name")),
                "picture_url": profile.picture_url(claims.get("picture"), suffixes=(".googleusercontent.com",))}

    refresh_token = data.get("refresh_token")
    if isinstance(refresh_token, str) and 0 < len(refresh_token) <= 8192:
        # Returned only to backend callers after identity validation.
        return Exchange(identity, refresh_token)
    return Exchange(identity)


class Google(Provider):
    key = "google"
    label = "Google"
    setting_prefix = "GOOGLE"
    oidc = True
    retains_credential = True

    def prepare(self):
        google_credentials.cipher()

    def authorization_url(self, state, nonce, verifier, *, consent=False):
        return authorization_url(state, nonce, verifier, consent=consent)

    def consent_retry_url(self, state, nonce, verifier, subject):
        return authorization_url(state, nonce, verifier, consent=True, login_hint=subject)

    async def exchange(self, code, attempt):
        try:
            return await exchange_identity(code, attempt.code_verifier, attempt.nonce_hash)
        except GoogleAuthError as exc:
            raise ValueError("Google identity verification failed") from exc

    def allowed_picture_url(self, value):
        return profile.picture_url(value, suffixes=(".googleusercontent.com",))

    def stored_credential(self, link):
        return link.google_refresh_token if link else None

    def encrypt_credential(self, credential):
        return google_credentials.encrypt(credential) if credential else None

    def store_credential(self, link, credential):
        if credential:
            link.google_refresh_token = credential
