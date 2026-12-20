#!/bin/sh
# Phone app test in real Chrome: fresh demo database, its own server on port 8070. Used by CI and by developers.
# usage: scripts/e2e-phone.sh [screenshot folder]     After an intended visual change: UPDATE_SCREENS=1 scripts/e2e-phone.sh
set -eu
cd "$(dirname "$0")/.."
out=${1:-$(mktemp -d)}
db=cm_e2e
web=cm_e2e_web
mods=$(ls -d addons/cm_*/ | xargs -n1 basename | paste -sd, -)
trap 'docker rm -f $web >/dev/null 2>&1 || true; docker compose exec -T db dropdb -U odoo --if-exists --force $db' EXIT
docker compose up -d --wait db
docker compose exec -T db dropdb -U odoo --if-exists --force "$db"
docker compose run --rm -T odoo -- -d "$db" -i "$mods" --stop-after-init --log-level=warn
password=$(docker compose run --rm -T odoo -- shell -d "$db" --no-http --log-level=warn < scripts/seed_demo.py | tail -n1 | tr -d '\r\n')
docker compose run -d --rm --name "$web" -p 127.0.0.1:8070:8069 odoo -- -d "$db" --db-filter="^$db\$" >/dev/null
for _ in $(seq 1 60); do curl -sf -o /dev/null http://127.0.0.1:8070/web/login && break; sleep 2; done
# the phone under test is in Nepal: on a UTC clock its "today" is a day behind from 18:15 to 24:00 UTC
TZ=Asia/Kathmandu node scripts/e2e-phone.mjs http://127.0.0.1:8070 "$db" "$password" "$out"
