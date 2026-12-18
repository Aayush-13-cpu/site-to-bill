# Implementation progress log, Developer B

Modules M02, M03, M04, M08, M09, M10, M13 and CI. Requirement status is in AUDIT.md and TRACEABILITY.md (B rows). Developer A's log:
PROGRESS.md.

## Task manifest

| Phase | Task | Requirement IDs | Owned files | Branch | Status |
|---|---|---|---|---|---|
| P0 | CI | gate for both | `.github/workflows/ci.yml`, `scripts/test-odoo.sh` | `feat/b-p0-ci` | merged |
| P0 | Cost ledger and contracts | M10-01, M10-08, X-01, X-05, X-09 | `addons/cm_ledger`, `docs/contracts`, ADR 0004 | `feat/b-p0-ledger` | merged |
| P1 | Requests, quotes, PO, approvals, prices, three-way match | M04, M09-02, X-10 | `addons/cm_procurement` | `feat/b-p1-procurement` | merged |
| P1 | Wages and payroll foundation | M08, M01-07 | `addons/cm_labour` | `feat/b-p1-payroll` | merged |
| P2 | Schedule, daily report, suggestions, phone screens | M03, DES-06 to DES-08 | `addons/cm_planning`, `site-app/src/engineer` | `feat/b-p2-progress` | merged |
| P3 | Subcontracts, RA accounting, expenses, cash, P&L, dashboards | M09-01, M10, M13 | `addons/cm_finance`, `addons/cm_dashboard` | `feat/b-p3-finance` | merged |
| P4 | Tender, estimates, contracts, guarantees, variations | M02 | `addons/cm_tender` | `feat/b-p4-tender` | merged |
| Final | Link equipment and crusher with stores and finance; upgrade test | P2 joint gate, M13-04, X-01 | `addons/cm_plant_finance` | `feat/b-p4-plant-link` | done |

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

**17 Dec 2026, P2.** Schedule with critical path, daily plan, weather, due time, issue requests, and the engineer and manager phone
screens (M4 to M6). Sync contract 1.2.0. Found and fixed three existing bugs: photos taken offline were refused when the report was
submitted in the same sync; weather would have been lost the same way; site staff had an empty machine list because Odoo only shows
equipment to its followers. `scripts/e2e-phone.mjs` runs the whole flow in Chrome with the network really switched off: 27 checks pass.

The phone shell (`App.tsx`, `ui.tsx`, `screens.css`) has role-based tabs. **Developer A:** add store screens as new `Screen` values and
tabs for the `store` role.

**17 Dec 2026, integration with `feat/a-p1-stores`.** Merged Developer A's stores branch and resolved the overlap: contract 1.3.0 holds
both sides' 1.2.0 additions; storekeepers start on the store home, others on mine, and people with both roles can switch. New add-on
`cm_store_procurement` (installs itself when both sides are present) marks store locations, fills "ready" requests, and posts the issue
cost. **Joint P1 exit gate passes** (`cm_store_procurement/tests/test_joint_gate.py`): request, PO, partial receipt, issue, matched bill,
payment, each repeated safely.

**17 Dec 2026, P3.** Certified RA bills post to Odoo accounting and are marked paid by the client's payment. Subcontracts, site expenses
(office and phone), loans, ten reports with CSV export, and alerts on the overview. A figure that cannot be worked out shows as "Not
available", never zero.

**17 Dec 2026, P4.** Tenders, estimates with rate analysis, contract register, guarantees and insurance, variations, extensions and
claims. Winning a bid opens the project, its contract and its BOQ. Expiry dates and bid deadlines appear under Needs attention.

**17 Dec 2026, approval bypass fixed.** A review of the P1 to P4 locks found that a logged-in user could skip an approval by calling the
API directly: create a record that was already approved, add lines to an approved request or work order, or mark a bill as approved for
payment. The screens never offered this. Three small mixins in `cm_base/models/cm_draft_mixin.py` now close it for every approval record,
with tests in `cm_tender/tests/test_locks.py`. **Developer A:** inherit `cm.draft.mixin` on any new model that has a draft and an
approved state, `cm.line.lock.mixin` on its lines, and `cm.button.only.mixin` for approval marks on Odoo's own models.

**17 Dec 2026, integration with Developer A's P2 and P3.** Kept A's ledger posting (PR #12) and tested the P2 joint gate with real roles
and real stores: report, request, crusher production, two trucks, receipt on the phone, issue, machine and labour cost, reopen and
approve again (`cm_plant_finance/tests/test_plant_gate.py`). It found these, now fixed and tested:

- Approving a report that had a costed machine failed for every real user, because the approver may not write cost entries.
- A reopened report could not be approved again, because its machine cost reused the reversed event ID.
- Crusher operators could not dispatch. Dispatching grade "10mm" would have moved "Rebar 10mm".
- Stores were matched by similar names. They are now the store linked to the site.
- Crusher production never reached the yard's stock, so "own crusher first" could not see it. Trucks now use the existing phone transfer.
- Crusher supply was charged on dispatch and again on issue.
- Any logged-in user could change confirmed production.

**17 Dec 2026, upgrade test.** On a copy of the old database, installing accounting changed the company from NPR to USD and its country to
the US. `cm_ledger` now keeps what the owner set. See MIGRATIONS.md.

**17 Dec 2026, release 2.0.0-beta.1.** Added the server setup with HTTPS, the tested backup and restore procedure, guides per job,
workflow diagrams, release notes and INTEGRATION_REPORT.md. Office roles can export to Excel. Vendors are under Procurement > Vendors.

**17 Dec 2026, Part B finished, release 2.0.0-beta.2.**

- M10-09: cash flow statement and changes in equity. Testing them showed that registered payments never reached the cash figures. Fixed.
- M04: an order's vendor, price and quantity are locked from submission, also through the API. Vendors are listed from their first quote.
- X-07: every phone label in Nepali and English, with a test that fails when one is missing. **Developer A:** this includes `StoreApp.tsx`.
  Use `tr("...")` for new labels there and add the Nepali text to `i18n.ts`.
- DES-10: screens are compared with approved images. After an intended change, run `UPDATE_SCREENS=1 scripts/e2e-phone.sh` and look at them.
- CI now also runs the phone app in Chrome, an upgrade from `main`, and a Python check.
- `cm_crusher` uses `cm_base.group_crusher`, the follow-up that was open in PROGRESS.md.

Open in Part B: M13-06 (SMS/WhatsApp), until the owner names a provider and which messages to send.

**18 Dec 2026, revisions (owner request).** Approved records are locked; `cm.revision` is the way to change one. Anyone asks, with the
reason; the project manager approves (the record's own `action_reset_draft` reopens it, so its rules and reversals still apply) or
rejects with a note. On the Overview: "Ask for a revision", a "Revisions waiting" figure, and requests under Needs attention. Covers daily
logs, measurement entries and submitted bills. Other modules add theirs by extending `cm.revision._revisable()`.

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
| Product cost or costing method (Q2) | Cost of issued material | Uses Odoo's product cost. With none, the issue stands and is marked "No cost known" |
| Client bill, subcontract, expense and loan accounts | Posting | Posting stops and names the missing account |
| Machine cost code per project | Machine cost without a work item | Hours stay out of project cost and show under Needs attention |
| Shared overhead split (Q4) | Project P&L | Overhead stays on the project it was entered for |
