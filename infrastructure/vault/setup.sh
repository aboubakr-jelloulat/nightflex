#!/bin/sh
set -eu
umask 077
operation=${1:-ready}
case "$operation" in ready|import) ;; *) echo "Use ready or import." >&2; exit 1 ;; esac
die() { echo "$*" >&2; exit 1; }

inputs() {
    action=$1
    set -- -mount=secret
    [ "$action" != create ] || set -- "$@" -cas=0
    set -- "$@" nightflex/agent-runtime
    while read -r key path; do
        file="/inputs/$path"
        [ -f "$file" ] && [ -s "$file" ] || die "Prepare input: $path"
        jq -Rs . "$file" | jq -rj . | cmp -s - "$file"
        jq -eRs 'test("\\S") and (contains("\u0000") | not)' "$file" >/dev/null
        set -- "$@" "$key=@$file"
    done < /work/files.list
    [ "$action" = check ] || vault kv put "$@" >/dev/null
}

[ "$operation" != import ] || inputs check
state=
for attempt in $(seq 1 30); do
    state=$(vault status -format=json 2>/dev/null) && break
    code=$?
    [ "$code" -ne 2 ] || break
    sleep 1
done
printf '%s' "$state" | jq -e '(.initialized|type)=="boolean" and (.sealed|type)=="boolean"' >/dev/null

if printf '%s' "$state" | jq -e '.initialized == false' >/dev/null; then
    for record in /operator/vault-*.json /operator/vault-*.token /operator/vault-approle; do
        if [ -e "$record" ] || [ -L "$record" ]; then
            die "Uninitialized Vault has old operator records. Confirm the intended storage first."
        fi
    done
    inputs check
    (set -C; vault operator init -key-shares=1 -key-threshold=1 -format=json > /operator/vault-init.json)
    echo "Initialized new storage; recovery material saved privately."
fi

record=/operator/vault-init.json
key_field=unseal_keys_b64
if [ -e /operator/vault-current-recovery.json ] || [ -L /operator/vault-current-recovery.json ]; then
    record=/operator/vault-current-recovery.json
    key_field=keys_base64
    jq -e '.rekey_verified == true and .unseal_shares == 1' "$record" >/dev/null
fi
jq -e --arg field "$key_field" '
    .unseal_threshold == 1 and
    (.root_token | type == "string" and length > 0 and
        (test("\\s") | not) and (contains("\u0000") | not)) and
    (.[$field] | type == "array" and length == 1 and
        (.[0] | type == "string" and length > 0))
' "$record" >/dev/null

state=$(vault status -format=json) || test "$?" -eq 2
if printf '%s' "$state" | jq -e '.sealed == true' >/dev/null; then
    jq -c --arg field "$key_field" '{key: .[$field][0]}' "$record" |
        vault write -format=json sys/unseal - >/dev/null
fi
vault status >/dev/null
VAULT_TOKEN=$(jq -er '.root_token' "$record")
export VAULT_TOKEN
temporary=
role_file=
secret_file=
trap 'unset VAULT_TOKEN; rm -f "$temporary" "$role_file" "$secret_file" /tmp/.vault-token' EXIT

mounts=$(vault secrets list -format=json)
if printf '%s' "$mounts" | jq -e 'has("secret/")' >/dev/null; then
    printf '%s' "$mounts" | jq -e '."secret/".type == "kv" and ."secret/".options.version == "2"' >/dev/null
else
    vault secrets enable -path=secret kv-v2 >/dev/null
fi
vault policy write agent-read /work/agent-read.hcl >/dev/null
if [ "$operation" = import ]; then
    inputs import
else
    temporary=$(mktemp /tmp/agent-metadata.XXXXXX)
    if ! vault kv metadata get -mount=secret nightflex/agent-runtime >/dev/null 2>"$temporary"; then
        grep -Fxq 'No value found at secret/metadata/nightflex/agent-runtime' "$temporary" || die "Cannot verify the Agent document; nothing was imported."
        inputs create
        echo "Seeded the Agent document once."
    fi
fi

temporary=$(mktemp /tmp/agent-document.XXXXXX)
vault kv get -format=json -mount=secret nightflex/agent-runtime > "$temporary"
if ! jq -e '.data.data.auth_app_password | type == "string" and length > 0' "$temporary" >/dev/null; then
    version=$(jq -er '.data.metadata.version' "$temporary")
    test -s /inputs/infrastructure/secrets/auth_app_password.txt
    vault kv patch -mount=secret -cas="$version" nightflex/agent-runtime \
        auth_app_password=@/inputs/infrastructure/secrets/auth_app_password.txt >/dev/null
fi
rm -f "$temporary"
temporary=

methods=$(vault auth list -format=json)
if printf '%s' "$methods" | jq -e 'has("approle/")' >/dev/null; then
    printf '%s' "$methods" | jq -e '."approle/".type == "approle"' >/dev/null
else
    vault auth enable approle >/dev/null
fi
vault write auth/approle/role/nightflex-agent \
    token_policies=agent-read token_no_default_policy=true token_num_uses=0 \
    token_ttl=1h token_max_ttl=24h token_explicit_max_ttl=24h \
    bind_secret_id=true secret_id_ttl=24h secret_id_num_uses=0 >/dev/null

mkdir -p /operator/vault-approle
chmod 700 /operator/vault-approle
role_file=$(mktemp /operator/vault-approle/.role.XXXXXX)
secret_file=$(mktemp /operator/vault-approle/.secret.XXXXXX)
vault read -field=role_id auth/approle/role/nightflex-agent/role-id > "$role_file"
vault write -field=secret_id -f auth/approle/role/nightflex-agent/secret-id > "$secret_file"
test -s "$role_file" && test -s "$secret_file"
test ! -d /operator/vault-approle/role-id && test ! -d /operator/vault-approle/secret-id
mv "$role_file" /operator/vault-approle/role-id
mv "$secret_file" /operator/vault-approle/secret-id
echo "Vault is unsealed; AppRole credentials are ready."
