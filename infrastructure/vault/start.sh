#!/bin/sh
set -eu

login=$(jq -n --rawfile role "/run/secrets/${VAULT_SERVICE}_role_id" \
    --rawfile secret "/run/secrets/${VAULT_SERVICE}_secret_id" \
    '{role_id: $role, secret_id: $secret}')
response=$(curl -fsS --connect-timeout 5 --max-time 10 \
    -H 'Content-Type: application/json' --data "$login" "$VAULT_ADDR/v1/auth/approle/login")
token=$(printf '%s' "$response" | jq -er '.auth.client_token')
response=$(curl -fsS --connect-timeout 5 --max-time 10 -H "X-Vault-Token: $token" \
    "$VAULT_ADDR/v1/secret/data/nightflex/$VAULT_SERVICE")

case "$VAULT_SERVICE" in
    auth-db|torrent-service|social-service)
        POSTGRES_PASSWORD=$(printf '%s' "$response" | jq -er '.data.data.db_password')
        test -n "$POSTGRES_PASSWORD"
        export POSTGRES_PASSWORD
        ;;
    discovery-cache)
        REDIS_PASSWORD=$(printf '%s' "$response" | jq -er '.data.data.redis_password')
        test -n "$REDIS_PASSWORD"
        set -- "$@" --requirepass "$REDIS_PASSWORD"
        ;;
    grafana)
        GF_SECURITY_ADMIN_USER=$(printf '%s' "$response" | jq -er '.data.data.admin_user')
        GF_SECURITY_ADMIN_PASSWORD=$(printf '%s' "$response" | jq -er '.data.data.admin_password')
        GF_SMTP_PASSWORD=$(printf '%s' "$response" | jq -er '.data.data.smtp_password')
        test -n "$GF_SECURITY_ADMIN_USER"
        test -n "$GF_SECURITY_ADMIN_PASSWORD"
        test -n "$GF_SMTP_PASSWORD"
        export GF_SECURITY_ADMIN_USER GF_SECURITY_ADMIN_PASSWORD GF_SMTP_PASSWORD
        ;;
    *) echo "Unknown Vault consumer: $VAULT_SERVICE" >&2; exit 1 ;;
esac
unset login response token
exec "$@"
