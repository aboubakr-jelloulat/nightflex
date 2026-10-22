#!/bin/sh
set -eu

# The official Postgres entrypoint executes init scripts as the `postgres` user.
# Compose file-backed secrets retain their host ownership, so copy this one to a
# private, PostgreSQL-readable runtime location before privileges are dropped.
if [ "${1:-}" = "postgres" ] && [ -n "${SOCIAL_APP_PASSWORD_FILE:-}" ]; then
    if [ ! -r "$SOCIAL_APP_PASSWORD_FILE" ]; then
        echo "Cannot read SOCIAL_APP_PASSWORD_FILE" >&2
        exit 1
    fi

    runtime_secret_dir="$(mktemp -d /tmp/social-db-secret.XXXXXX)"
    chown postgres:postgres "$runtime_secret_dir"
    chmod 700 "$runtime_secret_dir"
    cp "$SOCIAL_APP_PASSWORD_FILE" "$runtime_secret_dir/social_app_password"
    chown postgres:postgres "$runtime_secret_dir/social_app_password"
    chmod 600 "$runtime_secret_dir/social_app_password"
    export SOCIAL_APP_PASSWORD_FILE="$runtime_secret_dir/social_app_password"
fi

exec /usr/local/bin/docker-entrypoint.sh "$@"
