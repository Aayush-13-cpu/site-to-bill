from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

SUN = date(2026, 12, 6)  # a Sunday; Saturday 12 Dec is the weekly holiday


@tagged("post_install", "-at_install")
class TestBoqTree(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "tree_engineer", groups="cm_base.group_site_engineer")
        cls.munshi = new_test_user(cls.env, "tree_munshi", groups="cm_base.group_munshi")
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "Tree Site", "privacy_visibility": "employees"})
        cls.private = Project.create({"name": "Tree Private", "privacy_visibility": "followers"})
        cls.project.message_subscribe((cls.engineer | cls.munshi).partner_id.ids)
        Boq = cls.env["cm.boq.item"]
        cls.dig, cls.fill, cls.pour = (Boq.create({"project_id": cls.project.id, "code": c, "section": s, "name": n, "unit": "cum",
                                                   "quantity": q, "rate": 100}) for c, s, n, q in (
            ("1.1", "Earthwork", "Excavation\nin all soils", 10), ("1.2", "Earthwork", "Backfill", 5), ("2.1", "Concrete", "M20 slab", 2)))
        cls.loose = Boq.create({"project_id": cls.project.id, "code": "9", "name": "Sundries", "unit": "ls", "quantity": 1, "rate": 50})
        Boq.create({"project_id": cls.private.id, "code": "1", "name": "Hidden", "unit": "cum", "quantity": 1, "rate": 1})

    def _tree(self, user):
        return self.env["cm.boq.item"].with_user(user).cm_boq_tree(self.project.id)

    def test_sections_and_subtotals(self):
        data = self._tree(self.engineer)
        self.assertEqual([s["name"] for s in data["sections"]], ["Earthwork", "Concrete", ""])
        self.assertEqual([s["amount"] for s in data["sections"]], [1500.0, 200.0, 50.0])
        self.assertEqual(data["total"], 1750.0)
        first = data["sections"][0]["items"][0]
        self.assertEqual((first["code"], first["name"], first["start"], first["editable"]), ("1.1", "Excavation\nin all soils", "", True))
        self.assertTrue(data["can_plan"])

    def test_plan_dates_create_then_move_the_activity(self):
        Boq = self.env["cm.boq.item"].with_user(self.engineer)
        row = Boq.cm_plan_dates(self.dig.id, "2026-12-06", "2026-12-14")  # 8 working days: Saturday 12 is off
        act = self.env["cm.activity"].search([("boq_item_id", "=", self.dig.id)])
        self.assertEqual((act.not_before, act.duration), (SUN, 8))
        self.assertEqual((row["start"], row["end"]), ("2026-12-06", "2026-12-14"))
        self.assertTrue(row["start_bs"] and row["end_bs"])
        row = Boq.cm_plan_dates(self.dig.id, "2026-12-07", False)  # only the start moves; the length stays
        self.assertEqual(len(self.env["cm.activity"].search([("boq_item_id", "=", self.dig.id)])), 1)
        self.assertEqual((row["start"], row["end"]), ("2026-12-07", "2026-12-15"))

    def test_the_schedule_still_decides(self):
        """A later project start or an activity it waits for moves the typed start; the screen shows the real date."""
        self.project.write({"date_start": date(2026, 12, 8), "date": date(2027, 6, 1)})  # Odoo keeps both or neither
        row = self.env["cm.boq.item"].with_user(self.engineer).cm_plan_dates(self.fill.id, "2026-12-06", "2026-12-06")
        self.assertEqual((row["start"], row["not_before"]), ("2026-12-08", "2026-12-06"))

    def test_bad_dates_are_refused(self):
        Boq = self.env["cm.boq.item"].with_user(self.engineer)
        with self.assertRaises(UserError):
            Boq.cm_plan_dates(self.dig.id, False, "2026-12-10")
        with self.assertRaises(UserError):
            Boq.cm_plan_dates(self.dig.id, "2026-12-10", "2026-12-09")

    def test_several_activities_stay_in_the_schedule(self):
        Act = self.env["cm.activity"]
        for _i in range(2):
            Act.create({"project_id": self.project.id, "boq_item_id": self.pour.id, "duration": 2, "not_before": SUN})
        row = next(i for s in self._tree(self.engineer)["sections"] for i in s["items"] if i["id"] == self.pour.id)
        self.assertEqual((row["activities"], row["editable"], row["start"]), (2, False, "2026-12-06"))
        with self.assertRaises(UserError):
            self.env["cm.boq.item"].with_user(self.engineer).cm_plan_dates(self.pour.id, "2026-12-07")

    def test_read_only_roles_and_hidden_projects_are_locked(self):
        """No sudo: a site clerk sees the tree read-only and the server refuses the change; other projects stay hidden."""
        data = self._tree(self.munshi)
        self.assertFalse(data["can_plan"])
        self.assertFalse(any(i["editable"] for s in data["sections"] for i in s["items"]))
        with self.assertRaises(AccessError):
            self.env["cm.boq.item"].with_user(self.munshi).cm_plan_dates(self.dig.id, "2026-12-07", "2026-12-08")
        self.assertFalse(self.env["cm.activity"].search([("boq_item_id", "=", self.dig.id)]))
        with self.assertRaises(AccessError):
            self.env["cm.boq.item"].with_user(self.munshi).cm_boq_tree(self.private.id)
