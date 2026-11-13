from vault_client import load_secrets

secrets = load_secrets("discovery-service")
TMDB_ACCESS_TOKEN = secrets["tmdb_access_token"]
REDIS_PASSWORD = secrets["redis_password"]


def get_secret(name: str) -> str | None:
    return {"TMDB_ACCESS_TOKEN": TMDB_ACCESS_TOKEN, "REDIS_PASSWORD": REDIS_PASSWORD}.get(name)
