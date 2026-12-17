#!/bin/sh
# Run every cm_* Odoo test in a fresh database. Used by CI and by developers.
# usage: scripts/test-odoo.sh [module,module...]     default: all cm_* modules
set -eu
cd "$(dirname "$0")/.."
mods=${1:-$(ls -d addons/cm_*/ | xargs -n1 basename | paste -sd, -)}
tags=$(echo "$mods" | sed 's/\([^,]*\)/\/\1/g')
db=cm_ci_test
log=$(mktemp)
docker compose up -d --wait db
docker compose exec -T db dropdb -U odoo --if-exists "$db"
docker compose run --rm -T odoo -- -d "$db" -i "$mods" --test-enable --stop-after-init --test-tags "$tags" >"$log" 2>&1 || true
grep -E " (ERROR|CRITICAL) " -A 25 "$log" || true
result=$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$log" | tail -1)
echo "${result:-No test result found. Last lines:}"
[ -n "$result" ] || { tail -40 "$log"; exit 1; }
docker compose exec -T db dropdb -U odoo --if-exists "$db"
# "0 tests" looks green but means nothing ran.
echo "$result" | grep -q "0 failed, 0 error(s) of [1-9]" && ! grep -qE " CRITICAL " "$log"
