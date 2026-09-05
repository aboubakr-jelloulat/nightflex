#!/bin/sh
set -e

# Install envsubst inside the PostgreSQL container
apk add --no-cache gettext


# Read the app password from Docker secret
SOCIAL_APP_PASSWORD=$(cat /run/secrets/social_app_password)
export SOCIAL_APP_PASSWORD

# replace ${SOCIAL_APP_PASSWORD} with actual value
envsubst < /docker-entrypoint-initdb.d/init.sql.template > /docker-entrypoint-initdb.d/00-init.sql

exec /usr/local/bin/docker-entrypoint.sh postgres