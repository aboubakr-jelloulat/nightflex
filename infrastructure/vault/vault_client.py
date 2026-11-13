import os
import time
from pathlib import Path

import hvac
from hvac.exceptions import VaultDown
from requests.exceptions import ConnectionError, Timeout


def load_secrets(service: str) -> dict:
    client = hvac.Client(url=os.getenv("VAULT_ADDR"), timeout=5)
    role_id = Path(f"/run/secrets/{service}_role_id").read_text().strip()
    secret_id = Path(f"/run/secrets/{service}_secret_id").read_text().strip()

    for attempt in range(10):
        try:
            client.auth.approle.login(role_id=role_id, secret_id=secret_id)
            response = client.secrets.kv.v2.read_secret_version(
                path=f"nightflex/{service}", mount_point="secret",
                raise_on_deleted_version=True,
            )
            values = response["data"]["data"]
            for key in values:
                if not isinstance(values[key], str) or not values[key].strip():
                    raise ValueError(f"Missing or invalid Vault value: {service}/{key}")
                values[key] = values[key].rstrip("\n")
            return values
        except (ConnectionError, Timeout, VaultDown):
            if attempt == 9:
                raise RuntimeError(f"Vault is unavailable for {service}") from None
            time.sleep(1)
