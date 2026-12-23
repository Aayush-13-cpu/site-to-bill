# Site-to-Bill — Construction Management on Odoo (Nepal)

Offline-first construction management for Nepali contractors, built as **custom Odoo addons** plus a small **offline site PWA**.
Promise: *Record once. Know daily. Bill faster.* Source concept: `Construction_Site_to_Bill_Pitch_Nepal` (24 slides).

## Status
- New device? Set up with `README.md` first.
- **Version 2.0.0-beta.2** (`CHANGELOG.md`, `docs/prd-v2/INTEGRATION_REPORT.md`). Requirement status: `docs/prd-v2/TRACEABILITY.md`.
  - Base: `cm_base` (roles, locations, Nepali units, brand, approval-lock mixins), `cm_boq` (BOQ, cost codes, recipes, BOQ upload from PDF/photo/Excel/CSV: `boq_reader.py`),
    `cm_audit` (hash-chained trail, checks, findings), `cm_dashboard` (Overview, Needs attention).
  - Site: `cm_dpr` (daily log, approval/lock, delays, EOT pack), `cm_planning`, `cm_labour` (attendance, wages, payroll),
    `cm_site_app` (sync API + offline phone app at `/site`, source `site-app/`, contract `docs/api/sync.md`).
  - Supply: `cm_procurement`, `cm_store`, `cm_equipment`, `cm_crusher`; bridges that install themselves: `cm_store_procurement`,
    `cm_plant_finance`. Quality and documents: `cm_quality`, `cm_documents`.
  - Money: `cm_ledger` (the only way to post a project cost: `env["cm.cost.ledger"].post`), `cm_billing` (MB, RA/IPC bills),
    `cm_finance` (invoices, subcontracts, loans, reports), `cm_tender` (tenders, estimates, contracts, variations).
- **Roles:** only admin and `cm_base.group_management` open `/odoo`; all others get `/site`. Limited users see assigned projects only: a new model with a
  project needs a rule in its module's `security/cm_project_rules.xml`. Never add company-wide rights to `group_pm`. See `docs/prd-v2/ROLES.md`.
- New approval models inherit `cm.draft.mixin`, their lines `cm.line.lock.mixin`; otherwise the API can skip the approval.
- Servers, backup, restore: `docs/OPERATIONS.md` (`docker-compose.prod.yml` + `deploy/Caddyfile`).
- **BS dates (A2, done):** `cm_base/bikram_sambat.py` + `cm_base/static/bs_calendar.json` (majority of 3 open-source
  tables, BS 2000–2086 = 1943-04-14…2030-04-13; outside → "n/a", never guessed). Add a BS field with
  `bs_date_field("date", "date_bs")`; phone app uses the same JSON via `site-app/src/bs.ts`.
- **Requirements: `Construction_PRD_v2/` is authoritative** (PRD, CONTRACT, DESIGN, ROADMAP, EXECUTION + both PDFs). Two developers:
  A = masters, stores, transfers, equipment, crusher, quality, documents, sync/theme/migrations; B = tender, DPR, procurement,
  payroll, payables, finance, dashboards. Status: `docs/prd-v2/` (AUDIT, TRACEABILITY, PROGRESS). Older roadmap
  `docs/planned-improvements.md` is background only.
- Git: short-lived branches `feat/<a|b>-<phase>-<task>`, push them and merge to `main` via PR when automated checks pass (ROADMAP.md).
  Never force-push `main`. Never commit `.env`, `config/odoo.conf` or database dumps.
- Dev DB `cm_dev` exists only on the owner's first device; a new device starts empty (README). It is in NPR and has demo project "Demo – Hospital Block B", RA-01 (submitted), audit runs, and demo
  logins `engineer` (site engineer) and `manager` (PM + auditor).
- Upstream: **https://github.com/odoo/odoo.git** (Odoo Community, LGPL-3), branch **`19.0`**, in `odoo/` as a shallow, sparse checkout: all 407 addons **except `l10n_*`** country packs. Add one with `git -C odoo sparse-checkout add addons/l10n_xx`.
- We **do not fork or edit** `odoo/`. We run it unchanged and add our `addons/` folder to `addons_path`.

## Architecture (one line each)
- **Odoo backend** = system of record. Reuse core apps first: `project`, `stock`, `purchase`, `account`, `uom`, `mail`, `portal`, `maintenance`.
- **Custom addons** in `addons/`, all prefixed `cm_` (see `docs/PLAN.md` §4).
- **Site PWA** in `site-app/` (React + TypeScript + Vite, IndexedDB queue). Built output is served **by an Odoo addon** (same origin: no CORS, same session).
- **Design system**: mockup theme from `Construction_PRD_v2/DESIGN.md` + `references/Site app mockups.pdf`, tokens in
  `design-system/site-to-bill/MASTER.md` and `site-app/src/styles.css`.

## Non-negotiable rules
1. **Reuse before build.** Check Odoo core → OCA → only then write a `cm_` model. (skill: `ecc:search-first`)
2. **Never patch Odoo core.** Extend with `_inherit`, views with `inherit_id` + xpath.
3. **Scope = PRD v2 modules M01–M13**, phased per `Construction_PRD_v2/ROADMAP.md`. Nothing outside the PRD. Unconfirmed business
   policy (tax rates, thresholds, wastage, internal rates) is configuration with no invented default; record gaps in PROGRESS.md.
4. **Approved records are locked.** Changes after approval require a revision; history is kept via `mail.thread` tracking.
5. **Money** uses `Monetary` fields in NPR. **Quantities** use `uom` rounding and `float_compare`, never `==`.
6. **Every sync write is idempotent** (`client_uuid` unique per record).
7. **Dual dates**: store AD (`fields.Date`), display BS + AD. Never store BS as the source of truth.
8. Every business rule from the slides' "System checks" columns becomes a constraint or check **with a test**.
9. Site UI follows the mockups and `MASTER.md`: 48px touch targets, minimal typing, visible sync state, works fully offline.
10. Quantities and hours are decimal (`digits=` on every Float, stored as numeric), never plain float.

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
# Dev env (Docker: deploy/odoo/Dockerfile = odoo:19.0 + Tesseract, Poppler, OpenCV; postgres:16; secrets in .env, see .env.example)
docker compose up -d                       # Odoo at http://127.0.0.1:8069; first start creates the DB and installs all modules
docker compose logs -f odoo
# Install everything / upgrade everything (always -u cm_base: the others share its abstract models)
docker compose run --rm odoo -- -d cm_dev -i cm_tender,cm_store,cm_store_procurement,cm_plant_finance,cm_quality,cm_documents --stop-after-init
docker compose run --rm odoo -- -d cm_dev -u cm_base --stop-after-init
# All Odoo tests on a fresh database
scripts/test-odoo.sh
# Phone app in real Chrome, with screen comparison (docs/prd-v2/screens/b-*.png). Intended visual change: UPDATE_SCREENS=1
scripts/e2e-phone.sh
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
