# Repository audit against PRD v2

Audited 17 Dec 2026, commit 8372904 (before any v2 work). Source: `Construction_Development_Package_v2/Construction_PRD_v2/`.

| Module | Owner | State at audit | Existing code reused | Gap |
|---|---|---|---|---|
| M01 Master data | A | Partial | `cm_base` (locations, units, BS dates), `cm_boq` | Cost codes, recipes, stores, internal rates, vendors |
| M02 Tender, estimation, contracts | B | Missing | `cm_boq` (`is_extra` items), EOT pack in `cm_dpr` | Everything else |
| M03 Planning and progress | B | Partial | `cm_dpr` daily log, delays, photos; `cm_billing` measurement book | Schedule, plan vs actual, weather, due time, suggestions, variation quantities |
| M04 Procurement | B | Missing | Odoo `purchase`, `stock` | Requisition, routing, quotes, approvals, price history, three-way match |
| M05 Stores | A | Missing | Odoo `stock` | All screens and rules |
| M06 Equipment and rental | A | Partial | Equipment lines on the daily log | Register, rates, rental, rent vs buy |
| M07 Crusher | A | Missing | none | Everything |
| M08 Labour and payroll | B | Partial | Labour lines on the daily log (trade, headcount, overtime, gang) | Workers, rates, labour cost, payroll, SSF and tax rules |
| M09 Subcontracts and payables | B | Missing | none | Everything |
| M10 Finance | B | Partial | `cm_billing` RA bill with retention, advance, VAT, TDS, ageing | Ledger posting, expenses, loans, cash forecast, P&L, statements |
| M11 Quality and safety | A | Missing | none | Everything |
| M12 Documents | A | Missing | Photo attachments on logs | Versioned documents |
| M13 Dashboards | B | Partial | `cm_dashboard`, receivables | Earned value vs cost, weekly and monthly views, alerts |
| Offline and sync | A | Partial | IndexedDB drafts, idempotent push, photos, service worker | Cursor pull, operation log, general outbox |

## Incompatible with PRD v2

| Existing | PRD v2 | Resolution |
|---|---|---|
| Navy and amber theme (`MASTER.md`) | Warm off-white and safety orange mockups | New phone screens use the mockup tokens. Developer A owns the shared theme switch |
| `CLAUDE.md` rule 3: no accounting, HR or payroll | M08 and M10 are in scope | PRD v2 overrides rule 3; `CLAUDE.md` updated |
| RA bill stops at "paid", with no accounting entry | Posted entries must balance | `cm_finance` posts the certified bill to Odoo accounting |
| Odoo's generic chart sets a 15% default tax | Never invent tax rates | `cm_ledger` clears it when the chart loads |
