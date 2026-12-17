from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestMasters(TransactionCase):
    """M01-05 cost codes, M01-14 recipes with wastage, M01-17 incompatible units rejected."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "Bridge"})
        cls.other = Project.create({"name": "Road"})
        cls.code = cls.env["cm.cost.code"].create({"project_id": cls.project.id, "code": "BR-P2-STL", "name": "Pier 2 steel"})
        cls.item = cls.env["cm.boq.item"].create({"project_id": cls.project.id, "code": "3.1", "name": "Rebar",
                                                  "unit": "kg", "quantity": 100, "rate": 1})
        cls.cement = cls.env["product.product"].create({"name": "OPC Cement", "uom_id": cls.env.ref("cm_base.uom_bag").id})

    def test_work_item_resolves_its_cost_code(self):
        self.item.cost_code_id = self.code
        self.assertEqual(self.item.cost_code_id.code, "BR-P2-STL")

    def test_cost_code_of_another_project_rejected(self):
        foreign = self.env["cm.cost.code"].create({"project_id": self.other.id, "code": "RD-1", "name": "Road"})
        with self.assertRaises(ValidationError):
            self.item.cost_code_id = foreign

    @mute_logger("odoo.sql_db")
    def test_cost_code_unique_per_project(self):
        self.env["cm.cost.code"].create({"project_id": self.other.id, "code": "BR-P2-STL", "name": "Same code, other project"})
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env["cm.cost.code"].create({"project_id": self.project.id, "code": " BR-P2-STL ", "name": "Dup"})

    def test_recipe_line_defaults_to_product_unit_and_has_no_seeded_wastage(self):
        line = self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 2.5})
        self.assertEqual(line.uom_id, self.env.ref("cm_base.uom_bag"))
        self.assertEqual(line.wastage_pct, 0.0)
        self.assertEqual(self.item.recipe_line_ids, line)
        self.assertFalse(self.env["cm.recipe.line"].search([("id", "!=", line.id)]), "no recipe values are seeded")

    def test_recipe_incompatible_unit_rejected(self):
        with self.assertRaises(ValidationError):
            self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id,
                                               "quantity": 1, "uom_id": self.env.ref("uom.product_uom_litre").id})

    @mute_logger("odoo.sql_db")
    def test_recipe_quantity_and_wastage_bounds(self):
        for vals in ({"quantity": 0}, {"quantity": 1, "wastage_pct": -1}):
            with self.assertRaises(IntegrityError), self.cr.savepoint():
                self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, **vals})
