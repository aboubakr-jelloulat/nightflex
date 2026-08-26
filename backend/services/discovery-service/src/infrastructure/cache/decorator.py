from src.infrastructure.cache.cache import get_cache, set_cache
from functools import wraps
import hashlib
import json


def cache(ttl: int = 3600, key_prefix: str = ""):
    """
        Cache decorator
        
        Args:
            ttl: Time to live in seconds 
            key_func: Optional prefix for cache key
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            cache_key = _generate_cache_key(func.__name__, key_prefix, args, kwargs)

            cached_data = await get_cache(cache_key)
            if cached_data is not None:
                return json.loads(cached_data)
            
            result = await func(*args, **kwargs)
            
            if result:
                await set_cache(cache_key, json.dumps(result), ttl)
            
            return result
        return wrapper
    return decorator

def _generate_cache_key(func_name: str, prefix: str, args: tuple, kwargs: dict) -> str:

    key_parts = [func_name]
    
    if args:
        key_parts.extend(str(arg) for arg in args)
    
    if kwargs:
        for k, v in sorted(kwargs.items()):
            key_parts.append(f"{k}:{v}")
    
    key_string = ":".join(key_parts)
    
    hash_obj = hashlib.md5(key_string.encode())
    hash_hex = hash_obj.hexdigest()[:10]
    
    if prefix:
        return f"{prefix}:{hash_hex}"
    return hash_hex

