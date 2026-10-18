"""Keyed code digests shared by purpose-separated email verification flows."""
import base64
import hashlib
import hmac
import json
from fastapi import HTTPException
from src.core.config import settings
from src.core.two_factor.crypto import keys


def digest(context: list, key_id=None):
    keys()
    key_id = key_id or settings.TWO_FACTOR_ACTIVE_KEY
    try:
        raw = base64.urlsafe_b64decode(json.loads(settings.TWO_FACTOR_KEYS)[key_id])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(503, "Email verification is temporarily unavailable.") from None
    key = hmac.digest(raw, b"nightflex/email-code/v1", "sha256")
    message = json.dumps(context, separators=(",", ":"))
    return key_id + ":" + hmac.new(key, message.encode(), hashlib.sha256).hexdigest()
