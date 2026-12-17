# Migration inventory and numbering (A coordinates)
Odoo migrations: `addons/<module>/migrations/<version>/{pre,post,end}-<name>.py`, run on `-u` when the manifest
version increases. Version format `19.0.MAJOR.MINOR.PATCH`. Rule: bump MINOR for new fields/models (no script needed
when ORM auto-creates them), add a script whenever existing rows must be converted. B announces its bumps in PR
descriptions; no two branches bump the same module version — rebase and take the next number.

| Module | Version | Migration scripts | Notes |
|---|---|---|---|
| cm_base | 19.0.1.1.2 | none | B (1.1.2): Construction is the first app after login; no schema change. B, P4 (1.1.1): three abstract mixins, no schema change. A, P1: `cm.location.site_type` (stored compute: existing top-level rows become `site`), `user_ids` (new m2m table) |
| cm_boq | 19.0.1.1.0 | none | P1: new models `cm.cost.code`, `cm.recipe.line`, field `cost_code_id`; new dependency `product` (already installed via cm_dpr) |
| cm_dpr | 19.0.1.1.0 | none | P1 (X-15): `ot_hours`, `hours_worked`, `idle_hours`, `fuel_litres`, delay `hours` float8 → numeric; the ORM casts the column in place on `-u` (Float `column_cast_from` includes float8), values kept, rounded to 2 decimals |
| cm_plant_finance | 19.0.1.0.0 | none | B: new, installs itself when cm_equipment, cm_crusher, cm_finance and cm_store_procurement are present |
| cm_crusher | 19.0.1.2.0 | none | B (1.2.0): the role "Crusher Operator" is replaced by "Crusher Supervisor" in `cm_base`. **Give the new role to anyone who had the old one.** A: P2 addon. B (1.1.0): `product_id` on grade stock, empty for existing rows and filled on the next batch or dispatch |
| cm_equipment | 19.0.1.0.1 | none | A: P2 addon. B (1.0.1): access fix, no schema change |
| cm_tender | 19.0.1.0.0 | none | B, P4: new addon, new tables only |
| cm_finance | 19.0.1.0.1 | none | B (1.0.1): two statements, and cash now includes registered payments; no schema change. B, P3: new addon; `cm.bill.invoice_id` is empty for old bills, which keep working |
| cm_store_procurement | 19.0.1.0.0 | none | B: new, installs itself when cm_store and cm_procurement are present; marks existing store locations |
| cm_planning | 19.0.1.0.0 | none | B, P2: new addon; adds `weather` to `cm.site.log`, `cm_report_due` to projects |
| cm_labour | 19.0.1.0.0 | none | B, P1: new addon; adds worker, work item, subcontractor and hours to `cm.site.log.labour`. Existing lines keep working |
| cm_procurement | 19.0.1.0.2 | none | B (1.0.2): orders are locked from submission, quotes mark the vendor; no schema change. (1.0.1): vendor menu only. P1: new addon; adds fields to `purchase.order(.line)`, `account.move`, `stock.location`, `stock.move` |
| cm_ledger | 19.0.1.0.1 | none | B, release (1.0.1): export permission only. P0: new addon; adds `budget_rate`, `is_overhead`, `allowance_qty` |
| cm_site_app | 19.0.1.2.0 | none | P0 (1.1.0): `cm.sync.operation`; P1 (1.2.0): masters contract 1.1.0, no schema change |
| cm_store | 19.0.1.0.0 | none (new) | P1: fields on `stock.warehouse` / `stock.move`, unique keys on `cm_client_uuid` and `cm_dispatch_move_id`; implies stock groups for storekeeper/PM. Installs `stock` (new dependency in existing DBs) |
| cm_audit | 19.0.1.0.0 | none | |
| cm_dashboard | 19.0.1.0.0 | none | |
| cm_billing | 19.0.1.2.0 | none | B, P4: `cm_variation_approved` on `cm.boq.item`. Existing extra items start unapproved; they were not billable before either |

Verification: `docker compose run --rm odoo -- -d cm_test -u <module> --test-enable --stop-after-init --test-tags /<module>`
on a DB that had the previous version installed (P0: cm_site_app 1.0.0 → 1.1.0 upgraded cleanly, 20 tests green;
P1 masters 2026-12-17: `cm_test` upgraded from the P0 versions, float8 → numeric verified by test, 120 tests green).
**Upgrade from v1 data, tested 17 Dec 2026** on a restored backup of `cm_dev`: `-u cm_base -i cm_tender,cm_store,cm_store_procurement,cm_plant_finance`,
90 seconds, no errors. Projects, BOQ value, logs, quantities, bills, audit hashes, files, logins, company currency and country were the same
before and after. Always include `-u cm_base`: it holds the shared models that the other modules inherit.

Planned new modules (A): ~~`cm_store`~~ (done P1: depends `stock` + `cm_site_app`; B's `purchase_stock` produces its receipt lines), `cm_equipment` (P2), `cm_crusher` (P2),
`cm_quality` / `cm_documents` (P4). Existing-data migration for M05: none (no stock data yet).
