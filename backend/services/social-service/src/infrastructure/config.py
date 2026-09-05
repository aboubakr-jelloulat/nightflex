from pydantic_settings import BaseSettings, SettingsConfigDict
import os
from pathlib import Path

def read_secret_file(path: str) -> str:
    """Read a secret from a file."""
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


class DB_Settings(BaseSettings):
    """Database settings."""


    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env", 
        env_file_encoding="utf-8"
    )

    postgres_user: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_password_local_env: str



    @property
    def postgres_password(self) -> str:
        secret = read_secret_file("/run/secrets/social_app_password")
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
        print(f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def postgres_sync_connection_string(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"



db_settings = DB_Settings()
