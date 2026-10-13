import os

from src.core.secrets import get_secret


class RedisConfig:
    redis_host: str = os.getenv("REDIS_HOST", "localhost")
    redis_port: int = int(os.getenv("REDIS_PORT", 6379))
    redis_db: int = int(os.getenv("REDIS_DB", 0))
    
    @classmethod
    def get_redis_password(cls) -> str | None:
        return get_secret("REDIS_PASSWORD")
