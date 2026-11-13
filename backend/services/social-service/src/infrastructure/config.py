import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
from urllib.parse import quote


from vault_client import load_secrets

secrets = load_secrets("social-service")
DB_PASSWORD = secrets["db_password"]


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



    @property
    def database_password(self) -> str:
        return DB_PASSWORD

    @property
    def postgres_connection_string(self) -> str:
        password = quote(self.database_password, safe="")
        return f"postgresql+asyncpg://{self.postgres_user}:{password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


db_settings = DB_Settings()
