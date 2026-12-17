# Shared ERD — Developer A entities (P0, contract 1.0.0)
Source: Construction_PRD_v2/CONTRACT.md "Entities and boundaries". Entity names there are proposals; this maps each
to an Odoo core model first, a `cm.*` model only for gaps. **Done** = exists in repo today; others are the agreed
target for the phase shown. B publishes its entities (Requisition, PO, Bill, Payment, LedgerEntry, RABill, Attendance…)
in its own contract docs; they attach to the same Project / CostCode / Product / Store keys below.

| CONTRACT entity | Model | Status | Phase |
|---|---|---|---|
| Project | `project.project` | done | — |
| Site | `cm.location` root row (`parent_id = False`) | done; `site_type` site/crusher, `user_ids` assignment (P1) | done |
| CostCentre | `account.analytic.account` (project analytic; plant/fleet own accounts) | missing (account not installed) | P1 with B (M10) |
| WorkItem / BOQ | `cm.boq.item` | done | — |
| CostCode | `cm.cost.code` (code, name, project; analytic link when B's accounting needs it); `cm.boq.item.cost_code_id` | done | P1 (M01) |
| Material | `product.product` (+ `product.category` seeded from C16–17 catalog as config) | partial | P1 |
| Unit | `uom.uom` + `cm_base` Nepali units + `UNIT_ALIASES` | done | — |
| Recipe | `cm.recipe.line` (boq_item, product, qty per BOQ unit, uom, wastage %) — values configured, never sample | done | P1 (M01) |
| Store | `stock.warehouse` per site / crusher (`cm_location_id`, related `cm_project_id`) — `cm_store` | done | P1 (M05) |
| StockMovement | `stock.move` (+ `cm_client_uuid` unique, `cm_boq_item_id`, `cm_cost_code_id`, `cm_recipient`, `cm_needs_attention`) | done (no valuation, Q2) | P1 |
| Receipt | done move on the incoming `stock.picking` line of B's PO (+ `cm_vehicle`, `cm_challan`, `cm_condition`, `cm_note`, challan photo `ir.attachment`); balance = Odoo backorder | done vs mock PO | P1 |
| StockCount | Odoo physical inventory on `stock.quant` (`inventory_quantity`, `user_id`; applied by stock manager → adjustment move) | done | P1 |
| Transfer | two `stock.move`s via company transit location: dispatch (`cm_dest_warehouse_id`) → receive (`cm_dispatch_move_id`, unique) | done (foundation) | P1 foundation, P2 full |
| Machine | `maintenance.equipment` (+ ownership owned/hired/internal, cost centre, hourly rate) | partial | P2 (M06) |
| EquipmentLog | `cm.equipment.log` (machine, site, date, worked/idle h + reason, fuel, breakdown) — today partly `cm.site.log.equipment` | partial | P2 |
| RentalAgreement | `cm.rental.agreement` (vendor, basis hour/day/month/trip, wet/dry, min hours, dates, advance, document) | missing | P2 |
| CrusherProduction | `cm.crusher.production` (date, raw t, output per grade t, run/breakdown h, power/diesel, wear parts) → stock moves raw→grade | missing | P2 (M07) |
| CrusherDispatch | outgoing `stock.picking` from crusher warehouse (+ vehicle, weighbridge slip, photo) → destination transfer | missing | P2 |
| ComplianceRecord | `cm.compliance.record` (permit/licence/EIA/royalty, dates, fee, renewal) | missing | P4 (M11) |
| DocumentVersion | `ir.attachment` + `cm.document` version chain (or OCA `dms`, check first) | missing | P4 (M12) |
| Attachment | `ir.attachment` (photo upload contract docs/api/sync.md §3, §5) | done (site log) | P1 generalise |
| UserRole | `res.groups` in `cm_base` + project membership (followers) — docs/prd-v2/ROLES.md | partial | P1 |
| SyncOperation | `cm.sync.operation` | done (P0) | — |
| AuditEvent | `cm.audit.log` (hash-chained) | done | — |

```mermaid
erDiagram
  PROJECT ||--o{ SITE_LOCATION : has
  PROJECT ||--o{ BOQ_ITEM : has
  PROJECT ||--o{ STORE : "has (P1)"
  BOQ_ITEM }o--|| COST_CODE : "resolves (P1)"
  BOQ_ITEM ||--o{ RECIPE_LINE : "needs (P1)"
  RECIPE_LINE }o--|| PRODUCT : uses
  PRODUCT }o--|| UOM : "measured in"
  STORE ||--o{ STOCK_MOVE : "in/out (P1)"
  STOCK_MOVE }o--o| BOQ_ITEM : "issued to"
  STOCK_MOVE }o--o| COST_CODE : "charged to"
  RECEIPT ||--|{ STOCK_MOVE : creates
  RECEIPT }o--|| PURCHASE_ORDER : "against (B)"
  TRANSFER ||--|{ STOCK_MOVE : "dispatch + receive"
  STOCK_COUNT }o--|| STORE : counts
  MACHINE ||--o{ EQUIPMENT_LOG : "daily (P2)"
  MACHINE }o--o| RENTAL_AGREEMENT : "if hired (P2)"
  CRUSHER_PRODUCTION }o--|| STORE : "crusher store (P2)"
  CRUSHER_DISPATCH ||--|| TRANSFER : "creates (P2)"
  SYNC_OPERATION }o--|| USER : "applied for"
  AUDIT_LOG }o--|| USER : "who"
```

Invariants owned by A (tests required when built): one confirmed receipt/issue = exactly one stock move; drafts
never post; transfer never double-counts (source − then destination +, in-transit in between); no negative server
stock unless a documented policy allows it; dispatch reduces crusher stock and creates exactly one linked transfer;
equipment log charges the site of the log date once; fuel counted once (not when already in a wet-hire/hour rate).
Double-count guard: once stores issue (M05) exists, DPR `material` lines stay a consumption note and must not post cost.
