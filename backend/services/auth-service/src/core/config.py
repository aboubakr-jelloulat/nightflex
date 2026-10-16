from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator, model_validator
from typing import Literal
from ipaddress import ip_network
from urllib.parse import urlsplit
from sqlalchemy import URL


def read_secret_file(path: str) -> str | None:
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)

    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    FORWARDED_ALLOW_IPS: str = "127.0.0.1,::1"

    postgres_user: str = "user"
    postgres_host: str = "auth-db"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "auth_db"
    postgres_password_local_env: str = ""

    jwt_secret_key_local_env: str = ""
    smtp_password_local_env: str = ""

    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    JWT_ISSUER: str = "auth-service"
    JWT_AUDIENCE: str = "nightflex"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=60)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)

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

    ARGON2_TIME_COST: int = Field(default=2, ge=2, le=10)
    ARGON2_MEMORY_COST: int = Field(default=19456, ge=19456, le=262144)
    ARGON2_PARALLELISM: int = Field(default=1, ge=1, le=8)
    ARGON2_HASH_LEN: int = Field(default=32, ge=32, le=64)

    EMAIL_ENABLED: bool = False
    FRONTEND_URL: str = "http://localhost:3000"

    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=60)

    SOCIAL_SERVICE_URL: str = "http://social-service:8003"

    GOOGLE_TOKEN_ENCRYPTION_KEY: str = Field(default="", validate_default=True)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = Field(default="", validate_default=True)
    GOOGLE_REDIRECT_URI: str = ""
    # Exact Origin supplied by a trusted development tunnel, if it rewrites Origin.
    GOOGLE_PROXY_ORIGIN: str = ""

    FACEBOOK_CLIENT_ID: str = ""
    FACEBOOK_CLIENT_SECRET: str = Field(default="", validate_default=True)
    FACEBOOK_REDIRECT_URI: str = ""
    FACEBOOK_GRAPH_API_VERSION: str = ""
    FACEBOOK_PROXY_ORIGIN: str = ""

    INTRA42_CLIENT_ID: str = ""
    INTRA42_CLIENT_SECRET: str = Field(default="", validate_default=True)
    INTRA42_REDIRECT_URI: str = ""
    # Exact loopback Origin supplied by a trusted development tunnel.
    INTRA42_PROXY_ORIGIN: str = ""

    @field_validator("GOOGLE_CLIENT_SECRET", "GOOGLE_TOKEN_ENCRYPTION_KEY", "FACEBOOK_CLIENT_SECRET", mode="before")
    @classmethod
    def oauth_secret(cls, value, info):
        return read_secret_file("/run/secrets/" + info.field_name.lower()) or value

    @field_validator("INTRA42_CLIENT_SECRET", mode="before")
    @classmethod
    def intra42_client_secret(cls, value):
        return read_secret_file("/run/secrets/intra42_client_secret") or value

    @field_validator("FORWARDED_ALLOW_IPS")
    @classmethod
    def trusted_proxy_addresses(cls, value: str) -> str:
        try:
            peers = [ip_network(peer.strip(), strict=False) for peer in value.split(",")]
            if any(peer.prefixlen == 0 for peer in peers):
                raise ValueError()
        except ValueError:
            raise ValueError("FORWARDED_ALLOW_IPS must contain explicit trusted IP addresses or CIDRs; wildcard trust is forbidden.") from None
        return ",".join(str(peer) for peer in peers)

    @model_validator(mode="after")
    def browser_configuration(self):
        try:
            origin = urlsplit(self.FRONTEND_URL)
            local = origin.hostname in {"localhost", "127.0.0.1", "::1"}
            valid = (origin.hostname and origin.port != 0 and not origin.username and not origin.password
                     and not origin.query and not origin.fragment and origin.path in {"", "/"}
                     and (origin.scheme == "https" or (self.ENVIRONMENT != "production" and local and origin.scheme == "http")))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("FRONTEND_URL must be an HTTPS origin (HTTP loopback is allowed only in development/test).")
        if not self.JWT_ISSUER.strip() or not self.JWT_AUDIENCE.strip():
            raise ValueError("JWT_ISSUER and JWT_AUDIENCE must be nonempty.")
        if self.EMAIL_CODE_RESEND_SECONDS >= self.EMAIL_CHALLENGE_TTL_SECONDS:
            raise ValueError("EMAIL_CODE_RESEND_SECONDS must be shorter than EMAIL_CHALLENGE_TTL_SECONDS.")
        return self

    def validate_runtime(self) -> None:
        # Called at ASGI startup, not while importing migration/tool modules.
        self.JWT_SECRET_KEY
        self.postgres_password
        if self.ENVIRONMENT == "production":
            if all(ip_network(peer).is_loopback for peer in self.FORWARDED_ALLOW_IPS.split(",")):
                raise ValueError("Set FORWARDED_ALLOW_IPS to the trusted reverse proxy peers before production startup.")
            if not (self.EMAIL_ENABLED and self.SMTP_HOST and self.SMTP_FROM and self.SMTP_USE_TLS):
                raise ValueError("Registration requires EMAIL_ENABLED, SMTP_HOST, SMTP_FROM and SMTP_USE_TLS in production.")
            from src.core.two_factor import keys
            # Validate the same key-ring parser used for registration codes.
            keys(self.TWO_FACTOR_KEYS, self.TWO_FACTOR_ACTIVE_KEY)

    @property
    def postgres_password(self) -> str:
        secret = read_secret_file("/run/secrets/auth_db_password")
        if secret:
            return secret
        if self.postgres_password_local_env:
            return self.postgres_password_local_env
        raise ValueError("No DB password (secret or POSTGRES_PASSWORD_LOCAL_ENV)")

    @property
    def DATABASE_URL(self) -> URL:
        return URL.create("postgresql+asyncpg", username=self.postgres_user,
                          password=self.postgres_password, host=self.postgres_host,
                          port=self.postgres_port, database=self.postgres_db)

    @property
    def JWT_SECRET_KEY(self) -> str:
        secret = read_secret_file("/run/secrets/auth_jwt_secret") or self.jwt_secret_key_local_env
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("JWT signing key must contain at least 32 bytes; use a cryptographically random secret.")
        return secret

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
