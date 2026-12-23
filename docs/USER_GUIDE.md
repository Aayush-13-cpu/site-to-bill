# Quick guide

One page per job. Read only yours.

The phone app is at your company's address followed by `/site`. Open it once with internet and log in, then add it to the Home
screen. **Android (Chrome):** menu, then **Add to Home screen**. **iPhone (Safari):** Share, then **Add to Home Screen**. Open it once
from the new icon while you still have internet, and log in again if it asks. After that it works without a signal. Everything you save stays on the phone until it is sent.

| On the phone you see | It means |
|---|---|
| Synced | The office has it |
| Waiting to send, or Offline | It is saved on this phone and goes by itself when there is a signal |
| Needs attention | The office system refused it. Open it to see why, correct it and send again |

Do not clear the browser's data while something is waiting. Use **नेपाली / English** under More to change the language.

## Who opens what

| Login | Opens |
|---|---|
| Administrator (sees and does everything, no role needed), or someone they gave the role **Management / Owner** | The office pages (`/odoo`) and the phone app |
| Everyone else | Only `/site`, on the page for their role. An office address sends them back there |

**Work** in the app lists every page of your role: open a list, search, tap **New**, fill in, **Save**, then use the buttons such as **Approve** or **Post**.
Finance, purchasing, auditors and quantity surveyors start there; others find it in the bottom bar or on their home page. The administrator has all of
them. These pages need a signal. The daily report, requests, store and crusher figures also work without one.

Jobs below that start with **Construction >**, **Procurement >** or **Crusher >** name the office menu. In the app, the page has the same name under **Work**.
Set-up, configuration and the Overview are only in the office.

**Give people their projects.** Until then they see none.

- **Project manager:** open the project and choose them as **Project Manager**. They see that project only.
- **Site engineer, storekeeper, supervisor, quantity surveyor:** Site Locations > the site > **Assigned users**, or add them as a follower of the project.
- **Finance, purchasing, auditor and crusher manager** work for the whole company, so they are not limited to a project.

## Admin: start a project

1. **Once:** Construction > Configuration > **Company Details**, then **Finance Setup**.
2. **Each project:** Construction > **Upload BOQ** > New. Choose or create the project, add the BOQ as PDF, Excel, CSV or photo, and click
   **Read BOQ**. All pages go in one file. A long scan continues in the background.
3. **Review.** Change, add, delete or reorder items. Red lines need a look: the number was not clear, or quantity x rate is not the printed
   amount. Correct the line, or tick **Checked** if it is right. The page also says which item numbers are missing and whether the total matches.
4. **Save to BOQ.** Units, a cost code for each item and the first site are created if they do not exist. Uploading again never changes items
   that are already there. You can still edit them under Construction > BOQ.

A PDF or photo needs a table with ruled lines. Numbers are always checked; compare the descriptions yourself.

## Site engineer

1. Open **Daily report** and follow the steps: Work, Labour, Machines, Photos.
2. Enter today's quantity for each work item. Yesterday's workers can be copied.
3. Tap **Send report** before the report time shown on the home screen.
4. To get material, open **Request material**. The app suggests what today's work needs. Check it, choose the date, and send.

A sent report is locked. If something is wrong, ask the office to send it back. Once it is approved, it needs a revision: open the
report under **Work > Daily Site Logs**, tap **Ask for a revision** and say what is wrong.

## Storekeeper

1. **Receive:** choose the order or truck, enter what really arrived, and take a photo of the challan. Mark what is damaged or short.
2. **Issue:** choose the material, the work item and who takes it. The app warns you when it is more than the work needs.
3. **Transfer** sends stock to another site. The other store must receive it.
4. **Count:** enter what you counted. The difference is kept for the office to decide.

## Manager

**On the phone,** open **Approvals**. Each card shows the quantity, the price and the budget left. Approve, or reject with a reason. Approvals
made offline are sent later, and the office checks them again at that moment.

**In the office** (administrator and management), start at **Construction > Overview**. "Needs attention" lists what is late, over budget, expiring or does not match.
Click a line to open it.

**Revisions.** Approved records are locked. Anyone can ask to change one with **Ask for a revision**, on the record under **Work** or on the Overview, giving the reason.
The request appears under "Needs attention". **Approve and reopen** turns the record back into a draft, to correct and approve again;
**Reject** needs a note. The reason is kept on the record. All requests are under **Construction > Revisions**. This works today for daily
logs, measurement entries and submitted bills. A certified bill stays final: correct it in the next bill.

## Quantity surveyor

1. **BOQ:** import from Excel, then connect each item to a cost code.
2. **Daily Site Logs:** check and approve. The measurement entries come from the approved reports.
3. **Measurement Book:** check and approve.
4. **Bills:** choose the project and the date. Quantities, retention, advance, TDS and VAT are filled in. Submit, then print.
5. **Contracts:** tenders, estimates, guarantees, variations and extensions of time. Extra work can be billed after its variation is approved.

## Crusher manager

The office gives you the role **Crusher Manager** and assigns you to your crusher (Site Locations > the crusher > Assigned users). You see
only your own crusher. Your phone shows its stock, today's production and loads, also without a signal.

Tap **Record production or a load** on your phone (needs a signal). The administrator can do the same, there or in the office **Crusher** app:

1. **Crusher > My Crushers:** open your crusher to see stock by grade, production, dispatches and the permit. You can edit its name, permit,
   royalty and the material of each grade, add grades, and add a new crusher. Only the office changes who manages it.
2. **Record production:** enter the raw material, the grades produced and the running hours, then confirm.
3. **Dispatch** on a grade, or **Dispatch truck:** enter the truck and the tonnes. The site store receives the same load.

## Equipment (project manager for their own projects, management for all)

1. **Construction > Equipment > Machines > New** (in the app: **Work > Machines**): choose the **Assigned site** and **Owned by company**, **Personally owned** (and by whom) or **Rental**.
2. For a rental, open the **Rental** tab and add the vendor, rate, basis and start date. A per-hour rate is charged to the site when
   **Hourly cost** is empty; for day, month or trip rates, set the Hourly cost.

## Buyer

1. **Procurement > Requests:** open an approved request and create quotes for up to three vendors.
2. Compare, click **Choose** and write why.
3. Send the order for approval. A price jump is shown before you order.
4. After that, only the manager can change the vendor, price or quantity. To correct something, ask the manager to reject the order.

## Finance

1. **Configuration > Finance Setup:** set the accounts and rates first. Nothing is guessed.
2. **Vendor bills:** a bill must match the order and the receipt before the manager can approve payment.
3. **Wages:** approved attendance becomes wages. Calculate the payroll, have it approved, then post it.
4. **Project:** set a machine cost code under Site reporting, so machine hours reach the project's cost.
5. **Finance > Reports:** cost and profit by project, cash forecast, trial balance, income statement, balance sheet, cash flow and changes
   in equity. Choose a period. **Export CSV** (office) opens in Excel.
6. To close a month, set **Closed up to** in Finance Setup. After that, nobody can post into it.
