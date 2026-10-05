"""One-time OAuth profile defaults; Google remains the default caller."""
import asyncio
import re
import secrets
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.avatar import MAX_AVATAR_BYTES, process_avatar
from src.models.user import User


def username_base(email: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "", email.split("@", 1)[0])
    if not value or not value[0].isascii() or not value[0].isalpha():
        value = "user" + value
    if len(value) < 3:
        value += "user"
    return value[:50]


async def create_user(session: AsyncSession, *, email: str, first_name: str,
                      last_name: str, avatar: bytes | None, password_hash: str,
                      username_seed: str | None = None, is_verified: bool = True) -> User:
    base = username_base(username_seed if username_seed is not None else email)
    for attempt in range(10):
        suffix = "" if attempt == 0 else str(secrets.randbelow(900000) + 100000)
        username = base[:50-len(suffix)] + suffix
        user = User(username=username, email=email, first_name=first_name, last_name=last_name,
                    password_hash=password_hash, is_verified=is_verified, avatar_data=avatar,
                    avatar_content_type="image/webp" if avatar else None)
        try:
            # A savepoint keeps the handoff lock and outer transaction on collision.
            async with session.begin_nested():
                session.add(user)
                await session.flush()
            return user
        except IntegrityError:
            # Retry only username collisions; email conflicts must never link accounts.
            if (await session.execute(select(User.id).where(User.email == email))).first():
                raise
            if not (await session.execute(select(User.id).where(User.username == username))).first():
                raise
    raise ValueError("Could not allocate a unique username. Please try again.")


def allowed_picture_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if (url.scheme == "https" and host.endswith(".googleusercontent.com")
                and not url.username and not url.password and url.port in (None, 443)):
            return value
    except ValueError:
        pass
    return None


async def import_avatar(picture_url: str | None, *, validate_url=allowed_picture_url) -> bytes | None:
    url = validate_url(picture_url)
    if url is None:
        return None
    try:
        # Provider-approved image hosts only; redirects cannot escape the allowlist.
        async with asyncio.timeout(5):
            async with httpx.AsyncClient(timeout=4, follow_redirects=False) as client:
                async with client.stream("GET", url) as response:
                    response.raise_for_status()
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_AVATAR_BYTES:
                            return None
                    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                    return await asyncio.to_thread(process_avatar, bytes(data), content_type)
    except (httpx.HTTPError, TimeoutError, ValueError):
        # Optional avatar failure never prevents registration.
        return None
