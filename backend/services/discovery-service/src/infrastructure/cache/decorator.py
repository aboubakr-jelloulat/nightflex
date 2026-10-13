from src.infrastructure.cache.cache import get_cache, set_cache
from functools import wraps
import hashlib
import json
import logging

from redis.exceptions import RedisError


logger = logging.getLogger(__name__)


def cache(ttl: int = 3600, key_prefix: str = ""):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            cache_key = _generate_cache_key(func.__name__, key_prefix, args[1:], kwargs)
            try:
                cached_data = await get_cache(cache_key)
                if cached_data is not None:
                    return json.loads(cached_data)
            except (RedisError, TypeError, ValueError, json.JSONDecodeError) as exc:
                logger.warning("Cache read failed; bypassing cache (%s)", type(exc).__name__)

            result = await func(*args, **kwargs)

            if result is not None:
                try:
                    await set_cache(cache_key, json.dumps(result, separators=(",", ":")), ttl)
                except (RedisError, TypeError, ValueError) as exc:
                    logger.warning("Cache write failed; bypassing cache (%s)", type(exc).__name__)

            return result
        return wrapper
    return decorator

def _generate_cache_key(func_name: str, prefix: str, args: tuple, kwargs: dict) -> str:

    key_payload = {
        "function": func_name,
        "args": args,
        "kwargs": sorted(kwargs.items()),
    }
    key_string = json.dumps(
        key_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)
    
    hash_hex = hashlib.sha256(key_string.encode("utf-8")).hexdigest()

    if prefix:
        return f"{prefix}:{hash_hex}"
    return hash_hex
