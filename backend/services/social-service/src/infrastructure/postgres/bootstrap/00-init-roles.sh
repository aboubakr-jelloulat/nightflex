#!/bin/sh
set -eu 

get_secret() {
    secret_file=$1 # The file path to read the docker secret 
    fallback=${2:-} # fallback environment variable

    # -n : Checks if the path is not empty.
    # -n : Checks if the path is readable.

    if [ -n "$secret_file" ] && [ -r "$secret_file" ]; then
        cat "$secret_file"
    else
        printf '%s' "$fallback"
    fi
}

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=app_password="$(get_secret "${SOCIAL_APP_PASSWORD_FILE:-}" "${SOCIAL_APP_PASSWORD:-}")" <<'SQL'
SELECT format(
    'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD %L',
    'social_app',
    :'app_password'
)
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'social_app')
\gexec

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS social;
ALTER SCHEMA social OWNER TO CURRENT_USER;
GRANT USAGE ON SCHEMA social TO social_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA social TO social_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA social TO social_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA social GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO social_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA social GRANT USAGE, SELECT ON SEQUENCES TO social_app;

REVOKE ALL ON DATABASE social_db FROM PUBLIC;
GRANT CONNECT ON DATABASE social_db TO social_app;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

ALTER ROLE social_app IN DATABASE social_db SET search_path = social, public;
SQL
