from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user


class ProcurementCase(TransactionCase):
    """Bridge B-7 from the mockups (M6): cement must be bought, aggregate is in the crusher yard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.engineer = new_test_user(env, "pr_engineer", groups="cm_base.group_site_engineer")
        cls.buyer = new_test_user(env, "pr_buyer", groups="cm_procurement.group_procurement")
        cls.accountant = new_test_user(env, "pr_accountant", groups="cm_ledger.group_accountant")
        cls.pm = new_test_user(env, "pr_pm", groups="cm_base.group_pm")
        cls.today = fields.Date.context_today(env.user)
        cls.project = env["project.project"].create({"name": "Bridge B-7", "privacy_visibility": "employees"})
        cls.project.user_id = cls.pm
        cls.project.message_subscribe(cls.engineer.partner_id.ids)
        cls.boss = new_test_user(env, "pr_boss", groups="cm_base.group_management")
        cls.code = env["cm.cost.code"].create({"project_id": cls.project.id, "code": "BR-P2", "name": "Pier P2"})
        cls.item = env["cm.boq.item"].create({"project_id": cls.project.id, "code": "2.1", "name": "Pier P2 footing", "unit": "cum",
                                              "quantity": 100, "rate": 15000, "budget_rate": 12000, "cost_code_id": cls.code.id})
        Product = env["product.product"]
        cls.cement = Product.create({"name": "Cement OPC 53", "is_storable": True, "uom_id": env.ref("cm_base.uom_bag").id})
        cls.aggregate = Product.create({"name": "Aggregate 20 mm", "is_storable": True,
                                        "uom_id": env.ref("uom.product_uom_cubic_meter").id})
        wh = env["stock.warehouse"].search([("company_id", "=", env.company.id)], limit=1)
        Location = env["stock.location"]
        cls.store = Location.create({"name": "Store B", "usage": "internal", "location_id": wh.lot_stock_id.id, "cm_project_id": cls.project.id})
        cls.yard = Location.create({"name": "Crusher yard", "usage": "internal", "location_id": wh.view_location_id.id, "cm_is_crusher": True})
        env["stock.quant"]._update_available_quantity(cls.aggregate, cls.yard, 40)
        env["stock.quant"]._update_available_quantity(cls.cement, cls.store, 120)
        Partner = env["res.partner"]
        cls.vendors = Partner.create([{"name": n} for n in ("Himalaya Supplies", "Everest Traders", "Koshi Cement")])

    def _request(self, cement=300, aggregate=12, user=None, **vals):
        lines = [(0, 0, {"product_id": p.id, "quantity": q}) for p, q in ((self.cement, cement), (self.aggregate, aggregate)) if q]
        return self.env["cm.requisition"].with_user(user or self.engineer).create({
            "project_id": self.project.id, "boq_item_id": self.item.id, "needed_by": self.today + timedelta(days=2),
            "line_ids": lines, **vals})

    def _approved(self, **kw):
        req = self._request(**kw)
        req.action_submit()
        req.with_user(self.pm).action_approve()
        return req

    def _order(self, price=800, **kw):
        """An approved purchase order for cement."""
        req = self._approved(aggregate=0, **kw)
        order = req.with_user(self.buyer).cm_create_quote(self.vendors[0])
        order.order_line.write({"price_unit": price, "tax_ids": [(5,)]})
        order.cm_choose("Lowest price")
        order.button_confirm()
        order.with_user(self.pm).button_approve()
        return order

    def _receive(self, order, qty):
        picking = order.sudo().picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=[]).button_validate()
        return picking

    def _bill(self, order, qty=None, price=None):
        order.sudo().action_create_invoice()
        bill = order.sudo().invoice_ids.sorted("id")[-1]
        line = bill.invoice_line_ids.filtered("purchase_line_id")
        bill.write({"invoice_date": self.today, "ref": f"V-{bill.id}"})
        if qty is not None:
            line.quantity = qty
        if price is not None:
            line.price_unit = price
        bill.action_post()
        return bill
