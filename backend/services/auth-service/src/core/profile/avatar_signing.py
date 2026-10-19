"""Signed URLs for serving stored profile avatars."""
import base64
import binascii
import hmac
import re
from hashlib import sha256

from src.core.config import settings

def sign_avatar_url(user_id: str, expires_at: int) -> str:
    payload = f"{user_id}:{expires_at}"
    digest = hmac.new(
        settings.JWT_SECRET_KEY.encode(), payload.encode(), sha256
    ).digest()
    signature = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return f"/api/v1/profile/avatar/{user_id}?sig={signature}&exp={expires_at}"


def verify_avatar_signature(user_id: str, expires_at: int, signature: str) -> bool:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", signature):
        return False
    try:
        provided = base64.b64decode(signature + "=", altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        return False
    if len(provided) != 32 or base64.urlsafe_b64encode(provided).decode().rstrip("=") != signature:
        return False
    expected = hmac.new(
        settings.JWT_SECRET_KEY.encode(),
        f"{user_id}:{expires_at}".encode(),
        sha256,
    ).digest()
    return hmac.compare_digest(expected, provided)
