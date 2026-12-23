# Release notes

## Unreleased

**New: start a project from its BOQ file**

- **Construction > Upload BOQ** reads a PDF, scan, photo, Excel or CSV. Review and correct the items, then save. Units, cost codes and the
  first site are created if they are missing. Files are read on your own server; nothing is sent to an outside service.
- The first `docker compose up -d` creates the database and installs every module, with Nepal and NPR set.
- **Company Details** under Configuration.
- **Upgrade:** the server now uses its own image. Run `docker compose build` before the usual upgrade command.

**New look for Save and Settings**

- Forms in the office have real **Save** and **Discard** buttons instead of a cloud and a cross, and the gear is an **Actions** button.
- Company Details, Finance Setup and Settings are laid out as cards. On the phone, **Save** stays in view at the bottom and More is one tidy settings page.

**Phone app, offline**

- The first visit saves the whole app on the phone (before, some files were saved only on the second visit), and typing `/site` with no signal
  opens it. Install steps for Android and iPhone are in the quick guide.

**Roles: everybody sees only their own work** (read this before you upgrade)

- **Only the administrator opens the office pages (`/odoo`).** They see and do everything, without needing a role. Every other login goes to its own page in `/site`, also when somebody types an
  office address. The administrator can give an owner the new role **Management / Owner**, which opens the office too.
- **A project manager sees only the projects where the administrator chose them as Project Manager.** They still approve requests, orders and
  payments there, and add and change the machines and rental agreements on them. They no longer have payroll, wage rates, loans, journal entries, the audit trail or the configuration.
- **Site engineers, storekeepers, supervisors and quantity surveyors see only assigned projects:** Site Locations > Assigned users, or a
  follower of the project. **After the upgrade they see no project until they are assigned.**
- Retention released to a subcontractor now needs payment approval, like any other bill.
- **Every role has its features in `/site`**, on the new **Work** pages: finance (bills, expenses, loans, payroll, reports), purchasing (requests,
  quotes, orders, vendors), quantity surveyor (BOQ, measurements, RA bills, contracts), auditor (runs, findings, trail), crusher manager
  (production, loads, stock), project manager and site engineer. The administrator has all of them there too. These pages need a signal.

**Phone app, crusher and login**

- A crusher manager's phone opens on their crusher (stock, production, loads, money to collect). Before, it said that no store was set up and
  offered the site log.
- The login screen no longer comes back while you are logged in. Installed before this version? Remove the icon once and add it again.

**Changed**

- **Crusher** is its own app for crusher managers (the role was Crusher Supervisor), with one page per crusher. A manager sees only the
  crushers they are assigned to. Project managers no longer have it: give the role to whoever runs each crusher.

**New**

- **Construction > Equipment:** machines owned by the company, personally owned (and by whom) or rental with the rate. An hourly rental rate
  is now charged when the machine has no hourly cost.

- **Revisions:** ask to change an approved daily log, measurement entry or submitted bill, with the reason. The project manager approves
  (the record reopens as a draft) or rejects with a note. Requests are on the Overview and under Construction > Revisions.

## 2.0.0-beta.2 (17 December 2026)

**Upgrade if you use beta.1:** it corrects two errors that affect money.

**Fixed**

- **Cash position and cash forecast** left out registered payments, so they were wrong after the first client or vendor payment.
- **Purchase orders:** through the API, a buyer could approve an order or change its price after approval. Vendor, price and quantity are now
  locked from the moment the order is sent for approval.
- Users with the role Crusher Supervisor could not record production or dispatch.
- The vendor list was empty until a vendor had a bill.
- After login, the office opened Odoo's chat. It now opens Construction > Overview.
- The Nepali text on the store's two main buttons was hard to read.
- The phone's generic store-to-store transfer did not lower the crusher's own by-grade stock count when sent from a crusher (real stock was
  always correct).
- Transport trip cost multiplied a flat per-trip rate by tonnes hauled instead of by the number of trips.

**New**

- Quality, safety, incidents, permits and versioned documents
- Cash flow statement and changes in equity
- The whole phone app, including the store, in Nepali and English labels
- `scripts/backup.sh` for nightly backups

**When you upgrade:** give the role Crusher Supervisor to anyone who had Crusher Operator. Then follow "Upgrade" in
[docs/OPERATIONS.md](docs/OPERATIONS.md) and add `-i cm_quality,cm_documents` to the upgrade command.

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
