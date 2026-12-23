from datetime import timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged

from .common import ProcurementCase


@tagged("post_install", "-at_install")
class TestProcurement(ProcurementCase):
    def test_mixed_request_routes_each_line_on_its_own(self):
        """DESIGN M p6, mandatory: cement goes to purchasing, aggregate becomes a crusher transfer."""
        req = self._approved()
        cement, aggregate = (req.line_ids.filtered(lambda l: l.product_id == p) for p in (self.cement, self.aggregate))
        self.assertEqual((cement.route, cement.qty_purchase, cement.qty_crusher, cement.on_site_qty), ("purchase", 300, 0, 120))
        self.assertEqual((aggregate.route, aggregate.qty_crusher, aggregate.qty_purchase), ("crusher", 12, 0))
        transfer = aggregate.sudo().picking_id
        self.assertEqual((transfer.state, transfer.location_id, transfer.location_dest_id), ("draft", self.yard, self.store))
        self.assertFalse(cement.sudo().picking_id)
        # Planning only: nothing moved and nothing was bought.
        self.assertEqual(self.env["cm.supply"].stock(self.aggregate)[self.aggregate.id], 40)
        self.assertFalse(req.sudo().order_ids)

    def test_crusher_gives_what_it_has_and_the_rest_is_bought(self):
        line = self._approved(cement=0, aggregate=55).line_ids
        self.assertEqual((line.route, line.qty_crusher, line.qty_purchase), ("mixed", 40, 15))

    def test_issue_request_uses_the_site_store_first(self):
        line = self._approved(cement=150, aggregate=0, kind="issue").line_ids
        self.assertEqual((line.route, line.qty_store, line.qty_purchase), ("mixed", 120, 30))

    def test_only_the_manager_approves_and_rejection_needs_a_reason(self):
        req = self._request()
        req.action_submit()
        self.assertTrue(req.name.startswith("R-"))
        with self.assertRaises(AccessError):
            req.action_approve()
        with self.assertRaises(UserError):
            req.with_user(self.engineer).write({"state": "approved"})
        with self.assertRaises(UserError):
            req.with_user(self.engineer).line_ids[0].write({"quantity": 1})
        with self.assertRaises(UserError):
            req.with_user(self.pm).cm_reject(" ")
        req.with_user(self.pm).cm_reject("Order less cement")
        req.line_ids[0].write({"quantity": 200})  # the engineer can correct and resend
        req.action_submit()
        self.assertEqual((req.state, req.reject_reason), ("submitted", False))

    def test_request_checks_project_and_unit(self):
        other = self.env["project.project"].create({"name": "Other", "message_partner_ids": [(4, self.engineer.partner_id.id)]})
        with self.assertRaises(ValidationError):
            self._request(project_id=other.id)
        with self.assertRaises(ValidationError):
            self._request().line_ids[0].uom_id = self.env.ref("uom.product_uom_litre")

    def test_three_quotes_chosen_vendor_and_reason(self):
        req = self._approved(aggregate=0)
        quotes = [req.with_user(self.buyer).cm_create_quote(v) for v in self.vendors]
        with self.assertRaises(UserError):
            req.with_user(self.buyer).cm_create_quote(self.vendors[0])  # one quote per vendor
        for quote, price in zip(quotes, (800, 780, 820)):
            quote.order_line.price_unit = price
        with self.assertRaises(UserError):
            quotes[1].button_confirm()  # nobody chose yet
        with self.assertRaises(UserError):
            quotes[1].cm_choose("")
        quotes[1].cm_choose("Lowest price, delivers tomorrow")
        quotes[1].button_confirm()
        self.assertEqual((quotes[1].state, quotes[1].cm_quote_count), ("to approve", 3))
        with self.assertRaises(AccessError):
            quotes[1].button_approve()  # the buyer cannot approve
        quotes[1].with_user(self.pm).button_approve()
        self.assertEqual([q.state for q in quotes], ["cancel", "purchase", "cancel"])

    def test_partial_receipt_leaves_the_order_balance_open(self):
        order = self._order()
        self._receive(order, 200)
        self.assertEqual((order.order_line.product_qty, order.order_line.qty_received), (300, 200))
        open_picking = order.sudo().picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        self.assertEqual(open_picking.move_ids.product_uom_qty, 100)

    def test_price_history_and_jump_alert(self):
        self._order(price=800)
        self._order(price=900)
        stats = self.cement._cm_price_stats()
        self.assertEqual((stats["latest"], stats["lowest"], stats["average"], stats["count"]), (900, 800, 850, 2))
        quote = self._approved(aggregate=0).with_user(self.buyer).cm_create_quote(self.vendors[2])
        quote.order_line.price_unit = 1000
        self.assertFalse(quote.cm_price_warning)  # no threshold configured, so no alert is invented
        self.env.company.cm_price_jump_pct = 10
        self.env.invalidate_all()
        self.assertTrue(quote.cm_price_warning)

    def test_new_request_form_opens_before_a_work_item_is_chosen(self):
        form = Form(self.env["cm.requisition"].with_context(default_project_id=self.project.id))
        self.assertFalse(form.budget_known)

    def test_budget_left_counts_orders_once(self):
        self.assertEqual(self.item._cm_budget_left(), 1200000)
        self._order(price=800)  # 300 bags = 240,000 committed
        self.assertEqual(self.item._cm_budget_left(), 960000)
        self.env["cm.cost.ledger"].post({  # Developer A's issue event for 100 of those bags
            "event_id": "issue:t1", "project_id": self.project.id, "boq_item_id": self.item.id, "date": self.today,
            "cost_type": "material", "amount": 80000, "name": "Cement", "product_id": self.cement.id, "quantity": 100})
        self.assertEqual(self.item._cm_budget_left(), 960000)
        self.item.budget_rate = 0
        self.assertIsNone(self.item._cm_budget_left())  # not set is not zero

    def test_material_plan_compares_required_ordered_received_issued(self):
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 5, "wastage_pct": 2})
        order = self._order()
        self._receive(order, 200)
        plan = self.env["cm.material.plan"].search([("project_id", "=", self.project.id), ("product_id", "=", self.cement.id)])
        self.assertAlmostEqual(plan.required_qty, 510)
        self.assertEqual((plan.purchased_qty, plan.received_qty, plan.issued_qty), (300, 200, 0))
        self.assertFalse(plan.days_known)  # daily use not configured: no guess
        plan.write({"daily_use": 100, "lead_days": 7})
        plan.invalidate_recordset()
        self.assertIn("Reorder", plan.alert)

    def test_phone_request_is_idempotent_and_locked_after_sending(self):
        Req = self.env["cm.requisition"].with_user(self.engineer)
        data = {"uuid": "req-1", "project_id": self.project.id, "boq_item_id": self.item.id,
                "needed_by": str(self.today + timedelta(days=2)), "note": "pour planned Saturday",
                "lines": [{"uuid": "a", "product_id": self.cement.id, "quantity": 300},
                          {"uuid": "b", "product_id": self.aggregate.id, "quantity": 12}]}
        first = Req._cm_sync_push(data)
        data["lines"].pop()  # removed on the phone
        self.assertEqual(Req._cm_sync_push(data)["id"], first["id"])
        req = Req.browse(first["id"])
        self.assertEqual(req.line_ids.mapped("client_uuid"), ["a"])
        self.assertEqual(Req._cm_sync_push({**data, "submit": True})["state"], "submitted")
        self.assertIn("error", Req._cm_sync_push({**data, "note": "changed"}))
        with self.assertRaises(UserError):
            Req._cm_sync_push({"uuid": "x", "lines": [{"uuid": "q"}]})

    def test_manager_decides_from_the_phone(self):
        req = self._request()
        req.action_submit()
        Approval = self.env["cm.approval"]
        self.assertEqual(Approval.with_user(self.engineer).waiting(), [])
        card = next(c for c in Approval.with_user(self.pm).waiting() if c["kind"] == "requisition" and c["id"] == req.id)
        self.assertEqual((len(card["lines"]), card["budget_left"]), (2, 1200000))
        with self.assertRaises(AccessError):
            Approval.with_user(self.engineer).decide({"kind": "requisition", "id": req.id, "approve": True})
        decision = {"kind": "requisition", "id": req.id, "approve": True}
        self.assertEqual(Approval.with_user(self.pm).decide(decision)["state"], "approved")
        self.assertIn("error", Approval.with_user(self.pm).decide(decision))  # decided already: nothing happens twice

    def test_vendor_master(self):
        """M04: management keeps the vendor list, buyers use it and cannot change a vendor's details, sites do not see it."""
        menu = self.env.ref("cm_procurement.menu_cm_vendors")
        visible = {u: menu.id in self.env["ir.ui.menu"].with_user(u)._visible_menu_ids() for u in (self.boss, self.pm, self.buyer, self.engineer)}
        self.assertEqual(visible, {self.boss: True, self.pm: False, self.buyer: True, self.engineer: False})
        vendor = self.env[menu.action.res_model].with_user(self.boss).with_context(default_supplier_rank=1).create(
            {"name": "Narayani Steel", "vat": "301234567", "phone": "056-520000"})
        found = self.env["res.partner"].with_user(self.buyer).search([("supplier_rank", ">", 0), ("vat", "=", "301234567")])
        self.assertEqual(found, vendor)
        with self.assertRaises(AccessError):
            found.write({"vat": "300000000"})
        self.assertFalse(self.vendors[2].supplier_rank)
        self._approved(aggregate=0).with_user(self.buyer).cm_create_quote(self.vendors[2])
        self.assertTrue(self.vendors[2].supplier_rank)  # listed from the first quote, not only after a bill

    def test_buyer_cannot_approve_or_change_an_approved_order_through_the_api(self):
        """M04: the manager approves the price and quantity, so a buyer may not set the status or edit them afterwards.

        UserError includes AccessError: newer Odoo 19 builds refuse some of these themselves.
        """
        req = self._approved(aggregate=0)
        order = req.with_user(self.buyer).cm_create_quote(self.vendors[0])
        order.order_line.write({"price_unit": 800, "tax_ids": [(5,)]})
        order.cm_choose("Lowest price")
        with self.assertRaises(UserError), self.env.cr.savepoint():
            order.write({"state": "purchase"})
        with self.assertRaises(UserError), self.env.cr.savepoint():  # dropping the project must not avoid the manager
            order.write({"cm_project_id": False})
            order.button_approve()
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.env["purchase.order"].with_user(self.buyer).create({"partner_id": self.vendors[0].id, "cm_project_id": self.project.id, "state": "purchase"})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.env["purchase.order"].with_user(self.buyer).with_context(default_state="purchase").create({"partner_id": self.vendors[0].id, "cm_project_id": self.project.id})
        order.button_confirm()
        self.assertEqual(order.state, "to approve")
        order.with_user(self.pm).button_approve()
        line = order.order_line
        for name, edit in {"price": lambda: line.write({"price_unit": 950}), "quantity": lambda: line.write({"product_qty": 900}),
                           "new line": lambda: line.copy({"order_id": order.id}), "through the order": lambda: order.write({"order_line": [(1, line.id, {"price_unit": 950})]}),
                           "leave the project": lambda: order.write({"cm_project_id": False})}.items():
            with self.subTest(name), self.assertRaises(AccessError), self.env.cr.savepoint():
                edit()
        self.assertEqual((line.price_unit, line.product_qty, len(order.order_line)), (800, 300, 1))
        order.write({"partner_ref": "HS-77"})  # the vendor's own number is still the buyer's to fill in
        line.with_user(self.pm).write({"product_qty": 310})
        self._receive(order, 310)
        self.assertEqual(line.qty_received, 310)
