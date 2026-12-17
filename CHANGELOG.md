# Release notes

## Unreleased (since 2.0.0-beta.1)

- Quality, safety and compliance: test records (cube, slump, rebar, density/CBR, pile, pressure) with lab bills
  posted to the cost ledger, safety checklists and incidents, permit/licence/EIA expiry tracking.
  The beta note below ("quality and document modules are not built yet") no longer applies to these.
- Document control: versioned drawings, contracts, approvals and correspondence; a new version never changes or
  removes an older one.
- Preventive equipment maintenance: a daily check opens one maintenance request per machine past its running-hours
  threshold.
- Fixed: the phone's generic store-to-store transfer did not lower the crusher's own by-grade stock count when
  sent from a crusher (real stock was always correct); transport trip cost no longer multiplies a flat per-trip
  rate by tonnes hauled.

## 2.0.0-beta.1 (17 December 2026)

First version built on the version 2 requirements. Use it for trials with real users. It is a beta because the quality and document modules
are not built yet.

**New**

- Procurement: material requests from the phone, three-quote comparison, approvals, price history, and a match of order, receipt and bill
  before payment
- Stores: receipts with challan photo, issues, transfers between sites and counts, all offline
- Machines and crusher: hours, idle time, fuel, rentals, production and dispatch
- Labour: attendance, wage rates with approval, payroll
- Finance: one cost ledger, subcontracts, site expenses, loans, closed periods, profit by project, cash flow and financial statements
- Tenders and contracts: estimates with rate analysis, bids, guarantees, variations and extensions of time
- Planning: schedule, progress and alerts for late work
- Phone app: separate homes for engineer, storekeeper and manager, approvals on the phone, and a Nepali / English switch
- Server setup with HTTPS, and a tested backup and restore procedure

**Changed**

- Approved records can no longer be changed or created through the API.
- Extra BOQ items need an approved variation before they can be billed.
- Quantity surveyors, managers and finance can export to Excel. Site roles cannot.

**Upgrade from version 1:** back up, then follow "Upgrade" in [docs/OPERATIONS.md](docs/OPERATIONS.md). Existing data is kept.

**Before real use:** enter your tax, wage and approval settings in Configuration > Finance Setup. Read the known limits in the
[integration report](docs/prd-v2/INTEGRATION_REPORT.md).

## 1.0

Daily site logs, BOQ, measurement book, RA bills, audit trail, delay register and the first offline phone app. It was not tagged.
