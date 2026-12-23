# Site App Sync API (v1) — contract 1.5.0

Contract between the offline site app (`site-app/`) and Odoo (`addons/cm_site_app`).
Change this file first, then both sides. All calls are Odoo JSON-RPC (`type="jsonrpc"`), same origin, Odoo session cookie.
Every call runs **as the logged-in user**: Odoo access rights and project visibility rules apply. No `sudo`.

Contract version: semver in `masters.contract` and every `ops/push` result (`addons/cm_site_app/models/cm_sync_operation.py: CONTRACT_VERSION`).
Minor = backward compatible (new optional keys/actions). Major = new route prefix (`/cm/api/v2/`) with v1 kept until all phones update.
Authoritative requirements: `Construction_PRD_v2/CONTRACT.md` (offline-first protocol). Machine-readable: `docs/api/openapi.yaml`.

Session expired → JSON-RPC error `code: 100`. The app keeps queuing and asks to log in when online.

## 1. `POST /cm/api/v1/masters`  → reference data for the pickers
Params: none. Result:
```json
{
  "contract": "1.5.0",
  "user": {"id": 7, "name": "Hari", "can_submit": true, "site_ids": [5]},
  "projects":  [{"id": 2, "name": "Hospital Block B"}],
  "locations": [{"id": 5, "project_id": 2, "name": "Block B", "site_type": "site"},
                {"id": 6, "project_id": 2, "name": "Block B / Ground Floor", "site_type": false}],
  "boq_items": [{"id": 9, "project_id": 2, "code": "2.1", "name": "M20 RCC…", "unit": "Cu.M", "photo_required": true,
                 "cost_code_id": 11}],
  "cost_codes": [{"id": 11, "project_id": 2, "code": "HB-RCC", "name": "RCC works"}],
  "recipes":   [{"id": 21, "boq_item_id": 9, "product_id": 3, "quantity": 6.5, "uom_id": 31, "wastage_pct": 0}],
  "stores":    [{"id": 4, "project_id": 2, "location_id": 5, "name": "Block B store"}],
  "products":  [{"id": 3, "name": "OPC Cement", "uom_id": 31, "uom": "Bag (50 kg)"}],
  "equipment": [{"id": 4, "name": "Concrete pump"}],
  "trades":    [["mason", "Mason (Dakarmi)"], …],
  "delay_causes": [["rain", "Rain / Weather"], …],
  "logs": [{"id": 12, "project_id": 2, "date": "2026-11-17", "state": "submitted"}]
}
```
`logs` = the user's visible logs of the last 7 days (to show server status). Full download each time (small data).

Added in **1.1.0** (backward compatible: new optional keys; a phone with 1.0.0 masters cached keeps working):
- `user.site_ids`: top-level locations (sites) the user is assigned to (M01-15).
- `locations[].site_type`: `site` | `crusher` on top-level locations, `false` on sub-locations (M01-02, M01-11).
- `boq_items[].cost_code_id` (or `false`) and `cost_codes`: a work item resolves its cost code (M01-05).
- `recipes`: material per **one BOQ unit** of `boq_item_id`, in `uom_id`, with `wastage_pct` (M01-14). Empty unless the
  contractor configured them; the app must show "no plan", never a default (PROGRESS.md Q4).
- `stores`: stores the user may pick. Always `[]` until `cm_store` is installed (it overrides `_cm_sync_stores`).
- Server rejects a quantity whose unit does not convert to the product's unit (M01-17), e.g. cement bags in litres.
- Fixture: `addons/cm_site_app/tests/fixtures/masters_v1.json` (checked by `test_masters.py` and `site-app/src/masters.test.ts`).

Added in **1.2.0** (backward compatible):
- `user.can_store` (storekeeper role → phone opens Store home) and `boq_items[].quantity` (BOQ quantity, for the plan check).
- Filled by `cm_store` for users with the store role (`[]` for everyone else, and when `cm_store` is not installed).
  Quantities are in the product's unit; server-confirmed only (the phone adds its own pending ops separately):
  - `stock`: `[{store_id, product_id, quantity}]` on hand per store.
  - `open_receipts`: `[{id, store_id, reference, vendor, product_id, uom_id, ordered, received, remaining, due_date}]` —
    open incoming receipt lines (an approved PO becomes one in Odoo `purchase_stock`; Developer B's M04). `id` is the
    `receipt_line_id` of §4.1. Mock until B lands: `addons/cm_store/tests/fixtures/po_open_v1.json`.
  - `in_transit`: `[{id, uuid, from_store_id, to_store_id, product_id, quantity, date}]` dispatched, not yet received.
  - `plans`: `[{boq_item_id, product_id, allowance, issued}]` — allowance = recipe qty × BOQ qty × (1 + wastage %);
    only where a recipe is configured. No row = "no plan" (never a default).
  - `store_attention`: `[{kind, store_id, product_id, quantity, …}]`; `kind` = `low` (`minimum`: Odoo reordering rule,
    only if configured; no "days left" until a daily-use basis is decided, PROGRESS Q9) | `due` (`reference`, `date`:
    open receipt due today or earlier) | `check` (`reference`, `ordered`, `condition`, `move_id`: damaged/short,
    over-receipt or transfer difference waiting for the office) | `ready` (`reference`, `source`: approved request ready,
    filled by Developer B's requisition interface via `stock.move._cm_store_ready_requests`; empty until then).
  - `store_today`: `[{store_id, received, issued}]` phone entries posted today (user's time zone); stores with none omitted.

## 2. `POST /cm/api/v1/logs/push`  → create/update one day's log (idempotent)
Params: `{"log": {...}}`
```json
{
  "uuid": "phone-generated", "project_id": 2, "date": "2026-11-17",
  "remarks": "optional", "submit": false,
  "work":      [{"uuid": "…", "boq_item_id": 9, "location_id": 5, "quantity": 18, "note": ""}],
  "labour":    [{"uuid": "…", "trade": "mason", "headcount": 6, "ot_hours": 0, "gang": "Ram", "note": ""}],
  "material":  [{"uuid": "…", "product_id": 3, "quantity": 130, "uom_id": 31, "note": ""}],
  "equipment": [{"uuid": "…", "equipment_id": 4, "hours_worked": 5, "idle_hours": 2, "fuel_litres": 30, "note": ""}],
  "delay":     [{"uuid": "…", "cause": "equipment", "hours": 2, "location_id": 5, "note": "Pump stopped"}],
  "deleted":   ["uuid of a line removed on the phone"]
}
```
Rules:
- Log = the one with this `uuid`, else the existing log for (project, date), else a new one. One log per project per day.
- Lines are **upserted by `uuid`**: same uuid → update, new uuid → create. Re-sending the same payload changes nothing.
- `deleted` removes only lines with those uuids in this log.
- Log not in draft (submitted/approved): nothing is changed. If the payload has **new** line uuids → `error` (so the phone keeps them and tells the user). Otherwise the call succeeds and returns the server state.
- `submit: true` → submit after saving. If the user may not submit or a check fails, the data is still saved and `warning` explains why.
- Unknown keys are ignored; wrong types → error.

Result: `{"id": 12, "state": "draft|submitted|approved", "warning": "…"?, "error": "…"?}`

## 3. `POST /cm/api/v1/photos/push`  → attach one photo (idempotent)
Params: `{"log_id": 12, "uuid": "…", "name": "pour.jpg", "mimetype": "image/jpeg", "data": "<base64>"}`
- Only `image/jpeg|png|webp`, max 8 MB base64. Same `uuid` again → returns the existing attachment.
- The app compresses to ~1600 px / JPEG 0.7 (~200 KB) and uploads after the log push returns its `id`.
Result: `{"id": 44}`

Added in **1.3.0** by `cm_planning` (backward compatible: new optional keys):
- `projects[].report_due`: `"18:00"`, or `null` when the project has no due time.
- `user.roles`: any of `manager`, `engineer`, `store`, `finance`. The phone picks the home screen from these.
- `plan`: `[{project_id, boq_item_id, date, quantity}]` for today and the next 6 days, so targets show without signal.
- `done_today`: `[{project_id, boq_item_id, quantity}]` already on today's log on the server.
- `materials`: `[{project_id, product_id, on_hand, days_left, lead_days}]`. `days_left` is `null` until daily use is configured.
- `crusher`: `[{product_id, quantity}]` in crusher yards. `workers`: `[{id, name, trade}]`. `uoms`: `[{id, name}]` used by recipes. `overhead_codes`: cost code IDs usable without a work item.
- `requisitions`: open and recent material requests with their lines and routes. `approvals`: what waits for this manager, else `[]`.
- Daily log (§2): optional `weather` (`clear`, `cloudy`, `rain`); labour lines accept `employee_id`, `subcontractor_id`, `boq_item_id`, `hours`.

Added in **1.4.0** by `cm_crusher` (backward compatible: new optional keys, only for users with the role Crusher Manager):
- `crushers`: `[{id, name, unit, stock: [{id, grade, qty}], total, made_today, made_week, sent_today, trips_today, drafts, to_collect, to_collect_count,
  permit_days}]`, the user's own crushers (`permit_days` is `null` without a permit date). `currency`: the company's symbol. The phone opens the crusher home.

## 4. `POST /cm/api/v1/ops/push`  → generic, idempotent operation outbox (since 1.0.0)
The phone writes every confirmed entry as an **operation** to its IndexedDB outbox (`site-app/src/outbox.ts`) *before*
showing local success, then sends pending ops in write order. New entities (receipt, issue, transfer, count, equipment
log, crusher production/dispatch, request …) are added as new `action`s here; no new routes.

Params: `{"ops": [{"op_id": "uuid", "action": "site_log.upsert", "payload": {...}}, …]}` (max 100, sent in order).
Result: `{"contract": "1.5.0", "results": [{"op_id": "…", "status": "…", "result": {...}?, "error": {"code", "message"}?}]}`

| status | meaning | phone does |
|---|---|---|
| `applied` | done now, remembered under `op_id` | remove from outbox |
| `duplicate` | `op_id` was already applied (e.g. timeout after commit); `result` = the **original** result | remove from outbox |
| `conflict` | server state wins (code `locked`: record approved/submitted in office); nothing changed, not remembered | keep, mark *needs attention*, show `error.message`; user may correct and resubmit |
| `rejected` | codes `validation`, `access_denied`, `unknown_action`, `forbidden` (op_id belongs to another user); not remembered | keep, mark *needs attention* (never silently dropped) |
| `retry` | transient (same op sent concurrently) | keep pending, retry later |

Rules (tested in `addons/cm_site_app/tests/test_ops.py`, `site-app/src/outbox.test.ts`):
- Each op runs in its own DB savepoint **as the logged-in user**; one bad op never blocks the others.
- Only `applied` ops are stored (`cm.sync.operation`: op_id unique, user, action, result). A rejected op can be corrected
  and re-sent with the same `op_id`.
- Ops belong to the user who queued them; logout never deletes the outbox.
- Actions in 1.0.0: `site_log.upsert` (payload = §2 `log`).
- Actions in 1.3.0 (`cm_planning`):
  - `requisition.upsert`: `{uuid, project_id, boq_item_id, kind: "purchase"|"issue", needed_by, priority: "normal"|"urgent", note, submit, lines: [{uuid, product_id, quantity, uom_id?}]}`.
    The line list is complete: a line left out was removed. Result `{id, name, state, warning?}`. Already sent and changed: `conflict`.
  - `approval.decide`: `{kind: "requisition"|"purchase_order"|"bill", id, approve, reason?}`. Managers only. Queued offline it is only an
    intent: the server checks again on arrival and answers `conflict` if somebody decided first.
  - `expense.upsert` (`cm_finance`): `{uuid, project_id, date, kind: "cash"|"bill"|"advance", amount, description, boq_item_id?, cost_code_id?, submit}`.
    Needs a work item, or a cost code listed in `overhead_codes`. Photos: `attachment.add` with `res_model` `cm.site.expense`.
- Error code `closed_period`: the date is before the accounting lock date. Nothing was saved.
- Actions in 1.0.0: `site_log.upsert` (payload = §2 `log`). Added in 1.2.0: `stock.receipt`, `stock.issue`,
  `stock.transfer`, `stock.count` (§4.1–4.4, addon `cm_store`), `attachment.add` (§5). Addons register actions by
  overriding `cm.sync.operation._cm_actions()`; an action whose addon is not installed is `unknown_action`.
- `retry` is also returned when another device holds the same stock rows (`LockError`): re-send later, never a dup.
- Every stock op carries its own record `uuid` (unique per stock move): re-sending it under a new `op_id` returns
  the existing record, never a second move.
- Shared fixture: `addons/cm_site_app/tests/fixtures/ops_push_v1.json` (both test suites load it; `@name` = test id).

### 4.1 `stock.receipt` — receive against a PO line (M05-01, M05-10, M05-11)
Payload `{uuid, store_id, receipt_line_id, quantity, vehicle, challan, condition: good|damaged|short, note}`.
Posts exactly one done stock move supplier → store for `quantity`; the rest of the line stays open (Odoo backorder) =
PO balance. `condition` ≠ good or quantity above the open balance → `needs_attention` (disposition per approved policy,
PROGRESS Q2; nothing is auto-rejected). Result `{id, state, needs_attention, ordered, received, remaining}`.
Fixture `addons/cm_store/tests/fixtures/ops_stock_receipt_v1.json`.

### 4.2 `stock.issue` — issue to a work item (M05-02, M05-03, SYNC-11)
Payload `{uuid, store_id, product_id, boq_item_id, quantity, recipient, note}` (quantity in the product's unit; work
item of the store's project). The server locks the product's stock in that store and rejects (`validation`) an issue
above what is on hand — two devices can never drive server stock negative; a concurrent one gets `retry` first.
One done move store → production (consumption) with `cm_boq_item_id` and `cm_cost_code_id` = the work item's cost code.
Result `{id, state, cost_code_id, plan, stock_left}`; `plan` = `{status: within|exceeded, allowance, issued_before,
issued_after}` or `{status: no_plan}`. Exceeding is a warning, not a block. Fixture `ops_stock_issue_v1.json`.

### 4.3 `stock.transfer` — between stores via transit (M05-04)
`{uuid, step: "dispatch", store_id, to_store_id, product_id, quantity, note}` → one move store → company transit
location (source −, in transit +); result `{id, state: in_transit|received}`.
`{uuid, step: "receive", dispatch_uuid, quantity, note}` → one move transit → destination store; at most once per
dispatch (database unique key), never more than dispatched; a smaller quantity stays in transit and is flagged
`needs_attention` (variance policy PROGRESS Q3). Result `{id, state, needs_attention}`. Fixture `ops_stock_transfer_v1.json`.

### 4.4 `stock.count` — stock count (M05-05)
`{uuid, store_id, lines: [{product_id, counted}]}` → sets Odoo's counted quantity on the store's stock (who counted
is kept). Stock does not change until the office applies the count (Inventory → Physical Inventory, stock manager),
which posts one adjustment move per variance. Result `{state: "submitted", lines: [{product_id, theoretical, counted,
variance}]}`. Fixture `ops_stock_count_v1.json`.

## 5. Attachments (contract 1.0.0; generalised in 1.2.0)
Photos/files are stored on the phone as IndexedDB **blobs** keyed by their own `uuid` (never object URLs), compressed,
and uploaded after the owning record is confirmed (§3). Upload is idempotent by `uuid`; the server checks type by
magic bytes. The phone counts a file as sent only on server acknowledgement and never shows *Synced* while a file is
pending.

**1.2.0 — `attachment.add` op** (any registered record, e.g. a challan photo on a receipt):
`{uuid, res_model, res_uuid, name, mimetype, sha256, data}`. `res_uuid` is the phone's uuid of a record created by an
earlier op (the server id is not known offline; ops apply in order). Registered models: `stock.move` (cm_store);
addons add theirs via `cm.sync.operation._cm_attachable()`. Same type/size/magic-byte checks as §3; `sha256` (hex of
the decoded bytes) must match, so a truncated upload is rejected and re-sent; it may be `null` only where the browser
has no WebCrypto (plain http). Idempotent by file `uuid`. On the phone the op holds only `blob` (IndexedDB key);
`flushOutbox` fills `data` when sending, sends at most one file per request, and frees the blob after the server
acknowledges it. Fixture `addons/cm_store/tests/fixtures/ops_attachment_add_v1.json`. Result `{id}`.

## 6. Offline protocol status (Construction_PRD_v2/CONTRACT.md → this repo)
| Contract item | Status | Where |
|---|---|---|
| Durable local save before success; quota/write failure surfaces | done | `outbox.enqueue` awaits IndexedDB write |
| `client UUID`, `op_id` idempotency, duplicate returns original result | done | §4, `cm.sync.operation` |
| Persistent storage request | done | `main.tsx` → `requestPersistentStorage()` |
| Sync on online event / foreground / timer | done | site log: `App.tsx` + `sync.ts`; store: `StoreApp.tsx` (`online`, `visibilitychange`, start-up, timer) |
| Bounded exponential backoff | done (store ops) | `stores.ts: backoff` 30 s → 15 min; offline waits for `online`, not counted as failure |
| Last successful sync shown | done (store) | Store home + More |
| Conflict keeps local payload, shows reason | done | §2 locked-log error, §4 `conflict` |
| Server permission on every write | done | handlers run as user, record rules apply |
| `base_version` optimistic concurrency for master edits | planned P1 | add optional `base_version` to op; reject `stale_version` |
| Cursor/tombstone pull | planned P1 | masters is a full download today (small data) |
| Dependency-ordered ops (PO → receipt) | partial | ops are sent and applied in write order |
| Closed-period rejection (`closed_period`) | done | `cm_ledger`, `test_closed_period_reaches_the_phone_with_its_code` |
| Negative-stock prevention on concurrent issues | planned P1 (M05) | stock.quant check inside the op savepoint |
| Closed-period rejection (`closed_period`) | planned with B (M10) | error code reserved |
| Negative-stock prevention on concurrent issues | done | §4.2: quant row lock + on-hand check; `test_store.py`, live 2-session test `docs/prd-v2/evidence/p1-stores-offline-and-concurrency.txt` |
| Local pending projection separate from server balance | done (store) | `stores.ts: pendingDelta`, "waiting to sync" labels |

## 7. Work pages (since 1.5.0, online only)
`masters` gains two optional keys: `desk` (`[{title, items: [{title, ref | report}]}]`, the features of this user's role) and `user.desk_first`
(open the work pages after login). Everything else is `POST /cm/api/v1/desk/<call>` (jsonrpc, model `cm.desk`):

| Call | Parameters | Result |
|---|---|---|
| `menu` | – | same as `masters.desk` |
| `rows` | `ref, term, offset` | `{rows: [{id, title, state, cells}], more, create}`, 40 at a time |
| `form` | `ref, changes?` | the form as data: sections, fields, lines, buttons, prints. `changes` = unsaved entries, nothing is written |
| `save` | `ref, changes` | creates or updates, answers like `form` |
| `press` | `ref, name, line?` | `{ref, closed}` next page, or `{pdf}`. Only a button that is on the page now |
| `options` | `ref, field, term, changes?, line?` | `[{id, text}]`, limited by the field's own filter |
| `delete`, `reports`, `report` | | |

The pages are built from the office views the user's role can open, so a new `cm_` form works here once its menu is in `FEATURES`
(`cm_site_app/models/cm_desk.py`). Every call runs as the user: access rights, record rules and the models' checks decide.
These writes are not queued and have no `client_uuid`; a lost answer can mean the record was saved, so the user checks the list first.
