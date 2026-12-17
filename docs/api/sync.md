# Site App Sync API (v1) — contract 1.2.0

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
  "contract": "1.2.0",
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

Added in **1.2.0** by `cm_planning` (backward compatible: new optional keys):
- `projects[].report_due`: `"18:00"`, or `null` when the project has no due time.
- `user.roles`: any of `manager`, `engineer`, `store`, `finance`. The phone picks the home screen from these.
- `plan`: `[{project_id, boq_item_id, date, quantity}]` for today and the next 6 days, so targets show without signal.
- `done_today`: `[{project_id, boq_item_id, quantity}]` already on today's log on the server.
- `materials`: `[{project_id, product_id, on_hand, days_left, lead_days}]`. `days_left` is `null` until daily use is configured.
- `crusher`: `[{product_id, quantity}]` in crusher yards. `workers`: `[{id, name, trade}]`. `uoms`: `[{id, name}]` used by recipes.
- `requisitions`: open and recent material requests with their lines and routes. `approvals`: what waits for this manager, else `[]`.
- Daily log (§2): optional `weather` (`clear`, `cloudy`, `rain`); labour lines accept `employee_id`, `subcontractor_id`, `boq_item_id`, `hours`.

## 4. `POST /cm/api/v1/ops/push`  → generic, idempotent operation outbox (since 1.0.0)
The phone writes every confirmed entry as an **operation** to its IndexedDB outbox (`site-app/src/outbox.ts`) *before*
showing local success, then sends pending ops in write order. New entities (receipt, issue, transfer, count, equipment
log, crusher production/dispatch, request …) are added as new `action`s here; no new routes.

Params: `{"ops": [{"op_id": "uuid", "action": "site_log.upsert", "payload": {...}}, …]}` (max 100, sent in order).
Result: `{"contract": "1.2.0", "results": [{"op_id": "…", "status": "…", "result": {...}?, "error": {"code", "message"}?}]}`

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
- Actions in 1.2.0 (`cm_planning`):
  - `requisition.upsert`: `{uuid, project_id, boq_item_id, kind: "purchase"|"issue", needed_by, priority: "normal"|"urgent", note, submit, lines: [{uuid, product_id, quantity, uom_id?}]}`.
    The line list is complete: a line left out was removed. Result `{id, name, state, warning?}`. Already sent and changed: `conflict`.
  - `approval.decide`: `{kind: "requisition"|"purchase_order"|"bill", id, approve, reason?}`. Managers only. Queued offline it is only an
    intent: the server checks again on arrival and answers `conflict` if somebody decided first.
- Error code `closed_period`: the date is before the accounting lock date. Nothing was saved.
- Shared fixture: `addons/cm_site_app/tests/fixtures/ops_push_v1.json` (both test suites load it; `@name` = test id).

## 5. Attachments (contract 1.0.0)
Photos/files are stored on the phone as IndexedDB **blobs** keyed by their own `uuid` (never object URLs), compressed,
and uploaded after the owning record is confirmed (§3). Upload is idempotent by `uuid`; the server checks type by
magic bytes. The phone counts a file as sent only on server acknowledgement and never shows *Synced* while a file is
pending. P1 generalises §3 to any owning record (`res_model` + server id) when receipts/challans need photos.

## 6. Offline protocol status (Construction_PRD_v2/CONTRACT.md → this repo)
| Contract item | Status | Where |
|---|---|---|
| Durable local save before success; quota/write failure surfaces | done | `outbox.enqueue` awaits IndexedDB write |
| `client UUID`, `op_id` idempotency, duplicate returns original result | done | §4, `cm.sync.operation` |
| Persistent storage request | done | `main.tsx` → `requestPersistentStorage()` |
| Sync on online event / foreground / timer | done (site log) | `App.tsx` + `sync.ts` (`syncAll` single-flight) |
| Conflict keeps local payload, shows reason | done | §2 locked-log error, §4 `conflict` |
| Server permission on every write | done | handlers run as user, record rules apply |
| `base_version` optimistic concurrency for master edits | planned P1 | add optional `base_version` to op; reject `stale_version` |
| Cursor/tombstone pull | planned P1 | masters is a full download today (small data) |
| Dependency-ordered ops (PO → receipt) | partial | ops are sent and applied in write order |
| Closed-period rejection (`closed_period`) | done | `cm_ledger`, `test_closed_period_reaches_the_phone_with_its_code` |
| Negative-stock prevention on concurrent issues | planned P1 (M05) | stock.quant check inside the op savepoint |
