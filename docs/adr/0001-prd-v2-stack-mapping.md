# ADR 0001 — Map PRD v2 onto the existing Odoo 19 + PWA stack
Date: 2026-12-17 · Status: accepted (owner decision) · Owner: Developer A

## Context
`Construction_PRD_v2/` (PRD, CONTRACT, DESIGN, ROADMAP, EXECUTION + Claude(1).PDF, Site app mockups.pdf) is the new
authoritative scope: 13 modules M01–M13 for buildings, roads, bridges, crusher and fleet. C13 suggests "Android-first
mobile app + web app + PostgreSQL + clean API". The repo already runs Odoo 19 Community, `cm_*` addons, a React/TS PWA
(`site-app/`) with IndexedDB, and an Odoo-served JSON-RPC sync API.

## Decision
Keep the stack. Mapping:
| PRD term | Implementation |
|---|---|
| Mobile app (Android-first) | `site-app/` PWA, installable, served by `cm_site_app` at `/site` |
| Web/office app | Odoo backend UI + `cm_*` views (B owns office shell) |
| PostgreSQL + "clean API" | Odoo ORM on PostgreSQL; `/cm/api/v1/*` JSON-RPC (docs/api/sync.md, docs/api/openapi.yaml) |
| Migrations | Odoo module versions + `migrations/<version>/pre|post-*.py` (docs/prd-v2/MIGRATIONS.md) |
| Entities (CONTRACT.md) | Odoo core models first (`project`, `stock`, `purchase`, `account`, `uom`, `maintenance`, `hr`), `cm.*` only for gaps (docs/prd-v2/ERD.md) |
| UUID shared identifiers | Odoo integer ids server-side + `client_uuid` / `op_id` from the phone (unique constraints) |
| Ledger / accounting | Odoo `account` (no parallel ledger, PRD M10) |
| Stores, stock movements, transfers | Odoo `stock` (`stock.picking`, `stock.move`, `stock.quant`, inter-warehouse routes) extended by `cm_store` |
| Machines | `maintenance.equipment` extended (`cm_equipment`, P2) |

## Consequences
- P1 adds `stock`/`purchase`/`account` dependencies; CLAUDE.md rule 3 ("no accounting/HR modules in phase 1") is
  overridden by PRD v2 ROADMAP (P1 = master/accounting/procurement/stores/payroll). Recorded in PROGRESS.md.
- Never patch `odoo/`; extend with `_inherit`.
