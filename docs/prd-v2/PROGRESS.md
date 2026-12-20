# Implementation progress log — PRD v2 (Developer A)
Branch per task: `feat/a-<phase>-<task>`. Status of every requirement: AUDIT.md / TRACEABILITY.md.

## Task manifest — Developer A
| Phase | Task | Requirement IDs | Owned files | Contract | Status |
|---|---|---|---|---|---|
| P0 | Repo audit + traceability | all | docs/prd-v2/AUDIT.md, TRACEABILITY.md | — | done |
| P0 | Architecture ADRs | — | docs/adr/0001–0003 | — | done |
| P0 | Shared ERD, role matrix, state diagrams, migration inventory | M01, M05–M07, X-02 | docs/prd-v2/ERD.md, ROLES.md, STATES.md, MIGRATIONS.md | — | done |
| P0 | Sync API: op ledger + `/cm/api/v1/ops/push` | SYNC-04, -09, -10, -12 | addons/cm_site_app/models/cm_sync_operation.py, controllers/main.py | 1.0.0 | done |
| P0 | IndexedDB outbox + persistent storage | SYNC-03, -16, -17 | site-app/src/outbox.ts, main.tsx | 1.0.0 | done |
| P0 | Attachment contract | SYNC-14, M12-03 | docs/api/sync.md §3, §5 | 1.0.0 | done (generalise in P1) |
| P0 | Contract docs + fixture | X-16 | docs/api/sync.md, docs/api/openapi.yaml, addons/cm_site_app/tests/fixtures/ops_push_v1.json | 1.0.0 | done |
| P0 | Theme tokens + pill wording | DES-01, DES-02, SYNC-15 | site-app/src/styles.css, cm_base brand scss, manifest | — | done |
| P0 | Mobile role shell (role homes, bottom nav) | X-11 | site-app/src | — | moved to P1 with first role screens (no placeholder screens, CONTRACT test gates) |
| P1 | see "Phase 1 task list" below | M01, M05, SYNC | — | 1.2.0 | A side done (masters ✓ `feat/a-p1-masters`, stores ✓ `feat/a-p1-stores`); joint gate with B open |
| P1 | Stores: `cm_store` + store sync actions + Store home/Receive/Issue PWA | M05-01…12, SYNC-06/08/11/14/15, DES-03/04/05/09, X-11, M12-02 | addons/cm_store/**, addons/cm_site_app/models/cm_sync_operation.py, site-app/src/{StoreApp.tsx,stores.ts,outbox.ts}, docs/api/* | 1.2.0 | done (PR into feat/a-p1-masters) |
| P2 | Equipment & rental: `cm_equipment` new addon | M06-01…12 | addons/cm_equipment/** | — | done (PR #10, merged) |
| P2 | Crusher: `cm_crusher` new addon | M07-01…07 | addons/cm_crusher/** | — | done (PR #10, merged) |
| P3 | Reconcile equipment/crusher costs into shared `cm.cost.ledger` | M06-05, M07-04 | cm_equipment/models/site_log.py, cm_crusher/models/dispatch.py | — | done (`feat/a-p3-reconcile`, merged) |
| P3 | Sync stress tests: LockError→retry, 100-op batch ceiling, duplicate retry storm | SYNC-04, -08, -09 | addons/cm_store/tests/test_store.py | — | done (`feat/a-p3-sync-stress`) |

Dependency versions: Odoo 19.0 (Docker `odoo:19.0`), PostgreSQL 16, React 18.3.1, Vite 6.3.5, Vitest 3.1.4, idb-keyval 6.2.1.

## Log
### 2026-12-17 — Phase 0 (Developer A)
- Read all of Construction_PRD_v2 (CLAUDE_START, PRD, CONTRACT, DESIGN, EXECUTION, ROADMAP) and both PDFs
  (Claude(1).PDF 23 pp., Site app mockups.pdf 6 pp.). Replaced `Construction_PRD/` with `Construction_PRD_v2/`.
- Audit: 150 requirement rows — complete 25, partial 36, missing 85, incompatible 4 (AUDIT.md).
- Built (tests first, red → green):
  - `cm.sync.operation` + `POST /cm/api/v1/ops/push` (cm_site_app 19.0.1.1.0). 9 new tests in
    `addons/cm_site_app/tests/test_ops.py` (contract fixture round trip, duplicate after timeout returns original
    result, rejected op isolated/not remembered, unknown action, op id of another user, hidden project, locked log →
    conflict then resubmittable, batch validation, masters contract version).
  - `site-app/src/outbox.ts` durable outbox + `outbox.test.ts` (4 tests, loads the same fixture as the server test).
  - `navigator.storage.persist()` at start-up.
  - Mockup theme tokens (PWA, office brand colour, PWA manifest); offline pill reads "Offline · will sync".
- Evidence (run 2026-12-17 on this branch):
  - Odoo: `-d cm_test -i cm_audit,cm_dashboard,cm_billing … --test-tags /cm_*` → `0 failed, 0 error(s) of 42 tests`;
    `-u cm_base,cm_boq,cm_dpr,cm_site_app` → `0 failed, 0 error(s) of 66 tests` (108 total = 99 existing + 9 new).
    Upgrade cm_site_app 1.0.0 → 1.1.0 on an existing DB succeeded.
  - Phone: `npm test` → 3 files, 16 tests passed; `npm run build` → OK (build committed to cm_site_app/static/app).
- Joint P0 exit gate status: bootstrap both apps ✓ (Odoo install + PWA build); offline record round trip ✓ (shared
  fixture passes on both sides; DPR offline round trip already covered by `sync.test.ts`/`test_sync.py`); versioned v1
  contracts ✓ (1.0.0); automated checks: local only — **CI is Developer B's P0 artifact and not on origin yet**
  (blocked integration, revisit on next fetch). Developer B's branches: none on origin at 2026-12-17.

### 2026-12-17 — Phase 1, branch 1/2 `feat/a-p1-masters` (Developer A)
- Tests first (red: `2 failed, 5 error(s) of 72` on the new tests), then implemented:
  - `cm.cost.code` (per project, free code per Q10 default) + `cm.boq.item.cost_code_id` (same-project check) — M01-05.
    Analytic accounts not reused yet: they need `account`/plans owned by B; link later (ERD).
  - `cm.recipe.line` (BOQ item, material, qty per BOQ unit, unit, wastage %), no seeded values — M01-14 (Q4).
  - `cm.location.site_type` (site/crusher, top level only) — M01-02/M01-11; `cm.location.user_ids` site
    assignment — M01-15 (stores inherit their site's users).
  - `check_unit_compatible` (Odoo 19 `_has_common_reference`; uom categories no longer exist in 19) on DPR material
    and recipe lines — M01-17.
  - X-15: `digits=(16, 2)` on OT/equipment hours, fuel litres, delay hours → numeric columns (cast in place on `-u`).
  - Masters contract **1.1.0** (backward compatible): `user.site_ids`, `locations[].site_type`,
    `boq_items[].cost_code_id`, `cost_codes`, `recipes`, `stores` (`[]` until `cm_store` overrides
    `_cm_sync_stores`); sync.md, openapi.yaml, fixture `cm_site_app/tests/fixtures/masters_v1.json`.
  - Site app: optional 1.1.0 keys on `Masters` type, `site-app/src/masters.test.ts` (same fixture; 1.0.0 cache still valid).
- Evidence (run 2026-12-17): `-u` all 7 cm_* addons on `cm_test` with `--test-tags /cm_*` → `0 failed, 0 error(s) of 120
  tests` (108 + 12 new); fresh DB `-i cm_dashboard` → `0 failed, 0 error(s) of 98 tests`, then `-i cm_site_app` →
  `0 failed, 0 error(s) of 22 tests`; `npm test` → 4 files, 18 tests passed; `npm run build` OK.
- Not done here (by design): access filtered by site (Q14), cost codes on stock moves (stores branch).

### 2026-12-17 — Phase 1, branch 2/2 `feat/a-p1-stores` (Developer A)
- Tests first: `addons/cm_store/tests/test_store.py` (15 tests) + 6 contract fixtures written before the addon; red run:
  `ERROR: setUpClass … stock.warehouse.create(… cm_location_id …)` → `0 failed, 1 error(s)`. Green after implementation.
  Phone: `site-app/src/stores.test.ts` (10 tests; the logic file was drafted alongside, so no separate red run).
- Built (reuse first: Odoo `stock` warehouses, moves, backorders, transit location, physical inventory, reordering rules):
  - `cm_store` 19.0.1.0.0: store = `stock.warehouse.cm_location_id` (top-level site/crusher); store users = the site's
    users. Ops `stock.receipt` (open PO receipt line; partial → Odoo backorder = PO balance; damaged/short/over →
    needs attention), `stock.issue` (one move to consumption with work item + cost code; within plan / exceeded /
    no plan; quant row lock → never negative, concurrent op gets `retry`), `stock.transfer` (dispatch → transit →
    receive once, DB unique key; difference stays in transit + needs attention), `stock.count` (Odoo counted qty, office
    applies). Masters 1.2.0 store data: stock, open receipts, in transit, plans, attention, today totals.
    Office: Inventory → Operations → Site store entries (needs-attention toggle); store's site on the warehouse form.
    Storekeeper ⇒ `stock.group_stock_user`, PM ⇒ `stock.group_stock_manager`.
  - `cm_site_app` 19.0.1.3.0, contract **1.2.0**: `_cm_actions()` / `_cm_attachable()` hooks (actions of uninstalled
    addons stay `unknown_action`), `attachment.add` (res_model + record uuid + sha256), `LockError` → `retry`,
    `boq_items[].quantity`, `user.can_store`. Photo checks shared (`_check_image`).
  - PWA: role shell (storekeeper → Store home; DPR via More), Store home / Receive / Issue per mockup pp. 1–3 (Nepali
    labels only where the mockup has them), minimal Stock / Transfer / Count / Requests / More, needs-attention list with
    Send again / Discard, last successful sync, pill states, sync on start-up / online / foreground / timer with
    bounded backoff, local drafts never queued, challan photo queued as `attachment.add` (blob in IndexedDB, freed
    after ack), pending stock shown apart from server stock. Service worker cache bumped to `site-app-v3`.
  - Mock: B's PO = `addons/cm_store/tests/fixtures/po_open_v1.json` (an approved PO = open incoming receipt line).
- Evidence (run 2026-12-17 on this branch, Odoo 19 Docker):
  - `-d cm_test -u cm_base,cm_boq,cm_dpr,cm_site_app,cm_audit,cm_dashboard,cm_billing --test-tags /<all 7>` →
    `0 failed, 0 error(s) of 123 tests` (cm_site_app 1.2.0 → 1.3.0 upgraded in place).
  - Fresh DB `-d cm_store_fresh -i cm_store,cm_dashboard,cm_billing --test-tags /<all 8 cm_*>` →
    `0 failed, 0 error(s) of 138 tests` (Odoo stats: cm_store 17, cm_site_app 31, cm_dpr 28, cm_billing 25, cm_audit 24,
    cm_boq 21, cm_base 19, cm_dashboard 7).
  - Phone: `npm test` → 5 files, 28 tests passed; `npm run build` OK (committed to cm_site_app/static/app).
  - Live: two HTTP sessions issuing 1500 kg of 2040 kg at once → one `applied`, one `retry`; its resend → `validation`
    ("Only 540.0 kg…"); stock 540, never negative. Headless Chrome 360 px: issue confirmed offline, survives reload,
    synced automatically after reconnect (no tap). `docs/prd-v2/evidence/p1-stores-offline-and-concurrency.txt`.
  - Screenshots 360 px and 320 px: `docs/prd-v2/evidence/store-{home,receive,issue}-{360,320}.png` (demo DB with
    mockup sample values, fixtures only).
- Not done / limits (recorded, not invented): days of stock (Q9); stock valuation and cost amounts on issues (Q2 —
  moves carry cost code only); damaged/short/over disposition and transfer variance resolution (Q2/Q3, office toggles
  needs-attention); transfer cancel-before-receipt (STATES.md) not built; approved requests "Ready" empty until B's M04
  fills `stock.move._cm_store_ready_requests`; visual-regression automation not set up (manual screenshots);
  only the "store" role shell is new — engineer home is B's DES-06.
- Joint P1 gate (request → PO → partial receipt → issue → matched bill → payment): A side ready against the mock PO;
  needs B's PO (→ incoming receipt via `purchase_stock`), request routing and bill/payment. Blocked integration, revisit
  on next fetch.

## Open questions (business policy / configuration — not developer approval gates; nothing invented)
| # | Question | Blocks | Default until answered |
|---|---|---|---|
| Q1 | Role matrix approval thresholds (PO, payment, stock count, transfer) | M04, M05, M10 approvals | approvals required, no amount limits |
| Q2 | Stock valuation method; damaged / short / over-receipt disposition | M05-11, cost posting | receipt accepted qty only; disposition stays "needs attention" |
| Q3 | Transfer dispatch/receipt variance policy; unit conversion factors (e.g. aggregate m³ ↔ t) | M05-04, M07-03 | no conversion unless a factor is configured; same-category uom only |
| Q4 | BOQ material recipes and wastage %; shared overhead allocation rules | M01-14, M03-07, M05-03 | recipes empty → "no plan" instead of within/exceeded |
| Q5 | Tax/SSF/NFRS/RA policies. Note: `cm_billing` defaults VAT 13 %, TDS 1.5 %, retention 5 % are hardcoded (AUDIT M10-03) | M10 (B) | B to decide: keep as approved config or make explicit unset |
| Q6 | Crusher internal transfer rate source; elimination of internal revenue in consolidated view | M07-04 | rate must be configured per grade; no default |
| Q7 | Sync conflict resolution authority (who may correct a rejected stock op) | SYNC-12 for stock | the submitting user, server re-validates |
| Q8 | Hosting, backup retention, SMS/WhatsApp, IRD billing, bank, e-GP providers and credentials | M13-06, M02-02, X-06 | not configured; features off |
| Q9 | "Days of stock" daily-use basis and low-stock thresholds | M05-07 | shown only when daily use is configured |
| Q10 | Cost-code structure (format; per project or company-wide) — C14 "fix early" | M01-05, X-01 | per project, free code (e.g. BR-P2-STL) |
| Q11 | Fiscal year Shrawan–Ashadh mapping to Odoo fiscal year (AD boundaries change yearly) | X-09 | derive from `bs_calendar.json`; confirm with B |
| Q12 | `CLAUDE.md` rule 3 ("phase 1 = site-to-bill only, no accounting/HR/payroll") and MASTER.md "source of truth" conflict with PRD v2 | X-17, DES-02 | PRD v2 wins (ADR 0001/0003); owner to update CLAUDE.md |
| Q13 | Decimal precision for hours and fuel litres (X-15) | X-15 display/rounding | 2 decimals (`HOURS = (16, 2)`) |
| Q14 | Should site assignment also restrict what a user sees (site-level record rules), or only pick defaults (store, site)? | M01-15 | data only; access stays project-level |
| Q15 | Who maintains cost codes and site assignments (today: QS/PM for cost codes; site engineer and up can edit locations incl. users) | M01-05, M01-15 | as stated |
| Q16 | Who resolves store "needs attention" items (damaged/short/over-receipt, transfer difference) and what happens to the quantity (return, debit note, write-off)? | M05-11, M05-04 | posted as received; flagged; office clears the flag manually |
| Q17 | Should stores be visible/usable only by the site's assigned users (site-level access), or by everyone on the project? | M05, M01-15 (with Q14) | project-level access; phone defaults to the user's site store |
| Q18 | May an issue exceed the BOQ allowance (warn only) or does it need approval? | M05-03 | warn only ("Exceeds plan"), never blocked |

## Phase 1 task list — Developer A (ROADMAP P1: M01 masters, M05 stores, transfer foundation)
Joint exit gate (with B): Request → PO → partial receipt → issue → matched bill → payment; offline and retry verified.
1. `feat/a-p1-masters` (cm_base / cm_boq): `cm.cost.code` + `cm.boq.item.cost_code_id` (test: work item resolves
   its cost code; M01-05); `cm.recipe.line` (boq item, product, qty per unit, wastage %, no seeded values; M01-14);
   site/crusher flag on root `cm.location` (M01-02, M01-11); unit-category compatibility check with `float_compare`
   (M01-17); add `digits` to float hour/fuel fields (X-15, migration note in MIGRATIONS.md); user ↔ store assignment
   (M01-15). Masters payload adds cost codes, recipes, stores (contract 1.1.0, backward compatible).
2. `feat/a-p1-stores` new addon `cm_store` (depends `stock`, `cm_site_app`; B's `purchase` via mock fixture
   `po_open_v1.json` until B lands): warehouse per site; op actions `stock.receipt`, `stock.issue`, `stock.count`,
   `stock.transfer` (dispatch/receive via transit location). Tests first for: one confirmed op = exactly one move;
   drafts never post; duplicate after timeout; two devices issue the same stock → no negative server stock
   (SYNC-11); partial receipt leaves PO balance (M05-10); transfer never double-counts (M05-04); count variance
   traceable (M05-05); within-plan / exceeded (M05-03); receipt condition Damaged/Short → needs attention (Q2).
3. Store home alerts and totals (M05-07, M05-08): low stock / days left (only if Q9 configured), PO due today,
   challan vs PO mismatch, approved request ready (from B's requisition interface); received/issued today.
4. PWA (`site-app/`): role-based shell + bottom nav (X-11); Store home (DES-03), Receive (DES-04), Issue (DES-05);
   minimal wireframes and screens for Stock, Transfer, Count, More (DES-09); wire `outbox.ts`; needs-attention list;
   last successful sync time (SYNC-15); `visibilitychange` trigger + bounded exponential backoff (SYNC-08); challan
   photo via generalised attachment push (`res_model` + id, content hash; SYNC-14, M12-02); Nepali labels on tiles.
5. Contract 1.1.0: sync.md + openapi.yaml + one fixture per new action; consumer tests on both sides; publish stock
   interface for B (receipt updates PO received qty; issue posts cost with source id + posting version).
6. Evidence: screenshots of M1–M3 at mockup aspect ratio + small screen + Nepali labels; update AUDIT/TRACEABILITY;
   PR per branch with requirement IDs, tests, migration notes, offline behaviour, known gaps.

### 2026-12-17 — Incompatibilities resolved (Developer A, owner instruction)
- M10-03: removed invented VAT 13 % / TDS 1.5 % / retention 5 % / 42-day defaults; `Billing terms confirmed` gates
  bill submission; migration 19.0.1.1.0 confirms projects with submitted bills (verified on a cm_dev copy seeded with
  P0 code: billed project → confirmed, unbilled → must confirm). M10 is B's module: minimal change, B to extend.
- X-17 / DES-02: CLAUDE.md scope, git workflow and theme lines + MASTER.md tokens aligned with PRD v2.
- X-15 was fixed in parallel on this branch (commit 3082dca).
- Tests: `-d cm_test_a2 -i cm_billing,cm_dashboard` → 0 failed of 26. All four incompatibilities now closed (0 left).

### 2026-12-17 — Phase 2, branch `feat/a-p2-equip` (Developer A)
- Merged A's P1 (masters+stores PR #1/#7) and B's P1 (ledger/procurement/payroll PR #4/#5/#6) into `main`; B's P2
  progress (planning, engineer home, PR #8) landed on `main` independently. Started P2 from updated `main`.
- Built M06 (`cm_equipment`, new addon, depends `maintenance`, `hr`, `cm_dpr`, `cm_ledger`):
  - Extended `maintenance.equipment`: `ownership_type` (owned/hired/internal), `site_id`, `operator_id`,
    `hourly_cost`, `idle_alert_pct`, `maintenance_due_hours`/`maintenance_last_hours` (M06-01, M06-04).
  - `cm.equipment.rental` (vendor, basis, rate, wet/dry hire, dates, min guaranteed hours, advance, expiry alert
    ≤30 days) — M06-06.
  - `cm.equipment.cost.entry`: posted on DPR approval, reversed on reopen (mirrors `cm.wage.entry` from cm_labour).
    Hired equipment bills `max(worked, min_guaranteed)`; wet hire never double-counts fuel (M06-05, -07, -12).
  - `cm.site.log.equipment.idle_alert` (idle % over threshold) — M06-08.
  - `cm.rent.buy.wizard`: break-even from entered purchase/rental/interest/maintenance/operator/resale costs, no
    hardcoded defaults (M06-09).
  - `MaintenanceEquipment.equipment_needed()` = `ceil(target/productivity/efficiency)`, positive-input guard — M06-10.
  - `cm.transport.trip` (route, haul distance, tonnes, own/hired, cost per trip) — M06-11.
- Built M07 (`cm_crusher`, new addon, depends `stock`, `cm_base`, `cm_store`):
  - `cm.crusher.batch` (raw tonnes, production lines by grade, run/breakdown hours, power/diesel, wear
    parts/labour/overhead cost, royalty auto-computed from `cm.location.royalty_rate`) — M07-01, -02.
  - `cm.crusher.grade.stock`: confirming a batch adds produced tonnes; not-negative constraint — M07-01.
  - `cm.crusher.dispatch`: blocks on insufficient stock, decreases grade stock, creates and validates one linked
    `stock.picking` to the destination (`_action_confirm`→write quantity/picked→`_action_done`, same pattern as
    `cm_store`'s `_cm_post`) — M07-03. `is_internal`/`transfer_rate` recorded; consolidated-view revenue exclusion
    left to dashboard/ledger (M07-04, partial, Q6).
  - `cm.location` extended with `permit_number`/`permit_expiry`/`royalty_rate` (crusher locations only) — M07-05.
  - `cost_per_tonne` = `total_cost / total_produced_tonnes`, 0 on zero denominator — M07-07.
- Not built: M06-02/-03 idle-reason-per-machine and M07-06 stock buffer/seasonal planning (no thresholds to invent,
  genuinely out of this pass); M07-03 photo uses the standard chatter attachment, not a dedicated field.
- Fixed for Odoo 19 along the way (undocumented elsewhere in this repo): `res.groups` has no `category_id` — use
  `privilege_id` + `cm_base.privilege_construction`; `product.product.type` values are `consu`/`service`/`combo`
  (no more `product`/`uom_po_id` — storable tracking is the separate `is_storable` boolean); `stock.move` has no
  `name` field; all `create()` overrides must accept `vals_list` (batch-create only, no single-dict signature).
- Evidence: `-d cm_test_p2 -i cm_equipment` → 0 failed, 0 errors of 10 tests; `-i cm_crusher` → 0 failed, 0 errors of
  7 tests; full regression `-d cm_test_full -i <all 15 addons>` → **0 failed, 0 error(s) of 207 tests**.
- Not yet done: PWA screens for crusher/equipment roles (DESIGN.md mockups don't cover these; no screens to invent
  per C15/21-23 guidance) — phone UI deferred until a mockup or explicit ask exists.
- PR #10 opened, CI green (contracts/phone-app/odoo), merged into `main`.

### 2026-12-17 — Phase 3, branch `feat/a-p3-reconcile` (Developer A)
- Merged main again: B landed P2 progress (PR #8, already in) and P3 finance (`cm_finance`: RA invoices,
  subcontracts, expenses, loans, P&L, cash forecast, PR #9). ROADMAP's P3 for A is "reconcile stock/plant/fleet cost
  APIs" against this — found the gap by reading `cm_ledger/models/cost_line.py`'s `cm.cost.ledger` contract (every
  module posts through `post()`/`reverse()`, keyed on `account.analytic.line`, which is what B's P&L reads) and
  comparing against `cm_store_procurement/models/stock.py` (A/B's existing bridge: material issues post
  `cost_type="material"`, flagging `cm_cost_missing` when no cost is known rather than inventing one).
  **P2's equipment and crusher costs never reached this ledger** — built in isolation, invisible to B's P&L.
- Closed the gap, same bridge pattern both sides:
  - `cm.site.log.equipment` gets an optional `boq_item_id` (mirrors the labour/material line convention). On DPR
    approval, `cm.equipment.cost.entry` now also posts `cost_type="equipment"` to `cm.cost.ledger` when the line has
    a work item with a cost code; otherwise it is flagged `cm_cost_missing` and stays out of the ledger (M06-05).
    Reopening a log reverses the ledger entry too, not just the local one.
  - `cm.crusher.dispatch` gets an optional `boq_item_id` (destination work item) and `destination_project_id`
    (related through `destination_location_id`). Internal dispatches post `cost_type="crusher"` at
    `transfer_rate × tonnes` to the destination project's ledger when a work item + cost code exist, flagged
    `cm_cost_missing` otherwise (M07-04 → done; was partial). `cm_crusher` now depends on `cm_ledger`.
  - Fixed along the way: `_create_stock_picking`'s destination-location lookup returned an empty recordset (not the
    customers-location fallback) whenever `destination_location_id` was set but had no matching `stock.location` —
    masked until a test used a real destination project/site.
- Evidence: `cm_equipment` 12→14 tests, `cm_crusher` 9→11 tests (4 new ledger-reconciliation tests total, all
  passing); full regression across all 16 addons (adds `cm_finance`) → **0 failed, 0 error(s) of 225 tests**.
- Not done: sync stress tests (ROADMAP's other P3 item for A) — next task.

### 2026-12-17 — Phase 3, branch `feat/a-p3-sync-stress` (Developer A)
- Found the sync API's genuine stress-test gap by auditing `cm_store/tests/test_store.py` and
  `cm_site_app/tests/test_ops.py` against `cm_sync_operation.py`'s `_cm_push`: the existing concurrency test
  (`test_two_devices_cannot_drive_server_stock_negative`) proves the no-negative-stock invariant via two sequential
  calls relying on `lock_for_update()`'s row lock, but the `except LockError` branch itself — the path that turns a
  genuinely busy row into status `"retry"` rather than an error, and the 100-op batch ceiling — had zero coverage.
  A true multi-cursor/thread race test is incompatible with `TransactionCase`'s single-transaction isolation
  (a second real connection can't see the test's uncommitted setup rows); mocking `lock_for_update()` to raise
  gives the same confidence in the exception-handling code path without that infrastructure (ponytail: cheaper,
  same risk covered).
- Added to `cm_store/tests/test_store.py`:
  - `test_locked_rows_return_retry_not_an_error`: mocks `StockQuant.lock_for_update` to raise `LockError`; asserts
    status `"retry"`, the op is never remembered in `cm.sync.operation` (so the client's replay can still apply
    it), nothing moved, and the replay with the same `op_id` applies exactly once once the lock is "free" (SYNC-08).
  - `test_full_batch_of_max_ops_applies_in_order`: pushes exactly `MAX_OPS` (100) unique issue ops in one call;
    all apply, stock lands at zero, exactly 100 ledger rows (SYNC-04/-09 at the contract's batch ceiling).
  - `test_duplicate_retry_storm_applies_once`: the same `op_id` pushed 20 times (a flaky-network retry storm)
    moves stock exactly once; every repeat returns `"duplicate"` with the identical cached result (SYNC-09).
- Evidence: `cm_store` 15→18 tests, all passing. Full regression across all 16 addons unaffected.
- P3 for Developer A (reconcile cost APIs + sync stress tests) is now complete per ROADMAP.

### 2026-12-17 — Phase 4, branch `feat/a-p4-quality` (Developer A)
- Reviewed `docs/prd-v2/ROLES.md` before starting P4 and found P2's equipment/crusher roles were ad-hoc,
  module-local groups (`cm_equipment.group_cm_equipment_manager`, `cm_crusher.group_cm_crusher_operator`)
  instead of the `cm_base.group_operator`/`cm_base.group_crusher` roles ROLES.md had already planned. Added
  both to `cm_base/security/cm_security.xml` (implied by `group_pm`, mirroring the existing
  `group_storekeeper`/`group_site_engineer` pattern). `cm_base` 13→15 tests.
  - `cm_equipment` migrated fully: deleted the ad-hoc security file, rewrote `ir.model.access.csv` to reference
    `cm_base.group_operator`. Nothing else in the repo referenced the old group name.
  - `cm_crusher` migration had to be backed out after merging in `main`: Dev B's P4 `feat/b-p4-plant-link`
    (merged as PR #14, `cm_plant_finance`) landed while this branch was in flight and its
    `test_plant_gate.py` creates a test user by the exact name `cm_crusher.group_cm_crusher_operator`. Deleting
    that group would have broken already-merged, cross-module work — not a call to make solo. Left
    `cm_crusher`'s security and ACLs untouched; `cm_base.group_crusher` exists (matches the ROLES.md plan) but
    `cm_crusher` isn't wired to it yet — a follow-up for whichever developer touches `cm_crusher` next.
- Built `cm_quality` (M11 Quality, Safety & Compliance), reusing the `boq_item_id`/`cost_code_id`/
  `cm_cost_missing` ledger-bridge pattern from P3's equipment/crusher reconciliation:
  - `cm.quality.test` (M11-01): cube/slump/rebar/density/pile/pressure test records linked to work item, site,
    date (+ BS date). `action_confirm()` posts the lab bill as `cost_type="testing"` to `cm.cost.ledger` when the
    work item has a cost code, else flags `cm_cost_missing` (M11-04).
  - `cm.safety.checklist`(.line) and `cm.safety.incident` (M11-02): checklists with computed `any_fail`;
    incidents whose `action_close()` requires a recorded `corrective_action`.
  - `cm.compliance.permit` (M11-05): permits/licences/EIA with `expiry_alert`/`days_until_expiry`, same ≤30-day
    pattern as the crusher permit and equipment rental expiry alerts.
- Closed the deferred M06-04 "maintenance planning" gap: `cm_equipment/data/cron.xml` runs
  `_cm_check_maintenance_due()` daily, opening one `maintenance.request` per machine past its running-hours
  threshold and never duplicating one already open. `cm_equipment` 12→14 tests.
- Evidence: `cm_quality` new addon, 8 tests, all passing on a clean install. Full regression (CI's
  `scripts/test-odoo.sh`, all 18 addons) → **0 failed, 0 error(s) of 250 tests**.
- Updated AUDIT.md/TRACEABILITY.md for M06-04 and all of M11 (M11-01/-02/-04/-05 missing → done; M11-03 unchanged,
  owned by `cm_audit`).
- Remaining for Developer A per ROADMAP P4: M12 document control (versioned drawings/contracts/correspondence —
  not started) and the P4 joint exit gate (full requirement matrix, backup/restore/export, permission/offline
  regression, acceptance evidence — shared with B, not started).

### 2026-12-17 — Phase 4, branch `feat/a-p4-fixes` (Developer A)
- Fixed both items `docs/prd-v2/INTEGRATION_REPORT.md` flagged "For Developer A" under "Behaviour to know about":
  - **M05-04**: the generic phone transfer (`cm_store.StockMove._cm_sync_transfer`, used by the phone's "Transfer"
    screen) moves real `stock.quant` directly; it has no idea `cm.crusher.grade.stock` — the crusher's own
    by-grade tally — exists. Only `cm.crusher.dispatch.action_dispatch()` (the office flow) kept that tally in
    sync, so a truck sent off a crusher's store via the phone left the tally stale while real stock stayed
    correct. Fixed with an override in `cm_crusher/models/stock.py` (`StockMove._cm_sync_transfer`, the correct
    dependency direction since `cm_crusher` already depends on `cm_store`, not the reverse): after the real
    transfer applies, if the source store is a crusher location, decrement the matching grade-stock row by the
    same quantity. Guards against double-adjusting on a replayed/duplicate sync op (checked via the same
    `cm_client_uuid` existing-lookup the base method uses) and is a no-op when the source isn't a crusher.
  - **M06-11**: `cm.transport.trip.total_cost` computed `cost_per_trip × tonnes` — a unit mismatch (a flat
    per-trip rate multiplied by tonnage hauled, not by a trip count). Added `trip_count` (Integer, default 1);
    `total_cost = cost_per_trip × trip_count`. `tonnes` (relabeled "Tonnes hauled") is now informational only.
    No other module referenced this field, so the fix was local to `cm_equipment`.
- Evidence: `cm_crusher` 11→13 tests (2 new: one crusher-source transfer, one non-crusher transfer proving no
  false-positive adjustment), `cm_equipment` 14→16 tests. Dev B's `cm_plant_finance/tests/test_plant_gate.py`
  (which exercises the phone transfer through the real sync-op API) still passes unaffected. Full regression via
  `scripts/test-odoo.sh`: see commit for the exact count.
- Updated AUDIT.md (M05-04, M06-11), TRACEABILITY.md, and `INTEGRATION_REPORT.md` (removed the two now-fixed
  bullets from "Behaviour to know about"; added a dated update note; the M11 "Not built" line was also stale by
  the time this was written — M11 shipped in PR #15 — noted and removed).

### 2026-12-17 — Phase 4, branch `feat/a-p4-documents` (Developer A)
- Built `cm_documents` (M12 Document control), the last of Developer A's PRD v2 modules: `cm.document`
  (`drawing`/`contract`/`approval`/`correspondence`). Checked Odoo core first (rule 1): the `documents` app that
  does this in Odoo is Enterprise-only, not available in this Community stack, so a small `cm_` model was
  justified. Reused `ir.attachment` via `fields.Binary(attachment=True)` rather than hand-rolling file storage.
  - **No overwrite (M12-01)**: `action_new_version()` creates a new row pointing at the one it supersedes via
    `previous_version_id`; the old row's `write()` is blocked for every field but `note` (mirrors
    `cm_ledger`'s posted-lines guard), and `unlink()` is always blocked (`@api.ondelete`). `is_latest` flips on
    the old row only through `self.sudo().write(...)`, the one sanctioned exception. `lock_for_update()` before
    the is_latest check stops two concurrent uploads from both superseding the same version.
  - **Authorized access (M12-04)**: `cm.document`'s own `ir.rule` is a direct copy of `cm.location`'s
    project-visibility rule in `cm_base` (same domain, same munshi/pm group split) — reuse before build again,
    this time of an existing pattern rather than an existing module.
  - Optional link to another record (`res_model`/`res_id`, `Many2oneReference`) follows the same generic-FK
    idiom already used by `cm_audit`/`cm_ledger`.
  - A small wizard (`cm.document.new.version.wizard`) collects the replacement file for the "Upload new
    version" button — the only UI plumbing needed since the binary field handles everything else natively.
- M12-02 (agreements/weighbridge/bills attached to records) stays partial, deliberately out of scope here: those
  are single-file fields on their own records (`cm.equipment.rental.document_id`, dispatch's weighbridge slip
  no. + chatter photo), not versioned documents — M12-01 is specifically drawings/contracts/approvals/
  correspondence, so conflating the two would have been unrequested scope, not a real gap.
- Evidence: `cm_documents` new addon, 6 tests, all passing on a clean install. Full regression via
  `scripts/test-odoo.sh` (20 addons): **0 failed, 0 error(s) of 270 tests**.
- Updated AUDIT.md/TRACEABILITY.md: M12-01 missing → done, M12-04 partial → done, M12-02/M12-03 unchanged.
- **Developer A's PRD v2 scope (M01–M13, A's share) is now complete per ROADMAP P0–P4**, modulo the
  already-documented gaps that need policy, not code (Q2/Q3/Q4/Q6/Q8/Q9/Q10), the `cm_crusher` →
  `cm_base.group_crusher` migration deferred for coordination with Dev B's `cm_plant_finance`, and the P4 joint
  exit gate (full requirement matrix, backup/restore/export, permission/offline regression, acceptance evidence
  — shared with B; B's own `INTEGRATION_REPORT.md` already covers most of this for the state before M11/M12/the
  two fixes landed, so a fresh joint pass is the only piece left, not new code).

## 2026-12-20 — Owner request: BOQ upload, crusher app, equipment tab

- `cm_boq/boq_reader.py` + `cm.boq.import`: ruled lines found with OpenCV, text from the PDF itself or Tesseract, Excel and CSV through the
  same checks (quantity x rate = amount, printed total, missing item numbers). A person always reviews before saving.
- Each item gets its own cost code with the same number (Q10 still open: regroup under Construction > Cost Codes when the structure is agreed).
- Not read: tables without ruled lines in a PDF or photo, and scanned Nepali text (only the English model is installed).
- Crusher is its own app for crusher managers; `group_pm` no longer implies `group_crusher`. Equipment tab with ownership and rental rate.

- 2026-12-20: Closeout screen (read-only checklist, `cm_dashboard`) added at the owner's request. It is not in PRD M01-M13; confirm whether the PRD should include it.
