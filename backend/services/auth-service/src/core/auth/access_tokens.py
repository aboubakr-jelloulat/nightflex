from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt

from src.core.config import settings


STREAM_TOKEN_AUDIENCE = f"{settings.JWT_AUDIENCE}:stream"
_REQUIRED_CLAIMS = ["sub", "exp", "iat", "iss", "aud", "jti", "ver", "amr", "auth_time", "sid"]


def _create_token(
    subject: str,
    expires_minutes: int,
    *,
    audience: str,
    extra_claims: dict | None = None,
    absolute_expiry: datetime | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=expires_minutes)
    if absolute_expiry is not None:
        expire = min(expire, absolute_expiry.replace(tzinfo=timezone.utc))
    payload = {
        "sub": subject,
        "jti": str(uuid4()),
        "iss": settings.JWT_ISSUER,
        "aud": audience,
        "iat": now,
        "exp": expire,
    }
    if extra_claims:
        if payload.keys() & extra_claims.keys():
            raise ValueError("Extra claims cannot override reserved access-token claims")
        payload.update(extra_claims)
    validate_session_claims(payload)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(
    subject: str,
    expires_minutes: int | None = None,
    *,
    extra_claims: dict | None = None,
    absolute_expiry: datetime | None = None
) -> str:
    return _create_token(
        subject,
        settings.ACCESS_TOKEN_EXPIRE_MINUTES if expires_minutes is None else expires_minutes,
        audience=settings.JWT_AUDIENCE,
        extra_claims=extra_claims,
        absolute_expiry=absolute_expiry,
    )


def create_stream_token(claims: dict) -> str:
    """Create a stream-only token that cannot authenticate normal API calls."""
    return _create_token(
        claims["sub"],
        settings.STREAM_TOKEN_EXPIRE_MINUTES,
        audience=STREAM_TOKEN_AUDIENCE,
        extra_claims={
            "ver": claims["ver"],
            "amr": claims["amr"],
            "auth_time": claims["auth_time"],
            "sid": claims["sid"],
            "purpose": "stream",
        },
    )


AUTHENTICATION_METHODS = frozenset(
    {"pwd", "oauth:google", "oauth:facebook", "oauth:42", "email_code", "email_verification", "2fa_setup"}
)


def validate_session_claims(claims: dict) -> None:
    methods = claims.get("amr")
    if (
        type(claims.get("ver")) is not int
        or claims["ver"] < 0
        or not isinstance(methods, list)
        or not methods
        or any(not isinstance(method, str) or method not in AUTHENTICATION_METHODS for method in methods)
        or not {"pwd", "oauth:google", "oauth:facebook", "oauth:42"}.intersection(methods)
        or type(claims.get("auth_time")) is not int
        or claims["auth_time"] <= 0
    ):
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
        options={"require": _REQUIRED_CLAIMS},
    )
    validate_session_claims(claims)
    return claims


def decode_stream_token(token: str) -> dict:
    claims = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=STREAM_TOKEN_AUDIENCE,
        options={"require": [*_REQUIRED_CLAIMS, "purpose"]},
    )
    validate_session_claims(claims)
    if claims.get("purpose") != "stream":
        raise jwt.InvalidTokenError("Invalid stream token purpose")
    return claims


def current_authentication(user, claims: dict) -> bool:
    return claims["ver"] == user.auth_version and (
        not user.is_2fa_enabled or bool({"email_code", "2fa_setup"}.intersection(claims["amr"]))
    )
