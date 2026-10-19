import json
import hashlib
import logging
from functools import wraps
from redis.exceptions import RedisError

from src.infrastructure.cache.cache import get_cache, set_cache

logger = logging.getLogger(__name__)


def cache(ttl=3600, key_prefix=""):
    def decorator(func):

        @wraps(func)
        async def wrapper(self, query, page=1):

            # generate a unique Redis key
            raw_key = json.dumps([query, page])
            key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
            key = f"{key_prefix}:{key_hash}"

            try:
                cached = await get_cache(key)

                if cached is not None:
                    return json.loads(cached)

            except (RedisError, ValueError, TypeError):
                logger.warning("Redis cache read failed")

            # call the original function
            result = await func(self, query, page)

            # cache only non empty search results
            if result and (isinstance(result, list)
                or (isinstance(result, dict) and result.get("results"))):
                try:
                    await set_cache(key, json.dumps(result), ttl)
                except (RedisError, ValueError, TypeError):
                    logger.warning("Redis cache write failed")

            return result

        return wrapper
    return decorator
