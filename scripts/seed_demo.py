"""Demo data from the PRD mockups (Bridge B-7). For a throwaway database only, never production.

docker compose run --rm -T odoo -- shell -d cm_demo --no-http < scripts/seed_demo.py
The last line printed is the password of every demo user: asha (engineer), bikash (manager), sunita (finance), gopal (buyer).
"""
import secrets
from datetime import timedelta

from odoo import fields

if env["project.project"].search_count([("name", "=", "Bridge B-7, Site B")]):
    raise SystemExit("Demo data is already there.")
password = secrets.token_urlsafe(12)
ref, today = env.ref, fields.Date.context_today(env.user)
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
client = env["res.partner"].create({"name": "Department of Roads (demo)"})
project = env["project.project"].create({"name": "Bridge B-7, Site B", "privacy_visibility": "employees", "partner_id": client.id, "user_id": bikash.id,
                                         "date_start": today - timedelta(days=10), "date": today + timedelta(days=200), "cm_report_due": 18.0})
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
env.cr.commit()
print(password)
