"""Server-only encryption for Google revocation credentials."""
from cryptography.fernet import Fernet
from fastapi import HTTPException
from src.core.config import settings


def cipher():
    try:
        return Fernet(settings.GOOGLE_TOKEN_ENCRYPTION_KEY.encode())
    except (ValueError, TypeError):
        raise HTTPException(503, "Google connection storage is unavailable. Please try again later.") from None


def encrypt(token: str) -> str:
    return cipher().encrypt(token.encode()).decode()


def decrypt(value: str) -> str:
    return cipher().decrypt(value.encode()).decode()
