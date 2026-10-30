#!/usr/bin/env python3
"""Prepare Vault safely for local development, then export its runtime inputs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "infrastructure/cybersec/private"
INIT_RECORD = PRIVATE / "vault-init.json"
READER_TOKEN = PRIVATE / "vault-reader.token"
VAULT_COMPOSE = ["docker", "compose", "-f", str(ROOT / "infrastructure/docker/docker-compose.vault.yml")]


class SetupError(Exception):
    pass


def run_vault(arguments, *, input_data=None, accepted_codes=(0,)):
    result = subprocess.run(
        VAULT_COMPOSE + ["exec", "-T", "vault"] + arguments,
        input=input_data,
        capture_output=True,
        cwd=ROOT,
        timeout=60,
    )
    if result.returncode not in accepted_codes:
        raise SetupError("Vault command failed. Check Docker and the private Vault recovery record.")
    return result


def write_private(path, content):
    PRIVATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    PRIVATE.chmod(0o700)
    descriptor, temporary_name = tempfile.mkstemp(prefix=path.name + ".", dir=PRIVATE)
    try:
        with os.fdopen(descriptor, "wb") as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, path)
    except Exception:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def local_inputs_are_ready():
    result = subprocess.run(
        [sys.executable, str(ROOT / "infrastructure/vault/secrets.py"), "check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if result.returncode:
        raise SetupError("Prepare the 16 ignored secret/.env input files before the first make run.")


def start_and_wait_for_vault():
    subprocess.run(VAULT_COMPOSE + ["up", "-d", "--build"], check=True, cwd=ROOT)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            result = run_vault(["vault", "status", "-format=json"], accepted_codes=(0, 2))
            return json.loads(result.stdout)
        except (SetupError, json.JSONDecodeError):
            time.sleep(1)
    raise SetupError("Vault did not become ready within 90 seconds.")


def read_init_record():
    try:
        record = json.loads(INIT_RECORD.read_text(encoding="utf-8"))
        unseal_key = record["unseal_keys_b64"][0]
        root_token = record["root_token"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise SetupError("Vault is initialized but its private vault-init.json recovery record is unavailable.") from None
    if not isinstance(unseal_key, str) or not isinstance(root_token, str) or not unseal_key or not root_token:
        raise SetupError("The private Vault recovery record is invalid.")
    return unseal_key, root_token


def initialize_new_vault():
    local_inputs_are_ready()
    if INIT_RECORD.exists():
        # The running Vault reports itself as uninitialized, so its old data is
        # already gone.  The record can only belong to a previous local volume;
        # rotate it when creating the replacement Vault.
        print("Replacing the stale private Vault recovery record for a new local Vault.")
    result = run_vault([
        "vault", "operator", "init", "-key-shares=1", "-key-threshold=1", "-format=json",
    ])
    try:
        record = json.loads(result.stdout)
        if not record["unseal_keys_b64"][0] or not record["root_token"]:
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError):
        raise SetupError("Vault initialization returned an invalid recovery record.") from None
    write_private(INIT_RECORD, json.dumps(record, indent=2).encode("utf-8") + b"\n")
    print("Initialized a new Vault and saved its private recovery record.")
    return record["unseal_keys_b64"][0], record["root_token"]


def unseal(unseal_key):
    # The key arrives via stdin, never command-line arguments or terminal output.
    run_vault(["sh", "-ec", "IFS= read -r key; vault operator unseal \"$key\""], input_data=(unseal_key + "\n").encode())
    status = run_vault(["vault", "status", "-format=json"], accepted_codes=(0, 2))
    try:
        if json.loads(status.stdout)["sealed"]:
            raise SetupError("Vault remained sealed after the local recovery key was supplied.")
    except json.JSONDecodeError:
        raise SetupError("Could not verify Vault seal state.") from None


def login_and_export(root_token, import_local_inputs):
    try:
        # Vault supports '-' to read the token from stdin, keeping it out of argv.
        run_vault(["vault", "login", "-no-print", "-"], input_data=(root_token + "\n").encode())
        run_vault(["sh", "/vault/scripts/bootstrap.sh"])
        if import_local_inputs:
            subprocess.run([sys.executable, str(ROOT / "infrastructure/vault/secrets.py"), "import"], check=True, cwd=ROOT)
            print("Imported local runtime inputs into the new Vault.")
        token = run_vault([
            "vault", "token", "create", "-policy=runtime-read", "-no-default-policy", "-ttl=24h", "-field=token",
        ]).stdout.strip()
        if not token:
            raise SetupError("Vault did not return a runtime reader token.")
        write_private(READER_TOKEN, token + b"\n")
        subprocess.run([sys.executable, str(ROOT / "infrastructure/vault/secrets.py"), "export"], check=True, cwd=ROOT)
    finally:
        # Do not leave the root token cached in the long-lived Vault container.
        subprocess.run(VAULT_COMPOSE + ["exec", "-T", "vault", "rm", "-f", "/home/vault/.vault-token"], cwd=ROOT, check=False)


def main():
    try:
        status = start_and_wait_for_vault()
        is_new = not status.get("initialized", False)
        if is_new:
            unseal_key, root_token = initialize_new_vault()
            unseal(unseal_key)
        else:
            unseal_key, root_token = read_init_record()
            if status.get("sealed", True):
                unseal(unseal_key)
                print("Unsealed the existing local Vault.")
        login_and_export(root_token, is_new)
        print("Vault is ready and runtime files were exported.")
    except (OSError, subprocess.SubprocessError, SetupError) as error:
        print(f"Vault setup failed: {error}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
