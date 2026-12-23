from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestBoq(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "boq_engineer", groups="cm_base.group_site_engineer")
        cls.qs = new_test_user(cls.env, "boq_qs", groups="cm_base.group_qs")
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "Hospital Block", "privacy_visibility": "employees"})
        cls.private_project = Project.create({"name": "Private Dam", "privacy_visibility": "followers"})
        cls.project.message_subscribe((cls.engineer | cls.qs).partner_id.ids)
        cls.Item = cls.env["cm.boq.item"]
        cls.item = cls.Item.create({
            "project_id": cls.project.id, "code": "2.1", "section": "Concrete Works",
            "name": "M20 RCC in slab", "unit": "Cu.M", "quantity": 120.5, "rate": 15250.75,
        })

    def _item(self, **vals):
        return self.Item.create({"project_id": self.project.id, "code": "9.9", "name": "X",
                                 "unit": "m3", "quantity": 1, "rate": 1, **vals})

    # Money -----------------------------------------------------------------
    def test_amount_is_qty_times_rate(self):
        self.assertAlmostEqual(self.item.amount, 120.5 * 15250.75, places=2)
        self.item.quantity = 10
        self.assertAlmostEqual(self.item.amount, 152507.5, places=2)
        self.assertTrue(self.item.currency_id)
        self.assertEqual(self.item.currency_id, self.project.currency_id)

    @mute_logger("odoo.sql_db")
    def test_negative_quantity_or_rate_rejected(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._item(quantity=-1)
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._item(code="9.8", rate=-5)

    # Units -----------------------------------------------------------------
    def test_contract_unit_text_maps_to_odoo_unit(self):
        cases = {
            "Cu.M": "uom.product_uom_cubic_meter", "cum": "uom.product_uom_cubic_meter",
            "sq. m": "uom.product_uom_square_meter", "Sqm": "uom.product_uom_square_meter",
            "R.M.": "uom.product_uom_meter", "Rmt": "uom.product_uom_meter",
            "cft": "uom.product_uom_cubic_foot", "Sq.Ft": "uom.product_uom_square_foot",
            "Nos": "uom.product_uom_unit", "Kg": "uom.product_uom_kgm", "MT": "uom.product_uom_ton",
            "Bag": "cm_base.uom_bag", "Qtl": "cm_base.uom_quintal", "L.S.": "cm_base.uom_lump_sum",
        }
        for text, xmlid in cases.items():
            self.item.unit = text
            self.assertEqual(self.item.uom_id, self.env.ref(xmlid), text)
        self.assertEqual(self.item.unit, "L.S.")  # contract text is kept exactly as written

    def test_blank_line_description_does_not_crash_display_name(self):
        self.item.name = "\n"
        self.assertEqual(self.item.display_name, "2.1")

    def test_unknown_unit_is_flagged_not_guessed(self):
        self.item.unit = "trip"
        self.assertFalse(self.item.uom_id)
        self.assertIn(self.item, self.Item.search([("uom_id", "=", False)]))

    # Codes -----------------------------------------------------------------
    @mute_logger("odoo.sql_db")
    def test_duplicate_code_in_same_project_rejected(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._item(code=" 2.1 ")  # stripped to "2.1" before the unique check
        self.Item.create({"project_id": self.private_project.id, "code": "2.1", "name": "Y",
                          "unit": "m3", "quantity": 1, "rate": 1})

    # Excel import (Odoo's base_import calls load()) -------------------------
    def test_import_rows_via_load(self):
        fields = ["code", "section", "name", "unit", "quantity", "rate"]
        rows = [
            ["1.1", "Earthwork", "Excavation in ordinary soil", "cum", "350", "450"],
            ["1.2", "Earthwork", "Backfilling", "Cu.M", "120.75", "300.5"],
        ]
        result = self.Item.with_context(default_project_id=self.project.id).load(fields, rows)
        self.assertFalse(result["messages"], result["messages"])
        imported = self.Item.browse(result["ids"])
        self.assertEqual(imported.mapped("project_id"), self.project)
        self.assertEqual(imported.mapped("uom_id"), self.env.ref("uom.product_uom_cubic_meter"))
        # Each line is rounded to the paisa, as on a bill: 120.75 x 300.5 = 36285.375 -> 36285.38
        self.assertEqual(sorted(imported.mapped("amount")), [36285.38, 157500.0])

    @mute_logger("odoo.sql_db")
    def test_import_bad_rows_reports_errors_and_saves_nothing(self):
        fields = ["code", "name", "unit", "quantity", "rate"]
        rows = [["3.1", "Brick work", "cum", "10", "100"], ["2.1", "Duplicate of existing code", "cum", "1", "1"]]
        result = self.Item.with_context(default_project_id=self.project.id).load(fields, rows)
        self.assertTrue(result["messages"])
        self.assertFalse(self.Item.search([("project_id", "=", self.project.id), ("code", "=", "3.1")]))

    # Security --------------------------------------------------------------
    def test_roles(self):
        vals = {"project_id": self.project.id, "code": "5.1", "name": "Plaster", "unit": "sqm",
                "quantity": 10, "rate": 100}
        with self.assertRaises(AccessError):
            self.Item.with_user(self.engineer).create(vals)
        self.assertIn(self.item, self.Item.with_user(self.engineer).search([]))
        created = self.Item.with_user(self.qs).create(vals)
        with self.assertRaises(AccessError):
            created.with_user(self.qs).unlink()

    def test_item_cannot_move_to_another_project(self):
        with self.assertRaises(UserError):
            self.item.with_user(self.qs).write({"project_id": self.private_project.id})
        # Same move via Excel import (update by id) is reported as an error, not applied.
        result = self.Item.load([".id", "project_id/.id"], [[str(self.item.id), str(self.private_project.id)]])
        self.assertTrue(result["messages"])
        self.assertEqual(self.item.project_id, self.project)

    def test_visibility_follows_project(self):
        hidden = self.Item.create({"project_id": self.private_project.id, "code": "1", "name": "Z",
                                   "unit": "m3", "quantity": 1, "rate": 1})
        self.assertNotIn(hidden, self.Item.with_user(self.engineer).search([]))
        self.private_project.message_subscribe(partner_ids=self.engineer.partner_id.ids)
        self.assertIn(hidden, self.Item.with_user(self.engineer).search([]))
