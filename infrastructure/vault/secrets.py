#!/usr/bin/env python3
"""Move the project's local input files into/out of one Vault KV v2 document."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "infrastructure/cybersec/private"
READER = PRIVATE / "vault-reader.token"
SECRET_DIR = ROOT / "infrastructure/secrets"
COMPOSE = ["docker", "compose", "-f",
           str(ROOT / "infrastructure/docker/docker-compose.vault.yml")]
SECRET_NAMES = [
    "tmdb_access_token.txt", "social_db_root_password.txt", "social_app_password.txt",
    "redis_password.txt", "postgres_password.txt", "auth_jwt_secret.txt",
    "auth_db_password.txt", "auth_smtp_password.txt", "facebook_client_secret.txt",
    "google_client_secret.txt", "google_token_encryption_key.txt",
    "intra42_client_secret.txt", "two_factor_enrollment_secret_key.txt",
    "two_factor_keys_local.txt", "auth_csrf_secret.txt",
]
FILES = ["infrastructure/secrets/" + name for name in SECRET_NAMES] + [
    "backend/services/auth-service/.env", "infrastructure/monitoring/.env",
]


class SetupError(Exception):
    pass


def validate(files):
    if not isinstance(files, dict) or set(files) != set(FILES):
        raise SetupError("Expected all 16 runtime files. Check inputs and run make vault-import.")
    for name in FILES:
        value = files[name]
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise SetupError("Empty or invalid file content: " + name)
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise SetupError("Invalid UTF-8 content: " + name) from None
    return files


def local_files():
    files = {}
    for name in FILES:
        try:
            files[name] = (ROOT / name).read_bytes().decode("utf-8")
        except (OSError, UnicodeError):
            raise SetupError("Prepare this readable UTF-8 input file: " + name) from None
    return validate(files)


def vault(command, data=b""):
    try:
        result = subprocess.run(COMPOSE + ["exec", "-T", "vault"] + command,
                                input=data, capture_output=True, cwd=ROOT, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise SetupError("Cannot run Vault. Check Docker and make vault-up / vault-unseal.") from None
    if result.returncode:
        raise SetupError("Vault request failed. Check unseal, setup login, or renew the reader with make vault-token.")
    return result.stdout


def import_files():
    files = local_files()
    payload = json.dumps({"files": files}).encode("utf-8")
    vault(["vault", "kv", "put", "-mount=secret", "nightflex/runtime", "-"], payload)
    print("Imported 16 files into Vault; no values displayed.")


def export_files():
    try:
        token = READER.read_bytes().decode("utf-8").strip()
    except (OSError, UnicodeError):
        raise SetupError("Reader token missing/unreadable. Run make vault-token after operator login.") from None
    if not token or any(char.isspace() for char in token):
        raise SetupError("Reader token is empty/invalid. Regenerate it with make vault-token.")
    # Pass the reader through stdin, never through argv or a root-token fallback.
    command = ('IFS= read -r VAULT_TOKEN || exit 1; '
               'test -n "$VAULT_TOKEN" || exit 1; export VAULT_TOKEN; '
               'exec vault kv get -format=json -mount=secret nightflex/runtime')
    raw = vault(["sh", "-c", command], (token + "\n").encode("utf-8"))
    try:
        files = json.loads(raw)["data"]["data"]["files"]
    except (ValueError, KeyError, TypeError):
        raise SetupError("Vault runtime document is invalid. Review inputs and run make vault-import.") from None
    files = validate(files)
    # Staging stays in an ignored private directory, never beside tracked code.
    PRIVATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    SECRET_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    PRIVATE.chmod(0o700)
    SECRET_DIR.chmod(0o700)
    with tempfile.TemporaryDirectory(prefix="vault-export-", dir=PRIVATE) as stage:
        staged = []
        for index, name in enumerate(FILES):
            target = ROOT / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.parent.stat().st_dev != Path(stage).stat().st_dev:
                raise SetupError("Runtime output paths must share the project filesystem for atomic export.")
            temporary = Path(stage) / str(index)
            temporary.write_bytes(files[name].encode("utf-8"))
            temporary.chmod(0o600 if name.endswith("/.env") else 0o644)
            staged.append((temporary, target))
        # Every value and staged file is ready before the first replacement.
        for temporary, target in staged:
            os.replace(temporary, target)
    print("Exported 16 runtime files from Vault; recreate app containers to refresh mounts.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["check", "import", "export"])
    operation = parser.parse_args().operation
    try:
        if operation == "check":
            local_files()
            print("Validated 16 local input files; no values displayed.")
        elif operation == "import":
            import_files()
        else:
            export_files()
    except SetupError as error:
        parser.exit(1, str(error) + "\n")
    except OSError:
        parser.exit(1, "Cannot stage/write runtime files. Check directory ownership and free space.\n")


if __name__ == "__main__":
    main()
           