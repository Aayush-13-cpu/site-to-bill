# Migration inventory and numbering (A coordinates)
Odoo migrations: `addons/<module>/migrations/<version>/{pre,post,end}-<name>.py`, run on `-u` when the manifest
version increases. Version format `19.0.MAJOR.MINOR.PATCH`. Rule: bump MINOR for new fields/models (no script needed
when ORM auto-creates them), add a script whenever existing rows must be converted. B announces its bumps in PR
descriptions; no two branches bump the same module version — rebase and take the next number.

| Module | Version | Migration scripts | Notes |
|---|---|---|---|
| cm_base | 19.0.1.0.0 | none | brand colour change is an asset, no data |
| cm_boq | 19.0.1.0.0 | none | |
| cm_dpr | 19.0.1.0.0 | none | |
| cm_site_app | 19.0.1.1.0 | none | P0: new model `cm.sync.operation` (auto-created), ACL |
| cm_audit | 19.0.1.0.0 | none | |
| cm_dashboard | 19.0.1.0.0 | none | |
| cm_billing | 19.0.1.0.0 | none | |

Verification: `docker compose run --rm odoo -- -d cm_test -u <module> --test-enable --stop-after-init --test-tags /<module>`
on a DB that had the previous version installed (P0: cm_site_app 1.0.0 → 1.1.0 upgraded cleanly, 20 tests green).
Planned new modules (A): `cm_store` (P1, depends stock + B's purchase), `cm_equipment` (P2), `cm_crusher` (P2),
`cm_quality` / `cm_documents` (P4). Existing-data migration for M05: none (no stock data yet).
