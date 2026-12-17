# Cost ledger contract v1

```python
env["cm.cost.ledger"].post({...})              # returns the ledger line
env["cm.cost.ledger"].reverse(event_id, date)  # equal, opposite line; never delete
```

| Key | Required | Meaning |
|---|---|---|
| `event_id` | yes | Unique and stable, e.g. `issue:<uuid>`. Posting it again returns the first line |
| `project_id`, `date` | yes | Odoo ID and AD date |
| `cost_type` | yes | `labour`, `material`, `equipment`, `fuel`, `subcontract`, `crusher`, `testing`, `expense`, `overhead`, `finance` |
| `amount` | yes | Positive cost in company currency |
| `name` | yes | Short description |
| `boq_item_id` | unless overhead | Work item; its cost code is used automatically |
| `cost_code_id` | if the item has none | Cost code |
| `product_id`, `quantity`, `uom_id` | no | Material quantity, used for planned vs issued |
| `partner_id`, `source_model`, `source_id` | no | Traceability |

**Rejected with a clear message:** missing or unknown keys, negative amount, no cost code, work item of another project, closed
period, and a repeated `event_id` with a different amount, project or type.

**Event prefixes:** `issue:`, `equipment:`, `fuel:`, `crusher_dispatch:` belong to A. `labour:`, `expense:`, `guarantee:` belong to B. End the ID with a
version (`:v2`) when the source can be reopened and posted again. A reversed ID can never be used a second time.

**Do not double count:** if an equipment rate already includes fuel, do not post a separate `fuel` event. Crusher supply is charged once: on
issue when the load went into a site's store, or on dispatch when it went straight to a work item.

**Machine hours without a work item** are charged to the project's machine cost code (Project > Site reporting). While that is empty they
stay out of the ledger and show under Needs attention.
