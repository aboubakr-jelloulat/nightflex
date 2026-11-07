#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$ROOT"
PRIVATE="$ROOT/infrastructure/cybersec/private"
MANIFEST="$ROOT/infrastructure/vault/agent/files.list"
compose() { docker compose -f "$ROOT/infrastructure/docker/docker-compose.vault.yml" "$@"; }

if ! compose exec -T vault vault status >/dev/null 2>&1; then
    echo "Start Vault and unseal it first; see make vault-up / vault-unseal." >&2
    exit 1
fi
test -f "$PRIVATE/vault-approle/role-id" && test -s "$PRIVATE/vault-approle/role-id"
test -f "$PRIVATE/vault-approle/secret-id" && test -s "$PRIVATE/vault-approle/secret-id"
mkdir -p "$PRIVATE"
chmod 700 "$PRIVATE"
stage=$(mktemp -d "$PRIVATE/.agent-render.XXXXXX")
trap 'rm -rf "$stage"' EXIT
export VAULT_RENDER_DIR="$stage"
export LOCAL_UID=$(id -u) LOCAL_GID=$(id -g)
compose run --rm -T --no-deps vault-agent

device=$(df -P "$stage" | awk 'NR==2 {print $1}')
while read -r key path; do
    test -f "$stage/$key" && test -s "$stage/$key"
    LC_ALL=C grep -q '[^[:space:]]' "$stage/$key"
    test ! -d "$path"
    parent=$(dirname "$path")
    mkdir -p "$parent"
    test -w "$parent"
    test "$(df -P "$parent" | awk 'NR==2 {print $1}')" = "$device"
done < "$MANIFEST"

mkdir -p infrastructure/secrets
chmod 700 infrastructure/secrets
while read -r key path; do
    mv "$stage/$key" "$path"
done < "$MANIFEST"
echo "Published all 17 Agent outputs; recreate application containers to refresh mounts."
