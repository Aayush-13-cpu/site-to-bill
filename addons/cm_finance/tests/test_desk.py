from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.cm_procurement.tests.common import ProcurementCase


@tagged("post_install", "-at_install")
class TestDesk(ProcurementCase):
    """The work pages in /site: each role finds its own features there, and only those."""

    def _ref(self, user, menu, **extra):
        name = self.env.ref(menu).name
        ref = next((i["ref"] for g in self.env["cm.desk"].with_user(user).menu() for i in g["items"] if i["title"] == name), None)
        self.assertTrue(ref, f"{user.login} has no {name}")
        return {**ref, "kind": "form", **extra}

    def _titles(self, user):
        return {i["title"] for g in self.env["cm.desk"].with_user(user).menu() for i in g["items"]}

    @staticmethod
    def _cell(form, name):
        return next((f for s in form["sections"] for f in s["fields"] if f["name"] == name), None)

    @staticmethod
    def _buttons(form):
        return [b["name"] for b in form["buttons"]]

    def test_each_role_has_its_features(self):
        qs = new_test_user(self.env, "pr_qs", groups="cm_base.group_qs")
        money = {"Payroll", "Wage Rates", "Loans", "Journal Entries", "Site Expenses"}
        for user, has, has_not in (
            (self.engineer, {"Daily Site Logs", "Material Requests", "BOQ"}, money | {"Purchase Orders", "Vendor Bills", "Subcontracts", "Reports", "RA / IPC Bills"}),
            (self.buyer, {"Material Requests", "Purchase Orders", "Vendors", "Material Plan"}, money | {"Daily Site Logs", "Subcontracts"}),
            (self.accountant, money | {"Vendor Bills", "Subcontracts", "Reports", "RA / IPC Bills", "Cost Ledger"}, {"Daily Site Logs", "Purchase Orders", "Audit Trail"}),
            (qs, {"Measurement Book", "RA / IPC Bills", "BOQ"}, money | {"Purchase Orders", "Vendor Bills"}),
            (self.pm, {"Purchase Orders", "Vendor Bills", "Subcontracts", "RA / IPC Bills", "Reports", "Daily Site Logs"}, money | {"Audit Trail"}),
        ):
            titles = self._titles(user)
            self.assertFalse((has - titles) | (has_not & titles), user.login)
        everything = set().union(*(self._titles(u) for u in (self.engineer, self.buyer, self.accountant, qs, self.pm)))
        self.assertFalse(everything & {"Dashboard", "Overview", "Company Details", "Units of Measure", "Setup"})
        for user in (self.boss, self.env.ref("base.user_admin")):
            self.assertFalse(everything - self._titles(user), user.login)

    def test_every_page_opens(self):
        order = self._order()
        self._receive(order, 100)
        self._bill(order, qty=100)
        qs = new_test_user(self.env, "pr_qs", groups="cm_base.group_qs")
        self.project.message_subscribe(qs.partner_id.ids)
        for user in (self.engineer, self.buyer, self.accountant, qs, self.pm, self.boss):
            desk = self.env["cm.desk"].with_user(user)
            for item in (i for g in desk.menu() for i in g["items"] if "ref" in i):
                with self.subTest(user=user.login, page=item["title"]):
                    ref = item["ref"]
                    if ref["kind"] == "list":
                        page = desk.rows(ref)
                        for row in page["rows"][:2]:
                            desk.form({**ref, "kind": "form", "id": row["id"]})
                        if page["create"]:
                            desk.form({**ref, "kind": "form", "id": False})
                    else:
                        desk.form(ref)

    def test_expense_from_entry_to_posting(self):
        desk = self.env["cm.desk"].with_user(self.accountant)
        ref = self._ref(self.accountant, "cm_finance.menu_cm_expense")
        other = self.env["project.project"].create({"name": "Other"})
        self.env["cm.cost.code"].create({"project_id": other.id, "code": "OT-1", "name": "Other code"})
        codes = desk.options(ref, "cost_code_id", "", {"project_id": self.project.id})
        self.assertEqual([c["id"] for c in codes], self.code.ids)  # limited as on the office form
        form = desk.save(ref, {"project_id": self.project.id, "name": "Tea", "amount": 500, "cost_code_id": self.code.id, "boq_item_id": self.item.id})
        ref["id"] = form["id"]
        self.assertEqual(self._buttons(form), ["action_submit"])
        with self.assertRaises(AccessError):  # a button that is not on the page now
            desk.press(ref, "action_post")
        desk.press(ref, "action_submit")
        self.assertIn("action_post", self._buttons(desk.form(ref)))
        with self.assertRaises(UserError):  # the model's own lock still decides
            desk.save(ref, {"amount": 1})

    def test_request_becomes_an_order(self):
        buyer, pm = (self.env["cm.desk"].with_user(u) for u in (self.buyer, self.pm))
        ref = self._ref(self.engineer, "cm_procurement.menu_cm_requisition")
        lines = {"rows": [{"id": False, "values": {"product_id": self.cement.id, "quantity": 5}}], "removed": []}
        engineer = self.env["cm.desk"].with_user(self.engineer)
        vals = {"project_id": self.project.id, "boq_item_id": self.item.id, "needed_by": str(self.today)}
        self.assertEqual(self._cell(engineer.form(ref), "line_ids")["rows"], [])  # no ghost line on a new form
        self.assertEqual(len(self._cell(engineer.form(ref, {**vals, "line_ids": lines}), "line_ids")["rows"]), 1)
        ref["id"] = engineer.save(ref, {**vals, "line_ids": lines})["id"]
        engineer.press(ref, "action_submit")
        self.assertNotIn("action_approve", self._buttons(engineer.form(ref)))
        pm.press(ref, "action_approve")
        wizard = buyer.press(ref, "action_new_quote")["ref"]
        wizard["id"] = buyer.save(wizard, {"vendor_ids": [{"id": self.vendors[0].id}]})["id"]
        buyer.press(wizard, "action_create")
        order = self.env["purchase.order"].search([("cm_requisition_id", "=", ref["id"])])
        self.assertEqual(order.order_line.product_qty, 5)
        page = self._ref(self.buyer, "cm_procurement.menu_cm_orders", id=order.id)
        line = {"rows": [{"id": order.order_line.id, "values": {"price_unit": 800, "tax_ids": []}}], "removed": []}
        self.assertEqual(self._cell(buyer.form(page, {"order_line": line}), "amount_total")["value"], 4000)  # shown before saving
        self.assertEqual(order.amount_total, 0)
        self.assertEqual(self._cell(buyer.save(page, {"order_line": line}), "amount_total")["value"], 4000)

    def test_ask_for_a_revision(self):
        site = self.env["cm.location"].create({"name": "Pier", "project_id": self.project.id})
        entry = self.env["cm.measurement"].create({"location_id": site.id, "project_id": self.project.id, "boq_item_id": self.item.id, "mb_no": "1", "mb_page": "1", "manual_qty": 2})
        ref = self._ref(self.engineer, "cm_billing.menu_cm_measurement", id=entry.id)
        desk = self.env["cm.desk"].with_user(self.engineer)
        self.assertNotIn("cm_ask_revision", self._buttons(desk.form(ref)))  # not locked yet
        entry.action_approve()
        ask = desk.press(ref, "cm_ask_revision")["ref"]
        self.assertEqual(desk.form(ask)["buttons"], [])
        ask["id"] = desk.save(ask, {"reason": "3 m³, not 2"})["id"]
        self.env["cm.desk"].with_user(self.pm).press(ask, "action_approve")
        self.assertEqual(entry.state, "draft")

    def test_nothing_beyond_the_role(self):
        other = self.env["project.project"].create({"name": "Other"})
        item = self.env["cm.boq.item"].create({"project_id": other.id, "code": "9", "name": "Other work", "unit": "cum", "quantity": 1, "rate": 1})
        desk = self.env["cm.desk"].with_user(self.engineer)
        for ref in ({"model": "account.move"}, {"model": "cm.payroll"}, {"model": "cm.boq.item", "id": item.id}):
            with self.assertRaises(AccessError):
                desk.form(ref)
        self.assertNotIn(item.id, [r["id"] for r in desk.rows({"model": "cm.boq.item"})["rows"]])
        with self.assertRaises(AccessError):  # a field that is not on the form
            self.env["cm.desk"].with_user(self.accountant).save(self._ref(self.accountant, "cm_finance.menu_cm_expense"), {"move_id": 1, "company_id": 1})
        with self.assertRaises(AccessError):
            desk.press({"model": "cm.boq.item", "id": self.item.id}, "unlink")
        with self.assertRaises(UserError):
            desk.form({"model": "no.such.model"})
