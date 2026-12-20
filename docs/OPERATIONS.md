# Deployment, backup and restore

For the person who runs the server. Every command here was tested on 17 December 2026 on a separate stack.

## What you need

- A Linux server with Docker, Compose 2.24 or newer, and `unzip`. Start with 4 CPU cores and 8 GB of memory, then adjust to real use.
- A domain name that points to the server, with ports 80 and 443 open. Phones need HTTPS to work offline.
- Git access to this repository.

Vercel and similar hosts do not work: Odoo is a long-running server with its own database and files.

## First installation

**1. Get the code and create the settings files.**

```bash
git clone https://github.com/Aayush-13-cpu/site-to-bill.git && cd site-to-bill
sed "s/change-me/$(openssl rand -hex 24)/" .env.example > .env
sed "s/change-me/$(openssl rand -hex 24)/" config/odoo.conf.example > config/odoo.conf
```

**2. Add your database name and domain to `.env`.** Replace the `DB_NAME` line that is already there.

```
DB_NAME=site_to_bill
SITE_DOMAIN=app.example.com
```

**3. Define a short command** for the rest of this page. Run it again in each new terminal.

```bash
prod() { docker compose -f docker-compose.yml -f docker-compose.prod.yml "$@"; }
```

**4. Create the database.** To move an existing system here, follow [Restore](#restore) instead.

```bash
prod run --rm odoo -- -d site_to_bill -i cm_tender,cm_store,cm_store_procurement,cm_plant_finance,cm_quality,cm_documents --stop-after-init
```

**5. Set the admin password** before the server is online. Replace `choose-a-password`. (Country Nepal and NPR are already set.)

```bash
prod run --rm -T odoo -- shell -d site_to_bill --no-http <<'EOS'
env.ref("base.user_admin").write({"password": "choose-a-password", "group_ids": [(4, env.ref("cm_audit.group_auditor").id)]})
env.cr.commit()
EOS
```

**6. Start it.**

```bash
prod up -d
```

Open `https://app.example.com`. Caddy gets the certificate by itself. The phone app is at `/site`.

**7. Fill in the business settings** under Configuration > Finance Setup. The software never guesses a tax, wage or approval limit. A
feature that needs one stops and names it.

## Automatic deployment from GitHub

When CI passes on `main`, the Release workflow moves the `production` branch to that commit. The server checks that branch every
two minutes, backs up the database, upgrades and restarts (`scripts/deploy.sh`). GitHub holds no key for the server.

Set up once, as root, on a server with Docker, Compose, Git, `unzip` and `openssl`:

```bash
git clone https://github.com/Aayush-13-cpu/site-to-bill.git /srv/site-to-bill && cd /srv/site-to-bill
sed "s/change-me/$(openssl rand -hex 24)/" .env.example > .env
sed "s/change-me/$(openssl rand -hex 24)/" config/odoo.conf.example > config/odoo.conf
sed -i 's/^DB_NAME=.*/DB_NAME=site_to_bill/' .env
printf 'SITE_DOMAIN=app.example.com\n' >> .env
scripts/deploy.sh                       # first install; the admin password is written to ./admin-password
cp deploy/systemd/site-to-bill-deploy.* /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now site-to-bill-deploy.timer
```

**Without a domain** (plain `http://SERVER-IP/odoo`), also add `CADDYFILE=Caddyfile.http` to `.env` before the first install.
Passwords then travel unencrypted and phones cannot work offline, so use it only until there is a domain.

**When another web server already owns ports 80 and 443**, set `CADDYFILE=Caddyfile.http`, `HTTP_PORT=127.0.0.1:8069` and
`HTTPS_PORT=127.0.0.1:8070` in `.env`, and let that web server pass a port of its own to `127.0.0.1:8069` (with WebSocket
upgrade, `Host $http_host` and `X-Forwarded-Proto`).

Watch it with `journalctl -u site-to-bill-deploy -n 100`. A release that failed leaves the previous version running and is not
retried; delete `.failed` to try again. A failed database upgrade may need [Restore](#restore).

## Backup

One file holds the database and all photos and attachments.

```bash
scripts/backup.sh site_to_bill
```

It prints the file name when the backup is complete and checked. Run it before every upgrade, and every night with `cron`
(`crontab -e`, here at 01:15, with your own path):

```
15 1 * * * /srv/site-to-bill/scripts/backup.sh site_to_bill
```

- **Copy the file to another place.** A backup on the same server is lost with the server.
- It contains private data: names, wages and bills. Restrict who can read it, and never commit it to Git. `backups/` is ignored.
- Keep `.env` and `config/odoo.conf` somewhere safe as well. They are not in the backup.
- How long to keep backups is the company's decision. Nothing deletes old ones automatically.

## Restore

Restore into a **new** database name first, and switch over when it is right. This works on a new server too, after steps 1 to 3 above.

```bash
prod up -d --wait db
prod run --rm -T odoo sh -c 'cat > /tmp/restore.zip && PGPASSWORD="$PASSWORD" odoo db --db_host "$HOST" -r "$USER" load site_to_bill_restored /tmp/restore.zip' < backups/FILE.zip
```

Then set `DB_NAME=site_to_bill_restored` in `.env` and run `prod up -d`.

For a practice restore, add `-n` after `load`. It switches off email and scheduled jobs, so a copy cannot contact anyone.

**Check it:** log in, open Construction > Overview, open one approved daily report with a photo and one bill, then open the audit trail and
check that it says the trail is intact.

Practise this every few months. A backup that was never restored is only a hope.

## Upgrade

```bash
# 1. back up (see above)
prod stop odoo
git pull --ff-only
prod build
prod run --rm odoo -- -d site_to_bill -u cm_base --stop-after-init
prod up -d
```

Phones keep working while the server is stopped and send their entries afterwards.

`-u cm_base` upgrades every module of this project. Upgrading a single module can fail, because they share models from `cm_base`.

**From version 1**, add the new modules in the same command:

```bash
prod run --rm odoo -- -d site_to_bill -u cm_base -i cm_tender,cm_store,cm_store_procurement,cm_plant_finance,cm_quality,cm_documents --stop-after-init
```

**If an upgrade goes wrong:** go back to the previous release with `git checkout <tag>`, then restore the backup.

## When something is wrong

| Problem | Check |
|---|---|
| Page does not open | `prod ps`, then `prod logs --tail 50 odoo` |
| No certificate | `prod logs caddy`. The domain must point to this server and port 80 must be open |
| "Internal Server Error" after an update | The `-u cm_base` step was skipped |
| Phone says "Needs attention" | Open the item. It shows what the server refused and why. Nothing is deleted from the phone |
| A posting stops and names an account | Set that account in Configuration > Finance Setup |

**Never run `docker compose down -v`.** It deletes the database and all photos.
