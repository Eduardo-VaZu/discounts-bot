#!/bin/sh
# Loads /backups/<name>.dump into the app database, replacing what is there.
set -eu
name="${1:?usage: restore.sh <name>}"
test -f "/backups/$name.dump" || { echo "no backups/$name.dump" >&2; exit 1; }
pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner "/backups/$name.dump"
echo "restored backups/$name.dump"
