#!/bin/sh
set -eu
umask 077
operation=${1:-ready}

for attempt in $(seq 1 30); do
    state=$(vault status -format=json 2>/dev/null) && break
    test "$?" -ne 2 || break
    sleep 1
done
printf '%s' "$state" | jq -e '(.initialized|type)=="boolean"' >/dev/null

record=/operator/vault-init.json
if printf '%s' "$state" | jq -e '.initialized == false' >/dev/null; then
    test ! -e "$record" || { echo "Vault storage and its initialization file do not match." >&2; exit 1; }
    (set -C; vault operator init -key-shares=1 -key-threshold=1 -format=json > "$record")
    operation=import
fi
if printf '%s' "$state" | jq -e '.sealed == true' >/dev/null; then
    jq -c '{key: .unseal_keys_b64[0]}' "$record" | vault write sys/unseal - >/dev/null
fi
vault status >/dev/null
VAULT_TOKEN=$(jq -er '.root_token' "$record")
export VAULT_TOKEN

if ! vault secrets list -format=json | jq -e 'has("secret/")' >/dev/null; then
    vault secrets enable -path=secret kv-v2 >/dev/null
fi
if ! vault auth list -format=json | jq -e 'has("approle/")' >/dev/null; then
    vault auth enable approle >/dev/null
fi
if [ "$operation" = import ]; then
    sh /work/import.sh
fi
# Add SMTP to the existing Grafana secret without replacing its admin credentials.
if ! vault kv get -mount=secret -field=smtp_password nightflex/grafana >/dev/null 2>&1; then
    smtp_password=$(vault kv get -mount=secret -field=smtp_password nightflex/auth-service)
    test -n "$smtp_password"
    printf '%s' "$smtp_password" | vault kv patch -mount=secret nightflex/grafana smtp_password=- >/dev/null
    unset smtp_password
fi
for service in auth-service auth-db discovery-service discovery-cache torrent-service social-service grafana; do
    vault kv get -mount=secret "nightflex/$service" >/dev/null || {
        echo "Import the existing values once with make vault-import." >&2
        exit 1
    }
done
if [ "$(vault kv get -mount=secret -field=db_user nightflex/auth-service 2>/dev/null)" != auth_app ]; then
    vault kv patch -mount=secret nightflex/auth-service \
        db_password=@/inputs/infrastructure/secrets/auth_app_password.txt db_user=auth_app >/dev/null
fi
sh /work/roles.sh
echo "Vault is ready. Services can fetch their secrets directly."
