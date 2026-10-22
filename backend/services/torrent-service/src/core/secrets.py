import os
from pathlib import Path


def get_secret(name: str) -> str | None:
    """Read NAME_FILE first, then NAME for local development."""
    secret_path = os.getenv(f"{name}_FILE")
    if secret_path:
        try:
            return Path(secret_path).read_text(encoding="utf-8").rstrip("\r\n")
        except (OSError, UnicodeError):
            pass
    return os.getenv(name)
