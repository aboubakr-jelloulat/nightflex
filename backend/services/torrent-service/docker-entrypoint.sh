#!/bin/sh
set -eu

if [ "$(id -u)" = "0" ]; then
  : "${DOWNLOAD_PATH:=/app/downloads}"
  mkdir -p "$DOWNLOAD_PATH"
  chown nightflex:nightflex "$DOWNLOAD_PATH"
  exec setpriv --reuid=nightflex --regid=nightflex --init-groups "$@"
fi

exec "$@"
