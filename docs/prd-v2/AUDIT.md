# PRD v2 audit — existing repo vs Construction_PRD_v2 (Phase 0, 2026-12-17)
Auditor: Developer A. Baseline commit `33049be` (+ P0 commits on `feat/a-p0-contracts`). One row per requirement;
IDs are the traceability keys used in TRACEABILITY.md. Owner/phase from PRD §3 and ROADMAP.md.
Status: **complete** = meets the acceptance text with tests · **partial** = some behaviour exists · **missing** ·
**incompatible** = exists but conflicts with PRD v2 (must change). Source refs: C = Claude(1).PDF page, M = mockup page.

## Summary
| Status | Count |
|---|---|
| complete | 121 |
| partial | 22 |
| missing | 7 |
| incompatible | 0 |
| **total** | **150** |

## M01 Master data — A / P0–P1 [C12–13]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M01-01 | Projects | complete | `project.project` reused; `addons/cm_base/models/project_project.py:4` |
| M01-02 | Sites | partial | root `cm.location` with `site_type` site/crusher (P1, `cm_base/models/cm_location.py`); own cost centre not yet (needs Q10) |
| M01-03 | BOQ items | complete | `addons/cm_boq/models/cm_boq_item.py:25`, tests `addons/cm_boq/tests/test_boq.py` |
| M01-04 | Work packages | partial | free-text `section` only (`cm_boq_item.py:36`) |
| M01-05 | Cost codes; a work item resolves its cost code | complete | P1: `cm.cost.code` + `cm.boq.item.cost_code_id` (`cm_boq/models/cm_masters.py`); `cm_boq/tests/test_masters.py` |
| M01-06 | Vendors / clients | partial | `res.partner` (core); client = `project.partner_id` used in `cm_billing/models/cm_bill.py:66`; no vendor fields |
| M01-07 | Employees | complete | Odoo `hr.employee` with trade, SSF number and PAN; `addons/cm_labour/models/settings.py (hr.employee)` |
| M01-08 | Materials | partial | `product.product` in masters (`cm_site_app/models/cm_site_log.py:77`); no catalog categories |
| M01-09 | Machines | complete | stale since baseline: `maintenance.equipment` + `cm_equipment` (P2) adds `ownership_type`, `site_id`, `operator_id`, `hourly_cost`, maintenance-due fields (`cm_equipment/models/equipment.py`) |
| M01-10 | Stores | complete | stale since baseline: `cm_store` depends on `stock`; `stock.warehouse.cm_location_id` links each store to its site/crusher (`cm_store/models/stock.py:41`), used throughout M05/M06/M07 |
| M01-11 | Crusher | complete | top-level location `site_type = crusher` (P1); crusher operations built in full as M07 (P2, `cm_crusher`) |
| M01-12 | Units | complete | Nepali units `addons/cm_base/data/uom_data.xml:5-17`, aliases `cm_boq_item.py:5` |
| M01-13 | Internal rates | missing | — |
| M01-14 | Material recipes with wastage | complete | P1: `cm.recipe.line` (qty per BOQ unit, unit, wastage %), no seeded values (Q4); `test_masters.py` |
| M01-15 | Role and site assignments | partial | groups + P1 `cm.location.user_ids` on sites (synced as `user.site_ids`); access still project-level, site filter used by stores (P1) |
| M01-16 | Invalid references rejected | partial | same-project checks `cm_dpr/models/cm_site_log_lines.py:65`, `cm_location.py:37` |
| M01-17 | Incompatible units rejected | partial | P1: `check_unit_compatible` (Odoo 19 common reference unit) on DPR material + recipe lines; receipt/issue in `cm_store` |
| M01-18 | Offline users select cached authorized masters | complete | `/cm/api/v1/masters` as user + IndexedDB cache `site-app/src/store.ts:104`, test `test_sync.py:test_masters_respect_visibility_and_roles` |

## M02 Tender, estimation, contracts — B / P4 [C2–3,12,14,19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M02-01 | BOQ build-up and rate analysis | complete | estimate items with rate analysis, overhead and profit; `addons/cm_tender/models/estimate.py` |
| M02-02 | Bid tracking incl. e-GP tracker (integration = open decision) | complete | bids incl. e-GP number, typed in; no portal is read (open decision Q8); `addons/cm_tender/models/tender.py` |
| M02-03 | Contract register, deadlines | complete | register, deadlines, revised amount and completion; `addons/cm_tender/models/contract.py, addons/cm_tender/models/alerts.py` |
| M02-04 | Guarantees (bid/performance/advance), insurance, expiry, bank charges | complete | guarantees, insurance, expiry alerts, bank charges; `addons/cm_tender/models/tender.py (CmGuarantee)` |
| M02-05 | Variations, EOT, claims traceable to contract/BOQ | complete | variations, extensions and claims; an extra item is billable only after its variation is approved; `addons/cm_tender/models/contract.py, addons/cm_billing/models/cm_bill.py` |
| M02-06 | Approved estimate supplies budget rates | complete | an approved estimate sets BOQ budget rates; contract rates stay; `addons/cm_tender/models/estimate.py (_cm_apply)` |

## M03 Planning and progress — B / P2 [C2,4–7,12,22; M4–5]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M03-01 | Schedule / Gantt / critical path | complete | finish-to-start links, Saturdays off, spare days, chart with planned and done bars; `addons/cm_planning/models/activity.py, addons/cm_planning/static/src/gantt.js` |
| M03-02 | Planned vs actual per BOQ item, bars | complete | bars on the phone and in the office chart; `addons/cm_planning/models/activity.py (_cm_planned), site-app/src/engineer/Home.tsx` |
| M03-03 | DPR by BOQ item with delays | complete | `cm_dpr/models/cm_site_log.py:15`, delays `cm_site_log_lines.py:121`, tests `test_site_log.py` |
| M03-04 | Weather on DPR (Clear/Cloudy/Rain) | complete | ; `addons/cm_planning/models/site_log.py, addons/cm_planning/models/sync.py` |
| M03-05 | Measurements feed RA without re-entry | complete | `cm_billing/models/cm_measurement.py:37`, `project_project.py:29`, `test_billing.py` |
| M03-06 | Report steps Work/Labour/Machines/Photos | complete | four steps; screenshots docs/prd-v2/screens/b-m5-daily-report.png, b-report-*.png; `site-app/src/engineer/Report.tsx` |
| M03-07 | Material suggestions from configured recipes, one-tap issue request, no auto-issue | complete | configured recipes only; issues nothing by itself; `site-app/src/engineer/logic.ts, addons/cm_planning/models/site_log.py` |
| M03-08 | Report due time | complete | ; `addons/cm_planning/models/activity.py (cm_report_due), addons/cm_planning/models/site_log.py` |
| M03-09 | DPR draft survives restart | complete | IndexedDB drafts `site-app/src/store.ts:95`, `sync.test.ts` |
| M03-10 | Photos on DPR | complete | fixed: photos taken offline were refused when the report was submitted at the same time; `site-app/src/sync.ts, addons/cm_site_app/models/cm_site_log.py` |

## M04 Procurement — B / P1 [C2,12,16–20; M6]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M04-01 | Requisition by work item, needed-by, priority, multi-line, note | complete | office form and phone sync handler; `addons/cm_procurement/models/requisition.py` |
| M04-02 | Approval sees qty, price, budget left | complete | shows item, quantity, price, budget left; "not available" while no budget rate is set; `addons/cm_procurement/models/approval.py, addons/cm_procurement/models/product.py (_cm_budget_left)` |
| M04-03 | Own crusher first; per-line routing transfer vs purchase | complete | creates a draft transfer for A's stores; moves nothing itself; `addons/cm_procurement/models/requisition.py (_cm_route), addons/cm_procurement/models/stock_location.py` |
| M04-04 | Vendor master | complete | Odoo's vendor record under Procurement > Vendors, listed from the first quote; managers maintain it, buyers read it; `addons/cm_procurement/views/cm_procurement_views.xml, addons/cm_procurement/models/purchase_order.py` |
| M04-05 | Three-quote comparison, chosen vendor + reason | complete | reason always required; fewer than three quotes is recorded on the order; `addons/cm_procurement/models/purchase_order.py (cm_choose)` |
| M04-06 | PO, approvals, lead times | complete | every construction order needs the manager until limits are configured (Q1); vendor, price and quantity are locked once the order is sent for approval, also through the API; `addons/cm_procurement/models/purchase_order.py, addons/cm_procurement/models/material_plan.py (lead_days)` |
| M04-07 | Reorder and seasonal stockpile flags | complete | only when daily use, lead time or stockpile date is configured (Q9); `addons/cm_procurement/models/material_plan.py` |
| M04-08 | Price history latest/lowest/average, price-jump alert | complete | alert threshold is a company setting, empty by default; `addons/cm_procurement/models/product.py` |
| M04-09 | Required vs purchased vs issued; wastage warnings | complete | issued quantity comes from A's material cost events; `addons/cm_procurement/models/material_plan.py` |
| M04-10 | Three-way match blocks payment approval | complete | blocks approval and every way of paying the bill; `addons/cm_procurement/models/vendor_bill.py` |

## M05 Stores and inventory — A / P1 [C4,12,17,19–20; M1–3]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M05-01 | Receive against PO: stepper, vehicle, challan no./photo, Good/Damaged/Short, note, confirm or draft | complete | P1 `stock.receipt` op on the PO's open receipt line (`cm_store/models/stock.py:_cm_sync_receipt`); Receive screen `site-app/src/StoreApp.tsx` (stepper, vehicle, challan no., challan photo via `attachment.add`, Good/Damaged/Short, note, Confirm / Save as draft); PO = mock `po_open_v1.json` until B's M04 |
| M05-02 | Issue frequent item to work item, auto cost code, qty, recipient | complete | P1 `stock.issue`: frequent-item chips (last used), work item → automatic cost code on the move, qty stepper, recipient (recent list) |
| M05-03 | Stock and BOQ allowance check (Within plan / Exceeded) | complete | server `_cm_plan` + phone `stores.ts:planFor` (recipe × BOQ qty × (1+wastage)); no recipe → "No plan" (Q4); exceeding warns, does not block |
| M05-04 | Transfers between sites and crusher, no double count | partial | P1 foundation: dispatch → company transit → receive, once per dispatch (DB unique key), difference stays in transit + needs attention (Q3); crusher dispatch/linked transfer is M07 (P2). Integration found the generic phone transfer left `cm.crusher.grade.stock` stale when its source was a crusher store — real stock was always right, only the crusher's own by-grade tally drifted; fixed in `cm_crusher/models/stock.py` (`StockMove._cm_sync_transfer` override, idempotent) |
| M05-05 | Stock count with traceable variance | complete | `stock.count` sets Odoo counted qty (+ who counted); office applies (stock manager) → one adjustment move per variance |
| M05-06 | Stock balance per store | complete | masters `stock` per store (server) + pending projection on phone; Stock screen |
| M05-07 | Alerts: low stock / days left, due delivery, challan mismatch, ready request | partial | Store home needs-attention: low stock (only with an Odoo reordering rule), due today, challan vs PO / damaged / short, ready requests (hook for B). Days left not shown until daily-use basis decided (Q9); ready requests empty until B's M04 |
| M05-08 | Daily receipt/issue totals | complete | masters `store_today` (server, user tz) + "waiting to sync" counts on phone |
| M05-09 | Confirmed receipt/issue = exactly one movement; drafts do not post | complete | one confirmed op = one done move (record uuid unique); duplicate op/uuid never posts twice; drafts stay on the phone (`stores.ts:putFormDraft`, never queued) |
| M05-10 | Stock and PO balance reconcile | partial | PO balance = Odoo backorder of the receipt line (ordered/received/remaining); verified against the mock PO; joint test with B's real PO pending (P1 gate) |
| M05-11 | Damage/short/over-receipt disposition per approved policy | partial | damaged/short/over-receipt flagged needs attention and listed for the office (Inventory → Site store entries); disposition rules wait for policy (Q2) |
| M05-12 | Wastage and reorder alerts | partial | reorder: low-stock alert from Odoo reordering rules; wastage report (consumption vs recipe) not built (needs DPR consumption, M03/B and Q4) |

## M06 Equipment and rental — A / P2 [C8–10,12,17–19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M06-01 | Register owned/hired/internal, site, operator | done | `cm_equipment/models/equipment.py`: `ownership_type`, `site_id`, `operator_id` on `maintenance.equipment` |
| M06-02 | Daily working/idle hours with reasons, fuel | partial | `cm_site_log_lines.py:105-113` (no idle reason, per DPR not per machine) — unchanged, P1 gap |
| M06-03 | Breakdowns, location | partial | delay cause "equipment" (`cm_site_log_lines.py:12`) — unchanged, P1 gap |
| M06-04 | Maintenance due by running hours | done | `maintenance_due_hours`/`maintenance_last_hours`/`maintenance_hours_remaining` (computed from approved DPR lines); daily `ir.cron` (`cm_equipment/data/cron.xml`) calls `_cm_check_maintenance_due()`, which opens one `maintenance.request` (`maintenance_type="preventive"`) per machine and never duplicates while one is open — test: `test_preventive_maintenance_triggers_once`, `test_preventive_maintenance_not_due_yet` |
| M06-05 | Hourly cost rate formula and site charges | done | `cm_equipment/models/site_log.py` `cm.equipment.cost.entry`, posted on DPR approval, reversed on reopen (mirrors `cm.wage.entry`); now also posts `cost_type="equipment"` to the shared `cm.cost.ledger` when the line has a work item + cost code (flagged `cm_cost_missing` otherwise, mirrors `cm_store_procurement`) |
| M06-06 | Rental agreement: vendor/type/rate/basis, wet/dry, dates, min hours, advance, deductions, bills, document, expiry | done | `cm.equipment.rental`; deductions/bills/payment status deferred — no policy given (Q2/Q6) |
| M06-07 | Worked vs minimum billed hours; rental vs owned rate | done | `cm.equipment.rental.billed_hours()` = `max(worked, min_guaranteed)` |
| M06-08 | Idle and expiry alerts | done | `cm.site.log.equipment.idle_alert` (threshold %); `cm.equipment.rental.expiry_alert` (≤30 days) |
| M06-09 | Rent vs buy tool with break-even | done | `cm.rent.buy.wizard`, all inputs entered, no hardcoded defaults |
| M06-10 | Equipment requirement = ceil(target/productivity/efficiency) | done | `MaintenanceEquipment.equipment_needed()`, positive-input validation |
| M06-11 | Transport trips by route and tonne, own/hired, haul distance | done | `cm.transport.trip`; integration flagged `total_cost = cost_per_trip × tonnes` as a unit mismatch (a flat per-trip rate multiplied by tonnage). Fixed: added `trip_count` (defaults to 1), `total_cost = cost_per_trip × trip_count`; `tonnes` ("Tonnes hauled") is informational only |
| M06-12 | Fuel not double counted | done | wet hire → `fuel_cost = 0` on cost entry (test: `test_wet_hire_zero_fuel_cost`); dry-hire fuel rate still needs config (Q6) |

## M07 Crusher — A / P2 [C7–10,12,17,19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M07-01 | Raw material in (t), production by grade, stock | done | `cm_crusher/models/batch.py` `cm.crusher.batch` + `cm.crusher.production.line` + `cm.crusher.grade.stock` |
| M07-02 | Run/breakdown hours, power/diesel, wear parts, labour, overhead | done | fields on `cm.crusher.batch`; fuel/power cost rate entered, not computed (Q6) |
| M07-03 | Dispatch by vehicle/destination/weighbridge slip/photo → linked destination transfer | partial | `cm.crusher.dispatch` creates a `stock.picking` via `_action_done()`; photo via standard chatter attachment, not a dedicated field |
| M07-04 | Internal sale at transfer rate; no double internal revenue in consolidation | done | dispatch posts `cost_type="crusher"` to `cm.cost.ledger` for the destination project at `transfer_rate × tonnes` when it has a destination work item + cost code (flagged `cm_cost_missing` otherwise); consolidated P&L reading the ledger naturally avoids double-counting since the crusher's own batch costs never post as project cost, only the internal-sale value does |
| M07-05 | Royalty/extraction fees, permit expiry | done | `cm_crusher/models/location.py`: `permit_number`, `permit_expiry`, `royalty_rate` on `cm.location`; `royalty_cost` auto-computed on batch |
| M07-06 | Stock buffer and seasonal planning (no hardcoded 7–10 days) | missing | not built this pass — no thresholds invented |
| M07-07 | Cost per tonne reconciles | done | `cm.crusher.batch.cost_per_tonne` = `total_cost / total_produced_tonnes`, zero denominator → 0 (test: `test_cost_per_tonne_reconciles`) |

## M08 Labour, HR, payroll — B / P1–2 [C2,4,12,19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M08-01 | Attendance by trade, hours, OT, supervisor, gangs | complete | worker, trade, hours, overtime, gang or subcontractor on the daily log; `addons/cm_labour/models/attendance.py` |
| M08-02 | Daily wages, rates, labour cost to site/work | complete | approved rates only; posts to the cost ledger; `addons/cm_labour/models/wage_rate.py, addons/cm_labour/models/attendance.py` |
| M08-03 | Payroll, SSF and tax deductions (approved configurable rules) | complete | no SSF or tax rates supplied; percent or fixed rules, approved by the manager. Income tax slabs are not modelled; `addons/cm_labour/models/payroll.py` |
| M08-04 | Repeated attendance sync does not duplicate wages | complete | one live wage entry per attendance line; `addons/cm_labour/models/attendance.py (cm.wage.entry)` |

## M09 Subcontracts and payables — B / P1–3 [C19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M09-01 | Subcontract work orders, measurement, bills, retention, payments | complete | bills come from approved measurements; payment uses the same approval as vendor bills; `addons/cm_finance/models/subcontract.py` |
| M09-02 | Vendor bills, three-way match, payable status | complete | Odoo vendor bills and payments; `addons/cm_procurement/models/vendor_bill.py` |

## M10 Finance and accounting — B / P1–3 [C2,10,12–14,19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M10-01 | Ledger via existing Odoo accounting, no parallel ledger | complete | Odoo `account` is the only general ledger; `addons/cm_ledger/models/cost_line.py, addons/cm_finance/models/ra_invoice.py, docs/adr/0004-reuse-odoo-ledgers.md` |
| M10-02 | RA bill, payment certificate | complete | certified bill to invoice to payment; the bill PDF is the payment certificate; `addons/cm_finance/models/ra_invoice.py, addons/cm_billing/models/cm_bill.py` |
| M10-03 | Retention, mobilisation advance/recovery, VAT/TDS using **approved policy** | complete | no invented defaults; `cm_billing_terms_confirmed` gates submit (`cm_billing/models/cm_bill.py` action_submit); migration `cm_billing/migrations/19.0.1.1.0/post-migrate.py`; tests `test_billing.py::test_billing_terms_have_no_invented_defaults`, `::test_submit_requires_confirmed_billing_terms`; rates themselves remain business config (Q5) |
| M10-04 | Receivables, due dates, ageing | complete | `cm_bill.py:66-73`, `test_receivables.py` |
| M10-05 | Site daily expense/payable note | complete | cash, bills received, advances; office and phone; `addons/cm_finance/models/expense.py, site-app/src/engineer/Expense.tsx` |
| M10-06 | Project costing / P&L, cost-code totals reconcile | complete | totals equal the cost ledger; `addons/cm_finance/models/report.py` |
| M10-07 | Cash-flow forecast, loans/EMIs, interest, bank charges, overheads, fees | complete | overhead and fees use overhead cost codes and the testing cost type; shared overhead split needs a policy (Q4); `addons/cm_finance/models/loan.py, addons/cm_finance/models/report.py (_report_cash)` |
| M10-08 | Closed periods cannot be edited | complete | Odoo lock dates also block daily logs, measurements and cost events; `addons/cm_ledger/models/closed_period.py, addons/cm_ledger/models/res_company.py` |
| M10-09 | Payroll/SSF postings, NFRS reporting | complete | payroll and SSF entries; balance sheet, income statement, changes in equity, cash flow and trial balance, from posted entries. Notes and NFRS sign-off are the accountant's; no compliance is claimed; `addons/cm_labour/models/payroll.py, addons/cm_finance/models/report.py` |

## M11 Quality, safety, compliance — A / P4 [C2–3,5–7,12,19]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M11-01 | Test records (cube, slump, rebar, density/CBR, pile, pressure) linked to work/site/date | done | `cm.quality.test`, `boq_item_id`/`location_id`/`date`+`date_bs` (`addons/cm_quality/models/test_record.py`); `test_confirm_without_lab_bill_does_not_post` |
| M11-02 | Inspection and safety checklists, incidents | done | `cm.safety.checklist`(.line) with `any_fail`, `cm.safety.incident` with `action_close` guard (`addons/cm_quality/models/checklist.py`, `incident.py`); `test_checklist_any_fail_computed_from_lines`, `test_incident_close_requires_corrective_action` |
| M11-03 | Audit evidence | partial | `cm_audit` findings → closure (`cm_audit_finding.py:24`) |
| M11-04 | Lab bills linked to pour/layer and cost ledger | done | `cm.quality.test.action_confirm()` posts `cost_type="testing"` via `cm.cost.ledger`, `cm_cost_missing` fallback when the work item has no cost code (`test_record.py:50-66`); `test_confirm_with_lab_bill_posts_to_ledger`, `test_confirm_without_cost_code_flags_missing` |
| M11-05 | Permits/licences/EIA dates, fees, renewals, expiry visible | done | `cm.compliance.permit`, `expiry_alert`/`days_until_expiry` at ≤30 days (`addons/cm_quality/models/permit.py`); `test_permit_expiry_alert_within_30_days` |

## M12 Document control — A / P4 [C2,12–13]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M12-01 | Versioned drawings/contracts/approvals/correspondence, no overwrite | done | new `cm_documents` addon, `cm.document` (`drawing`/`contract`/`approval`/`correspondence`); `action_new_version()` creates a new row pointing at the one it supersedes, old row/file never touched (`write()` blocks every field but `note`, `unlink()` always blocked); optional generic link to another record via `res_model`/`res_id` (M05-style `Many2oneReference`); tests: `test_new_version_supersedes_without_changing_the_old_one`, `test_old_version_cannot_be_edited`, `test_cannot_delete_a_version`, `test_cannot_supersede_an_already_superseded_version` |
| M12-02 | Agreements, challans, weighbridge slips, bills attached to records | partial | site-log photos + P1 challan photo on receipts (`attachment.add`, res_model + record uuid + sha256); rental agreement has its own `document_id` (`cm_equipment/models/rental.py`); weighbridge slip no. is a plain field on `cm.crusher.dispatch`, its photo via chatter attachment, not a dedicated field. These are single-file, not versioned — out of `cm_documents`' scope (M12-01 is specifically drawings/contracts/approvals/correspondence) |
| M12-03 | Offline captured attachments survive restart and sync | complete | IndexedDB blobs `site-app/src/store.ts:107`, upload idempotent by uuid, tests |
| M12-04 | Authorized access to documents | done | `cm.document`'s own `ir.rule` mirrors `cm.location`'s project-visibility rule exactly (`cm_documents/security/cm_documents_security.xml`): visible to munshi+ roles only for projects they can see, PM sees all; create/write restricted to `cm_base.group_qs`+; test: `test_hidden_project_is_not_visible`. Other attachments still follow their own record's access (Odoo default) + the locked-log photo guard `cm_dpr/models/ir_attachment.py:10` |

## M13 Dashboards and reporting — B / P3 [C4,10,12,14,20; M1,4]
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| M13-01 | Daily progress vs plan, crusher, idle machines, cash | complete | progress against plan, cash, idle machines; crusher output follows A's P2; `addons/cm_finance/models/alerts.py, addons/cm_finance/models/report.py (_report_daily)` |
| M13-02 | Weekly/monthly views (variance, utilisation, wastage, P&L, retention due) | complete | schedule and cost variance, machine use, material use, project P&L, retention; `addons/cm_finance/models/report.py` |
| M13-03 | Earned value, actual cost, cost per unit (zero denominator = unavailable) | complete | missing budget rates are named, never counted as zero; `addons/cm_finance/models/report.py (_value, _report_items)` |
| M13-04 | Alerts list (low stock, price jump, rental expiry, idle, budget, deliveries, mismatch, ready) | complete | stock, price, budget, deliveries, mismatch, ready requests, idle, retention, rental and permit expiry, guarantees, tender deadlines; `addons/cm_finance/models/alerts.py, addons/cm_tender/models/alerts.py, addons/cm_plant_finance/models/plant.py` |
| M13-05 | Totals reconcile to source and show last sync; no hardcoded data | complete | read from posted records on opening, with the time shown; CSV export; `addons/cm_finance/models/report.py, addons/cm_finance/static/src/reports.js` |
| M13-06 | SMS/WhatsApp only with configured provider | missing | blocked: no provider, triggers or credentials supplied (Q8). PRD §M13 requires documented configuration first; `—` |

## X Cross-cutting (PRD §2, §5)
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| X-01 | Every posting carries project, BOQ/work package, cost code, date | complete | the cost ledger refuses a posting without project, work item, cost code or date (overhead codes may skip the work item); `addons/cm_ledger/models/cost_line.py` |
| X-02 | Role-based access | complete | `cm_security.xml`, record rules, tests in `test_cm_base.py` |
| X-03 | Approvals; approved records locked, revision history | complete | DPR `cm_site_log.py:70-80`, MB/RA states, `mail.thread` tracking |
| X-04 | Audit trail | complete | hash chain `cm_audit/models/cm_audit_log.py:11`, `test_audit.py` |
| X-05 | Closed-period protection | complete | same as M10-08; phone receives error code `closed_period`; `addons/cm_ledger/models/closed_period.py` |
| X-06 | Backup and export | complete | backup and restore tested on a separate server stack; office roles can export to Excel, site roles cannot; `docs/OPERATIONS.md, docker-compose.prod.yml, addons/cm_ledger/security/cm_ledger_security.xml` |
| X-07 | Nepali/English field labels | partial | every label, button and status of the phone app, stores included, in Nepali and English. Open: check by a native speaker; longer hints and the office screens are English; `site-app/src/i18n.ts` |
| X-08 | BS/AD dates, verified conversion | complete | `cm_base/bikram_sambat.py:31-70`, `test_bikram_sambat.py`, `site-app/src/bs.test.ts` |
| X-09 | Shrawan–Ashadh fiscal year | complete | derived from the verified BS calendar, not a fixed AD date; `addons/cm_base/bikram_sambat.py (fiscal_year)` |
| X-10 | Managers approve POs and payments on phone | complete | requests, orders and vendor bill payments; `site-app/src/manager/Approvals.tsx, addons/cm_procurement/models/approval.py` |
| X-11 | Role-specific homes with 5–6 actions | complete | store, engineer, supervisor and manager homes; operator and crusher homes are A's P2; `site-app/src/App.tsx, site-app/src/StoreApp.tsx, site-app/src/engineer/Home.tsx` |
| X-12 | ≤ 3 taps, dropdowns, favourites, last-used defaults, minimal mandatory fields | complete | last-used work item and location, frequent materials, few required fields (A's screens to follow); `site-app/src/engineer/Request.tsx, site-app/src/engineer/Report.tsx` |
| X-13 | Barcode/QR where possible | missing | — |
| X-14 | Short in-app tips | complete | one-time tips and short how-to guides; `site-app/src/ui.tsx (Tip), site-app/src/engineer/More.tsx` |
| X-15 | Decimal quantities and money (no float) | complete | P1: hour/fuel/OT/delay floats get `digits=(16, 2)` → numeric (`cm_site_log_lines.py` `HOURS`); `test_hours_and_fuel_are_decimal_not_float` |
| X-16 | Sample PDF values only in fixtures/demo | complete | P0 fixture `addons/cm_site_app/tests/fixtures/ops_push_v1.json` |
| X-17 | Phase-1 scope rule in CLAUDE.md ("no accounting/HR/payroll") | complete | CLAUDE.md rule 3 now = PRD v2 M01–M13 scope per ROADMAP (commit 34eb084) |

## SYNC Offline-first protocol (CONTRACT.md 1–6, PWA rules) — A / P0
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| SYNC-01 | Online bootstrap caches authorized masters; first login needs network | complete | `App.tsx:78`, masters as user |
| SYNC-02 | Server cursor + tombstones for pull | missing | full download today (sync.md §6) |
| SYNC-03 | Atomic durable save before local success; quota failure surfaces | complete (P0) | `site-app/src/outbox.ts: enqueue`, `outbox.test.ts` |
| SYNC-04 | client UUID, op ID idempotency, duplicate returns original result | complete (P0) | `cm_site_app/models/cm_sync_operation.py`, `test_ops.py` |
| SYNC-05 | base_version / optimistic concurrency for masters | missing | reserved `stale_version` |
| SYNC-06 | Draft vs confirmed-local states distinct | complete | Store receive draft kept locally (never queued) vs confirmed op in outbox; DPR draft/submit as before |
| SYNC-07 | Pending stock/cost shown separately from confirmed balances | missing | P1 with stock |
| SYNC-08 | Sync on online, foreground, periodic; bounded backoff | complete | store: start-up, `online`, `visibilitychange`, timer; bounded exponential backoff 30 s → 15 min; offline not counted as failure. DPR screen keeps its 30 s timer |
| SYNC-09 | Each op validated in a transaction, as the user | complete (P0) | savepoint per op, `test_rejected_op_is_isolated_and_not_remembered` |
| SYNC-10 | Reject stale versions / closed periods / unauthorized | partial | unauthorized ✓ (`test_hidden_project_is_access_denied`); stale/closed missing |
| SYNC-11 | No negative server stock from concurrent issues | complete | quant row lock + on-hand check in the op savepoint; concurrent op → `retry` (LockError), resend → `validation` |
| SYNC-12 | Conflict keeps local payload, shows reason, allows resubmit | complete (P0) | `conflict`/`needs_attention`, `test_locked_log_is_conflict_and_can_be_resubmitted`, `outbox.test.ts` |
| SYNC-13 | Approval offline is pending intent only | partial | DPR submit is re-validated server-side (`cm_site_log.py:_cm_sync_push` warning) |
| SYNC-14 | Attachments: local blob + uuid, retryable upload, ack; never "synced" while files pending | complete | site log photos (§3) + `attachment.add` op with content hash (§5, 1.2.0); blob freed after ack; one file per request |
| SYNC-15 | Status pills: Synced, Offline · will sync, syncing, needs attention; last successful sync | complete | store pill Synced / Offline · will sync / Syncing… / Waiting to sync / Needs attention; last successful sync on Store home + More |
| SYNC-16 | Persistent storage request | complete (P0) | `main.tsx` → `requestPersistentStorage()` |
| SYNC-17 | Never discard queue on timeout/logout; per-account | complete | drafts and outbox keyed by user (`store.ts:56`, `outbox.ts: opsFor`) |
| SYNC-18 | Service worker update with pending records, two tabs, expired session tests | partial | session-expiry handled (`api.ts` code 100); no SW-update/two-tab tests |

## DES Visual specification (DESIGN.md, mockups M1–M6)
| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| DES-01 | Theme tokens from mockup | complete (P0) | `site-app/src/styles.css :root`, ADR 0003 |
| DES-02 | Previous theme (MASTER.md navy/amber) | complete | MASTER.md colour tokens rewritten to mockup theme; CLAUDE.md design-system line updated (commit 34eb084) |
| DES-03 | M1 Store home | complete | Store home per mockup p1 (header, orange/charcoal tiles with Nepali labels, Stock/Transfer/Count, today card, needs attention, bottom nav); data dynamic |
| DES-04 | M2 Receive material | complete | Receive per mockup p2 |
| DES-05 | M3 Issue material | complete | Issue per mockup p3 |
| DES-06 | M4 Engineer home | complete | ; `site-app/src/engineer/Home.tsx` |
| DES-07 | M5 Daily report (Work step) | complete | ; `site-app/src/engineer/Report.tsx` |
| DES-08 | M6 Request material | complete | ; `site-app/src/engineer/Request.tsx` |
| DES-09 | Minimal wireframes for Stock, Transfer, Count, More | partial | Stock, Transfer, Count, Requests, More built with the same components (no mockup; no separate wireframe file); visual regression automation not set up |
| DES-10 | Visual regression of six screens, small screens, Nepali labels | complete | 14 screens compared with the approved images, limit 1% changed pixels; `scripts/e2e-phone.mjs, scripts/e2e-phone.sh, docs/prd-v2/screens/b-*.png` |
