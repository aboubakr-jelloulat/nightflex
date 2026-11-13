#!/bin/sh
set -eu
umask 077

for svc in auth-service auth-db discovery-service discovery-cache \
           torrent-service social-service grafana; do

    vault policy write "$svc" - <<EOF
path "secret/data/nightflex/$svc" { capabilities = ["read"] }
EOF

    vault write "auth/approle/role/$svc" \
        token_policies="$svc" \
        token_ttl=15m token_max_ttl=15m secret_id_ttl=0 >/dev/null

    vault read -field=role_id "auth/approle/role/$svc/role-id" \
        > "/operator/${svc}_role_id"

    if [ ! -s "/operator/${svc}_secret_id" ]; then
        vault write -f -field=secret_id "auth/approle/role/$svc/secret-id" \
            > "/operator/${svc}_secret_id"
    fi
done

chmod 644 /operator/*_role_id /operator/*_secret_id
