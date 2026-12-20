#!/bin/sh
# Bring this server to the commit on the `production` branch (moved there by GitHub after CI passes on main).
# Run by deploy/systemd/site-to-bill-deploy.timer; safe to run by hand. usage: scripts/deploy.sh
set -eu

main() {
    cd "$(dirname "$0")/.."
    exec 9>.deploy.lock
    flock -n 9 || return 0

    git fetch -q origin production
    new=$(git rev-parse origin/production)
    old=$(cat .deployed 2>/dev/null || true)
    [ "$new" != "$old" ] || return 0
    # a release that failed is not retried every few minutes; delete .failed to try again
    [ "$new" != "$(cat .failed 2>/dev/null || true)" ] || return 0

    db=$(sed -n 's/^DB_NAME=//p' .env)
    [ -n "$db" ] || { echo "set DB_NAME in .env"; return 1; }
    prod() { docker compose -f docker-compose.yml -f docker-compose.prod.yml "$@"; }

    prod up -d --wait db
    exists=$(prod exec -T db psql -U odoo -d postgres -tAc "select 1 from pg_database where datname='$db'")
    if [ -n "$exists" ]; then
        prod up -d odoo
        scripts/backup.sh "$db" # no backup, no upgrade
    fi

    trap 'echo "$new" > .failed; echo "deploy of $new failed"; [ -z "$old" ] || { git checkout -q --detach "$old"; prod up -d; }' EXIT
    git checkout -q --detach "$new"
    prod build -q
    prod stop odoo
    mods=$(ls -d addons/cm_*/ | xargs -n1 basename | paste -sd, -)
    prod run --rm -T odoo -- -d "$db" -i "$mods" -u cm_base --stop-after-init

    if [ -z "$exists" ]; then
        # a new database starts as admin/admin: replace that before anyone can reach it
        (umask 077; openssl rand -base64 18 > admin-password)
        prod run --rm -T -e CM_ADMIN_PASSWORD="$(cat admin-password)" odoo -- shell -d "$db" --no-http --log-level=warn <<'EOS'
import os
env.ref("base.user_admin").write({"password": os.environ["CM_ADMIN_PASSWORD"], "group_ids": [(4, env.ref("cm_audit.group_auditor").id)]})
env.cr.commit()
EOS
        echo "new database: the admin password is in $(pwd)/admin-password"
    fi

    prod up -d
    trap - EXIT
    echo "$new" > .deployed
    rm -f .failed
    echo "deployed $new"
}

main "$@"; exit
