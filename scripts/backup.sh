#!/bin/sh
# Back up one database and all its files into backups/. Safe to run from cron: an incomplete backup is never kept.
# usage: scripts/backup.sh <database>
set -eu
umask 077
cd "$(dirname "$0")/.."
mkdir -p backups
file=backups/$1-$(date +%F-%H%M).zip
trap 'rm -f "$file.part"' EXIT
docker compose exec -T odoo sh -c 'PGPASSWORD="$PASSWORD" exec odoo db --db_host "$HOST" -r "$USER" dump "$0" -' "$1" > "$file.part" 2> /dev/null
unzip -tq "$file.part" > /dev/null
mv "$file.part" "$file"
echo "$file"
