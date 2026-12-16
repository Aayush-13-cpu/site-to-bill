---
name: nepal-construction
description: Domain knowledge for Nepali construction contracting (DPR, BOQ, MB, RA/IPC bills, retention, advance recovery, VAT/TDS, variations, BS dates, local units, site roles). Use for any business logic, data model, report or test in this project.
---

# Nepal Construction Domain (Site-to-Bill)

Core idea: **one approved site entry is reused** for DPR, BOQ progress, measurement, bill, cost control and audit. Nobody types the same fact twice.

## Glossary
| Term | Meaning |
|---|---|
| DPR | Daily Progress Report: work done, labour, material, equipment, delays, photos for one day |
| BOQ | Bill of Quantities: contract items with code, description, unit, quantity, rate |
| MB | Measurement Book: dated, located measurements (nos × L × B × H) that justify quantities |
| RA bill / IPC | Running Account bill / Interim Payment Certificate: periodic bill with previous, current and cumulative quantities |
| Joint measurement | Contractor + consultant measure together; approval status matters |
| Variation / extra item | Work outside the contract BOQ; needs an instruction, quantity and photo trail before it can be claimed |
| SI / RFI / NCR | Site Instruction / Request for Information / Non-Conformance Report |
| Retention | % withheld from each bill, released later |
| Advance recovery | Mobilisation advance recovered as a % of each bill |
| TDS | Tax deducted at source (rate per IRD rules and contract type; configurable, never hardcoded) |
| VAT | 13% in Nepal. Odoo 19 has **no `l10n_np`** module: create VAT/TDS taxes and the chart of accounts in `cm_base` data or company setup; verify current IRD guidance |
| Munshi | Site clerk / supervisor who records attendance and site facts |
| Mistri / gang | Skilled worker / labour group under a gang leader; piece-rate or day-wage |
| Challan | Supplier delivery note; GRN = Goods Receipt Note |

## Roles (who records what — slides 14 and 18)
| Role | Records | Approves |
|---|---|---|
| Munshi / supervisor | Attendance, gangs, equipment opening status, material request | — |
| Storekeeper | Challan, GRN, issue, transfer, physical count | — |
| Site engineer | Work qty + location, inspection, photos, instructions; submits DPR | DPR |
| QS | Measurement, MB, bill quantities | MB, bill draft |
| PM / owner | — | Exceptions, bills, rates, advances, payments |

Head office keeps authority over rates, advances, deductions and final payment.

## Daily rhythm
Morning: attendance, equipment status, material request → During work: quantities, challans, inspections → Evening: close labour/equipment, material use, delay reason, engineer submits DPR → Weekly: measurement, store reconciliation, open issues → Monthly: MB + RA/IPC bill, supplier/subcontract statements, retention/advance/VAT/TDS file.

## Billing math (RA / IPC)
```
line.current_qty   = approved measured qty in period (never more than approved MB)
line.cumulative    = previous + current          (≤ BOQ qty unless approved variation)
gross              = Σ current_qty × rate
retention          = gross × retention%
advance_recovery   = gross × recovery%  (stop when advance fully recovered)
vat                = taxable base × 13%    (base per contract; confirm with QS)
tds                = configured rate on the configured base
net_payable        = gross − retention − advance_recovery − tds + vat
```
The order and base of deductions vary by contract. Keep them configurable per project and **test against a real contractor bill** to the paisa.

## Checks the system must run (from the deck)
- **DPR**: mandatory qty + location; duplicate or late entry; missing photo for flagged items; work on inactive BOQ item.
- **Billing**: billed ≤ approved measure; cumulative vs BOQ balance; duplicate measurement; unapproved extra work kept out of the normal BOQ.
- **Material (Phase 2)**: PO/GRN/invoice mismatch; duplicate challan/invoice no.; negative stock; actual vs BOQ theoretical allowance; unusual rate or wastage.
- **Labour/equipment (Phase 2)**: same worker on two sites one day; labour cost vs output; subcontract pay vs approved measure; fuel per equipment hour; idle hire cost.
- **Variation/quality (Phase 3)**: work done before variation approval; missing test for a controlled activity; superseded drawing in use; overdue RFI/NCR; claim lacking instruction/qty/photo.

## Dates
Store AD. Show **BS (Bikram Sambat) + AD** wherever a date is shown or printed. BS month lengths vary by year, so use a maintained lookup-table converter, never a formula. Test with known date pairs.

## Units
bag (cement), kg, quintal, ton, cft, m³, sq ft, sq m, rft / running metre, nos, LS (lump sum). Define in `cm_base` data. Odoo 19 has **no UoM categories**: each unit points to a reference unit via `relative_uom_id` + `relative_factor` (e.g. cft → m³ factor 0.0283168, sq ft → sq m 0.092903). Test the conversions.

## Never
- Never let a bill quantity come from anything but approved measurements.
- Never silently edit approved records; create a revision.
- Never hardcode tax rates; they are Odoo taxes configured per company.
- This product supports **internal** audit evidence only; it does not replace a statutory audit.
