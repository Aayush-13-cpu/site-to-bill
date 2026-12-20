# Sitora UI report, compared with our Odoo app

Date: 2026-12-20 (5 Poush 2083)

## 1. What was checked

**Start at section 8**: it is the logged-in app and the main findings. Seen: Home, Inbox, Docs, Chats, one project's screens, many company
list and settings pages, plus public pages and CSS. **Not seen:** create/edit forms and dialogs, phone layout, Insights activity log,
several company Finance and Inventory pages, and most project Resources and Finance screens (menu names only). The screenshot
folder `sitora/` shows the public sample workspace; its project tabs differ from the real product, which uses a project sidebar (8.1).

## 2. Design tokens

| Token | Light | Dark | Ours today |
|---|---|---|---|
| Page background | #F6F5F2 | #171512 | #F3F1EC (phone), #F8F9FA (office) |
| Card | #FFFEFD | #1D1B18 | #FFFFFF |
| Muted surface | #F1EEEA | #151310 | none |
| Text | #211E1A | #F3EFE9 | #1C2023 (phone), #0B1F33 navy (dashboard) |
| Muted text | #5B564E | #AAA49B | #666A6D |
| Primary | #C85D00, gradient to #B04E00 | #D97230 | #B34B00 |
| Border | text at 8% | text at 8% | #DAD8D1 |
| Success | #2E7A44 on #E9F4EC | #72C188 | #1E6B3A |
| Warning | #93650B on #FAF2DD | #DCA94C | #7A5600 |
| Danger | #BC3C2D on #FAEAE7 | #E37E70 | #B3261E |
| Info | #33628F on #E9F0F7 | #82ABD6 | #1F4E8C |

- **Fonts:** Inter (text), JetBrains Mono (money, codes, dates), Mukta (Devanagari).
- **Sizes (px):** label 11, table head 10.5 bold uppercase, caption 12.5, body 13, card title 15, section 18, page title 22–24, big figure 24.
- **Shape:** radius 10, badges 6, soft two-layer shadow plus a thin top highlight. Page max width 1312px.
- **Motion:** 120–220ms; cards lift slightly on hover.

**Do not copy two of their choices.** White text on #C85D00 is about 3.9:1, and their faint grey #8D8880 on the background is about 3.2:1.
Both are below the 4.5:1 our design system requires. Our #B34B00 (about 5.4:1) looks nearly the same and passes.

## 3. Layout

**Shell**
- Left sidebar, about 240px, same colour as the page. Top to bottom: collapse, back, forward, reload; "Search menu" (`/`); main items with
  icons and expandable children; project shortcuts with a progress ring and % measured; Help and Settings pinned at the bottom.
- Content sits in a rounded panel. Its header has the breadcrumb, search (Ctrl/⌘K), bookmark, EN/ने switch, notifications and avatar.
- Active item: filled pill (dashboard) or white pill with an orange bar (sample).

**Menu:** Home · Inbox · Projects (Overview, All projects, Schedule) · Finance (Bills, Payments, Budget) · Inventory (Stock, Purchase orders,
Deliveries) · Chats · Docs · Team (Attendance, Daily reports, Crews) · Insights · Help · Settings.

**Home dashboard**
1. Company header: logo, name, "4 active projects · 5 Poush 2083", three quick actions (Mark attendance, Add daily report, Record payment).
2. Setup checklist ("8 of 9 done", hideable), each row with a Completed or Pending badge.
3. Project and period filters.
4. One joined strip of five figures. The first is emphasised ("To collect − to pay").
5. "Project performance" table (status, measured, budget used, timeline) with "Needs attention" beside it.

**Project page**
- Initials tile, name, code chip, status badge, place and BS end date; Edit and one primary action at the right.
- Tabs with counts: Overview, BOQ, Schedule, Team, Finance, Documents, Alerts.
- Overview: work items table with segmented filter, needs attention, 8-week spend bars, milestone timeline.

## 4. Components

| Component | Sitora |
|---|---|
| Table | In a card with title and Filter. Head 36px, grey, uppercase. Rows about 53px, two lines: name, then category · Nepali word. Money right-aligned in mono. Total row. `⋯` row menu |
| Status badge | Pale fill, dark text of the same hue, 22px, 11px semibold |
| Money | `NPR 12,40,000.00` (lakh grouping); short form `NPR 48.2 Lakh` |
| People | Overlapping initials avatars |
| Attention row | 3px coloured left edge, title, one-line reason, one action (Order, Assign) |
| Buttons | Primary orange gradient; secondary white with border; header actions plain text. Sign-in uses a full pill |
| Segmented control | Grey track, white selected pill (filters, EN/ने) |

## 5. Our app today

Screenshots are in `ours/`.

| Area | Ours | Gap |
|---|---|---|
| Navigation | Orange top bar, 10+ items and a `+` overflow, separate apps for Inventory, Invoicing, etc. | Largest difference: no grouped sidebar |
| Dashboard | 10 equal figure cards in an uneven 7 + 3 grid; good "Needs attention" and receivables | No company header, filters or performance table |
| Project | Standard Odoo card showing "0 Tasks"; no project home page | **No tabbed project page** |
| Lists | Flat full-width Odoo lists | No card wrapper, two-line rows or mono money |
| Forms | Statusbar, ribbon and chatter; "Dec 19Clear" run together and "BS" wraps to its own line | Needs a cleaner header (the two faults are worth fixing regardless) |
| Colour | `cm_dashboard/static/src/overview.scss` still uses navy, teal and amber, not our brand tokens | Inconsistent today |
| Phone app (`/site`) | Large targets, bilingual, sync state | Already suited to site use. Keep it |

## 6. Building it in Odoo 19 (no core edits)

| Step | Work | Size |
|---|---|---|
| 1. Theme | New `cm_theme` addon: colour and radius SCSS variables, self-hosted fonts, cards, tables, badges, buttons; move dashboard colours to the same tokens | Small |
| 2. Sidebar | Extend the web client's navbar with an OWL template and SCSS in `cm_theme`. Check OCA for a 19.0 module first | Medium |
| 3. Dashboard | Rework `cm_dashboard`: header, joined figure strip, filters, performance table | Medium |
| 4. Project page | One OWL client action with the tabs, reading existing models | Medium to large, most value |
| 5. Dark mode, Ctrl+K polish | Odoo already has a Ctrl+K palette. Community has no dark mode as far as I know (not verified) | Later |

Lakh grouping is a language setting in Odoo, not code.

## 7. Decisions needed

1. `Construction_PRD_v2/DESIGN.md` is the authoritative theme. It already matches Sitora's colours closely; adopting the sidebar and new layouts goes beyond it, and the second developer should know.
2. Office app only (suggested), or the phone app too?
3. Dark mode now or later?

Take the layout ideas, not Sitora's name, logo, illustration or wording.

## 8. Logged-in app, clicked through (2026-12-20). Supersedes sections 1 and 3 where they differ

### 8.1 The idea that makes it simple: two sidebars, never a top menu
- **Company sidebar:** Home, Inbox, Projects, Finance, Inventory, Chats, Docs, Team, Insights; project shortcuts; Help, Settings.
- **Open a project and the sidebar is replaced:** "Back to app", project name and code, then only that project's work:
  Overview, Sites, Bill of quantities, Schedule, Today, Progress (Progress, Daily reports), Workforce (Team, Attendance, Payroll, Shifts,
  Labourer), Alerts, Resources (Overview, Stock, Stock movements, Transfers, Consumption, Material requests, Purchase orders, Deliveries,
  Quality checks, Equipment, Usage, Maintenance ...), Finance, Docs, Closeout.
- The user never picks the project again. Every screen inside is already filtered.

### 8.2 One page recipe, repeated everywhere
1. Header: icon or photo, title, page name, code chip, status badge, place, end date. **One** orange primary action at the right, rest under `...`.
2. Filters as small "Label value" buttons (Site, Time period).
3. A joined strip of 3 to 6 figures; the first is larger.
4. Segmented tabs with counts.
5. A table in a card: search, filter buttons, row menu. A detail panel at the right ("Pick a row to see it").
6. Empty state: icon, one bold sentence, one line saying what to do.
7. Loading: grey skeleton blocks in the shape of the page.

### 8.3 Project screens
| Screen | Primary action | Content |
|---|---|---|
| Overview | Edit project | Budget-used ring; project head; Measured / Reported / Certified %; timeline "At risk"; attendance; next actions; upcoming dates (All, Delayed, On track); "Needs attention" where **every line has a link that fixes it** |
| Bill of quantities | Import BOQ | Tabs Items, Cost summary, Variation orders. Tree table (A > A.1 > A.1.1) with coloured group rows, full specification, **start and end BS dates edited in the row**, column chooser, Undo, "Saved" (autosave) |
| Schedule | Create | Milestone status bar; "Regenerate from BOQ"; tabs Programme, Schedule, My tasks, Delayed, Site stops; planned / measured / reported / days behind |
| Today | Bulk attendance | Previous day and date picker; present, absent, work entries, materials; tabs Attendance, Materials used, Compiled day. Attendance is one tap per worker: Present, Absent, Late, Half day, Leave; overtime and reason in the row |
| Daily reports | Close today's log | Counts by Draft, Submitted, Approved. "Compiled day" is built from the day's records; **only weather, issues and notes are typed**. Recompile, Submit day, Export |
| Payroll | Create payroll run | Period, "This BS month", "Previous BS month"; net, workers, gross |
| Closeout | Complete | Checklist: final BOQ, pending payments, open issues, milestones, handover files, daily reports, each Ready or Needs review. Tabs for handover, delays and EOT, securities, attention |

### 8.4 Company screens
- **Home:** also has project performance (measured and budget bars, days overdue), timeline, attendance, stock shortages (`have / need`), overdue bills, spending chart, recent activity.
- **Payments, Deliveries, Stock, Vendors, Warehouses, Quality checks, Tickets:** the table-plus-detail recipe.
- **Settings:** tabs (Profile, Security, Company, Work calendar), then sub-tabs; each row is label and help text on the left, control on the right. Weekly holiday as day buttons. Language and theme (Light, Dark, System) per user.
- **Roles:** fixed roles (Accountant, Manager, Site engineer, Billing engineer, Site supervisor, Store keeper, Labour head, Viewer, Owner) with a permission count.

### 8.5 Why it feels easy (rules to copy)
1. One primary action per screen. 2. Context chosen once (the project). 3. Type only what the system cannot know.
4. Every warning links to its fix. 5. Edit in the table, not in a popup form. 6. Plain words ("Today", "Money on this project").

### 8.6 What this means for our Odoo app
| Priority | Change | Where |
|---|---|---|
| 1 | Sidebar replacing the top menu, with the project mode | new `cm_theme` (OWL override) |
| 2 | Project home with the figure strip and "Needs attention" links | `cm_dashboard` client action |
| 3 | Shared page header, figure strip, card table, empty state | `cm_theme`, reused by all screens |
| 4 | "Today" screen: one-tap attendance, materials, compiled daily log | `cm_dpr`, `cm_labour` |
| 5 | BOQ tree with in-row dates; closeout checklist | `cm_boq`, `cm_planning`; closeout is **new scope, check the PRD** |

### 8.7 Inbox, Docs, Chats, project menus
- **Inbox:** "Everything waiting for your decision, from every module." One table: name and type chip, why it waits and who raised it,
  project, days waiting, amount, severity; filters Queue and Project; count badge in the sidebar. **Highest value for little work:**
  our approvals already exist (`cm.draft.mixin`), only the single list is missing. Treat it as priority 2, beside the project home.
- **Docs:** folders at the left, filters (category, project, vendor, folder), grid or list of files, details panel; Upload document.
- **Chats:** the sidebar becomes the conversation list, with "Back to app". Odoo Discuss already covers this; only style it.
- **Project Finance menu:** Overview, Invoices, Running bills (RA), Measurement book, Billing terms, Payments, Expenses, Payroll, Budget,
  Account list, Journal entries (the list continued below the screen).
- **Project Docs menu:** Photos & videos, Docs.
