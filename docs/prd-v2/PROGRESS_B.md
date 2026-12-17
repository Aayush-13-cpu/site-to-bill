# Implementation progress log, Developer B

Modules M02, M03, M04, M08, M09, M10, M13 and CI. Requirement status is in AUDIT.md and TRACEABILITY.md (B rows). Developer A's log:
PROGRESS.md.

## Task manifest

| Phase | Task | Requirement IDs | Owned files | Branch | Status |
|---|---|---|---|---|---|
| P0 | CI | gate for both | `.github/workflows/ci.yml`, `scripts/test-odoo.sh` | `feat/b-p0-ci` | merged |
| P0 | Cost ledger and contracts | M10-01, M10-08, X-01, X-05, X-09 | `addons/cm_ledger`, `docs/contracts`, ADR 0004 | `feat/b-p0-ledger` | merged |
| P1 | Requests, quotes, PO, approvals, prices, three-way match | M04, M09-02, X-10 | `addons/cm_procurement` | `feat/b-p1-procurement` | PR #5 |
| P1 | Wages and payroll foundation | M08, M01-07 | `addons/cm_labour` | `feat/b-p1-payroll` | done |
| P2 | Schedule, daily report, suggestions, phone screens | M03, DES-06 to DES-08 | `addons/cm_planning`, `site-app/src/engineer` | `feat/b-p2-progress` | next |
| P3 | Subcontracts, RA accounting, expenses, cash, P&L, dashboards | M09-01, M10, M13 | `addons/cm_finance`, `addons/cm_dashboard` | `feat/b-p3-finance` | planned |
| P4 | Tender, estimates, contracts, guarantees, variations | M02 | `addons/cm_tender` | `feat/b-p4-tender` | planned |

## Log

**17 Dec 2026, P0.** Audited the repo, then found Developer A's branches and rebuilt on their masters and `ops/push` instead of my own
versions. Found that Odoo's generic chart sets a 15% default tax on new products; `cm_ledger` clears it. Cost codes belong to one
project, so the ledger also rejects a code from another project.

**17 Dec 2026, P1 procurement.** Requests, crusher-first routing, quotes, PO approval, price history, material plan, three-way match and
payment approval, on Odoo purchase, stock and account. Odoo ignored a buyer's click on Approve without a message; it now says who can
approve. Site store and crusher yard are read from `stock.location.cm_project_id` and `cm_is_crusher` until `cm_store` sets them.

**17 Dec 2026, P1 payroll.** Attendance is the labour step of the existing daily log, so nobody enters workers twice. Approving a log
prices each line with an approved wage rate and posts the cost once. A missing rate never blocks the site: the entry waits and is priced
when the rate is approved. Payroll uses approved rules only and posts one balanced entry.

## Business settings that are still empty (nothing invented)

| Setting | Needed for | Until it is set |
|---|---|---|
| VAT and TDS taxes | Bills, RA invoices | No tax is applied |
| Approval limits (Q1) | Requests, orders, payments | The project manager approves everything |
| Price jump alert % | Purchase orders | No alert |
| Daily use, lead time, stockpile date | Days left, reorder, stockpile flags | Shown as not set |
| Damaged, short and over-receipt policy (Q2) | Three-way match | Bill must equal what was received |
| Wage rates | Labour cost, payroll | Attendance is kept and marked "Needs attention" |
| SSF and tax rules | Payroll | Nothing is deducted, and the payroll says so |
| Wages, payable and advance accounts | Posting payroll | Posting stops and names the missing account |
| Employer SSF share as project cost | Labour cost per site | In the general ledger only, not in project cost |
