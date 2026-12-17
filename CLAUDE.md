# Site-to-Bill — Construction Management on Odoo (Nepal)

Offline-first construction management for Nepali contractors, built as **custom Odoo addons** plus a small **offline site PWA**.
Promise: *Record once. Know daily. Bill faster.* Source concept: `Construction_Site_to_Bill_Pitch_Nepal` (24 slides).

## Two developers, one repo
Developer A: M01, M05, M06, M07, M11, M12, sync, theme, migrations. Developer B: M02, M03, M04, M08, M09, M10, M13, CI. Work on `feat/<a|b>-<phase>-<task>` branches, open a PR, merge when CI is green. Contracts: `docs/contracts/`. Progress: `docs/progress/`. All costs post through `cm.cost.ledger`; never add a second ledger.

## Status
- New device? Set up with `README.md` first.
- Built, tested (`scripts/test-odoo.sh` + the phone app's) and installed in `cm_dev`: `cm_base` (roles, locations, Nepali units, navy brand),
  `cm_boq` (BOQ + Excel import), `cm_dpr` (daily site log, approval/lock, DPR PDF, BOQ progress, delay register, EOT evidence pack),
  `cm_site_app` (sync API + offline phone app at `/site`, source `site-app/`, contract `docs/api/sync.md`),
  `cm_audit` (hash-chained append-only trail, 8 checks, findings → closure, audit PDF),
  `cm_dashboard` (Construction Overview home), `cm_billing` (Measurement Book + RA/IPC bill: retention, advance
  recovery, TDS, VAT; due dates, ageing, overdue reminders, receivables per client).
- **BS dates (A2, done):** `cm_base/bikram_sambat.py` + `cm_base/static/bs_calendar.json` (majority of 3 open-source
  tables, BS 2000–2086 = 1943-04-14…2030-04-13; outside → "n/a", never guessed). Add a BS field with
  `bs_date_field("date", "date_bs")`; phone app uses the same JSON via `site-app/src/bs.ts`.
- Roadmap: `docs/planned-improvements.md`. A1, A2, A4, A5 done. **Next: A3 Nepali language**, then deployment
  (needs a Docker server + domain; Vercel cannot run Odoo).
- Git: commit and push tested work through PRs (PRD v2). Never commit `.env`, `config/odoo.conf` or database dumps.
- Dev DB `cm_dev` exists only on the owner's first device; a new device starts empty (README). It is in NPR and has demo project "Demo – Hospital Block B", RA-01 (submitted), audit runs, and demo
  logins `engineer` (site engineer) and `manager` (PM + auditor).
- Upstream: **https://github.com/odoo/odoo.git** (Odoo Community, LGPL-3), branch **`19.0`**, in `odoo/` as a shallow, sparse checkout: all 407 addons **except `l10n_*`** country packs. Add one with `git -C odoo sparse-checkout add addons/l10n_xx`.
- We **do not fork or edit** `odoo/`. We run it unchanged and add our `addons/` folder to `addons_path`.

## Architecture (one line each)
- **Odoo backend** = system of record. Reuse core apps first: `project`, `stock`, `purchase`, `account`, `uom`, `mail`, `portal`, `maintenance`.
- **Custom addons** in `addons/`, all prefixed `cm_` (see `docs/PLAN.md` §4).
- **Site PWA** in `site-app/` (React + TypeScript + Vite, IndexedDB queue). Built output is served **by an Odoo addon** (same origin: no CORS, same session).
- **Design system**: `design-system/site-to-bill/MASTER.md` (source of truth for colours, type, touch rules).

## Non-negotiable rules
1. **Reuse before build.** Check Odoo core → OCA → only then write a `cm_` model. (skill: `ecc:search-first`)
2. **Never patch Odoo core.** Extend with `_inherit`, views with `inherit_id` + xpath.
3. **Scope is PRD v2** (`Construction_Development_Package_v2/Construction_PRD_v2/`), which replaced the old site-to-bill-only rule. Build only what it documents. Never invent tax rates or financial policies: leave them unset and configurable.
4. **Approved records are locked.** Changes after approval require a revision; history is kept via `mail.thread` tracking.
5. **Money** uses `Monetary` fields in NPR. **Quantities** use `uom` rounding and `float_compare`, never `==`.
6. **Every sync write is idempotent** (`client_uuid` unique per record).
7. **Dual dates**: store AD (`fields.Date`), display BS + AD. Never store BS as the source of truth.
8. Every business rule from the slides' "System checks" columns becomes a constraint or check **with a test**.
9. Site UI follows `MASTER.md`: 48px touch targets, minimal typing, visible sync state, works fully offline.

## Project skills (custom, in `.claude/skills/`)
| Skill | Use when |
|---|---|
| `odoo-addon` | Writing or reviewing any Odoo model, view, security, report, controller or test |
| `nepal-construction` | Any domain logic: DPR, BOQ, MB, RA/IPC, retention, VAT/TDS, BS dates, units, roles |
| `site-pwa-offline` | Anything in `site-app/` or the sync API |

Third-party skill: `headroom` (cuts LLM input tokens in code that calls an LLM; nothing in this app does yet). Unmodified copy from https://github.com/headroomlabs-ai/headroom, v0.46.0, 17 Dec 2026, Apache-2.0.

Full skill routing (ECC + ui-ux-pro-max), by phase: `docs/SKILLS.md`.

## Commands
```bash
# Optional: Odoo source in odoo/ (git-ignored; README says how to get it). Update it:
git -C odoo -c http.version=HTTP/1.1 pull --depth 1
# Dev env (Docker: odoo:19.0 + postgres:16; secrets in .env, see .env.example)
docker compose up -d                       # Odoo at http://127.0.0.1:8069
docker compose logs -f odoo
# Create/init the dev DB once (no demo data; Odoo 19 default)
docker compose run --rm odoo -- -d cm_dev -i base --stop-after-init
# Install / upgrade an addon
docker compose run --rm odoo -- -d cm_dev -i <addon> --stop-after-init   # -u to upgrade
# Odoo tests for one addon (throwaway DB). Already installed in cm_test? Use -u, or 0 tests run.
docker compose run --rm odoo -- -d cm_test -i <addon> --test-enable --stop-after-init --test-tags /<addon>
# odoo/ (source checkout) is for reading core code only; Docker runs the image's Odoo.
# Phone app (PWA). `npm run build` writes into addons/cm_site_app/static/app (commit the build output).
cd site-app && npm test && npm run build      # then open http://127.0.0.1:8069/site
cd site-app && npm run dev                     # hot reload; proxies /cm and /web to Odoo on :8069
# Service workers and offline need https on real phones (localhost is exempt).
```

## Workflow
- New feature: `/ecc:orch-add-feature` (plan gate → TDD → review → commit gate).
- Bug: `/ecc:orch-fix-defect`. Review: `/code-review` or `ecc:python-reviewer` / `ecc:react-reviewer`.
- Before a PR: `ecc:verification-loop`. Keep diffs small (ponytail).
