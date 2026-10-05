from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from urllib.parse import quote

def read_secret_file(path: str) -> str | None:
    """Read a secret from a file."""
    try:
        with open(path, "r") as f:
            return f.read().strip() or None
    except (FileNotFoundError, PermissionError, OSError):
        return None


class DB_Settings(BaseSettings):
    """Database settings."""


    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env", 
        env_file_encoding="utf-8",
        extra="ignore",  # The shared .env also contains non-database settings.
    )

    postgres_user: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_password_local_env: str | None = None
    postgres_password_file: str | None = None
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 1
    redis_password_local_env: str | None = None
    redis_password_file: str | None = None



    @property
    def postgres_password(self) -> str:
        secret_path = self.postgres_password_file or "/run/secrets/social_app_password"
        secret = read_secret_file(secret_path)
        if secret:
            return secret
        
        if self.postgres_password_local_env:
            return self.postgres_password_local_env
        
        raise ValueError(
            "No database password found! Please set:\n"
            "1. POSTGRES_PASSWORD_LOCAL_ENV in .env file, or\n"
            "2. Create /run/secrets/social_app_password")


    @property
    def postgres_connection_string(self) -> str:
        password = quote(self.postgres_password, safe="")
        return f"postgresql+asyncpg://{self.postgres_user}:{password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_password(self) -> str:
        secret_path = self.redis_password_file or "/run/secrets/redis_password"
        secret = read_secret_file(secret_path)
        if secret:
            return secret

        if self.redis_password_local_env:
            return self.redis_password_local_env

        raise ValueError(
            "No Redis password found! Please set REDIS_PASSWORD_LOCAL_ENV "
            "or provide REDIS_PASSWORD_FILE."
        )


db_settings = DB_Settings()
