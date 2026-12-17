# ADR 0004: Reuse Odoo's accounting, purchase and stock; no parallel ledger

Status: accepted, 17 Dec 2026 (Developer B). Requirement: `Construction_PRD_v2/CONTRACT.md`, M04, M10. Builds on ADR 0001.

**Decision**

1. **Cost ledger = Odoo analytic lines** (`account.analytic.line`) on each project's analytic account. `cm_ledger` adds work
   item, cost code, cost type and a unique event ID. All modules post through `cm.cost.ledger`.
2. **General ledger = Odoo `account`.** Vendor bills, RA invoices, payroll and expenses are journal entries.
3. **Purchase orders and receipts = Odoo `purchase` and `stock`.** Partial receipts and PO balances are native.
4. **Closed period = Odoo's lock dates**, also enforced on daily logs, measurements and cost events.

**How double counting is prevented**

| Cost | Enters the cost ledger when | Vendor bill line |
|---|---|---|
| Stock material | It is issued to a work item (Developer A posts the event, see `docs/contracts/cost-ledger.md`) | No `cm_cost_type`, so no project cost |
| Subcontract, testing, direct services | The vendor bill is posted | Has `cm_cost_type` |
| Labour | Attendance on the daily log is approved | The payroll journal entry carries no project cost |
| Equipment, fuel | The equipment log is accepted (Developer A) | No `cm_cost_type` |

**Consequence:** the general ledger and the cost ledger answer different questions (statutory result, site result). The
project report shows cost-ledger figures only and never adds the two together.

**Not available in Odoo Community, so built here:** payroll, Gantt view, loans, financial statements, three-way match.
