from pydantic_settings import BaseSettings, SettingsConfigDict

# settings schema class
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    ENVIRONMENT: str = "development"
    DATABASE_URL: str

    # JWT
    JWT_SECRET_KEY: str = "dev-secret-change-me-please-use-at-least-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"
    JWT_AUDIENCE: str = "nightflex"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Password hashing (argon2)
    ARGON2_TIME_COST: int = 2
    ARGON2_MEMORY_COST: int = 19456
    ARGON2_PARALLELISM: int = 1
    ARGON2_HASH_LEN: int = 32

    # Email
    EMAIL_ENABLED: bool = False
    FRONTEND_URL: str = "http://localhost:3000"

    # OAuth — Google
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    # OAuth — Facebook
    FACEBOOK_CLIENT_ID: str = ""
    FACEBOOK_CLIENT_SECRET: str = ""
    FACEBOOK_REDIRECT_URI: str = ""

    # OAuth — 42 Intra
    INTRA42_CLIENT_ID: str = ""
    INTRA42_CLIENT_SECRET: str = ""
    INTRA42_REDIRECT_URI: str = ""

# settings schema object
settings = Settings()