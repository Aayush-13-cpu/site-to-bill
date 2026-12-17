# Procurement and stock contract v1

Everything uses Odoo's own `stock` and `purchase` records, so both sides meet on standard objects.

## Where stock lives

| Place | Record | Field set by |
|---|---|---|
| Site store | `stock.location`, usage internal, `cm_project_id` = the project | Developer A (field defined in `cm_procurement`) |
| Crusher yard | `stock.location`, usage internal, `cm_is_crusher` = true | Developer A |

Stock is whatever `stock.quant` says. Nobody keeps a second balance.

## Flow

```mermaid
stateDiagram-v2
    [*] --> draft: phone or office
    draft --> submitted: Send for approval
    submitted --> approved: PM
    submitted --> rejected: PM, with reason
    approved --> RFQ: purchase quantity
    approved --> Transfer: crusher quantity
    approved --> Issue: store quantity
    RFQ --> PO_to_approve: vendor chosen, with reason
    PO_to_approve --> PO: PM approves
    PO --> Receipt: A confirms, may be partial
    Receipt --> Bill: vendor bill
    Bill --> Payment: quantities and prices match, PM approves
```

## Routing, decided per line when the request is submitted

| Quantity | Rule |
|---|---|
| `qty_store` | Issue requests only: up to what the site store holds |
| `qty_crusher` | Up to what crusher yards hold |
| `qty_purchase` | The rest |

Routing only plans. It never issues stock or buys anything by itself.

## Hand-over points

| Event | Publisher | Consumer |
|---|---|---|
| Requisition approved, `qty_crusher` > 0 | B creates a draft internal `stock.picking` (crusher yard to site store, `cm_requisition_line_id` on the move) | A dispatches and receives it |
| Requisition approved, `qty_store` > 0 | B leaves the line at `qty_store` | A shows it as ready to issue |
| PO approved | Odoo creates the incoming `stock.picking` | A's Receive screen validates it. A partial receipt creates a backorder, so the PO balance stays open |
| Receipt validated | A | B's three-way match reads `purchase.order.line.qty_received` |
| Issue confirmed | A posts a `material` cost event with `product_id` and `quantity` | B's planned, purchased and issued report |

Damaged, short and over-receipt handling needs a business policy. Until one is set, the match simply compares billed with received.
