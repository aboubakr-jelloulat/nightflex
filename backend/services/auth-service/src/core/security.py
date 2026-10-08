from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

import hmac
import base64

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError

from src.core.config import settings

_password_hasher = PasswordHasher(
    time_cost=settings.ARGON2_TIME_COST,
    memory_cost=settings.ARGON2_MEMORY_COST,
    parallelism=settings.ARGON2_PARALLELISM,
    hash_len=settings.ARGON2_HASH_LEN,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(subject: str, expires_minutes: int | None = None, *, extra_claims: dict | None = None, absolute_expiry: datetime | None = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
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
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        options={"require": ["sub", "exp", "iat", "iss", "aud", "jti"]},
    )


def current_authentication(user, claims: dict) -> bool:
    methods = claims.get("amr", [])
    return (type(claims.get("ver", 0)) is int and claims.get("ver", 0) == user.auth_version
            and isinstance(methods, list) and all(isinstance(method, str) for method in methods)
            and (not user.is_2fa_enabled or bool({"otp", "email_code", "email_enrollment"}.intersection(methods))))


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
    expected = hmac.new(
        settings.JWT_SECRET_KEY.encode(),
        f"{user_id}:{expires_at}".encode(),
        sha256,
    ).digest()
    provided = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
    return hmac.compare_digest(expected, provided)
