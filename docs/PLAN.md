# Execution Plan: Site-to-Bill on Odoo

**Source**: Construction_Site_to_Bill_Pitch_Nepal (Aug 2026 concept deck)
**Upstream**: https://github.com/odoo/odoo.git (Community, LGPL-3), run unchanged; our code lives in `cm_` addons
**Complexity**: Large, delivered in 4 phases. Only Phase 1 is committed; later phases start only after pilot evidence.
**Status**: DRAFT. Waiting for confirmation.

---

## 1. Requirements restated

Build a construction management product for Nepali contractors in which **one site entry feeds DPR, BOQ progress, cost control and billing**.

| Must have (pilot) | Later (after pilot proves value) | Out of scope |
|---|---|---|
| Offline mobile daily site log (work qty, labour, material, equipment, delay, photos) | Material/store reconciliation vs BOQ | Full accounting, HR, payroll |
| BOQ import from the contractor's Excel | Labour gangs, piece rate, subcontract pay | Statutory audit |
| Measurement Book (MB) from approved site work | Equipment hours, fuel, idle cost | Custom per-client forks |
| RA / IPC bill: previous / current / cumulative, retention, advance, VAT/TDS | Variation, RFI, NCR, tests, drawings | Forking odoo/odoo |
| DPR PDF + print-ready MB/bill for signature and stamp | Internal audit findings to closure | |
| Roles: munshi, storekeeper, site engineer, QS, PM/owner | Exception dashboard, portfolio view | |
| BS + AD dates, Nepali units | Consultant/client approval portal | |

**Pilot success measures** (slide 20): same-day DPR rate, time to prepare reports and bills, count of missing photos/quantities/approvals, visibility of material and delay variance.

---

## 2. Key decisions (owner to confirm)

| # | Decision | Recommendation | Why |
|---|---|---|---|
| D1 | Odoo branch | **`19.0`** (chosen). Do not track `master` | 18.0 leaves support when 21.0 ships (~late 2027, inside year one); 20.0 is weeks old with thin OCA coverage. OCA `web`, `server-ux`, `reporting-engine`, `dms` all have 19.0 branches (checked 2026-11-16) |
| D2 | Community or Enterprise | **Community** (that is what odoo/odoo is) + OCA | Enterprise-only apps (Documents, Quality, Approvals, Studio) are replaced by OCA or by small `cm_` models |
| D3 | How we use odoo/odoo | Unchanged dependency: shallow clone or official Docker image of the same branch; our `addons/` on `addons_path` | No merge pain on Odoo security updates |
| D4 | Site app technology | React + TS + Vite PWA, served by an Odoo addon | Odoo's web client is not offline-first. Same origin avoids CORS and auth complexity |
| D5 | Dev and hosting | Docker Compose (Odoo + Postgres) for dev; one DB per customer in production (`dbfilter`) | Simple tenancy and simple backups |
| D6 | Licensing | `cm_` addons LGPL-3 (or proprietary; LGPL allows it for separate addons). Check each OCA module's licence; AGPL ones carry obligations for SaaS | Avoid surprises at commercial launch |

Record each decision as an ADR in `docs/adr/` (skill: `ecc:architecture-decision-records`).

---

## 3. What Odoo already gives us (reuse map)

| Slide need | Odoo core / OCA | Custom work left |
|---|---|---|
| Projects, sites | `project` | Site locations (Block / Floor / Chainage) |
| Central store → many sites, GRN, transfers, stock count | `stock` (one warehouse per site + central) | BOQ allowance vs consumption report |
| Material request, quotation compare, PO | `purchase`, `purchase_requisition` | Link to BOQ item / project |
| PO / GRN / invoice three-way match | `purchase` + `account` bill control | Exception list only |
| VAT 13%, TDS | `account` taxes (no `l10n_np` in 19.0, so define taxes ourselves) | Retention and advance recovery on RA bill |
| Units (bag, cft, rft, m³, sq ft) | `uom` (19.0: no categories; units chain via `relative_uom_id`) | — |
| Audit trail (who changed what) | `mail.thread` + `tracking=True` | Lock-after-approve rule |
| Photos and attachments | `ir.attachment` | Photo-required check |
| Equipment breakdown | `maintenance` | Hours, fuel, idle model |
| Approvals | `state` + `action_*` methods with role-group checks on each `cm_` model (OCA `base_tier_validation` is **not** on 19.0 yet; add it later only if multi-level tiers are needed) | Approve/reject buttons per role |
| Mobile-friendly backend | OCA `web_responsive` (19.0 ✓) | — |
| Excel export | OCA `report_xlsx` (19.0 ✓) | MB / bill worksheets |
| Consultant / client access | `portal` | Read/approve views |

Verify every core module and OCA module exists for the pinned branch before relying on it (`ecc:search-first`, `ecc:documentation-lookup`).

---

## 4. Repository layout

```
odoo/             odoo/odoo at the pinned branch (git-ignored or Docker image; never edited)
addons/
  cm_base/        Phase 1  site locations, Nepali UoMs, BS date widget, security groups (5 roles), menus
  cm_boq/         Phase 1  BOQ import (xlsx), BOQ items, measurement (MB), RA/IPC bill + QWeb/XLSX prints
  cm_dpr/         Phase 1  daily site log + lines, approval flow, DPR PDF, sync API controllers
  cm_site_app/    Phase 1  serves the built PWA (static) at /site; no models
  cm_material/    Phase 2  BOQ-allowance vs actual, wastage, inter-site transfer register
  cm_labour/      Phase 2  muster, gang/mistri, piece rate, subcontract measure and pay, advances
  cm_equipment/   Phase 2  opening/closing hours, fuel, idle and hire cost
  cm_dashboard/   Phase 2  exception dashboard (OWL), weekly PDF pack
  cm_variation/   Phase 3  site instruction, RFI, variation and claim, NCR, tests, drawing register
  cm_audit/       Phase 3  check runs, findings → owner → due date → closure
oca/              OCA repos needed (git submodules at the same branch)
site-app/         Phase 1  React PWA source (build output copied to cm_site_app/static/app)
docs/             PLAN.md, SKILLS.md, adr/, api/sync.md, research/
design-system/    site-to-bill/MASTER.md
```

Rule: a new addon only when a phase needs it. Do not create empty Phase 2/3 shells early.

---

## 5. Phase 0: Foundations (week 0–1)

| Step | Output | Skills |
|---|---|---|
| 0.1 Branch pinned to 19.0 (D1, done); confirm D2–D6 | ADR-001…006 | `ecc:architecture-decision-records`, `ecc:architect` agent |
| 0.2 Map the Odoo core addons we reuse (`project`, `stock`, `purchase`, `account`, `uom`) | `docs/research/odoo-reuse.md` | `graphify` on `odoo/addons/<those>`, `ecc:code-explorer` agent |
| 0.3 Run 3 contractor workflow reviews (30 min each, slide 23). Collect a real BOQ Excel, a real RA bill and a real DPR | `docs/research/` + sample files | `ecc:product-lens`, `ecc:market-research` |
| 0.4 Lean PRD from this plan + interviews | `.claude/prds/site-to-bill.prd.md` | `/ecc:plan-prd` |
| 0.5 Docker Compose dev env, repo skeleton, pre-commit (pylint-odoo, ruff, eslint), CI running Odoo tests | Green empty CI | `ecc:docker-patterns`, `ecc:deployment-patterns`, `ecc:git-workflow` |
| 0.6 Sync API contract (pull masters / push entries / upload photo) | `docs/api/sync.md` | `ecc:contract-first`, `ecc:api-design` |
| 0.7 Design system finalised | `design-system/site-to-bill/MASTER.md` | `ui-ux-pro-max`, `ecc:frontend-design-direction` |

**Exit**: decisions signed off, sample data in hand, CI green.

---

## 6. Phase 1: Pilot MVP, "site to bill" (weeks 2–6)

### 6.1 Data model (first cut)

| Model | Key fields | Notes |
|---|---|---|
| `cm.location` | project_id, name, parent_id | Block B > Floor 2 |
| `cm.boq.item` | project_id, code, section, description, uom_id, qty, rate, amount (computed), is_extra, active | Imported from Excel; `is_extra` keeps variations out of the contract BOQ |
| `cm.site.log` | project_id, date, prepared_by, checked_by, state (draft → submitted → approved), client_uuid (unique) | One per project and day. `mail.thread` |
| `cm.site.log.work` | log_id, boq_item_id, location_id, qty, remarks | Feeds MB on approval |
| `cm.site.log.labour` | log_id, trade, headcount, gang/mistri, ot_hours | |
| `cm.site.log.material` | log_id, product_id, qty, uom_id | Phase 2 posts it to stock |
| `cm.site.log.equipment` | log_id, name, hours, idle_hours | |
| `cm.site.log.delay` | log_id, cause (selection), hours, note | Creates a delay event |
| `cm.measurement` | boq_item_id, location_id, date, nos×L×B×H or qty, source_work_id, state (draft → joint → approved) | Approved DPR work lines create drafts; QS confirms |
| `cm.bill` + `cm.bill.line` | project, number, period, state (draft → submitted → certified → received); line: prev / current / cumulative qty from approved measurements; retention %, advance recovery, VAT, TDS | RA / IPC |

### 6.2 Business rules → constraints and tests (from the slides' "System checks")

| Rule | Where |
|---|---|
| Quantity and location mandatory on work lines | `cm.site.log.work` constraint |
| No work against an inactive BOQ item | constraint |
| Duplicate entry warning (same date + location + BOQ item) | check on submit |
| Late entry flag (submitted after a configurable cut-off) | computed field |
| Photo required for flagged BOQ items | check on submit |
| Approved log / measurement / bill cannot be edited | `write` override + record rule |
| Cumulative measured ≤ BOQ qty + tolerance, else flag as variation | `cm.measurement` |
| Billed qty ≤ approved measured qty | `cm.bill.line` constraint |
| Unapproved extra work excluded from normal BOQ billing | bill line domain |
| Net payable = gross − retention − advance recovery − TDS + VAT, in NPR | computed and tested with real bill numbers |

### 6.3 Build order (each step = one `/ecc:orch-add-feature` run)

1. `cm_base`: groups (munshi, storekeeper, site engineer, QS, PM/owner), record rules per project, Nepali UoMs, location model, BS/AD date display.
2. `cm_boq`: BOQ Excel import wizard (validate columns, preview, commit), BOQ list with progress %.
3. `cm_dpr`: site log model + approval flow + DPR QWeb PDF + photo folder by date/location.
4. `cm_dpr` sync controllers: `GET /cm/api/v1/masters?since=`, `POST /cm/api/v1/logs` (idempotent on client_uuid), `POST /cm/api/v1/photos`.
5. `site-app` + `cm_site_app`: login, project picker, "Today's site log" (the slide-1 screen), offline queue, sync badge, photo capture with client-side compression.
6. `cm_boq` measurement: approved work → draft MB lines, QS joint-measure screen, MB print.
7. `cm_boq` RA/IPC bill: generate from approved measurements, deductions, PDF + XLSX abstract, status tracking.
8. Pilot hardening: offline E2E, real-device test on a low-end Android over a throttled network, BS date tests, backup and restore drill.

### 6.4 Acceptance (Phase 1 done when)
- [ ] A site engineer submits a DPR fully offline; it syncs once with no duplicates after reconnect.
- [ ] The slide-16 example (Block B, M20 concrete, 18 m³, 22 workers, pump 2 h, photos) produces BOQ progress, a location record, labour, a delay event, a DPR PDF and an alert.
- [ ] An RA bill built from a real contractor's BOQ matches their manual Excel bill to the paisa.
- [ ] All §6.2 rules have passing tests; CI is green; coverage ≥ 80% on `cm_` business logic.
- [ ] One live project is using it daily (the 45-day pilot starts).

---

> Researched, Nepal-specific roadmap with priorities: [`planned-improvements.md`](planned-improvements.md).

## 7. Phase 2: Cost control (only after pilot evidence)
Material and store (`cm_material` on top of `stock`/`purchase`), labour + subcontract (`cm_labour`), equipment and fuel (`cm_equipment`), exception dashboard and weekly PDF pack (`cm_dashboard`).
Checks to implement: negative stock, duplicate challan/invoice, PO/GRN/invoice mismatch, actual vs BOQ theoretical consumption, worker on two sites the same day, fuel per equipment hour, subcontract payment vs approved measure.

## 8. Phase 3: Claims, quality, audit, portal
`cm_variation` (SI → RFI → variation → claim evidence pack, NCR, tests, drawing revisions), `cm_audit` (check runs, findings with risk level, owner, due date, evidence, sign-off), consultant/client portal approvals.

## 9. Phase 4: Commercial launch
Tiers from slide 21 (Starter / Growth / Pro) mapped to installed addons and project limits; per-customer DB provisioning, backups, monitoring, onboarding (Excel BOQ import as the first-day experience).

---

## 10. Risks

| Risk | Level | Mitigation |
|---|---|---|
| Odoo major upgrades break addons | HIGH | Pinned to 19.0; plan the 20.0/21.0 move with OCA `openupgrade` before 19.0 support ends (~late 2028); tests catch breakage |
| Offline sync duplicates or conflicts | HIGH | client_uuid idempotency; site entries editable only while draft; server wins after submit; E2E offline tests |
| Site staff don't use it daily | HIGH | ≤ 2-minute form, munshi enters attendance, weekly adoption review (slide 19) |
| Bill formats differ per client / consultant | MEDIUM | Bill data is generic; print layouts are per-project QWeb templates |
| BS↔AD conversion errors | MEDIUM | Use a maintained lookup-table library; test against known calendar dates |
| Missing Enterprise features in Community | MEDIUM | OCA modules or small `cm_` models; no Enterprise dependency |
| Photo storage growth | MEDIUM | Compress on device (~200 KB), filestore on disk, retention policy |
| Scope creep into ERP | MEDIUM | Phase gates; "add modules only after demand is proven" |
| AGPL obligations from OCA modules in SaaS | LOW | Licence check in Phase 0 |

---

## 11. Next actions
1. Confirm D2–D6 (D1 = 19.0, done).
2. Run `/ecc:plan-prd` with this file.
3. Then `/ecc:orch-build-mvp` (or `/ecc:orch-add-feature` per step 6.3) for Phase 1.

**WAITING FOR CONFIRMATION** before any code is written.
