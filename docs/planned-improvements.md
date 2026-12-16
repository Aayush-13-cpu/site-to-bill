# Planned Improvements — Site-to-Bill for the Nepali construction market

*Research date: 17 Nov 2026. Owner decision needed on priorities (see §6).*
*Companion to `docs/PLAN.md` (phases) and `docs/api/sync.md` (phone sync).*

---

## 1. Where we are today

| Built and tested | Module | Notes |
|---|---|---|
| Roles (munshi → storekeeper/engineer → QS → PM), site locations, Nepali units | `cm_base` | Navy brand, NPR |
| BOQ per project + Excel import (Odoo import), unit-text → unit mapping | `cm_boq` | |
| Daily site log (work, labour, materials, equipment, delays, photos), submit → approve → lock, DPR PDF, BOQ progress | `cm_dpr` | |
| Offline phone app (PWA) + idempotent sync API | `cm_site_app` | Tested offline in real Chrome |
| Tamper-evident audit trail (SHA-256 chain + DB trigger), 8 automatic checks, findings → closure, audit PDF | `cm_audit` | |
| Construction Overview dashboard (KPIs, 7-day log strip, value-weighted progress, needs-attention) | `cm_dashboard` | Lakh/crore money format |
| Measurement Book + RA/IPC bill (retention, advance recovery, TDS, VAT) | `cm_billing` | |
| BS + AD dates (A2) | `cm_base` | BS 2000–2086 |
| Bill due dates, ageing, overdue reminders, receivables by client (A4) | `cm_billing`, `cm_dashboard` | Partial payments and retention release are not recorded yet |
| Delay register + EOT evidence pack (A5) | `cm_dpr` | Site instructions are not linked yet (they arrive with C1) |

---

## 2. What similar products offer (research summary)

| Product | Market | Notable features | What we learn |
|---|---|---|---|
| **Bidhee Construction ERP** | Nepal (100+ construction/hydropower firms) | Site material ordering app, project planning, HR/payroll | Material ordering from site is table stakes in Nepal; pricing not public |
| **Project Sayogi** | Nepal | Site expenses & income, parties, transactions, inventory, "karobar" ledger | Small contractors want a **cash book per site** before they want ERP |
| **MatrixNet CMS** | Nepal/South Asia, from US$19/mo | BOQ estimation, workforce, vendors, tasks | Low entry price sets expectations |
| **Powerplay** | India | Daily progress, labour attendance with OT, material requests/PO/GRN, **petty cash with approvals**, automated daily/weekly reports | Same buyer profile as ours; attendance + petty cash drive daily use |
| **Onsite** | India | **GPS attendance → payroll**, material indent & GRN matching, **subcontractor running bills from measured qty** with retention, budget vs actual, Tally/Zoho export | Subcontractor (thekedar) billing and accounting export matter |
| **Procore** | Global enterprise | Drawings, RFIs, submittals, daily logs, financials, inspections linked to punch items and drawing revisions | Everything linked to evidence — matches our audit approach |
| **Fieldwire** | Global field teams | Plan markup, tasks, **punch lists**, inspections, forms | Punch/snag lists for handover |
| **Raken** | Global | Best-in-class daily report, consolidates subcontractor reports | Our DPR is on the right track |

**Gap we can own in Nepal:** none of the local products publicly shows *site-to-bill traceability* (site entry → MB → RA/IPC bill), *offline-first* field entry, *BS dates*, or a *tamper-evident audit*. Indian products have the features but not Nepal's bills, tax rules, calendar or language.

---

## 3. Nepal-specific facts that shape the product

| Topic | What we found | Product consequence |
|---|---|---|
| **Delays & cash flow** | Local studies: delays on most municipal projects (one municipality ~90% delayed); average cost overrun ~35% in one building study; **late progress payments by clients** rank among top causes and create contractor cash-flow problems | Track bills submitted → certified → received with **ageing**; build a **delay register → extension-of-time (EOT) evidence pack** |
| **TDS on contracts** | Income Tax Act s.89(1): 1.5% on resident contract payments above Rs 50,000; s.89(3): 5% non-resident (rates can change each Finance Act) | Configurable TDS per project; certificate tracking |
| **VAT & e-billing** | VAT 13%; IRD requires approved, CBMS-connected billing software above a turnover threshold (sources conflict: Rs 10–25 crore; recent change reported to Rs 20 crore). Approved cloud systems must host the server in Nepal | **Do not issue tax invoices ourselves** at first: export to the contractor's IRD-approved billing/accounting. Revisit IRD approval later |
| **RA/IPC format** | Government IPCs reference **MB number/page**, previous/current/cumulative, retention (5% in samples), advance recovery, advance income tax 1.5% | Matches `cm_billing` design |
| **Performance security (PPMO)** | 5% of bid price; if bid < 85% of estimate: `[(0.85 × estimate − bid) × 0.5] + 5% of bid` | Bid/guarantee calculator + **bank-guarantee expiry alerts** |
| **Minimum wage & SSF** | Private minimum reported NPR 19,550/month (from 17 Jul 2025); **public-project** workers Rs 43,500/month, wages via bank, **20% SSF** (10% employer + 10% agency) | Muster roll with wage checks per project type; SSF contribution report; bank payment file |
| **Messaging** | Viber widely used and growing; WhatsApp was blocked in the Sept 2025 social-media ban (current status unverified) | Notifications via **Viber + SMS fallback**, not WhatsApp-only |
| **Payments** | eSewa / Khalti / Fonepay gateways are collection-oriented; no confirmed bulk-payout API | Wage payment via **bank bulk-transfer file**, not wallets (verify with banks) |
| **Calendar** | No competitor publicly confirms BS-date support; several libraries exist (nepali-datetime, bikram-sambat, npdatetime) | BS + AD on every screen and print, from a vendored, tested lookup table |

---

## 4. Roadmap

Effort: S ≤ 3 days · M ≈ 1–2 weeks · L ≈ 3–4 weeks (one developer + Claude).
Every item follows the same pipeline: tests first → code → ECC review → real-browser check → your approval.

### Phase A — Finish "Site-to-Bill" and make it Nepali (next 4–6 weeks)

| # | Feature | Why (Nepal) | What | Effort | Done when |
|---|---|---|---|---|---|
| A1 | **Measurement Book + RA/IPC bill** *(done)* | The "Bill" in Site-to-Bill; matches government IPC format | MB from approved site work; RA bill with previous/current/cumulative; retention, advance recovery (capped), TDS, VAT; no double billing; over-BOQ blocked; PDF with MB page refs | M | A real contractor's last RA bill reproduced to the paisa |
| A2 | **Bikram Sambat dates** *(done)* | Every Nepali office works in BS | BS + AD on forms, lists, DPR, MB, bill, audit report, phone app; BS date picker on phone; vendored lookup table cross-checked against 2 libraries + known dates (2000–2100 BS) | M | 100% match on 500 sampled dates; all prints show both |
| A3 | **Nepali language (ने)** *(next)* | Munshi / supervisors read Nepali first | Nepali translation of the phone app + key office screens + DPR print; self-hosted Devanagari font | M | A munshi completes a log in Nepali without help |
| A4 | **Bill tracking & cash-flow ageing** *(done)* | Late client payment is a top cause of delay and cash crunch | Bills submitted / certified / received; days outstanding; ageing buckets (0–30/31–60/61–90/90+); retention receivable; dashboard tile + reminders | S | Dashboard shows overdue receivables per client |
| A5 | **Delay register → EOT evidence pack** *(done)* | Delays are the norm; contractors lose claims for lack of evidence | Group delay lines by cause (rain, client instruction, drawing…) with hours, photos, linked site instructions; PDF pack per period for extension-of-time claims | S | One-click EOT pack for any date range |

### Phase B — Daily-use features that drive adoption (weeks 7–14)

| # | Feature | Why | What | Effort |
|---|---|---|---|---|
| B1 | **Muster roll & wages** | Powerplay/Onsite lead with attendance; Nepal wage + SSF rules | Workers by name/gang, daily attendance + OT, day-wage / piece-rate, **minimum-wage check** (private vs public project rate), advances, wage sheet, **SSF contribution report**, bank transfer file; audit check "same worker on two sites same day" | L |
| B2 | **Site cash book (petty cash)** | Project Sayogi/Powerplay core; most leakage is here | Imprest per site, expense with photo voucher, category, approval, top-up; audit checks "expense without voucher", "split to avoid approval limit" | M |
| B3 | **Material indent → PO → GRN → issue** | Bidhee's core app; material leakage risk | Site indent from phone, PO, challan/GRN with photo, store issue to BOQ item, stock per site & central store; **consumption vs norm** check (cement bags per m³ etc. from DUDBC/DoR rate-analysis norms, configurable) | L |
| B4 | **Subcontractor (thekedar) work orders & bills** | Onsite feature; petty contracts are everywhere | Work order with rates per BOQ item, measured quantities, running bill with retention/advance/TDS, payable register; audit check "paid beyond measured" | M |
| B5 | **Viber / SMS notifications** | Viber is how sites talk; WhatsApp unreliable | "Log waiting for approval", "finding assigned", "bill overdue", daily summary to owner; SMS fallback | S |
| B6 | **Photo evidence hardening** | Photos settle disputes | Server timestamp + GPS (when allowed) stamped on the image, original kept; audit check "photo older than log date" | S |

### Phase C — Contract & quality control (weeks 15–22)

| # | Feature | What | Effort |
|---|---|---|---|
| C1 | **Variations, site instructions, RFIs** | Instruction → variation → rate basis → approval → billing (feeds A1's extra items); audit check "work before variation approval" | M |
| C2 | **Quality: inspections, tests, NCR, punch/snag list** | Checklists per activity, lab/field test results, NCRs with closure, handover snag list (Fieldwire/Procore pattern) | M |
| C3 | **Drawing register** | Drawing no., revision, issue/supersede; audit check "superseded drawing referenced" | S |
| C4 | **Tender & guarantee register** | PPMO performance-security calculator, bid security, **bank-guarantee expiry alerts** (performance, advance, retention BGs) | S |
| C5 | **Client / consultant portal** | Consultant reviews DPR, MB and bills, signs off joint measurements online; print kept for stamp | M |

### Phase D — Scale & commercial (later)

| # | Feature | Note |
|---|---|---|
| D1 | Accounting export (Excel/CSV; Tally-style vouchers) | Integrate, don't replace (pitch slide 7) |
| D2 | IRD e-billing (CBMS) — only if contractors ask us to issue tax invoices | Needs IRD approval + Nepal-hosted server; large compliance effort |
| D3 | Weekly owner PDF pack + portfolio cash requirement | Slide 14 "management output" |
| D4 | Multi-company SaaS: one DB per customer, backups, Nepal-hosted servers, plans (Starter/Growth/Pro) | Pricing from pitch slide 21 |
| D5 | Schedule (look-ahead plan vs actual) | Gantt-lite from BOQ quantities and daily progress |

---

## 5. Quality bar for every item

- **Accuracy:** money in NPR rounded to the paisa at each step; tax/percentage rates configurable per project and frozen on each bill; every rule has a test with real contractor numbers.
- **Reliability:** every new record type joins the audit trail; approved/submitted records lock; nothing is ever silently dropped (the phone shows errors).
- **Offline-first:** anything a site person enters (attendance, cash, indent, GRN photo) works offline in the phone app.
- **Bilingual + BS dates** on all new screens and prints.
- **Professional UI:** follows `design-system/site-to-bill/MASTER.md`; real-browser screenshot check before sign-off.

---

## 6. Decisions for the owner

1. **Order of Phase A** — recommended: A1 → A2 → A4 → A5 → A3 (BS dates and cash ageing give the biggest "built for Nepal" signal fastest).
2. **Wage/SSF scope (B1)** — attendance + wage sheet only, or full SSF + bank file? (Rules are changing; see §7.)
3. **Material norms (B3)** — DUDBC / DoR rate-analysis norms as defaults, or each contractor enters their own?
4. **Notifications (B5)** — Viber Business (paid per message via a partner) + SMS, or SMS only to start?
5. **IRD e-billing (D2)** — stay "export to your approved billing software" (recommended) or pursue approval?

## 7. Facts to verify before building (sources conflicted or were unofficial)

- IRD e-billing turnover threshold (reported Rs 10 / 20 / 25 crore) — read the current IRD Electronic Billing Procedure.
- SSF contribution split for private employers (31% total vs 20%) and which ministry now administers SSF (restructured in 2026).
- Minimum wage figures (blog sources) — confirm in the Nepal Gazette.
- Current TDS rates in this year's Finance Act; whether 3% applies without PAN.
- Whether WhatsApp is still blocked in Nepal; whether eSewa/Khalti/Fonepay offer bulk payout APIs.
- BS calendar library data range and accuracy (test against an official calendar).

---

## Sources
- Bidhee: [App Store](https://apps.apple.com/us/app/id1616375990) · [ShareSansar: 12 years](https://www.sharesansar.com/index.php/newsdetail/bidhee-marks-12-years-plans-ai-driven-expansion-in-software-solutions-2026-04-09)
- Project Sayogi: [listing](https://mwm.ai/apps/project-sayogi/6759708569) · MatrixNet: [Capterra](https://www.capterra.com/p/10047269/Construction-Management-System/)
- Powerplay: [Google Play](https://play.google.com/store/apps/details?id=in.powerplay.android.fieldapp&hl=en-US) · [Techjockey](https://www.techjockey.com/detail/powerplay) · [Software Finder](https://softwarefinder.com/construction/powerplay)
- Onsite: [features](https://onsiteteams.com/products/) · [subcontractor billing](https://onsiteteams.com/products/sub-contractor-management/) · [civil contractors](https://onsiteteams.com/civil-contractors/)
- Procore / Fieldwire / Raken: [Fieldwire: Procore alternatives](https://www.fieldwire.com/blog/procore-alternatives/) · [Workyard: Fieldwire alternatives](https://www.workyard.com/compare/best-fieldwire-alternatives) · [Kyro: punch list apps](https://kyro.ai/blog/top-10-punch-list-apps-in-2025-and-the-must-have-features-you-cant-skip)
- Tax: [Income Tax Act s.89](https://nepallaws.com/Laws/income-tax-act-2058-2002/chapter-17-withholding-on-payment/section-89-tax-withholding-in-making-payment-of-contraction-or-contract/) · [IRD rate schedule](https://www.ird.gov.np/public/pdf/1747549774.pdf)
- E-billing: [VATupdate booklet](https://www.vatupdate.com/2026/09/20/nepal-e-invoicing-e-reporting-country-booklet/) · [ICTFrame: Rs 200M threshold](https://ictframe.com/ird-mandates-electronic-billing/) · [Nexus Advisory](https://nexusadvisory.com.np/ird-approved-billing-software-nepal/) · [Hamro Invoice: Rule 17](https://hamroinvoice.com/blog/vat-bill-format-nepal-rule17-guide)
- IPC / procurement: [Sample DoR IPC](https://www.scribd.com/document/640862180/Untitled) · [PPMO Standard Bidding Document](https://bolpatra.gov.np/egp/download?alfId=02fdc5f7-a01f-456f-85a5-0e413e50166c&docId=69016456) · [Nepal tender guide](https://nepalengineeringtoolbox.com/resources/nepal-government-tender-guide/)
- Labour: [Asia News Network: Rs 43,500 public-project wage](https://asianews.network/nepal-sets-rs43500-as-new-minimum-monthly-wage-for-public-project-workers-twice-the-private-sector-rate/) · [Frontline: minimum wage 2025](https://frontline.com.np/blog/minimum-wage-in-nepal/)
- Delays: [Ghiring delay study](https://www.researchgate.net/publication/393508680_Analysis_of_Construction_Delay_Factors_A_Case_Study_of_Ghiring_Rural_Municipality_Nepal) · [Municipal delays (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S2452292926000123) · [Government projects realities](https://www.nepjol.info/index.php/jhcoe/article/download/91581/69684/262457)
- Messaging & payments: [Viber growth (B360)](https://b360nepal.com/over-the-course-of-last-12-months-we-have-seen-that-the-usage-of-viber-has-grown-by-20-in-nepal) · [Viber after social-media ban](https://www.nepalitelecom.com/2025/09/viber-becomes-most-download-app-in-nepal-after-social-media-ban.html) · [APINepal gateways](https://apinepal.com/)
- BS dates: [nepali-datetime](https://pypi.org/project/nepali-datetime/1.0.5.1) · [bikram-sambat](https://bikram-sambat.readthedocs.io/en/stable/) · [npdatetime](https://docs.rs/crate/npdatetime/latest)
- Khata Academy: [Construction accounting in Nepal](https://khataacademy.com/np/wp-content/uploads/2025/09/Master-Construction-Accounting-in-Nepal.pdf)
