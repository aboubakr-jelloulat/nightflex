from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


def read_secret_file(path: str) -> str | None:
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    ENVIRONMENT: str = "development"

    postgres_user: str = "user"
    postgres_host: str = "auth-db"
    postgres_port: int = 5432
    postgres_db: str = "auth_db"
    postgres_password_local_env: str = ""

    jwt_secret_key_local_env: str = ""
    smtp_password_local_env: str = ""

    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"
    JWT_AUDIENCE: str = "nightflex"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    TWO_FACTOR_ENROLLMENT_ENABLED: bool = False
    TWO_FACTOR_KEYS_FILE: str = "/run/secrets/auth_2fa_keys"
    # JSON map of key IDs to Fernet keys; environment fallback is development-only.
    TWO_FACTOR_KEYS_LOCAL: str = ""
    TWO_FACTOR_ACTIVE_KEY: str = "v1"
    TWO_FACTOR_TTL_SECONDS: int = Field(default=300, ge=30, le=600)
    TWO_FACTOR_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=10)
    TWO_FACTOR_ACCOUNT_LIMIT: int = Field(default=10, ge=1, le=100)
    TWO_FACTOR_WINDOW_SECONDS: int = Field(default=900, ge=60)
    TWO_FACTOR_SOURCE_LIMIT: int = Field(default=100, ge=1)
    TWO_FACTOR_OPERATION_LIMIT: int = Field(default=10, ge=1, le=100)
    EMAIL_CODE_TTL_SECONDS: int = Field(default=300, ge=30, le=600)
    EMAIL_CHALLENGE_TTL_SECONDS: int = Field(default=600, ge=60, le=900)
    EMAIL_CODE_RESEND_SECONDS: int = Field(default=60, ge=1, le=300)
    EMAIL_CODE_SEND_LIMIT: int = Field(default=5, ge=1, le=20)

    ARGON2_TIME_COST: int = 2
    ARGON2_MEMORY_COST: int = 19456
    ARGON2_PARALLELISM: int = 1
    ARGON2_HASH_LEN: int = 32

    EMAIL_ENABLED: bool = False
    FRONTEND_URL: str = "http://localhost:3000"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 15

    SOCIAL_SERVICE_URL: str = "http://social-service:8003"

    GOOGLE_TOKEN_ENCRYPTION_KEY: str = ""
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""
    # Exact Origin supplied by a trusted development tunnel, if it rewrites Origin.
    GOOGLE_PROXY_ORIGIN: str = ""

    FACEBOOK_CLIENT_ID: str = ""
    FACEBOOK_CLIENT_SECRET: str = ""
    FACEBOOK_REDIRECT_URI: str = ""
    FACEBOOK_GRAPH_API_VERSION: str = ""
    FACEBOOK_PROXY_ORIGIN: str = ""

    INTRA42_CLIENT_ID: str = ""
    INTRA42_CLIENT_SECRET: str = ""
    INTRA42_REDIRECT_URI: str = ""
    # Exact loopback Origin supplied by a trusted development tunnel.
    INTRA42_PROXY_ORIGIN: str = ""

    @property
    def postgres_password(self) -> str:
        secret = read_secret_file("/run/secrets/auth_db_password")
        if secret:
            return secret
        if self.postgres_password_local_env:
            return self.postgres_password_local_env
        raise ValueError("No DB password (secret or POSTGRES_PASSWORD_LOCAL_ENV)")

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def JWT_SECRET_KEY(self) -> str:
        secret = read_secret_file("/run/secrets/auth_jwt_secret")
        if secret:
            return secret
        if self.jwt_secret_key_local_env:
            return self.jwt_secret_key_local_env
        raise ValueError("No JWT secret (secret or JWT_SECRET_KEY_LOCAL_ENV)")

    @property
    def SMTP_PASSWORD(self) -> str:
        secret = read_secret_file("/run/secrets/auth_smtp_password")
        if secret:
            return secret
        return self.smtp_password_local_env

    @property
    def TWO_FACTOR_KEYS(self) -> str:
        secret = read_secret_file(self.TWO_FACTOR_KEYS_FILE)
        if secret:
            return secret
        if self.ENVIRONMENT in {"development", "test"}:
            return self.TWO_FACTOR_KEYS_LOCAL
        return ""


settings = Settings()
