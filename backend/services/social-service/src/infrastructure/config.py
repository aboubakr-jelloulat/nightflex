import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from urllib.parse import quote


def get_secret(name: str, fallback: str | None = None) -> str | None:
    """Read NAME_FILE first, then NAME for local development."""
    secret_path = os.getenv(f"{name}_FILE")
    if secret_path:
        try:
            return Path(secret_path).read_text(encoding="utf-8").rstrip("\r\n")
        except (OSError, UnicodeError):
            pass
    return os.getenv(name, fallback)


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
    postgres_password: str | None = None



    @property
    def database_password(self) -> str:
        secret = get_secret("POSTGRES_PASSWORD", self.postgres_password)
        if secret:
            return secret

        raise ValueError(
            "No database password found! Please set:\n"
            "1. POSTGRES_PASSWORD for local development, or\n"
            "2. POSTGRES_PASSWORD_FILE for Docker secrets")


    @property
    def postgres_connection_string(self) -> str:
        password = quote(self.database_password, safe="")
        return f"postgresql+asyncpg://{self.postgres_user}:{password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


db_settings = DB_Settings()
