from pydantic_settings import BaseSettings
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

    class Config:
        """tells Pydantic to automatically load environment variables from a .env file"""
        project_root = Path(__file__).resolve().parent.parent
        env_file = project_root / ".env"
        env_file_encoding = "utf-8"

    postgres_user: str = "social_app"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "social_db"

    postgres_password_local_env: str = ""  # for local dev


    @property
    def postgres_password(self) -> str:
        secret = read_secret_file("/run/secrets/social_app_password.txt")
        if secret:
            return secret
        
        if self.postgres_password_local_env:  # local
            return self.postgres_password_local_env
        
        env_password = os.getenv("POSTGRES_PASSWORD_LOCAL_ENV")
        if env_password:
            return env_password
        
        raise ValueError(
            "No database password found! Please set:\n"
            "1. POSTGRES_PASSWORD_LOCAL_ENV in .env file, or\n"
            "2. POSTGRES_PASSWORD environment variable, or\n""3. Create /run/secrets/social_app_password file")


    
    
    @property
    def postgres_connection_string(self) -> str:
        # print(f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def postgres_sync_connection_string(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    


db_settings = DB_Settings()
