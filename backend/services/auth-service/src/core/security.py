from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

import hmac
import base64
import binascii
import re

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

from src.core.config import settings

_password_hasher = PasswordHasher(
    time_cost=settings.ARGON2_TIME_COST,
    memory_cost=settings.ARGON2_MEMORY_COST,
    parallelism=settings.ARGON2_PARALLELISM,
    hash_len=settings.ARGON2_HASH_LEN,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


# One process-local hash: unknown users perform the same expensive verification step.
DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(48))


def password_needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(subject: str, expires_minutes: int | None = None, *, extra_claims: dict | None = None, absolute_expiry: datetime | None = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES if expires_minutes is None else expires_minutes
    )
    if absolute_expiry is not None:
        expire = min(expire, absolute_expiry.replace(tzinfo=timezone.utc))
    payload = {
        "sub": subject,
        "jti": str(uuid4()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": expire,
    }
    if extra_claims:
        if payload.keys() & extra_claims.keys():
            raise ValueError("Extra claims cannot override reserved access-token claims")
        payload.update(extra_claims)
    validate_session_claims(payload)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


AUTHENTICATION_METHODS = frozenset({"pwd", "oauth:google", "oauth:facebook", "oauth:42",
                                    "otp", "email_code", "email_verification", "2fa_setup"})


def validate_session_claims(claims: dict) -> None:
    """One explicit contract for tokens issued and accepted by Nightflex."""
    methods = claims.get("amr")
    if (type(claims.get("ver")) is not int or claims["ver"] < 0
            or not isinstance(methods, list) or not methods
            or any(not isinstance(method, str) or method not in AUTHENTICATION_METHODS for method in methods)
            or not {"pwd", "oauth:google", "oauth:facebook", "oauth:42"}.intersection(methods)
            or type(claims.get("auth_time")) is not int or claims["auth_time"] <= 0):
        raise jwt.InvalidTokenError("Invalid authentication claims")
    issued_at = claims.get("iat")
    if isinstance(issued_at, datetime):
        issued_at = int(issued_at.timestamp())
    if type(issued_at) is not int or claims["auth_time"] > issued_at:
        raise jwt.InvalidTokenError("Invalid authentication time")
    try:
        if not isinstance(claims.get("sid"), str):
            raise ValueError()
        UUID(claims["sid"])
    except ValueError:
        raise jwt.InvalidTokenError("Invalid session identifier") from None


def decode_access_token(token: str) -> dict:
    claims = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        options={"require": ["sub", "exp", "iat", "iss", "aud", "jti", "ver", "amr", "auth_time", "sid"]},
    )
    validate_session_claims(claims)
    return claims


def current_authentication(user, claims: dict) -> bool:
    # Callers supply claims returned by decode_access_token.
    return (claims["ver"] == user.auth_version
            and (not user.is_2fa_enabled or bool({"otp", "email_code", "2fa_setup"}.intersection(claims["amr"]))))


def generate_opaque_token() -> str:
    return token_urlsafe(48)


def hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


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
