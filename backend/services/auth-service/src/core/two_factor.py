"""TOTP interoperability and versioned, authenticated secret encryption."""
import json
import secrets
from datetime import datetime, timezone

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from src.core.config import settings


def now():
    return datetime.now(timezone.utc)


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def keys():
    try:
        data = json.loads(settings.TWO_FACTOR_KEYS)
        if not isinstance(data, dict) or not data:
            raise ValueError()
        result = {key: Fernet(value.encode()) for key, value in data.items() if key and ":" not in key}
        if len(result) != len(data) or settings.TWO_FACTOR_ACTIVE_KEY not in result:
            raise ValueError()
        return result
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(503, "Two-factor authentication is temporarily unavailable.") from None


def encrypt(secret):
    key = settings.TWO_FACTOR_ACTIVE_KEY
    return key + ":" + keys()[key].encrypt(secret.encode()).decode()


def decrypt(ciphertext):
    try:
        key, payload = ciphertext.split(":", 1)
        return keys()[key].decrypt(payload.encode()).decode()
    except (ValueError, KeyError, AttributeError, InvalidToken, UnicodeError):
        raise HTTPException(503, "Two-factor authentication is temporarily unavailable.") from None


def new_secret():
    return pyotp.random_base32(length=32)


def matching_step(secret, code, last_step=None, at=None):
    current = int((at or now()).timestamp()) // 30
    totp = pyotp.TOTP(secret, digits=6, interval=30)
    # A monotonic high-water mark also rejects older codes after accepting a future step.
    for step in (current, current - 1, current + 1):
        if (last_step is None or step > last_step) and secrets.compare_digest(totp.at(step * 30), code):
            return step
    return None


def provisioning_uri(secret, username):
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="Nightflex")
