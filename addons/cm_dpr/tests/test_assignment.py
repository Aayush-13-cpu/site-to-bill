from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestSiteAssignment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Assign", "privacy_visibility": "followers"})
        Loc = cls.env["cm.location"]
        cls.block_a = Loc.create({"name": "Block A", "project_id": cls.project.id})
        cls.floor_a = Loc.create({"name": "Floor 1", "project_id": cls.project.id, "parent_id": cls.block_a.id})
        cls.block_b = Loc.create({"name": "Block B", "project_id": cls.project.id})
        Item = cls.env["cm.boq.item"]
        cls.slab, cls.brick = [Item.create({"project_id": cls.project.id, "code": code, "name": code, "unit": "m3", "quantity": 100})
                               for code in ("SLAB", "BRICK")]
        cls.engineer = new_test_user(cls.env, "assigned_eng", groups="cm_base.group_site_engineer")
        cls.other = new_test_user(cls.env, "free_eng", groups="cm_base.group_site_engineer")
        cls.row = cls.env["cm.site.assignment"].create({
            "project_id": cls.project.id, "user_id": cls.engineer.id, "location_id": cls.block_a.id,
            "boq_item_id": cls.slab.id, "planned_qty": 50})
        cls.project.message_subscribe(cls.other.partner_id.ids)
        cls.log = cls.env["cm.site.log"].create({"project_id": cls.project.id, "date": "2026-01-05"})

    def _line(self, user, location, item, quantity=10):
        return self.env["cm.site.log.work"].with_user(user).create(
            {"log_id": self.log.id, "boq_item_id": item.id, "location_id": location.id, "quantity": quantity})

    def test_assigned_engineer_records_only_in_their_area(self):
        self.assertIn(self.engineer.partner_id, self.project.message_partner_ids)
        line = self._line(self.engineer, self.floor_a, self.slab)  # sub-location counts
        for location, item in ((self.block_b, self.slab), (self.floor_a, self.brick)):
            with self.assertRaises(AccessError):
                self._line(self.engineer, location, item)
        with self.assertRaises(AccessError):
            line.write({"location_id": self.block_b.id})
        theirs = self._line(self.other, self.block_b, self.brick)  # no rows: not restricted
        with self.assertRaises(AccessError):
            theirs.with_user(self.engineer).write({"quantity": 1})
        with self.assertRaises(AccessError):
            theirs.with_user(self.engineer).unlink()
        with self.assertRaises(AccessError):
            self.env["cm.measurement"].with_user(self.engineer).create(
                {"project_id": self.project.id, "boq_item_id": self.slab.id,
                 "location_id": self.block_b.id, "manual_qty": 1})

    def test_progress_counts_approved_work_in_the_area(self):
        self._line(self.engineer, self.floor_a, self.slab, 20)
        self._line(self.other, self.block_b, self.slab, 7)
        self.assertEqual(self.row.done_qty, 0)
        self.log.sudo().write({"state": "approved"})
        self.row.invalidate_recordset()
        self.assertEqual((self.row.done_qty, self.row.progress), (20, 40))

    def test_engineer_cannot_change_assignments(self):
        with self.assertRaises(AccessError):
            self.row.with_user(self.engineer).write({"location_id": self.block_b.id})

    def test_assign_every_item_at_once(self):
        wizard = self.env["cm.site.assignment.split"].create({
            "project_id": self.project.id, "user_id": self.engineer.id, "location_id": self.block_a.id, "share": 50})
        wizard.action_split()
        rows = self.env["cm.site.assignment"].search([("user_id", "=", self.engineer.id)])
        self.assertEqual(rows.boq_item_id, self.slab | self.brick)  # the one already there is not doubled
        self.assertEqual(len(rows), 2)
