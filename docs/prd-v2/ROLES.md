# Role matrix (P0)
Existing groups live in `addons/cm_base/security/cm_security.xml` (+ `cm_audit.group_auditor`). Visibility
(23 Dec 2026, owner's decision): a user sees **assigned** projects only. A project manager's are those where they are the Project Manager
(`project.user_id`); for site roles and QS, those they follow or whose site they are assigned to (`cm.location.user_ids`). Management, finance,
procurement, auditor and crusher manager work company-wide. One definition: `res.users.cm_limited` + `project.project.cm_is_mine` (`cm_base`),
used by the global rules in each module's `security/cm_project_rules.xml`. **A new model with a project needs a rule there** (a test checks it).
**Pages:** only `base.group_system` and `cm_base.group_management` open `/odoo`; everyone else is sent to `/site` (`cm_site_app/models/ir_http.py`). Their features are the **Work** pages there (`cm_site_app/models/cm_desk.py`, `docs/api/sync.md` §7): the office forms of the menus their role may open, never the dashboard or configuration. PRD C19–20: role-specific home with 5–6 actions; managers approve POs/payments on phone.
Approval thresholds and amounts are **business configuration — not set** (PROGRESS.md Q1).

| Role (PRD) | Odoo group | Status | Phone home (actions) | Can approve |
|---|---|---|---|---|
| Supervisor / foreman | `cm_base.group_munshi` | done | attendance, equipment status, site log draft | — |
| Storekeeper | `cm_base.group_storekeeper` (implies munshi; with `cm_store` also `stock.group_stock_user`) | done (P1 Store home) | Receive, Issue, Stock, Transfer, Count; bottom nav Home/Stock/Requests/More (mockup p1) | submits counts; office applies (management ⇒ `stock.group_stock_manager`, Q1) |
| Site engineer | `cm_base.group_site_engineer` (implies munshi) | done | Daily report, Request material (mockup p4) | submits DPR |
| Equipment operator / mechanic | `cm_base.group_operator` (implies munshi) | done (P2 roles; phone home still missing — no mockup) | equipment daily log | — |
| Crusher manager | `cm_base.group_crusher` (implies storekeeper) | own **Crusher** app since 19.0.1.3.0, limited to assigned crushers; `group_pm` does not imply it (admin has it) | own home + Work: production, dispatch, stock | — |
| Quantity surveyor | `cm_base.group_qs` | done | Work: BOQ, MB, RA bills, contracts | measurements |
| Procurement officer | `cm_procurement.group_procurement` | done | Work: requests, quotes, PO, vendors | — |
| Site accountant / finance | `cm_ledger.group_accountant` | done | Work: expenses, bills, payments, loans, payroll, reports | — |
| Project manager | `cm_base.group_pm` | done, own projects only | approvals on phone + Work: contracts, orders, bills, reports, machines and rentals (own projects) | DPR, MB, RA, PO*, payment*, subcontract, variation (*thresholds TBD) |
| Management / owner | `cm_base.group_management` (implies PM, crusher and every office role; `base.group_system` implies it, so an administrator needs no role) | done, all projects | same as PM | everything, and only they: payroll, wage rates, estimates, configuration |
| Auditor | `cm_audit.group_auditor` | done | Work: audit runs, findings, trail | finding closure |

Server rules (CONTRACT.md 4): every sync op runs as the user, so ACL + record rules apply; an offline approval is only
a pending intent. Revoked role ⇒ next op returns `access_denied` and stays on the phone as *needs attention*.
Site-level assignment (user ↔ site/store, not only project): **P1 done as data** — `cm.location.user_ids` on top-level sites, synced as `masters.user.site_ids`; a store belongs to a site, so its users are the site's users (cm_store). Access is still project-level (Q14).
