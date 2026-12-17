# Developer B: task manifest and progress log

Updated with every PR. Requirement IDs refer to PRD v2 §3. Evidence for each is in [../traceability.md](../traceability.md).

| Phase | Work | Modules | Files owned | Status |
|---|---|---|---|---|
| P0 | Audit, ADR, contracts, fixtures, CI, cost ledger | M01 contract, M10 | `addons/cm_ledger`, `docs/contracts`, `docs/api/openapi-v2.yaml`, `.github` | Done |
| P1 | Requests, quotes, PO, approvals, price history, three-way match; wages and payroll foundation | M04, M08, M09 | `addons/cm_procurement`, `addons/cm_labour` | Next |
| P2 | Schedule, daily report, attendance, suggestions, phone screens | M03, M08 | `addons/cm_planning`, `site-app/src/engineer` | Planned |
| P3 | Subcontracts, RA accounting, expenses, cash, P&L, dashboards | M09, M10, M13 | `addons/cm_finance`, `addons/cm_dashboard` | Planned |
| P4 | Tender, estimates, contracts, guarantees, variations, release | M02, M13 | `addons/cm_tender` | Planned |

## Log

- **17 Dec 2026, P0.** Audited the repo. Published the contracts. Added `cm_ledger`. Found that Odoo's generic chart sets a 15% default
  tax on new products and cleared it. Developer A had pushed nothing yet, so the `cm.cost.code` and `cm.material.recipe` contract
  models live in `cm_ledger`.
