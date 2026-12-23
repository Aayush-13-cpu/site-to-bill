"""Demo data from the PRD mockups (Bridge B-7). For a throwaway database only, never production.

docker compose run --rm -T odoo -- shell -d cm_demo --no-http < scripts/seed_demo.py
The last line printed is the password of every demo user: asha (engineer), bikash (manager), sunita (finance), gopal (buyer), ramesh (storekeeper),
hira (crusher manager, no crusher yet).
"""
import secrets
from datetime import timedelta

from odoo import fields

if env["project.project"].search_count([("name", "=", "Bridge B-7, Site B")]):
    raise SystemExit("Demo data is already there.")
password = secrets.token_urlsafe(12)
ref, today = env.ref, fields.Date.context_today(env.user.with_context(tz="Asia/Kathmandu"))  # the same day as the phones
npr = ref("base.NPR")
npr.active = True
if not env["account.move"].search_count([]):
    env.company.currency_id = npr
env.company.write({"name": "Demo Construction Pvt. Ltd.", "cm_price_jump_pct": 10})


def user(login, name, *groups):
    return env["res.users"].create({"login": login, "name": name, "password": password, "tz": "Asia/Kathmandu",
                                    "group_ids": [(6, 0, [ref(g).id for g in ("base.group_user", *groups)])]})


asha = user("asha", "Asha Rai", "cm_base.group_site_engineer")
bikash = user("bikash", "Bikash Shrestha", "cm_base.group_pm")
sunita = user("sunita", "Sunita Karki", "cm_ledger.group_accountant")
gopal = user("gopal", "Gopal Thapa", "cm_procurement.group_procurement")
ramesh = user("ramesh", "Ramesh Lama", "cm_base.group_storekeeper")
user("hira", "Hira Gurung", "cm_base.group_crusher")
client = env["res.partner"].create({"name": "Department of Roads (demo)"})
project = env["project.project"].create({"name": "Bridge B-7, Site B", "privacy_visibility": "employees", "partner_id": client.id, "user_id": bikash.id,
                                         "date_start": today - timedelta(days=10), "date": today + timedelta(days=200), "cm_report_due": 18.0})
project.message_subscribe((asha | ramesh).partner_id.ids)  # site roles see only the projects they are assigned to
pier = env["cm.location"].create({"name": "Pier P2", "project_id": project.id})
unit = {u: ref(x).id for u, x in (("bag", "cm_base.uom_bag"), ("kg", "uom.product_uom_kgm"), ("m3", "uom.product_uom_cubic_meter"))}
Product, Boq = env["product.product"], env["cm.boq.item"]
cement, steel, aggregate = (Product.create({"name": n, "is_storable": True, "uom_id": unit[u]}) for n, u in (
    ("Cement OPC 53", "bag"), ("Rebar 16 mm, Fe500", "kg"), ("Aggregate 20 mm", "m3")))
items = {}
for code, name, u, qty, rate, budget, cc in (("2.1", "Pier P2 footing, M25 concrete", "cum", 480, 15500, 13200, "BR-P2-CON"), ("2.2", "Rebar fixing, Fe500", "mt", 50, 142000, 121000, "BR-P2-STL"),
                                             ("2.3", "Pier P2 shuttering", "sqm", 1200, 950, 780, "BR-P2-SHU")):
    cost_code = env["cm.cost.code"].create({"project_id": project.id, "code": cc, "name": name})
    items[code] = Boq.create({"project_id": project.id, "code": code, "name": name, "unit": u, "quantity": qty, "rate": rate, "budget_rate": budget, "cost_code_id": cost_code.id})
env["cm.recipe.line"].create([{"boq_item_id": items["2.1"].id, "product_id": cement.id, "quantity": 7.5}, {"boq_item_id": items["2.2"].id, "product_id": steel.id, "quantity": 1000}])
env["cm.activity"].create([{"project_id": project.id, "boq_item_id": items[c].id, "duration": d} for c, d in (("2.1", 20), ("2.2", 20), ("2.3", 20))])
warehouse = env["stock.warehouse"].search([("company_id", "=", env.company.id)], limit=1)
if "cm_location_id" in env["stock.warehouse"]._fields:  # a real store for the phone; the site owns it
    store = env["stock.warehouse"].create({"name": "Store B", "code": "SB", "cm_location_id": pier.id}).lot_stock_id
else:
    store = env["stock.location"].create({"name": "Store B", "usage": "internal", "location_id": warehouse.lot_stock_id.id, "cm_project_id": project.id})
yard = env["stock.location"].create({"name": "Crusher yard", "usage": "internal", "location_id": warehouse.view_location_id.id, "cm_is_crusher": True})
for product, where, qty in ((cement, store, 120), (steel, store, 3240), (aggregate, store, 90), (aggregate, yard, 400)):
    env["stock.quant"]._update_available_quantity(product, where, qty)
env["cm.material.plan"]._cm_ensure(project, aggregate)
for product, use, lead in ((cement, 80, 2), (steel, 810, 1), (aggregate, 10, 1)):
    env["cm.material.plan"].search([("project_id", "=", project.id), ("product_id", "=", product.id)]).write({"daily_use": use, "lead_days": lead})
env["maintenance.equipment"].create([{"name": "Excavator EX-03"}, {"name": "Transit mixer TM-02"}])
env["hr.employee"].create([{"name": n, "cm_trade": t} for n, t in (("Hari Tamang", "mason"), ("Sita Magar", "bar_bender"), ("Ram Chaudhary", "helper"))])
for trade, daily, ot in (("mason", 1300, 220), ("bar_bender", 1350, 230), ("helper", 950, 160)):  # demo figures
    env["cm.wage.rate"].create({"trade": trade, "daily_rate": daily, "ot_rate": ot, "date_from": today - timedelta(days=60)}).action_approve()
vendors = env["res.partner"].create([{"name": n} for n in ("Himalaya Supplies", "Everest Traders", "Koshi Cement")])


def request(**kw):
    req = env["cm.requisition"].with_user(asha).create({"project_id": project.id, "boq_item_id": items["2.1"].id, "needed_by": today + timedelta(days=2), **kw})
    req.action_submit()
    return req


first = request(line_ids=[(0, 0, {"product_id": cement.id, "quantity": 400})])
first.with_user(bikash).action_approve()
for vendor, price in zip(vendors, (815, 790, 840)):
    first.with_user(gopal).cm_create_quote(vendor).order_line.write({"price_unit": price, "tax_ids": [(5,)]})
first.order_ids[1].with_user(gopal).cm_choose("Lowest price, delivers in two days")
first.order_ids[1].with_user(gopal).button_confirm()
request(priority="urgent", note="pour planned Saturday", line_ids=[(0, 0, {"product_id": cement.id, "quantity": 300}), (0, 0, {"product_id": aggregate.id, "quantity": 12})])
# Finance demo: accounts, yesterday's approved report, a certified bill, an expense and a loan. Rates are demo figures.
if "cm.site.expense" in env:
    Account = env["account.account"]
    for i, (field, kind) in enumerate((("income", "income"), ("vat", "liability_current"), ("tds", "asset_current"), ("retention", "asset_current"), ("advance", "liability_current"),
                                       ("sub_retention", "liability_current"), ("sub_expense", "expense"), ("site_expense", "expense"), ("loan", "liability_non_current"),
                                       ("interest", "expense"), ("worker_advance", "asset_current"), ("wage_expense", "expense"), ("wage_payable", "liability_current"))):
        name = f"cm_{field}_account_id"
        env.company[name] = Account.create({"code": f"NP{i:02d}", "name": env.company._fields[name].string.replace(" account", ""), "account_type": kind})
    project.write({"cm_retention_pct": 5, "cm_tds_pct": 1.5, "cm_vat_pct": 13, "cm_payment_days": 42, "cm_billing_terms_confirmed": True})
    worker = env["hr.employee"].search([("name", "=", "Hari Tamang")])
    for days_ago, concrete, rebar in ((3, 22, 2.4), (2, 24, 2.2), (1, 20, 2.5)):
        day = today - timedelta(days=days_ago)
        log = env["cm.site.log"].create({"project_id": project.id, "date": day, "weather": "clear", "work_ids": [
            (0, 0, {"boq_item_id": items["2.1"].id, "location_id": pier.id, "quantity": concrete}), (0, 0, {"boq_item_id": items["2.2"].id, "location_id": pier.id, "quantity": rebar})],
            "labour_ids": [(0, 0, {"trade": "mason", "employee_id": worker.id, "boq_item_id": items["2.1"].id, "ot_hours": 2}), (0, 0, {"trade": "helper", "headcount": 14, "gang": "Ram", "boq_item_id": items["2.1"].id})],
            "equipment_ids": [(0, 0, {"equipment_id": env["maintenance.equipment"].search([("name", "=", "Excavator EX-03")]).id, "hours_worked": 6, "idle_hours": 2, "fuel_litres": 60})]})
        log.action_submit()
        log.action_approve()
        env["cm.cost.ledger"].post({"event_id": f"demo:{days_ago}", "project_id": project.id, "boq_item_id": items["2.1"].id, "date": day, "cost_type": "material", "amount": concrete * 7.5 * 800,
                                    "name": "Cement issued", "product_id": cement.id, "quantity": concrete * 7.5, "uom_id": cement.uom_id.id})
    env["cm.measurement"].cm_generate_from_site_work(project.id).action_approve()
    bill = env["cm.bill"].create({"project_id": project.id, "period_to": today})
    bill.action_submit()
    bill.action_certify()
    bill.action_post_invoice()
    expense = env["cm.site.expense"].create({"project_id": project.id, "name": "Binding wire", "amount": 4500, "boq_item_id": items["2.2"].id})
    expense.action_submit()
    expense.action_post()
    env["cm.loan"].create({"name": "Excavator loan", "partner_id": env["res.partner"].create({"name": "Demo Bank"}).id, "principal": 8000000, "annual_rate": 11, "months": 48, "first_due": today + timedelta(days=12)}).action_plan()
if "cm_plant_code_id" in project._fields:
    project.cm_plant_code_id = env["cm.cost.code"].create({"project_id": project.id, "code": "BR-PLANT", "name": "Machines", "is_overhead": True})
    env["maintenance.equipment"].search([("name", "=", "Excavator EX-03")]).hourly_cost = 4200
# Tender demo: a bid with rate analysis, the bridge contract, a guarantee about to expire, a variation and an extension.
if "cm.tender" in env:
    bank = env["res.partner"].search([("name", "=", "Demo Bank")], limit=1)
    contract = env["cm.contract"].create({"name": "RD-12/2083", "project_id": project.id, "partner_id": client.id, "amount": 15680000, "signed_on": today - timedelta(days=20),
                                          "start": today - timedelta(days=10), "completion": today + timedelta(days=200)})
    env["cm.guarantee"].create([{"name": "PG-4471", "kind": "performance", "partner_id": bank.id, "contract_id": contract.id, "amount": 784000, "issue_date": today - timedelta(days=20), "expiry": today + timedelta(days=12)},
                                {"name": "CAR-220", "kind": "insurance", "partner_id": env["res.partner"].create({"name": "Demo Insurance"}).id, "contract_id": contract.id, "amount": 15680000,
                                 "issue_date": today - timedelta(days=20), "expiry": today + timedelta(days=345)}])
    variation = env["cm.variation"].create({"contract_id": contract.id, "name": "Retaining wall at abutment A1", "code": "V1", "unit": "cum", "quantity": 40, "rate": 16200, "instruction_ref": "SI-14"})
    variation.action_submit()
    env["cm.claim"].create({"contract_id": contract.id, "name": "Late handover of site", "days_claimed": 18, "instruction_ref": "DoR/318"}).action_submit()
    tender = env["cm.tender"].create({"name": "Karnali approach road, 4.2 km", "partner_id": client.id, "reference": "EGP-2083-0177", "deadline": fields.Datetime.now() + timedelta(days=5), "client_estimate": 98000000})
    env["cm.estimate"].create({"name": "Karnali road, first estimate", "tender_id": tender.id, "overhead_pct": 8, "profit_pct": 12, "line_ids": [
        (0, 0, {"code": "1.1", "name": "Excavation in ordinary soil", "unit": "cum", "quantity": 18500, "cost_ids": [
            (0, 0, {"kind": "equipment", "name": "Excavator", "quantity": 0.02, "unit": "hour", "rate": 3800}), (0, 0, {"kind": "labour", "name": "Helper", "quantity": 0.05, "unit": "day", "rate": 950})]}),
        (0, 0, {"code": "1.2", "name": "Sub-base, crushed aggregate", "unit": "cum", "quantity": 6200, "cost_ids": [
            (0, 0, {"kind": "material", "name": "Aggregate", "quantity": 1.28, "unit": "cum", "rate": 1650}), (0, 0, {"kind": "equipment", "name": "Roller and grader", "quantity": 0.04, "unit": "hour", "rate": 4200})]})]})
env.cr.commit()
print(password)
