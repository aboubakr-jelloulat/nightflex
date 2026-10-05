"""Redis-backed rate limits for comment mutations.

The limit is keyed by the authenticated user identifier, never by a client
supplied IP address or payload field. Redis makes the limit consistent when
the social service is scaled to more than one process or container.
"""

from __future__ import annotations

import logging
import time
from uuid import UUID

from fastapi import HTTPException, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.infrastructure.config import db_settings


logger = logging.getLogger(__name__)

COMMENT_WINDOW_SECONDS = 60
COMMENT_CREATE_MAX_REQUESTS = 5
COMMENT_UPDATE_MAX_REQUESTS = 10

_COUNTER_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('TTL', KEYS[1])}
"""

_redis: Redis | None = None


async def init_comment_rate_limiter() -> None:
    """Connect at startup so comment writes are never silently unprotected."""
    global _redis

    _redis = Redis(
        host=db_settings.redis_host,
        port=db_settings.redis_port,
        db=db_settings.redis_db,
        password=db_settings.redis_password,
        decode_responses=True,
        max_connections=10,
        socket_connect_timeout=5,
        socket_timeout=5,
    )
    await _redis.ping()


async def close_comment_rate_limiter() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def enforce_comment_write_limit(user_id: UUID, action: str) -> None:
    """Raise 429 when an authenticated user exceeds a comment write limit."""
    if action == "create":
        maximum = COMMENT_CREATE_MAX_REQUESTS
    elif action == "update":
        maximum = COMMENT_UPDATE_MAX_REQUESTS
    else:
        raise ValueError("unsupported comment rate-limit action")

    if _redis is None:
        logger.error("comment rate limiter is not initialized")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Comment actions are temporarily unavailable.",
            headers={"Retry-After": str(COMMENT_WINDOW_SECONDS)},
        )

    bucket = int(time.time() // COMMENT_WINDOW_SECONDS)
    key = f"rate-limit:comments:{action}:{user_id}:{bucket}"
    try:
        result = await _redis.eval(_COUNTER_SCRIPT, 1, key, COMMENT_WINDOW_SECONDS)
        count, ttl = int(result[0]), int(result[1])
    except (RedisError, OSError, TypeError, ValueError, IndexError):
        # Do not expose infrastructure details to callers or logs that may be
        # broadly visible in hosted environments.
        logger.warning("comment rate limiter request failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Comment actions are temporarily unavailable.",
            headers={"Retry-After": str(COMMENT_WINDOW_SECONDS)},
        ) from None

    if count > maximum:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many comment actions. Please try again shortly.",
            headers={"Retry-After": str(max(ttl, 1))},
        )
