# Role matrix (P0)
Existing groups live in `addons/cm_base/security/cm_security.xml` (+ `cm_audit.group_auditor`). Visibility: a user
sees projects that are public to employees or that they follow; PM sees all (`cm_location_*_rule`, Odoo project
rules). PRD C19–20: role-specific home with 5–6 actions; managers approve POs/payments on phone.
Approval thresholds and amounts are **business configuration — not set** (PROGRESS.md Q1).

| Role (PRD) | Odoo group | Status | Phone home (actions) | Can approve |
|---|---|---|---|---|
| Supervisor / foreman | `cm_base.group_munshi` | done | attendance, equipment status, site log draft | — |
| Storekeeper | `cm_base.group_storekeeper` (implies munshi; with `cm_store` also `stock.group_stock_user`) | done (P1 Store home) | Receive, Issue, Stock, Transfer, Count; bottom nav Home/Stock/Requests/More (mockup p1) | submits counts; office applies (PM ⇒ `stock.group_stock_manager`, Q1) |
| Site engineer | `cm_base.group_site_engineer` (implies munshi) | done | Daily report, Request material (mockup p4) | submits DPR |
| Equipment operator / mechanic | `cm_base.group_operator` (implies munshi) | done (P2 roles; phone home still missing — no mockup) | equipment daily log | — |
| Crusher supervisor | `cm_base.group_crusher` (implies storekeeper) | role defined in `cm_base` (P4); `cm_crusher` itself still uses its own ad-hoc `group_cm_crusher_operator` — `cm_plant_finance` (merged P4, Dev B) tests by that exact group name, so migrating `cm_crusher`'s ACLs needs a coordinated follow-up, not a solo change | production, dispatch | — |
| Quantity surveyor | `cm_base.group_qs` | done | (office) MB, bills | measurements |
| Procurement officer | — | missing → B (M04) | (office) quotes, PO | — |
| Site accountant / finance | — | missing → B (M10) | (office) expense, bills, payments | — |
| Project manager / owner (management) | `cm_base.group_pm` | done | approvals on phone (M04/M10, B) | DPR, MB, RA, PO*, payment* (*thresholds TBD) |
| Auditor | `cm_audit.group_auditor` | done | (office) audit runs | finding closure |

Server rules (CONTRACT.md 4): every sync op runs as the user, so ACL + record rules apply; an offline approval is only
a pending intent. Revoked role ⇒ next op returns `access_denied` and stays on the phone as *needs attention*.
Site-level assignment (user ↔ site/store, not only project): **P1 done as data** — `cm.location.user_ids` on top-level sites, synced as `masters.user.site_ids`; a store belongs to a site, so its users are the site's users (cm_store). Access is still project-level (Q14).
