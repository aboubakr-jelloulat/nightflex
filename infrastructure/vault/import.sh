#!/bin/sh
set -eu
cd /inputs/infrastructure/secrets

for file in auth_db_password auth_app_password auth_jwt_secret auth_csrf_secret auth_smtp_password \
    facebook_client_secret google_client_secret google_token_encryption_key \
    intra42_client_secret two_factor_keys_local two_factor_enrollment_secret_key \
    redis_password tmdb_access_token postgres_password social_app_password social_db_root_password \
    grafana_admin_user grafana_admin_password; do
    test -s "$file.txt"
    jq -Rs . "$file.txt" | jq -rj . | cmp -s - "$file.txt"
    jq -eRs 'test("\\S") and (contains("\u0000") | not)' "$file.txt" >/dev/null
done

vault kv put -mount=secret nightflex/auth-service \
    jwt_secret=@auth_jwt_secret.txt db_password=@auth_app_password.txt db_user=auth_app \
    csrf_secret=@auth_csrf_secret.txt smtp_password=@auth_smtp_password.txt \
    facebook_client_secret=@facebook_client_secret.txt google_client_secret=@google_client_secret.txt \
    google_token_encryption_key=@google_token_encryption_key.txt intra42_client_secret=@intra42_client_secret.txt \
    two_factor_keys=@two_factor_keys_local.txt enrollment_secret_key=@two_factor_enrollment_secret_key.txt >/dev/null

vault kv put -mount=secret nightflex/auth-db db_password=@auth_db_password.txt >/dev/null
vault kv put -mount=secret nightflex/discovery-service \
    tmdb_access_token=@tmdb_access_token.txt redis_password=@redis_password.txt >/dev/null
vault kv put -mount=secret nightflex/discovery-cache redis_password=@redis_password.txt >/dev/null
vault kv put -mount=secret nightflex/torrent-service db_password=@postgres_password.txt >/dev/null
vault kv put -mount=secret nightflex/social-service \
    db_password=@social_app_password.txt root_password=@social_db_root_password.txt >/dev/null
vault kv put -mount=secret nightflex/grafana \
    admin_user=@grafana_admin_user.txt admin_password=@grafana_admin_password.txt \
    smtp_password=@auth_smtp_password.txt >/dev/null
