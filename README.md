# Site-to-Bill

Construction management for contractors in Nepal. Site engineers record the day's work on a phone, even with no signal. The
office approves it, measures it, and turns it into a running bill (RA / IPC).

**Daily log → Approval → Measurement → Bill.** Each fact is entered once, and nobody types a quantity into a bill.

Built with Odoo 19 (Python), PostgreSQL 16, and an offline phone app in React and TypeScript.

## Features

- **Offline phone app** for engineers, storekeepers and managers: saves on the phone first and syncs when there is a connection
- **Daily site logs:** work, labour, materials, equipment, delays and photos, with approval, locking and a PDF report
- **Tenders and contracts:** estimates with rate analysis, bids, guarantees, variations and extensions of time
- **BOQ:** Bill of Quantities per project, with Excel import and progress tracking
- **Procurement:** material requests, three-quote comparison, approvals, and a match of order, receipt and vendor bill before payment
- **Stores, machines and crusher:** receipts, issues, transfers, counts, machine hours and crusher production
- **Labour and payroll:** attendance, wage rates, SSF and tax rules that the company enters itself
- **Billing:** Measurement Book and RA / IPC bills with retention, advance recovery, TDS and VAT
- **Receivables:** due dates, ageing and overdue reminders, by client
- **Finance:** one cost ledger, subcontracts, expenses, loans, closed periods, profit by project and financial statements
- **Quality and documents:** test records, safety checklists, incidents, permits and versioned drawings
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
docker compose run --rm odoo -- -d cm_dev -i cm_tender,cm_store,cm_store_procurement,cm_plant_finance,cm_quality,cm_documents --stop-after-init
```

**3. Set your admin password, the currency and the country.** Replace `choose-a-password` first.

```bash
docker compose run --rm -T odoo -- shell -d cm_dev --no-http <<'EOF'
npr = env.ref("base.NPR")
npr.active = True
env.ref("base.main_company").write({"currency_id": npr.id, "country_id": env.ref("base.np").id})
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

**5. Enter your business settings** in Configuration > Finance Setup. Tax rates, wage rates and approval limits are never guessed. A
feature that needs one stops and names it.

To try the app with example data, use a separate database. See the first lines of `scripts/seed_demo.py`.

## Guides

| Guide | For |
|---|---|
| [Quick guide](docs/USER_GUIDE.md) | Everyone who uses the app, one page per job |
| [Workflows](docs/WORKFLOWS.md) | How a request becomes a payment, and a daily report becomes a bill |
| [Deployment, backup and restore](docs/OPERATIONS.md) | The person who runs the server |
| [Release notes](CHANGELOG.md) | What is in each version, and what is not |
| [Project book (PDF)](docs/Site-to-Bill-Project-Book.pdf) | Developers new to the project: how it is built on Odoo and kept up to date |
| [Requirements](Construction_PRD_v2/) and [their status](docs/prd-v2/TRACEABILITY.md) | Developers |

## Tests

```bash
scripts/test-odoo.sh                      # all Odoo modules, in a separate test database
cd site-app && npm ci && npm test         # phone app
scripts/e2e-phone.sh                      # phone app in real Chrome: offline, sync, and the look of each screen
```

All must end with 0 failures. GitHub runs the same checks on every pull request.

## Making changes

| After changing | Run |
|---|---|
| A module in `addons/`, or after `git pull` | `docker compose run --rm odoo -- -d cm_dev -u cm_base --stop-after-init`, then `docker compose restart odoo` |
| The phone app in `site-app/` | `cd site-app && npm run build`, then commit `addons/cm_site_app/static/app/` |

Use `docker compose logs -f odoo` to see errors. Do not run `docker compose down -v`: it deletes the database.

## Project structure

| Path | Contents |
|---|---|
| `addons/cm_base` | Roles, site locations, units, BS dates |
| `addons/cm_boq` | Bill of Quantities |
| `addons/cm_dpr` | Daily logs, delay register, PDF reports |
| `addons/cm_planning` | Schedule and progress |
| `addons/cm_labour` | Attendance, wages, payroll |
| `addons/cm_procurement` | Requests, quotes, orders, vendor bill match |
| `addons/cm_store`, `addons/cm_store_procurement` | Site stores, and their link to purchasing |
| `addons/cm_equipment`, `addons/cm_crusher`, `addons/cm_plant_finance` | Machines, crusher, and their link to costs |
| `addons/cm_quality`, `addons/cm_documents` | Quality, safety, permits, versioned documents |
| `addons/cm_ledger`, `addons/cm_finance` | Cost ledger, posting, subcontracts, loans, reports |
| `addons/cm_tender` | Tenders, estimates, contracts, variations |
| `addons/cm_billing` | Measurement Book, bills, receivables |
| `addons/cm_audit` | Change history, checks, findings |
| `addons/cm_dashboard` | Home screen |
| `addons/cm_site_app` | Sync API and the built phone app |
| `site-app/` | Phone app source code |
| `docs/` | Guides, decisions, requirement status and the sync API contract |
| `deploy/`, `docker-compose.prod.yml` | Server setup with HTTPS |
| `design-system/` | Colours, type and touch rules |

## For Claude Code

1. Complete [Setup](#setup) and run the [tests](#tests) before changing anything.
2. Follow the rules in [`CLAUDE.md`](CLAUDE.md). The project skills in `.claude/skills/` load automatically. The plugins named
   in `docs/SKILLS.md` are optional.
3. Change `docs/api/sync.md` first whenever the phone app and server need to exchange something new.
4. The requirements are in `Construction_PRD_v2/`. Continue from the open rows in `docs/prd-v2/TRACEABILITY.md`. Two developers share
   the work, so run `git fetch` first and read `docs/prd-v2/PROGRESS.md` and `PROGRESS_B.md`.
