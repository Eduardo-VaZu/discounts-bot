#!/bin/sh
# Dumps the app database to /backups/<name>.dump (custom format). Runs inside the database
# container, which already has the credentials in its environment.
set -eu
name="${1:-descuentos}"
mkdir -p /backups
pg_dump -U "$POSTGRES_USER" -Fc -f "/backups/$name.dump" "$POSTGRES_DB"
echo "wrote backups/$name.dump"
