"""PostgreSQL counters shared by authentication features."""
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request
from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.config import settings
from src.core.infra.database import get_db
from src.core.shared.tokens import hash_token
from src.models.two_factor.two_factor_operation import AuthenticationThrottle


async def quota(session, identity, limit, *, charge=True, window_seconds=None):
    """Atomic shared counters. Callers explicitly commit attempts on authentication failure."""
    key = hash_token(identity)
    at = datetime.now(timezone.utc)
    if charge:
        stmt = insert(AuthenticationThrottle).values(key=key, count=1,
            expires_at=at + timedelta(seconds=settings.TWO_FACTOR_WINDOW_SECONDS if window_seconds is None else window_seconds))
        stmt = stmt.on_conflict_do_update(index_elements=[AuthenticationThrottle.key], set_={
            "count": case((AuthenticationThrottle.expires_at <= at, 1), else_=AuthenticationThrottle.count + 1),
            "expires_at": case((AuthenticationThrottle.expires_at <= at, stmt.excluded.expires_at), else_=AuthenticationThrottle.expires_at),
        }).returning(AuthenticationThrottle.count, AuthenticationThrottle.expires_at)
        row = (await session.execute(stmt)).one()
    else:
        row = (await session.execute(select(AuthenticationThrottle.count, AuthenticationThrottle.expires_at)
                .where(AuthenticationThrottle.key == key))).first()
    if row is None:
        return
    expiry = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expiry > at and (row.count > limit if charge else row.count >= limit):
        raise HTTPException(429, "Too many verification attempts. Try again later.",
            headers={"Retry-After": str(max(1, int((expiry - at).total_seconds())))})


async def source_limit(request: Request, session: AsyncSession = Depends(get_db)):
    # Do not parse arbitrary forwarded headers; proxy trust belongs to the ASGI server.
    address = request.client.host if request.client else "unknown"
    await quota(session, "source:" + address, settings.TWO_FACTOR_SOURCE_LIMIT)
    # Runs before account dependencies: persist malformed and unsuccessful requests too.
    await session.commit()


