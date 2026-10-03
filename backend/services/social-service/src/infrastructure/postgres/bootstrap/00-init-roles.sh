#!/bin/sh
set -eu 

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=app_password="$(cat /run/secrets/social_app_password)" <<'SQL'
SELECT format(
    'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD %L',
    'social_app',
    :'app_password'
)
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'social_app')
\gexec

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS social AUTHORIZATION social_app;

REVOKE ALL ON DATABASE social_db FROM PUBLIC;
GRANT CONNECT ON DATABASE social_db TO social_app;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

ALTER ROLE social_app IN DATABASE social_db SET search_path = social, public;
SQL
