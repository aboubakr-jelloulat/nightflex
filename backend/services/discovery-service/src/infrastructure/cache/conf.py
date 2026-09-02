import os

def read_secret_file(path: str) -> str | None:
    try:
        with open(path, "r") as file:
            return file.read().strip()
    except (FileNotFoundError, PermissionError, OSError):
        return None

class RedisConfig:
    redis_host: str = os.getenv("REDIS_HOST", "localhost")
    redis_port: int = int(os.getenv("REDIS_PORT", 6379))
    redis_db: int = int(os.getenv("REDIS_DB", 0))
    _redis_password: str | None = None
    
    @classmethod
    def get_redis_password(cls) -> str:
        if cls._redis_password is not None:
            return cls._redis_password
        
        secret_path = os.getenv("REDIS_SECRET_PATH", "/run/secrets/redis_password")
        secret = read_secret_file(secret_path)
        if secret:
            cls._redis_password = secret
            return secret
        
        local_redis_pass = os.getenv("REDIS_PASSWORD")
        if local_redis_pass:
            cls._redis_password = local_redis_pass
            return local_redis_pass
        
        raise ValueError(
            "No Redis password found! Please set:\n"
            "1. REDIS_PASSWORD in .env file (development, or\n"
            "2. Docker secret at /run/secrets/redis_password"
        )
