import json
from functools import wraps
from redis.asyncio import Redis
from src.infrastructure.cache.conf import RedisConfig as conf
from typing import Optional

redis: Optional[Redis] = None


"""Without a connection pool :
  every time your app talks to Redis  it creates a brand new connection.
  That's like calling your friend hanging up then calling again for every sentence you want to say. Each call takes time to connect.

With a connection pool :
  your app creates a few connections once, keeps them open
  and reuses them for all requests. Like having a direct phone line that stays open.
"""

async def init_redis():
    """Initialize Redis connection at app startup"""
    global redis
    try:
        redis = Redis(
            host=conf.redis_host,
            port=conf.redis_port,
            db=conf.redis_db,
            password=conf.get_redis_password(),
            decode_responses=True,
            max_connections=10, # creates the pool with 10 connections.
            socket_connect_timeout=5, # if Redis is down it tries for 5 seconds then fails
            socket_timeout=5 # How long to wait when READING/WRITING data
        )
        await redis.ping()
        print("Redis connected successfully")
    except Exception as e:
        print(f"Redis connection failed: {e}")
        raise


async def close_redis():
    """Close Redis connection at app shutdown"""
    global redis
    if redis:
        await redis.close()
        await redis.connection_pool.disconnect()

async def get_cache(key: str) -> Optional[str]:
    if not redis:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return await redis.get(key)

async def set_cache(key: str, value: str, ttl: int) -> None:
    if not redis:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    await redis.set(key, value, ex=ttl)

async def delete_cache(key: str) -> int:
    if not redis:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return await redis.delete(key)


def cache(ttl: int, key_prefix: str):
    """Cache async query/page results without making Redis availability critical."""
    def decorator(func):
        @wraps(func)
        async def wrapper(self, query: str, page: int = 1) -> dict:
            key = f"{key_prefix}:{query}:{page}"
            try:
                cached = await redis.get(key) if redis else None
                if cached is not None:
                    return json.loads(cached)
            except Exception:
                pass

            result = await func(self, query, page)
            try:
                if redis:
                    await redis.set(key, json.dumps(result), ex=ttl)
            except Exception:
                pass
            return result
        return wrapper
    return decorator
