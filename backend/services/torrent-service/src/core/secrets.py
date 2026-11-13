from vault_client import load_secrets

secrets = load_secrets("torrent-service")
DB_PASSWORD = secrets["db_password"]


def get_secret(name: str) -> str | None:
    return {"POSTGRES_PASSWORD": DB_PASSWORD}.get(name)
