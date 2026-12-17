# Contracts between Developer A and Developer B

Version 2.0. Change these files first, then the code, then both sides' tests. Adding an optional field is fine; renaming or
removing one needs a new version. JSON examples in `fixtures/` are loaded by the tests on both sides.

| Contract | Publisher | File |
|---|---|---|
| Cost ledger events | B | [cost-ledger.md](cost-ledger.md) |
| Requisition, PO, stock interface | B | [procurement.md](procurement.md) |
| Phone API v2 (requests, approvals, expenses) | B | [../api/openapi-v2.yaml](../api/openapi-v2.yaml) |
| Daily log sync v1 | A | [../api/sync.md](../api/sync.md) |

## Models published early for Developer A

`cm_ledger` contains small versions of two models that belong to M01: `cm.cost.code` and `cm.material.recipe`.
**Developer A: extend them with `_inherit`. Do not declare a second model with the same `_name`.**

## What Developer B expects from Developer A

| Need | Until it arrives |
|---|---|
| Site store and crusher yard as `stock.location` (see procurement.md) | Fields exist in `cm_procurement`; tests create the locations |
| Material issue posts a `material` cost event | Tests post the fixture `cost-event-issue.json` |
| Equipment log posts `equipment` and `fuel` cost events | Dashboards read whatever is posted |
| Shared phone shell, theme tokens and outbox | `site-app/src/ui/` and `site-app/src/outbox.ts` are interim versions |
