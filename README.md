# Site-to-Bill

Construction management for contractors in Nepal. Site engineers record the day's work on a phone, even with no signal. The
office approves it, measures it, and turns it into a running bill (RA / IPC).

**Daily log → Approval → Measurement → Bill.** Each fact is entered once, and nobody types a quantity into a bill.

Built with Odoo 19 (Python), PostgreSQL 16, and an offline phone app in React and TypeScript.

**Requirements v2** (two-developer build, modules M01–M13): `Construction_PRD_v2/` is authoritative. Status, audit and
traceability: `docs/prd-v2/`; decisions: `docs/adr/`; sync contract: `docs/api/sync.md` + `docs/api/openapi.yaml`.

## Features

- **Daily site logs:** work, labour, materials, equipment, delays and photos, with approval, locking and a PDF report
- **Offline phone app:** saves on the phone first and syncs when there is a connection
- **BOQ:** Bill of Quantities per project, with Excel import and progress tracking
- **Billing:** Measurement Book and RA / IPC bills with retention, advance recovery, TDS and VAT
- **Receivables:** due dates, ageing and overdue reminders, by client
- **Delay register:** one-click evidence PDF for extension-of-time claims
- **Audit:** tamper-evident history of every change, with automatic checks
- **Nepali dates:** Bikram Sambat (BS) shown next to AD

## Setup

You need Git and Docker with Compose. Node.js 22 is only needed to change the phone app. Run every command from the project
folder.

**1. Create the settings files.** They hold passwords, so they are not in this repository.

```bash
sed "s/change-me/$(openssl rand -hex 24)/" .env.example > .env
sed "s/change-me/$(openssl rand -hex 24)/" config/odoo.conf.example > config/odoo.conf
```

**2. Create the database and install the modules.** This takes a few minutes.

```bash
docker compose run --rm odoo -- -d cm_dev -i cm_dashboard,cm_site_app --stop-after-init
```

**3. Set your admin password and the currency.** Replace `choose-a-password` first.

```bash
docker compose run --rm -T odoo -- shell -d cm_dev --no-http <<'EOF'
npr = env.ref("base.NPR")
npr.active = True
env.ref("base.main_company").currency_id = npr
env.ref("base.user_admin").write({
    "password": "choose-a-password",
    "tz": "Asia/Kathmandu",
    "group_ids": [(4, env.ref("cm_audit.group_auditor").id)],
})
env.cr.commit()
EOF
```

**4. Start the app.**

```bash
docker compose up -d
```

| Open | Address |
|---|---|
| Office (log in as `admin`) | http://127.0.0.1:8069 |
| Phone app | http://127.0.0.1:8069/site |

The database starts empty. Create a project, add a site location and BOQ items, then record a daily log.

## Tests

```bash
# Odoo modules, in a separate test database
docker compose run --rm odoo -- -d cm_test -i cm_dashboard,cm_site_app --test-enable --stop-after-init \
  --test-tags /cm_base,/cm_boq,/cm_dpr,/cm_audit,/cm_billing,/cm_dashboard,/cm_site_app

# Phone app
cd site-app && npm ci && npm test
```

The Odoo run should end with `0 failed, 0 error(s) of 99 tests`. To run it again later, replace
`-i cm_dashboard,cm_site_app` with `-u cm_base`; otherwise Odoo skips the installed modules and runs 0 tests.

## Making changes

| After changing | Run |
|---|---|
| A module in `addons/` | `docker compose run --rm odoo -- -d cm_dev -u <module> --stop-after-init`, then `docker compose restart odoo` |
| The phone app in `site-app/` | `cd site-app && npm run build`, then commit `addons/cm_site_app/static/app/` |

Use `docker compose logs -f odoo` to see errors. Do not run `docker compose down -v`: it deletes the database.

## Project structure

| Path | Contents |
|---|---|
| `addons/cm_base` | Roles, site locations, units, BS dates |
| `addons/cm_boq` | Bill of Quantities |
| `addons/cm_dpr` | Daily logs, delay register, PDF reports |
| `addons/cm_billing` | Measurement Book, bills, receivables |
| `addons/cm_audit` | Change history, checks, findings |
| `addons/cm_dashboard` | Home screen |
| `addons/cm_site_app` | Sync API and the built phone app |
| `site-app/` | Phone app source code |
| `docs/` | Product plan, roadmap and sync API contract |
| `design-system/` | Colours, type and touch rules |

## For Claude Code

1. Complete [Setup](#setup) and run the [tests](#tests) before changing anything.
2. Follow the rules in [`CLAUDE.md`](CLAUDE.md). The project skills in `.claude/skills/` load automatically. The plugins named
   in `docs/SKILLS.md` are optional.
3. Change `docs/api/sync.md` first whenever the phone app and server need to exchange something new.
4. Continue from the roadmap in [`docs/planned-improvements.md`](docs/planned-improvements.md).

**Next:** Nepali language (A3), then deployment. Deployment is not set up yet. It needs a Linux server that runs Docker, a
domain, and HTTPS. Vercel cannot host it, because Odoo is a long-running server with its own database and files.
