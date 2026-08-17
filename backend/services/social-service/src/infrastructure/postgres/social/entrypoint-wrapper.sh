#!/bin/sh
set -e
PASS=$(cat /run/secrets/social_app_password)
psql -U postgres -d social_db -v social_app_password="$PASS" -f /docker-entrypoint-initdb.d/00-init.sql.template

# PostgreSQL doesn't understand :'social_app_password' as a placeholder so $PASS replace the placeholder with actual value

# This script initializes the PostgreSQL database during Docker container startup. 
# It securely reads the database password from Docker secrets and executes the SQL initialization script
