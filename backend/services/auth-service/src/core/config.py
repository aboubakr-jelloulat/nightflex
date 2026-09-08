from pydantic_settings import BaseSettings, SettingsConfigDict # a base class defining typed env var config. SettingsConfigDict used to configure how that class loads its values

class Settings(BaseSettings): # automatically gets the behavior of reading and validating its fields from environment variables
    model_config = SettingsConfigDict(env_file=".env") # configue this class to load values from .env file in addition to actual environment variables

    ENVIRONMENT: str = "development"
    DATABASE_URL: str

    JWT_SECRET_KEY: str = "dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "auth-service"
    JWT_AUDIENCE: str = "nightflex"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    ARGON2_TIME_COST: int = 2
    ARGON2_MEMORY_COST: int = 19456
    ARGON2_PARALLELISM: int = 1
    ARGON2_HASH_LEN: int = 32

    EMAIL_ENABLED: bool = False
    FRONTEND_URL: str = "http://localhost:3000"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 15

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    FACEBOOK_CLIENT_ID: str = ""
    FACEBOOK_CLIENT_SECRET: str = ""
    FACEBOOK_REDIRECT_URI: str = ""

    INTRA42_CLIENT_ID: str = ""
    INTRA42_CLIENT_SECRET: str = ""
    INTRA42_REDIRECT_URI: str = ""

settings = Settings()