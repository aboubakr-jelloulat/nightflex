#!/bin/sh
set -e
PASS=$(cat /run/secrets/social_app_password)
psql -U postgres -d social_db -v social_app_password="$PASS" -f /docker-entrypoint-initdb.d/00-init.sql.template