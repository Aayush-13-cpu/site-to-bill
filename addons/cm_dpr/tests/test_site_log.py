from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

PNG = b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


@tagged("post_install", "-at_install")
class TestSiteLog(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.munshi = new_test_user(cls.env, "dpr_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(cls.env, "dpr_engineer", groups="cm_base.group_site_engineer")
        cls.qs = new_test_user(cls.env, "dpr_qs", groups="cm_base.group_qs")
        cls.pm = new_test_user(cls.env, "dpr_pm", groups="cm_base.group_pm")
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "Hospital", "privacy_visibility": "employees"})
        cls.other = Project.create({"name": "Private Dam", "privacy_visibility": "followers"})
        cls.project.user_id = cls.pm
        cls.project.message_subscribe((cls.munshi | cls.engineer | cls.qs).partner_id.ids)
        Location = cls.env["cm.location"]
        cls.block_b = Location.create({"name": "Block B", "project_id": cls.project.id})
        cls.other_loc = Location.create({"name": "Intake", "project_id": cls.other.id})
        Boq = cls.env["cm.boq.item"]
        cls.concrete = Boq.create({"project_id": cls.project.id, "code": "2.1", "name": "M20 concrete",
                                   "unit": "cum", "quantity": 120, "rate": 15000})
        cls.other_item = Boq.create({"project_id": cls.other.id, "code": "1", "name": "Weir",
                                     "unit": "cum", "quantity": 1, "rate": 1})
        cls.cement = cls.env["product.product"].create({"name": "OPC Cement", "uom_id": cls.env.ref("cm_base.uom_bag").id})
        cls.pump = cls.env["maintenance.equipment"].create({"name": "Concrete pump"})
        cls.today = fields.Date.today()

    def _log(self, user=None, **vals):
        Log = self.env["cm.site.log"].with_user(user) if user else self.env["cm.site.log"]
        return Log.create({
            "project_id": self.project.id, "date": self.today,
            "work_ids": [(0, 0, {"boq_item_id": self.concrete.id, "location_id": self.block_b.id, "quantity": 18})],
            **vals,
        })

    def _approve(self, log):
        log.action_submit()
        log.action_approve()

    # Data rules ------------------------------------------------------------
    def test_site_staff_can_pick_any_machine(self):
        pumps = self.env["maintenance.equipment"].with_user(self.munshi).search([("id", "=", self.pump.id)])
        self.assertEqual(pumps.name, "Concrete pump")

    @mute_logger("odoo.sql_db")
    def test_one_log_per_project_per_day(self):
        self._log()
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._log()

    def test_work_line_must_belong_to_log_project(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._log(work_ids=[(0, 0, {"boq_item_id": self.other_item.id, "location_id": self.block_b.id, "quantity": 1})])
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._log(work_ids=[(0, 0, {"boq_item_id": self.concrete.id, "location_id": self.other_loc.id, "quantity": 1})])

    def test_archived_boq_item_rejected(self):
        self.concrete.active = False
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._log()

    @mute_logger("odoo.sql_db")
    def test_quantities_must_be_positive(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._log(work_ids=[(0, 0, {"boq_item_id": self.concrete.id, "location_id": self.block_b.id, "quantity": 0})])

    def test_material_unit_defaults_from_product(self):
        log = self._log(material_ids=[(0, 0, {"product_id": self.cement.id, "quantity": 10})])
        self.assertEqual(log.material_ids.uom_id, self.env.ref("cm_base.uom_bag"))

    def test_material_incompatible_unit_rejected(self):
        # M01-17: a bag of cement cannot be recorded in litres.
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._log(material_ids=[(0, 0, {"product_id": self.cement.id, "quantity": 10,
                                           "uom_id": self.env.ref("uom.product_uom_litre").id})])
        log = self._log(material_ids=[(0, 0, {"product_id": self.cement.id, "quantity": 500,
                                              "uom_id": self.env.ref("uom.product_uom_kgm").id})])
        self.assertEqual(log.material_ids.uom_id, self.env.ref("uom.product_uom_kgm"))

    def test_hours_and_fuel_are_decimal_not_float(self):
        # X-15: numeric columns, not float8.
        for model, field in (("cm.site.log.equipment", "hours_worked"), ("cm.site.log.equipment", "idle_hours"),
                             ("cm.site.log.equipment", "fuel_litres"), ("cm.site.log.labour", "ot_hours"),
                             ("cm.site.log.delay", "hours")):
            self.env.cr.execute("SELECT data_type FROM information_schema.columns WHERE table_name=%s AND column_name=%s",
                                (self.env[model]._table, field))
            self.assertEqual(self.env.cr.fetchone()[0], "numeric", f"{model}.{field}")

    def test_cannot_move_log_or_lines(self):
        log = self._log()
        with self.assertRaises(UserError):
            log.write({"project_id": self.other.id})
        yesterday = self._log(date=self.today - timedelta(days=1))
        with self.assertRaises(UserError):
            log.work_ids.write({"log_id": yesterday.id})

    # Workflow --------------------------------------------------------------
    def test_flow_and_roles(self):
        log = self._log(
            user=self.munshi,
            labour_ids=[(0, 0, {"trade": "helper", "headcount": 22})],
            material_ids=[(0, 0, {"product_id": self.cement.id, "quantity": 120})],
            equipment_ids=[(0, 0, {"equipment_id": self.pump.id, "hours_worked": 6, "idle_hours": 2, "fuel_litres": 15})],
            delay_ids=[(0, 0, {"cause": "equipment", "hours": 2, "note": "Pump stopped"})],
        )
        self.assertEqual(log.prepared_by_id, self.munshi)
        with self.assertRaises(AccessError):
            log.with_user(self.munshi).action_submit()
        log.with_user(self.engineer).action_submit()
        self.assertEqual((log.state, log.checked_by_id), ("submitted", self.engineer))
        with self.assertRaises(AccessError):
            log.with_user(self.engineer).action_approve()
        log.with_user(self.qs).action_approve()
        self.assertEqual((log.state, log.approved_by_id), ("approved", self.qs))

    def test_approved_log_is_locked_until_pm_reopens(self):
        log = self._log()
        self._approve(log)
        with self.assertRaises(UserError):
            log.with_user(self.qs).write({"remarks": "edit"})
        with self.assertRaises(UserError):
            log.work_ids.write({"quantity": 20})
        with self.assertRaises(UserError):
            log.write({"labour_ids": [(0, 0, {"trade": "mason", "headcount": 1})]})
        with self.assertRaises(UserError):
            log.work_ids.unlink()
        with self.assertRaises(AccessError):
            log.with_user(self.engineer).action_reset_draft()
        log.with_user(self.pm).action_reset_draft()
        self.assertEqual(log.state, "draft")
        log.work_ids.quantity = 20

    def test_status_only_changes_through_buttons(self):
        log = self._log(user=self.munshi)
        with self.assertRaises(UserError):
            log.with_user(self.munshi).write({"state": "approved", "approved_by_id": self.qs.id})
        with self.assertRaises(UserError):
            self.env["cm.site.log"].with_user(self.munshi).create(
                {"project_id": self.project.id, "date": self.today - timedelta(days=3), "state": "approved"})
        log.with_user(self.engineer).action_submit()
        # Clients can send any context over RPC: it must not unlock anything.
        with self.assertRaises(UserError):
            log.with_user(self.munshi).with_context(cm_log_unlock=True).write({"remarks": "late edit"})
        with self.assertRaises(UserError):
            log.work_ids.with_user(self.munshi).with_context(cm_log_unlock=True).write({"quantity": 1})

    def test_photos_frozen_once_submitted(self):
        log = self._log()
        log.photo_ids = [(0, 0, {"name": "pour.png", "datas": PNG, "mimetype": "image/png",
                                 "res_model": "cm.site.log", "res_id": log.id})]
        photo = log.photo_ids
        log.action_submit()
        with self.assertRaises(UserError):
            photo.with_user(self.engineer).unlink()
        with self.assertRaises(UserError):
            photo.with_user(self.engineer).write({"datas": PNG})
        log.with_user(self.engineer).action_reset_draft()
        photo.with_user(self.engineer).write({"name": "renamed.png"})

    def test_submit_needs_content(self):
        log = self._log(work_ids=[])
        with self.assertRaises(UserError):
            log.action_submit()

    def test_submit_blocks_duplicate_work_lines(self):
        line = {"boq_item_id": self.concrete.id, "location_id": self.block_b.id, "quantity": 5}
        log = self._log(work_ids=[(0, 0, line), (0, 0, line)])
        with self.assertRaises(UserError):
            log.action_submit()

    def test_photo_required_items_need_photos(self):
        self.concrete.photo_required = True
        log = self._log()
        with self.assertRaises(UserError):
            log.action_submit()
        log.photo_ids = [(0, 0, {"name": "pour.png", "datas": PNG, "mimetype": "image/png",
                                 "res_model": "cm.site.log", "res_id": log.id})]
        log.action_submit()
        self.assertEqual(log.state, "submitted")

    # BOQ progress ----------------------------------------------------------
    def test_boq_progress_counts_only_approved_work(self):
        log = self._log()
        self.assertEqual(self.concrete.done_quantity, 0)
        self._approve(log)
        self.assertEqual(self.concrete.done_quantity, 18)
        self.assertAlmostEqual(self.concrete.progress, 15.0)
        log.with_user(self.pm).action_reset_draft()
        self.assertEqual(self.concrete.done_quantity, 0)

    # Security --------------------------------------------------------------
    def test_visibility_follows_project(self):
        hidden = self.env["cm.site.log"].create({
            "project_id": self.other.id, "date": self.today,
            "work_ids": [(0, 0, {"boq_item_id": self.other_item.id, "location_id": self.other_loc.id, "quantity": 1})],
        })
        self.assertNotIn(hidden, self.env["cm.site.log"].with_user(self.munshi).search([]))
        self.assertFalse(self.env["cm.site.log.work"].with_user(self.munshi).search([("log_id", "=", hidden.id)]))
        self.assertNotIn(hidden, self.env["cm.site.log"].with_user(self.pm).search([]))
        self.other.user_id = self.pm  # the office makes them its project manager
        self.assertIn(hidden, self.env["cm.site.log"].with_user(self.pm).search([]))

    # The slide-16 example + printable DPR -----------------------------------
    def test_slide_16_example_and_dpr_report(self):
        log = self._log(
            labour_ids=[(0, 0, {"trade": "helper", "headcount": 22})],
            delay_ids=[(0, 0, {"cause": "equipment", "hours": 2, "note": "Pump stopped"})],
            photo_ids=[(0, 0, {"name": "pour.png", "datas": PNG, "mimetype": "image/png"})],
        )
        self.assertEqual((log.labour_total, log.delay_hours), (22, 2))
        html = self.env["ir.actions.report"]._render_qweb_html("cm_dpr.action_report_site_log", log.ids)[0].decode()
        for text in (log.date_bs, "Daily Progress Report", "M20 concrete", "Block B", "18", "Pump stopped",
                     "Prepared by", "data:image/png;base64"):
            self.assertIn(text, html)
