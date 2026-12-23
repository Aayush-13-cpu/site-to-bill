from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.cm_procurement.tests.common import ProcurementCase


@tagged("post_install", "-at_install")
class TestJointGate(ProcurementCase):
    """ROADMAP P1 joint exit gate: request, PO, partial receipt, issue, matched bill, payment. Both developers' real code."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.keeper = new_test_user(env, "gate_keeper", groups="cm_base.group_storekeeper")
        cls.project.message_subscribe(cls.keeper.partner_id.ids)
        (cls.store | cls.yard).write({"cm_project_id": False, "cm_is_crusher": False})  # use real cm_store warehouses instead
        site = env["cm.location"].create({"name": "Site B", "project_id": cls.project.id, "site_type": "site"})
        quarry = env["cm.location"].create({"name": "Crusher", "project_id": cls.project.id, "site_type": "crusher"})
        Warehouse = env["stock.warehouse"]
        cls.site_wh = Warehouse.create({"name": "Site B store", "code": "SB", "cm_location_id": site.id})
        cls.crusher_wh = Warehouse.create({"name": "Crusher yard", "code": "CR", "cm_location_id": quarry.id})
        env["stock.quant"]._update_available_quantity(cls.aggregate, cls.crusher_wh.lot_stock_id, 40)
        env["stock.quant"]._update_available_quantity(cls.cement, cls.store, -120)  # opening stock had no cost; start clean
        cls.cement.categ_id = env["product.category"].create({"name": "Average cost", "property_cost_method": "average"})

    def _op(self, op_id, action, payload):
        result, = self.env["cm.sync.operation"].with_user(self.keeper)._cm_push([{"op_id": op_id, "action": action, "payload": payload}])["results"]
        return result

    def _cost(self):
        return self.env["cm.cost.ledger"].costs([("cm_project_id", "=", self.project.id)])

    def test_request_to_payment(self):
        req = self._approved()
        self.assertEqual(req.line_ids.mapped("route"), ["purchase", "crusher"])
        order = req.with_user(self.buyer).cm_create_quote(self.vendors[0])
        self.assertEqual(order.sudo().picking_type_id.warehouse_id, self.site_wh)  # goods go to this site's store
        order.order_line.write({"price_unit": 800, "tax_ids": [(5,)]})
        order.cm_choose("Only vendor with stock")
        order.button_confirm()
        order.with_user(self.pm).button_approve()

        masters = self.env["cm.site.log"].with_user(self.keeper)._cm_sync_masters()
        ready = [a for a in masters["store_attention"] if a["kind"] == "ready" and a["store_id"] == self.site_wh.id]
        self.assertEqual([(a["reference"], a["quantity"], a["source"]) for a in ready], [(req.name, 12, "crusher")])
        line = next(r for r in masters["open_receipts"] if r["reference"] == order.name)
        receipt = {"uuid": "g-r1", "receipt_line_id": line["id"], "store_id": self.site_wh.id, "quantity": 200, "vehicle": "Lu 3 Kha 4821",
                   "challan": "CH-77310", "condition": "good"}
        first = self._op("g1", "stock.receipt", receipt)
        self.assertEqual(first["status"], "applied", first)
        self.assertEqual(self._op("g1", "stock.receipt", receipt)["status"], "duplicate")  # timeout after commit
        self.assertEqual((order.order_line.qty_received, order.order_line.product_qty), (200, 300))
        self.assertEqual(self._cost(), {})  # bought is not spent on the work yet

        issue = {"uuid": "g-i1", "store_id": self.site_wh.id, "product_id": self.cement.id, "boq_item_id": self.item.id, "quantity": 50, "recipient": "Foreman"}
        self.assertEqual(self._op("g2", "stock.issue", issue)["status"], "applied")
        self._op("g2", "stock.issue", issue)
        self._op("g3", "stock.issue", issue)  # same record under a new operation id
        self.assertEqual(self._cost(), {"material": 40000})  # 50 bags at the average cost of 800, once
        self.assertEqual(self._op("g4", "stock.issue", {**issue, "uuid": "g-i2", "quantity": 999})["status"], "rejected")

        bill = self._bill(order, qty=300)
        with self.assertRaises(UserError):
            bill.with_user(self.pm).action_cm_approve_payment()
        bill.button_draft()
        bill.invoice_line_ids.quantity = 200
        bill.action_post()
        bill.with_user(self.pm).action_cm_approve_payment()
        self.env["account.payment.register"].with_user(self.accountant).with_context(
            active_model="account.move", active_ids=bill.ids).create({}).action_create_payments()
        self.assertEqual(bill.amount_residual, 0)
        self.assertEqual(self._cost(), {"material": 40000})  # paying adds no second cost

    def test_issue_without_a_known_cost_is_flagged_not_guessed(self):
        self.env["stock.quant"]._update_available_quantity(self.aggregate, self.site_wh.lot_stock_id, 10)
        result = self._op("n1", "stock.issue", {"uuid": "n-i1", "store_id": self.site_wh.id, "product_id": self.aggregate.id,
                                                "boq_item_id": self.item.id, "quantity": 5})
        self.assertEqual(result["status"], "applied")
        move = self.env["stock.move"].browse(result["result"]["id"])
        self.assertTrue(move.cm_cost_missing)
        self.aggregate.standard_price = 2900
        move._cm_post_issue_cost()
        self.assertEqual((move.cm_cost_missing, self._cost()), (False, {"material": 14500}))
