# Requirement to test traceability

Test IDs are `module::Class.test`. Run one with `docker compose run --rm odoo -- -d cm_test -u <module> --test-enable --stop-after-init --test-tags /<module>:<Class>.<test>`.

| ID | Requirement (PRD v2) | Source | Code | Test |
|---|---|---|---|---|
| M01 | Work item resolves its cost code | C12, M3 | `cm_ledger/models/cost_line.py` | `cm_ledger::TestCostLedger.test_work_item_resolves_its_cost_code` |
| M01 | Incompatible units rejected; recipe with wastage | C17 | `cm_ledger/models/cost_code.py` | `…test_recipe_allowance_and_units` |
| M10 | One posting per event; safe to repeat | Contract | `cost_line.py` | `…test_same_event_posts_once_and_changed_values_are_refused` |
| M10 | Reversal, not deletion | Contract | `cost_line.py` | `…test_reversal_not_deletion` |
| M10 | Every posting carries project, work item, cost code, date | C11 | `cost_line.py` | `…test_invalid_events_are_rejected` |
| M10 | Closed periods cannot be edited | C11 | `closed_period.py`, `res_company.py` | `…test_closed_period_blocks_costs_and_site_records` |
| M10 | Direct bill costs reach the same ledger | C19 | `account_move_line.py` | `…test_direct_bill_cost_reaches_the_same_ledger` |
| M10 | No invented tax rates | Rule 14 | `chart_template.py` | `…test_no_invented_default_tax` |
| M10 | Shrawan to Ashadh fiscal year | C14 | `cm_base/bikram_sambat.py` | `…test_nepali_fiscal_year` |
