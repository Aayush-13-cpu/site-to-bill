# Site App Sync API (v1)

Contract between the offline site app (`site-app/`) and Odoo (`addons/cm_site_app`).
Change this file first, then both sides. All calls are Odoo JSON-RPC (`type="jsonrpc"`), same origin, Odoo session cookie.
Every call runs **as the logged-in user**: Odoo access rights and project visibility rules apply. No `sudo`.

Session expired → JSON-RPC error `code: 100`. The app keeps queuing and asks to log in when online.

## 1. `POST /cm/api/v1/masters`  → reference data for the pickers
Params: none. Result:
```json
{
  "user": {"id": 7, "name": "Hari", "can_submit": true},
  "projects":  [{"id": 2, "name": "Hospital Block B"}],
  "locations": [{"id": 5, "project_id": 2, "name": "Block B / Ground Floor"}],
  "boq_items": [{"id": 9, "project_id": 2, "code": "2.1", "name": "M20 RCC…", "unit": "Cu.M", "photo_required": true}],
  "products":  [{"id": 3, "name": "OPC Cement", "uom_id": 31, "uom": "Bag (50 kg)"}],
  "equipment": [{"id": 4, "name": "Concrete pump"}],
  "trades":    [["mason", "Mason (Dakarmi)"], …],
  "delay_causes": [["rain", "Rain / Weather"], …],
  "logs": [{"id": 12, "project_id": 2, "date": "2026-11-17", "state": "submitted"}]
}
```
`logs` = the user's visible logs of the last 7 days (to show server status). Full download each time (small data).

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
