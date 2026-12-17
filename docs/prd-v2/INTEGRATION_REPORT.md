# Integration report, version 2.0.0-beta.1

Date: 17 December 2026. For both developers and the project owner.

**Result:** the modules of both developers work together, and the tested flows reconcile. The PRD is **not** complete: at the time of this
report, 110 of 150 requirements were complete, 26 partial and 14 missing, with quality (M11) and documents (M12) the largest gaps (Developer
A's phase 4). M11 was completed after this report (PR #15; see AUDIT.md); the count above was not recomputed. Documents (M12) is still open.

**Update after this report (Developer A):** both items originally flagged "For Developer A" under "Behaviour to know about" — the phone
transfer not lowering the crusher's own grade count, and `cm.transport.trip` multiplying cost by tonnes — are fixed; see AUDIT.md
M05-04 and M06-11 for the change and test.

## What was tested

| Check | How to repeat it | Result |
|---|---|---|
| All Odoo modules on a fresh database | `scripts/test-odoo.sh` | 251 tests, 0 failed |
| Phone app, unit tests | `cd site-app && npm test` | 39 passed |
| Phone app in a real browser, with the network switched off and on | `scripts/e2e-phone.mjs` | 27 of 27 |
| Setup on an empty database, as in the README | README, steps 2 and 3 | All modules installed in 3 minutes, currency NPR, country Nepal |
| Upgrade of a copy of the version 1 database | `docs/OPERATIONS.md`, Upgrade | 90 seconds, no errors, same data |
| Backup, then restore on a separate server stack | `docs/OPERATIONS.md`, Restore | Same records and all 35 files |
| Production setup | `docker-compose.prod.yml` | HTTPS, redirect from HTTP, login, phone data, phone app files and live updates all work |

"Same data" means that these were compared before and after: projects, BOQ value, daily logs, quantities, bills, audit trail fingerprints,
files, company currency and logins.

## Flows that cross both developers' modules

| Flow | Test |
|---|---|
| Request → quotes → order → receipt → issue → cost → vendor bill → payment | `cm_store_procurement/tests/test_joint_gate.py`, `cm_procurement/tests/test_three_way_match.py` |
| Daily report → request → crusher production → two trucks → receipt on the phone → issue → machine and labour cost → reopen and approve again | `cm_plant_finance/tests/test_plant_gate.py` |
| Daily report → measurement → RA bill → invoice → payment → retention | `cm_finance/tests/test_finance.py` |
| Tender → estimate → contract, BOQ and budget | `cm_tender/tests/test_tender.py` |
| Nobody can skip an approval through the API | `cm_tender/tests/test_locks.py` |

Each cost reaches the project once: material on issue, labour and machines on approval of the report. Moving stock never creates a cost.

## Exports

| Export | Check | Result |
|---|---|---|
| Bill PDF | Amounts recalculated by hand | RA-01 net payable 41,253.75 is correct |
| Daily report PDF, audit PDF | Opened and read, over HTTPS | Correct |
| Extension-of-time PDF | Text compared with the delay records | Correct. Its layout was not checked in a browser |
| Excel: BOQ, bills, contracts, cost lines | Rows compared with the screen | All rows present |
| Excel as a site engineer | Attempted | Refused, as intended |

## Found and fixed during integration

- A logged-in user could skip an approval by calling the API directly. More than 20 cases are closed.
- Approving a report with a costed machine failed for real users, and a reopened report could not be approved again.
- Crusher material was charged twice. A grade "10mm" would have moved "Rebar 10mm".
- Upgrading from version 1 changed the company to US dollars.
- Nobody except the administrator could export to Excel.
- On the server, the login cookie was not marked as HTTPS-only.

## Known limits

**Needs a decision or input from the owner**

- VAT, TDS, SSF and wage rates, approval limits, accounts and the machine cost code of each project are empty on purpose.
- Income tax slabs are not built in, and the financial statements are not a certified NFRS set. An accountant must check them.
- SMS and WhatsApp need a provider. None is chosen.
- The Nepali words in the phone app need a check by a native speaker. The office screens are in English.

**Not built**

- Versioned drawings and documents (M12).
- Barcode and QR scanning (X-13). The phone downloads the full master data each time (SYNC-02).
- Automated comparison of screenshots with the mockups (DES-10). They were compared by eye.

**Behaviour to know about**

- The crusher does not convert cubic metres to tonnes, because no density is approved.
- A buyer who calls Odoo's own API directly can change the status field of a purchase order. The screens do not allow it, and the bill still
  needs a receipt and the manager's payment approval.
- Not tested: many users at the same time, real phones on a mobile network, and a public domain with a real certificate.
