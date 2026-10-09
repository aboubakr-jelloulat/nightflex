#!/bin/sh
set -eu

if [ -z "${SOCIAL_APP_PASSWORD_FILE:-}" ] || [ ! -r "$SOCIAL_APP_PASSWORD_FILE" ]; then
    echo "SOCIAL_APP_PASSWORD_FILE must point to a readable app-password secret" >&2
    exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=app_password="$(cat "$SOCIAL_APP_PASSWORD_FILE")" <<'SQL'
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'social_app') THEN
        CREATE ROLE social_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION;
    END IF;
END
$$;

ALTER ROLE social_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD :'app_password';

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS social AUTHORIZATION social_app;
ALTER SCHEMA social OWNER TO social_app;

REVOKE ALL ON DATABASE social_db FROM PUBLIC;
GRANT CONNECT ON DATABASE social_db TO social_app;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

ALTER ROLE social_app IN DATABASE social_db SET search_path = social, public;
SQL
