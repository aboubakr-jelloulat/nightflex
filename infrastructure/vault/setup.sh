#!/bin/sh
set -eu
umask 077
operation=${1:-ready}

require_import() {
    printf '%s\n' "$1" 'Run from the project root:' \
        'docker compose -f infrastructure/docker/docker-compose.vault.yml exec -T vault timeout 180 sh /work/setup.sh import' >&2
    exit 1
}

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

for service in auth-service auth-db discovery-service discovery-cache torrent-service social-service grafana; do
    vault kv get -format=json -mount=secret "nightflex/$service" | \
        jq -e '.data.data | type == "object"' >/dev/null || \
        require_import "Cannot read Vault secret nightflex/$service."
done
if [ "$(vault kv get -mount=secret -field=db_user nightflex/auth-service 2>/dev/null)" != auth_app ]; then
    require_import 'The auth-service secret must use db_user=auth_app; startup will not rewrite database credentials.'
fi
sh /work/roles.sh
echo "Vault is ready. Services can fetch their secrets directly."
