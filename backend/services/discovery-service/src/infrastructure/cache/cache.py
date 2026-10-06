import json
import logging
from functools import wraps
from typing import Optional

from redis.asyncio import Redis

from src.infrastructure.cache.conf import RedisConfig as conf

"""Without a connection pool :
  every time your app talks to Redis  it creates a brand new connection.
  That's like calling your friend hanging up then calling again for every sentence you want to say. Each call takes time to connect.

With a connection pool :
  your app creates a few connections once, keeps them open
  and reuses them for all requests. Like having a direct phone line that stays open.
"""


logger = logging.getLogger(__name__)

redis: Optional[Redis] = None


async def init_redis() -> None:
    """Initialize Redis connection at app startup."""
    global redis
    password = conf.get_redis_password()
    if not password:
        return
    try:
        redis = Redis(
            host=conf.redis_host,
            port=conf.redis_port,
            db=conf.redis_db,
            password=password,
            decode_responses=True,
            max_connections=10, # creates the pool with 10 connections.
            socket_connect_timeout=5, # if Redis is down it tries for 5 seconds then fails
            socket_timeout=5 # How long to wait when READING/WRITING data
        )
        await redis.ping()
        logger.info("Redis connected successfully")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        redis = None


async def close_redis() -> None:
    """Close Redis connection at app shutdown."""
    global redis
    if redis:
        await redis.aclose(close_connection_pool=True)
        redis = None


async def get_cache(key: str) -> Optional[str]:
    if not redis:
        return None
    return await redis.get(key)


async def set_cache(key: str, value: str, ttl: int) -> None:
    if not redis:
        return
    await redis.set(key, value, ex=ttl)


async def delete_cache(key: str) -> int:
    if not redis:
        return 0
    return await redis.delete(key)

def cache(ttl: int, key_prefix: str):
    """Cache an async function's JSON result in Redis."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = f"{key_prefix}:{args[1:]}:{sorted(kwargs.items())}"

            cached = await get_cache(key)
            if cached is not None:
                return json.loads(cached)

            result = await func(*args, **kwargs)
            await set_cache(key, json.dumps(result, default=str), ttl)
            return result

        return wrapper
    return decorator
