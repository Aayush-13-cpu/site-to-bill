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
| P1 | see "Phase 1 task list" below | M01, M05, SYNC | — | 1.1.0 | in progress (masters ✓ on `feat/a-p1-masters`) |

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
