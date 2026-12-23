from odoo.tests.common import TransactionCase
from odoo.tests import new_test_user
from odoo.exceptions import AccessError, UserError, ValidationError


class TestCrusher(TransactionCase):
    """M07: production adds grade stock, dispatch decreases it, cost/t reconciles."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Test Project Crusher"})
        cls.crusher_loc = cls.env["cm.location"].create({
            "name": "Test Crusher",
            "project_id": cls.project.id,
            "site_type": "crusher",
            "permit_number": "EXT-001",
            "permit_expiry": "2082-10-01",
            "royalty_rate": 50,
        })

    def _make_batch(self, grades, raw=100):
        lines = [(0, 0, {"grade": g, "tonnes": t}) for g, t in grades]
        batch = self.env["cm.crusher.batch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-15",
            "raw_tonnes": raw,
            "run_hours": 8,
            "production_line_ids": lines,
            "wear_parts_cost": 10000,
            "labour_cost": 20000,
            "overhead_cost": 5000,
        })
        return batch

    def test_production_adds_grade_stock(self):
        """Confirming a batch increases grade stock by produced tonnes."""
        batch = self._make_batch([("20mm", 40), ("10mm", 35), ("dust", 20)])
        self.assertEqual(batch.state, "draft")
        batch.action_confirm()
        self.assertEqual(batch.state, "confirmed")
        stock_20 = self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "20mm")]
        )
        self.assertAlmostEqual(stock_20.qty_on_hand, 40)

    def test_cost_per_tonne_reconciles(self):
        """cost_per_tonne = total_cost / total_produced. Royalty = raw × rate."""
        batch = self._make_batch([("GSB", 80)], raw=100)
        # royalty = 100 × 50 = 5000
        self.assertAlmostEqual(batch.royalty_cost, 5000)
        # total = 10000 + 20000 + 5000 + 5000 = 40000; produced = 80
        self.assertAlmostEqual(batch.total_cost, 40000)
        self.assertAlmostEqual(batch.cost_per_tonne, 500)

    def test_dispatch_decreases_stock(self):
        """Dispatching X tonnes reduces grade stock by X and creates a stock.picking."""
        batch = self._make_batch([("20mm", 60)])
        batch.action_confirm()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-16",
            "vehicle": "Ba-1-Kha-1234",
            "grade": "20mm",
            "tonnes": 15,
            "weighbridge_slip": "WB-001",
            "transfer_rate": 800,
        })
        dispatch.action_dispatch()
        self.assertEqual(dispatch.state, "dispatched")
        stock = self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "20mm")]
        )
        self.assertAlmostEqual(stock.qty_on_hand, 45)  # 60 - 15
        self.assertTrue(dispatch.stock_picking_id)

    def test_dispatch_blocked_when_insufficient_stock(self):
        """Dispatch raises UserError when grade stock < requested tonnes."""
        self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "10mm")]
        ).unlink()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-17",
            "vehicle": "Ba-1-Kha-5678",
            "grade": "10mm",
            "tonnes": 5,
        })
        with self.assertRaises(UserError):
            dispatch.action_dispatch()

    def test_dispatch_linked_picking_created(self):
        """Dispatching creates exactly one stock.picking."""
        batch = self._make_batch([("dust", 30)])
        batch.action_confirm()
        d = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-18",
            "vehicle": "Ba-1-Kha-9999",
            "grade": "dust",
            "tonnes": 10,
        })
        d.action_dispatch()
        self.assertTrue(d.stock_picking_id.id)
        self.assertEqual(d.stock_picking_id.state, "done")

    def test_permit_expiry_alert(self):
        """Permit expiry alert fires within 30 days."""
        from datetime import date, timedelta
        near_loc = self.env["cm.location"].create({
            "name": "Near Expiry Crusher",
            "project_id": self.project.id,
            "site_type": "crusher",
            "permit_expiry": (date.today() + timedelta(days=15)).isoformat(),
        })
        self.assertTrue(near_loc.permit_expiry_alert)

    def test_dispatch_internal_sale_reaches_shared_ledger(self):
        """Internal dispatch with a destination work item posts crusher cost to the shared ledger (M07-04)."""
        dest_project = self.env["project.project"].create({"name": "Destination Project"})
        dest_site = self.env["cm.location"].create({
            "name": "Destination Site", "project_id": dest_project.id, "site_type": "site",
        })
        boq_item = self.env["cm.boq.item"].create({
            "project_id": dest_project.id, "code": "BC-01", "name": "Base course", "unit": "m3", "quantity": 500,
        })
        cost_code = self.env["cm.cost.code"].create({"project_id": dest_project.id, "code": "CR-01", "name": "Crusher supply"})
        boq_item.cost_code_id = cost_code.id

        batch = self._make_batch([("20mm", 50)])
        batch.action_confirm()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-19",
            "vehicle": "Ba-2-Kha-0001",
            "destination_location_id": dest_site.id,
            "boq_item_id": boq_item.id,
            "grade": "20mm",
            "tonnes": 20,
            "transfer_rate": 800,
        })
        dispatch.action_dispatch()
        self.assertFalse(dispatch.cm_cost_missing)
        ledger_line = self.env["account.analytic.line"].search([("cm_event_id", "=", dispatch._cm_event())])
        self.assertEqual(len(ledger_line), 1)
        self.assertAlmostEqual(-ledger_line.amount, 16000)  # 20 t × 800
        self.assertEqual(ledger_line.cm_cost_type, "crusher")
        self.assertEqual(ledger_line.cm_project_id, dest_project)

    def test_dispatch_without_work_item_flags_cost_missing(self):
        """Internal dispatch without a destination work item never reaches the ledger, and is flagged."""
        batch = self._make_batch([("dust", 30)])
        batch.action_confirm()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-20",
            "vehicle": "Ba-2-Kha-0002",
            "grade": "dust",
            "tonnes": 10,
            "transfer_rate": 500,
        })
        dispatch.action_dispatch()
        self.assertTrue(dispatch.cm_cost_missing)
        self.assertFalse(self.env["account.analytic.line"].search([("cm_event_id", "=", dispatch._cm_event())]))

    def test_stock_not_negative(self):
        """Grade stock constraint prevents negative on-hand value."""
        stock = self.env["cm.crusher.grade.stock"].create({
            "location_id": self.crusher_loc.id,
            "grade": "neg-test",
            "qty_on_hand": 10,
        })
        with self.assertRaises(Exception):
            stock.write({"qty_on_hand": -1})
            stock.flush_recordset()

    def test_phone_transfer_off_crusher_keeps_grade_stock_in_sync(self):
        """The generic phone transfer (cm_store stock.transfer) must also empty the crusher's own grade
        tally, not just real stock — it used to leave cm.crusher.grade.stock stale (found in integration)."""
        keeper = new_test_user(self.env, "crusher_keeper", groups="cm_base.group_storekeeper")
        self.project.message_subscribe(keeper.partner_id.ids)
        crusher_wh = self.env["stock.warehouse"].create(
            {"name": "Crusher store", "code": "CRX", "cm_location_id": self.crusher_loc.id})
        site = self.env["cm.location"].create({"name": "Site Off-Crusher", "project_id": self.project.id})
        site_wh = self.env["stock.warehouse"].create({"name": "Site store", "code": "SOC", "cm_location_id": site.id})
        batch = self._make_batch([("20mm", 60)])
        batch.action_confirm()
        stock = self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "20mm")])
        product = stock._cm_product()
        result, = self.env["cm.sync.operation"].with_user(keeper)._cm_push([{
            "op_id": "op-tx-1", "action": "stock.transfer",
            "payload": {"uuid": "tx-1", "step": "dispatch", "store_id": crusher_wh.id, "to_store_id": site_wh.id,
                       "product_id": product.id, "quantity": 20},
        }])["results"]
        self.assertEqual(result["status"], "applied")
        self.assertAlmostEqual(stock.qty_on_hand, 40)  # 60 - 20, same as the real stock.quant

    def test_phone_transfer_between_sites_does_not_touch_crusher_stock(self):
        """A transfer that never touches a crusher store leaves cm.crusher.grade.stock untouched."""
        keeper = new_test_user(self.env, "crusher_keeper2", groups="cm_base.group_storekeeper")
        self.project.message_subscribe(keeper.partner_id.ids)
        site_a = self.env["cm.location"].create({"name": "Site A2", "project_id": self.project.id})
        site_b = self.env["cm.location"].create({"name": "Site B2", "project_id": self.project.id})
        wh_a = self.env["stock.warehouse"].create({"name": "Store A2", "code": "SA2", "cm_location_id": site_a.id})
        wh_b = self.env["stock.warehouse"].create({"name": "Store B2", "code": "SB2", "cm_location_id": site_b.id})
        stock = self.env["cm.crusher.grade.stock"].create(
            {"location_id": self.crusher_loc.id, "grade": "watch-me", "qty_on_hand": 5})
        product = self.env["product.product"].create(
            {"name": "Rebar 16 mm", "is_storable": True, "uom_id": self.env.ref("uom.product_uom_kgm").id})
        self.env["stock.quant"].sudo().create(
            {"location_id": wh_a.lot_stock_id.id, "product_id": product.id, "quantity": 100})
        result, = self.env["cm.sync.operation"].with_user(keeper)._cm_push([{
            "op_id": "op-tx-2", "action": "stock.transfer",
            "payload": {"uuid": "tx-2", "step": "dispatch", "store_id": wh_a.id, "to_store_id": wh_b.id,
                       "product_id": product.id, "quantity": 10},
        }])["results"]
        self.assertEqual(result["status"], "applied")
        self.assertAlmostEqual(stock.qty_on_hand, 5)

    def test_crusher_page(self):
        """One page per crusher: total stock, and dispatch pre-filled from a grade row."""
        self._make_batch([("20mm", 40), ("dust", 5)]).action_confirm()
        self.assertAlmostEqual(self.crusher_loc.crusher_stock_tonnes, 45)
        row = self.crusher_loc.grade_stock_ids.filtered(lambda s: s.grade == "20mm")
        self.assertEqual(row.action_cm_new_dispatch()["context"],
                         {"default_location_id": self.crusher_loc.id, "default_grade": "20mm"})
        view = self.env.ref("cm_crusher.view_cm_crusher_form")
        self.assertIn("grade_stock_ids", self.env["cm.location"].get_view(view.id, "form")["arch"])

    def test_each_manager_has_own_crusher_and_pm_has_no_crusher_app(self):
        mine = new_test_user(self.env, "cr_mine", groups="cm_base.group_crusher")
        other = new_test_user(self.env, "cr_other", groups="cm_base.group_crusher")
        pm = new_test_user(self.env, "cr_pm", groups="cm_base.group_pm")
        self.crusher_loc.user_ids = mine
        batch = self._make_batch([("20mm", 10)])
        Batch = self.env["cm.crusher.batch"]
        self.assertEqual(Batch.with_user(mine).search([("id", "=", batch.id)]), batch)
        self.assertFalse(Batch.with_user(other).search([("id", "=", batch.id)]))
        admin = new_test_user(self.env, "cr_admin", groups="base.group_system")
        self.assertEqual(Batch.with_user(admin).search([("id", "=", batch.id)]), batch)  # not theirs, and still open to them
        self.assertIn(self.crusher_loc.id, [c["id"] for c in self.env["cm.location"].with_user(admin).cm_crusher_home()["crushers"]])
        self.assertNotIn(self.crusher_loc.id, [c["id"] for c in self.env["cm.location"].with_user(other).cm_crusher_home()["crushers"]])
        menu = self.env.ref("cm_crusher.menu_crusher_root").id
        self.assertIn(menu, self.env["ir.ui.menu"].with_user(mine)._visible_menu_ids())
        self.assertNotIn(menu, self.env["ir.ui.menu"].with_user(pm)._visible_menu_ids())

    def test_manager_manages_own_crusher_only(self):
        mine = new_test_user(self.env, "cr_boss", groups="cm_base.group_crusher")
        other = new_test_user(self.env, "cr_else", groups="cm_base.group_crusher")
        self.crusher_loc.user_ids = mine
        crusher = self.crusher_loc.with_user(mine)
        crusher.write({"permit_number": "EXT-009", "royalty_rate": 75})
        crusher.write({"grade_stock_ids": [(0, 0, {"grade": "40mm"})]})
        new = self.env["cm.location"].with_user(mine).create(
            {"name": "Second Crusher", "project_id": self.project.id, "site_type": "crusher"})
        self.assertEqual(new.sudo().user_ids, mine)
        site = self.env["cm.location"].create({"name": "A Site", "project_id": self.project.id})
        for forbidden in (lambda: self.crusher_loc.with_user(other).write({"royalty_rate": 1}),
                          lambda: crusher.write({"user_ids": [(4, other.id)]}),
                          lambda: crusher.write({"site_type": "site"}),
                          lambda: site.with_user(mine).write({"name": "Mine now"}),
                          lambda: self.env["cm.location"].with_user(mine).create({"name": "B Site", "project_id": self.project.id})):
            with self.assertRaises(AccessError), self.cr.savepoint():
                forbidden()
        # what the dispatch form needs
        self.env["cm.boq.item"].with_user(mine).search([], limit=1).mapped("name")

    def test_phone_opens_on_the_managers_own_crushers(self):
        """The phone gets the crusher home for crusher managers only, with their own crushers only."""
        manager = new_test_user(self.env, "phone_crusher", groups="cm_base.group_crusher")
        keeper = new_test_user(self.env, "phone_keeper", groups="cm_base.group_storekeeper")
        self.crusher_loc.user_ids = manager
        self.env["cm.location"].create({"name": "Other crusher", "project_id": self.project.id, "site_type": "crusher", "user_ids": keeper.ids})
        self._make_batch([("20mm", 40)]).action_confirm()
        Log = self.env["cm.site.log"]
        masters = Log.with_user(manager)._cm_sync_masters()
        self.assertIn(self.crusher_loc.id, [c["id"] for c in masters["crushers"]])
        self.assertNotIn("Other crusher", [c["name"] for c in masters["crushers"]])
        self.assertEqual(next(c for c in masters["crushers"] if c["id"] == self.crusher_loc.id)["total"], 40)
        self.assertNotIn("crushers", Log.with_user(keeper)._cm_sync_masters())

    def test_work_pages_record_production_and_a_load(self):
        """The crusher manager, and the administrator without any role, record on the phone; a storekeeper has no crusher pages."""
        manager = new_test_user(self.env, "desk_crusher", groups="cm_base.group_crusher")
        self.crusher_loc.user_ids = manager
        keeper = new_test_user(self.env, "desk_keeper", groups="cm_base.group_storekeeper")
        self.assertNotIn("Crusher", [g["title"] for g in self.env["cm.desk"].with_user(keeper).menu()])
        for user in (manager, self.env.ref("base.user_admin")):
            desk = self.env["cm.desk"].with_user(user)
            pages = {i["title"]: i["ref"] for g in desk.menu() if g["title"] == "Crusher" for i in g["items"]}
            self.assertEqual(set(pages), {"My Crushers", "Production", "Dispatches", "Grade Stock"})
            line = {"rows": [{"id": False, "values": {"grade": "Desk 20 mm", "tonnes": 30}}], "removed": []}
            ref = {**pages["Production"], "kind": "form"}
            ref["id"] = desk.save(ref, {"location_id": self.crusher_loc.id, "raw_tonnes": 50, "production_line_ids": line})["id"]
            desk.press(ref, "action_confirm")
            self.assertEqual(self.env["cm.crusher.batch"].browse(ref["id"]).state, "confirmed")
            load = desk.press({**pages["My Crushers"], "kind": "form", "id": self.crusher_loc.id}, "action_cm_new_dispatch")["ref"]
            self.assertEqual((load["model"], load["context"]["default_location_id"]), ("cm.crusher.dispatch", self.crusher_loc.id))


class TestNepaliCrusher(TransactionCase):
    """Stock in m³, sold by the tipper load to an outside customer."""

    def test_cubic_metre_crusher_sells_tipper_loads(self):
        project = self.env["project.project"].create({"name": "Khola road"})
        crusher = self.env["cm.location"].create(
            {"name": "Khola crusher", "site_type": "crusher", "crusher_unit": "m3", "project_id": project.id})
        batch = self.env["cm.crusher.batch"].create(
            {"location_id": crusher.id, "production_line_ids": [(0, 0, {"grade": "20 mm", "tonnes": 30})]})
        batch.action_confirm()
        buyer = self.env["res.partner"].create({"name": "Buyer"})
        load = self.env["cm.crusher.dispatch"].create(
            {"location_id": crusher.id, "vehicle": "Ko 1 Kha 1234", "grade": "20 mm", "trips": 3, "per_trip": 4.5,
             "customer_id": buyer.id, "is_internal": False, "transfer_rate": 2000})
        self.assertEqual((load.tonnes, load.total_value), (13.5, 27000))
        load.action_dispatch()
        self.assertEqual(crusher.grade_stock_ids.product_id.uom_id, self.env.ref("uom.product_uom_cubic_meter"))
        home = self.env["cm.location"].cm_crusher_home()["crushers"]
        mine = next(c for c in home if c["id"] == crusher.id)
        self.assertEqual((mine["total"], mine["trips_today"], mine["to_collect"]), (16.5, 3, 27000))
        load.action_cm_mark_paid()
        self.assertTrue(load.paid)
        with self.assertRaises(ValidationError):
            crusher.crusher_unit = "t"
