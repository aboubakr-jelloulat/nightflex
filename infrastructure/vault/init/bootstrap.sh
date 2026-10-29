#!/bin/sh
set -eu

vault token lookup >/dev/null
mounts=$(vault secrets list -format=json)
if printf '%s\n' "$mounts" | jq -e 'has("secret/")' >/dev/null; then
    if ! printf '%s\n' "$mounts" | jq -e \
        '."secret/".type == "kv" and ."secret/".options.version == "2"' >/dev/null; then
        echo 'Stop: secret/ exists but is not KV v2. No mount was changed.' >&2
        exit 1
    fi
else
    vault secrets enable -path=secret kv-v2 >/dev/null
fi

vault policy write runtime-read /vault/policies/runtime-read.hcl >/dev/null
echo 'KV v2 and the read-only runtime policy are ready.'