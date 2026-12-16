---
name: odoo-addon
description: Conventions and checklist for writing, testing and reviewing custom Odoo addons (cm_* modules) on top of odoo/odoo Community. Use for any Odoo model, view, security rule, QWeb report, wizard, controller or Odoo test in this project.
---

# Odoo Addon Development (cm_* modules)

Upstream: https://github.com/odoo/odoo.git branch **19.0**, cloned in `odoo/`. We never edit it.
Look up APIs for 19.0 by reading `odoo/addons/<module>` and `odoo/odoo/` directly first, then `ecc:documentation-lookup`. Do not trust memory from older versions (e.g. `<tree>` is now `<list>`, `attrs` is gone).

## Before writing code
1. Can Odoo core or an OCA module already do it? (`ecc:search-first`). Prefer `_inherit` on `project.project`, `stock.*`, `purchase.order`, `account.move`.
2. Read `nepal-construction` for the business rule.
3. Write the test first (`ecc:tdd-workflow`).
4. Copy the pattern from the closest core module in `odoo/addons/` rather than inventing one.

## Module layout
```
cm_<name>/
  __manifest__.py      name, version "19.0.1.0.0", depends (minimal), data (security first), license
  __init__.py
  models/  <model>.py  one model per file
  views/   <model>_views.xml, menus.xml
  security/ cm_security.xml (groups, record rules), ir.model.access.csv
  data/     uom, sequences, default config
  reports/  QWeb templates
  wizards/
  controllers/
  tests/    test_<feature>.py
  static/
```

## Model rules
- `_name = "cm.<thing>"`, `_description` always set, `_order` explicit.
- Inherit `mail.thread` (and `mail.activity.mixin` if it has an approval workflow); `tracking=True` on qty, rate, state and approver fields. This **is** the audit trail.
- `state` = `fields.Selection`; transitions only through `action_*` methods that check the current state and the user's group.
- Lock approved records: override `write` / `unlink` to raise `UserError` when state is approved and the change touches business fields.
- Money: `fields.Monetary(currency_field="currency_id")`; NPR from the company.
- Quantity: `fields.Float(digits="Product Unit of Measure")` + `uom_id`; compare with `float_compare(..., precision_rounding=uom.rounding)`.
- Dates: `fields.Date` (AD) as storage. BS is computed/displayed only.
- Validation: `@api.constrains` for invariants (raise `ValidationError`), check-on-submit for warnings. Messages translatable `_("...")`.
- Sync models: `client_uuid = fields.Char(index=True, copy=False)` + unique constraint on `client_uuid`.
- Computed fields that are searched or grouped → `store=True` with correct `@api.depends`.
- Never raw SQL for writes; read-only SQL only for heavy reports, parameterised.
- No `sudo()` without a one-line comment explaining why.

## Security (every new model)
- `ir.model.access.csv` rows for each role group: munshi, storekeeper, site engineer, QS, PM/owner.
- Record rule: users see only projects they are members of.
- Approve buttons: `groups="cm_base.group_..."` in the view **and** a group check in the Python method.

## Views
- `inherit_id` + xpath to extend core views; never copy a core view.
- List, form, search (filters: My projects, Today, Pending approval); kanban only where the site needs it.
- Keep forms short; put rarely used fields in a notebook page.

## Reports
- QWeb PDF for DPR, MB, RA/IPC bill, with signature and stamp boxes (print-ready, slides 9 and 13).
- XLSX via OCA `report_xlsx` for the bill abstract.
- Show BS and AD dates on every print.

## Controllers (sync API)
- Explicit `auth=` and CSRF handling; validate every payload field (trust boundary).
- Idempotent writes keyed on `client_uuid`; return the server id per client_uuid.
- Contract lives in `docs/api/sync.md` (`ecc:contract-first`); change the contract first.

## Tests
- `odoo.tests.TransactionCase`; `@tagged("post_install", "-at_install")` for cross-module flows.
- One test per rule in PLAN §6.2. Use real sample numbers from contractor bills.
- Run: `./odoo/odoo-bin -c odoo.conf -d cm_test -i <addon> --test-enable --stop-after-init --test-tags /<addon>`.
- Test access rights with `with_user(<role user>)`, not only as admin.

## Review checklist
- [ ] Reused core/OCA instead of duplicating
- [ ] Access CSV + record rules for every model
- [ ] Approved records locked; tracking on key fields
- [ ] `float_compare` for quantities, Monetary for money
- [ ] Constraints have tests; tests pass as non-admin role users
- [ ] Manifest `depends` minimal; no file under `odoo/` modified
- [ ] Then run `ecc:python-reviewer`, and `ecc:security-reviewer` for controllers
