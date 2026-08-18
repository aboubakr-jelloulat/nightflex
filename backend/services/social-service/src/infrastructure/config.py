from pydantic_settings import BaseSettings


def read_secret_file(path: str) -> str:
    """Read a secret from a file."""
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        raise FileNotFoundError(f"Secret file not found: {path}")


class DB_Settings(BaseSettings):
    """Database settings."""

    class Config:
        """tells Pydantic to automatically load environment variables from a .env file"""
        env_file = "../.env"
        env_file_encoding = "utf-8"

    postgres_user: str = "social_app"
    postgres_host: str = "social-db"
    postgres_port: int = 5432
    postgres_db: str = "social_db"

    postgres_password_local_env: str = ""  # for local dev

    @property
    def postgres_password(self) -> str:
        try:
            return read_secret_file("/run/secrets/social_app_password")
        except FileNotFoundError:
            if self.postgres_password_local_env:
                return self.postgres_password_local_env
        raise ValueError("No database password found! Set secret file or in local env variable.")
    
    @property
    def postgres_connection_string(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def postgres_sync_connection_string(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    


db_settings = DB_Settings()
