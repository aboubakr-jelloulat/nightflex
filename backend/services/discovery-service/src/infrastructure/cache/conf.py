import os

def read_secret_file(path: str) -> str:
    try:
        with open(path, "r") as file:
            return file.read().strip()
    except FileNotFoundError:
        return None

class RedisConfig:
    redis_host: str = os.getenv("REDIS_HOST", "localhost")
    redis_port: int = int(os.getenv("REDIS_PORT", 6379))
    redis_db: int = int(os.getenv("REDIS_DB", 0))
    
    @classmethod
    def redis_password(self) -> str: 
        secret = read_secret_file("/run/secrets/redis_password.txt") # Docker secrets prod
        if secret:
            return secret
        
        local_redis_pass = os.getenv("REDIS_PASSWORD") # env variables dev
        if local_redis_pass:
            return local_redis_pass
        
        raise ValueError(
            "No redis password found! Please set:\n"
            "1. REDIS_PASSWORD in .env file, or\n"
            "2. REDIS_PASSWORD environment variable, or\n"
            "3. Create /run/secrets/redis_password file.txt")
