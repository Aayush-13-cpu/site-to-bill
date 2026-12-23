from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.cm_finance.tests.test_finance import FinanceCase


@tagged("post_install", "-at_install")
class TestPlantGate(FinanceCase):
    """ROADMAP P2 joint exit gate, with real roles and stores: report, request, crusher transfer, issue; machine and labour cost posted once."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.qs = new_test_user(env, "plant_qs", groups="cm_base.group_qs")
        cls.keeper = new_test_user(env, "plant_keeper", groups="cm_base.group_storekeeper")
        cls.operator = new_test_user(env, "plant_operator", groups="cm_base.group_crusher")
        cls.project.message_subscribe((cls.qs | cls.keeper).partner_id.ids)
        (cls.store | cls.yard).write({"cm_project_id": False, "cm_is_crusher": False})  # use real cm_store warehouses instead
        cls.site = env["cm.location"].create({"name": "Site B", "project_id": cls.project.id, "site_type": "site"})
        cls.quarry = env["cm.location"].create({"name": "Crusher K", "project_id": cls.project.id, "site_type": "crusher"})
        cls.site_wh = env["stock.warehouse"].create({"name": "Site B store", "code": "SB", "cm_location_id": cls.site.id})
        cls.crusher_wh = env["stock.warehouse"].create({"name": "Crusher yard", "code": "CR", "cm_location_id": cls.quarry.id})
        cls.ton = env.ref("uom.product_uom_ton")
        cls.grit = env["product.product"].create({"name": "Aggregate 20 mm (t)", "is_storable": True, "uom_id": cls.ton.id, "standard_price": 1500})
        cls.machine = env["maintenance.equipment"].create({"name": "Excavator EX-03", "hourly_cost": 4000})
        cls.plant_code = env["cm.cost.code"].create({"project_id": cls.project.id, "code": "PLANT", "name": "Machines", "is_overhead": True})

    def _log(self, **line):
        log = self.env["cm.site.log"].with_user(self.engineer).create({"project_id": self.project.id, "date": self.today - timedelta(days=1),
                                                                       "equipment_ids": [(0, 0, {"equipment_id": self.machine.id, "hours_worked": 6, "idle_hours": 2, **line})]})
        log.action_submit()
        return log

    def _qty(self, product, warehouse):
        return sum(self.env["stock.quant"].search([("product_id", "=", product.id), ("location_id", "child_of", warehouse.lot_stock_id.id)]).mapped("quantity"))

    def _batch(self, tonnes=40, grade="20mm"):
        batch = self.env["cm.crusher.batch"].with_user(self.operator).create({"location_id": self.quarry.id, "raw_tonnes": tonnes, "production_line_ids": [(0, 0, {"grade": grade, "tonnes": tonnes})]})
        batch.action_confirm()
        return batch

    def _dispatch(self, tonnes, grade="20mm", **vals):
        load = self.env["cm.crusher.dispatch"].with_user(self.operator).create({"location_id": self.quarry.id, "destination_location_id": self.site.id, "vehicle": "Lu 3 Kha 4821", "grade": grade, "tonnes": tonnes, **vals})
        load.action_dispatch()
        return load

    def _op(self, op_id, action, payload):
        result, = self.env["cm.sync.operation"].with_user(self.keeper)._cm_push([{"op_id": op_id, "action": action, "payload": payload}])["results"]
        return result

    def test_report_request_crusher_transfer_issue(self):
        """The whole chain through the users who do it. Every cost is posted once."""
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.grit.id, "quantity": 0.5})
        self.env["cm.crusher.grade.stock"].with_user(self.boss).create({"location_id": self.quarry.id, "grade": "20mm", "product_id": self.grit.id})
        self._batch(40)
        self.assertEqual(self._qty(self.grit, self.crusher_wh), 40)

        req = self.env["cm.requisition"].with_user(self.engineer).create({"project_id": self.project.id, "boq_item_id": self.item.id, "needed_by": self.today + timedelta(days=2), "line_ids": [(0, 0, {"product_id": self.grit.id, "quantity": 12})]})
        req.action_submit()
        req.with_user(self.pm).action_approve()
        self.assertEqual(req.line_ids.route, "crusher")  # own crusher first, from what it really produced
        ready = lambda: [a["quantity"] for a in self.env["stock.move"]._cm_store_ready_requests(self.site_wh)]
        self.assertEqual(ready(), [12])

        self._dispatch(5)
        self.assertEqual(ready(), [7])  # one truck is on its way
        load = self._dispatch(7)
        self.assertEqual((ready(), req.line_ids.sudo().picking_id.state), ([], "cancel"))
        grade = self.env["cm.crusher.grade.stock"].search([("location_id", "=", self.quarry.id), ("grade", "=", "20mm")])
        self.assertEqual((grade.qty_on_hand, self._qty(self.grit, self.crusher_wh), self._qty(self.grit, self.site_wh)), (28, 28, 0))  # not at the site before it arrives

        masters = self.env["cm.site.log"].with_user(self.keeper)._cm_sync_masters()
        truck = next(t for t in masters["in_transit"] if t["uuid"] == load.stock_picking_id.move_ids.cm_client_uuid)
        arrive = {"uuid": "p-r1", "step": "receive", "dispatch_uuid": truck["uuid"], "quantity": 7}
        self.assertEqual(self._op("p1", "stock.transfer", arrive)["status"], "applied")
        self.assertEqual(self._op("p1", "stock.transfer", arrive)["status"], "duplicate")
        self.assertEqual(self._qty(self.grit, self.site_wh), 7)
        issue = {"uuid": "p-i1", "store_id": self.site_wh.id, "product_id": self.grit.id, "boq_item_id": self.item.id, "quantity": 4, "recipient": "Foreman"}
        self.assertEqual(self._op("p2", "stock.issue", issue)["status"], "applied")

        self.project.cm_plant_code_id = self.plant_code
        self.env["cm.wage.rate"].create({"trade": "mason", "daily_rate": 1000, "date_from": self.today - timedelta(days=10)}).action_approve()
        log = self._log()
        log.with_user(self.qs).action_approve()
        self.assertEqual(self.costs(), {"material": 6000, "equipment": 24000})
        log.with_user(self.pm).action_reset_draft()
        self.assertEqual(self.costs().get("equipment"), 0)
        log.with_user(self.engineer).write({"equipment_ids": [(1, log.equipment_ids.id, {"hours_worked": 8})], "labour_ids": [(0, 0, {"trade": "mason", "headcount": 3, "boq_item_id": self.item.id})]})
        log.with_user(self.engineer).action_submit()
        log.with_user(self.qs).action_approve()
        self.assertEqual(self.costs(), {"material": 6000, "equipment": 32000, "labour": 3000})

    def test_machine_hours_wait_for_a_cost_code_and_are_never_lost(self):
        self._log().with_user(self.qs).action_approve()
        self.assertFalse(self.costs())
        waiting = lambda: [a for a in self.env["cm.dashboard"].with_user(self.boss)._cm_alerts() if a["kind"] == "finance" and a["res_id"] == self.project.id]
        self.assertIn("6 hours", waiting()[0]["meta"])
        with self.assertRaises(UserError):
            self.project.cm_plant_code_id = self.code  # work codes need a work item
        self.project.cm_plant_code_id = self.plant_code
        self.project.cm_plant_code_id = self.plant_code  # saving again posts nothing twice
        self.assertEqual((self.costs(), waiting()), ({"equipment": 24000}, []))

    def test_grade_never_moves_a_similar_material(self):
        rebar = self.env["product.product"].create({"name": "Rebar 10mm", "is_storable": True, "uom_id": self.ton.id})
        self._batch(grade="10mm")
        load = self._dispatch(5, grade="10mm")
        self.assertNotEqual(load.stock_picking_id.move_ids.product_id, rebar)
        cubic = self.env["cm.crusher.grade.stock"].with_user(self.boss)
        with self.assertRaises(UserError), self.cr.savepoint():  # tonnes are never turned into cubic metres by guessing
            cubic.create({"location_id": self.quarry.id, "grade": "GSB", "product_id": self.aggregate.id})

    def test_dispatch_needs_real_stock(self):
        self._batch(10)
        with self.assertRaises(UserError), self.cr.savepoint():
            self._dispatch(11)
        self._dispatch(5, destination_location_id=False)  # sold to an outside customer
        self.assertEqual(sum(self.env["stock.quant"].search([("location_id", "=", self.crusher_wh.lot_stock_id.id)]).mapped("quantity")), 5)

    def test_crusher_supply_is_charged_once(self):
        """Into the store: charged on issue. Straight to the work: charged on dispatch. Never both."""
        self.env["cm.crusher.grade.stock"].create({"location_id": self.quarry.id, "grade": "20mm", "product_id": self.grit.id})
        self._batch(40)
        stored = self._dispatch(10, transfer_rate=1800)
        self.assertEqual((self.costs(), stored.cm_cost_missing), ({}, False))
        direct = self._dispatch(5, transfer_rate=1800, boq_item_id=self.item.id)
        self.assertEqual((self.costs(), direct.stock_picking_id.move_ids.cm_dest_warehouse_id.id), ({"crusher": 9000}, False))

    def test_machine_hours_on_a_work_item_are_charged_there_only(self):
        self.project.cm_plant_code_id = self.plant_code
        self._log(boq_item_id=self.item.id).with_user(self.qs).action_approve()
        line = self.env["account.analytic.line"].search([("cm_project_id", "=", self.project.id), ("cm_cost_type", "=", "equipment")])
        self.assertEqual((line.cm_boq_item_id, line.cm_cost_code_id, -line.amount), (self.item, self.code, 24000))

    def test_confirmed_production_and_dispatch_are_locked(self):
        batch, load = self._batch(), self._dispatch(5)
        grade = self.env["cm.crusher.grade.stock"].search([("location_id", "=", self.quarry.id)])
        for action in (lambda: batch.production_line_ids.with_user(self.operator).write({"tonnes": 9999}), lambda: batch.write({"raw_tonnes": 1}), lambda: batch.write({"state": "draft"}),
                       lambda: load.write({"tonnes": 1}), lambda: grade.with_user(self.pm).write({"qty_on_hand": 9999}),
                       lambda: self.env["cm.crusher.batch"].with_user(self.operator).create({"location_id": self.quarry.id, "state": "confirmed"})):
            with self.assertRaises(UserError), self.cr.savepoint():
                action()

    def test_rental_and_permit_dates_reach_the_attention_list(self):
        rental = self.env["cm.equipment.rental"].create({"equipment_id": self.machine.id, "vendor_id": self.vendors[0].id, "rate": 1, "start_date": self.today, "end_date": self.today + timedelta(days=5)})
        self.quarry.permit_expiry = self.today + timedelta(days=20)
        found = {(a["res_model"], a["res_id"]): a["risk"] for a in self.env["cm.dashboard"].with_user(self.boss)._cm_alerts()}
        self.assertEqual((found.get(("cm.equipment.rental", rental.id)), found.get(("cm.location", self.quarry.id))), ("high", "medium"))
