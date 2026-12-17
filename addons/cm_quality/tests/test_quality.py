from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestQuality(TransactionCase):
    """M11: quality test records, safety checklists/incidents, permit expiry."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Test Project QA"})
        cls.boq_item = cls.env["cm.boq.item"].create({
            "project_id": cls.project.id, "code": "WI-01", "name": "Pier P2 concrete", "unit": "m3",
        })
        cls.boq_item_no_code = cls.env["cm.boq.item"].create({
            "project_id": cls.project.id, "code": "WI-02", "name": "Sub-base", "unit": "m3",
        })
        cls.cost_code = cls.env["cm.cost.code"].create({
            "project_id": cls.project.id, "code": "CC-01", "name": "Concrete works",
        })
        cls.boq_item.cost_code_id = cls.cost_code.id

    def test_confirm_with_lab_bill_posts_to_ledger(self):
        test = self.env["cm.quality.test"].create({
            "test_type": "cube", "boq_item_id": self.boq_item.id,
            "date": "2082-04-15", "lab_bill_amount": 1500,
        })
        test.action_confirm()
        self.assertEqual(test.state, "confirmed")
        self.assertFalse(test.cm_cost_missing)
        line = self.env["account.analytic.line"].search([("cm_event_id", "=", test._cm_event())])
        self.assertEqual(len(line), 1)
        self.assertEqual(line.amount, -1500)

    def test_confirm_without_cost_code_flags_missing(self):
        test = self.env["cm.quality.test"].create({
            "test_type": "slump", "boq_item_id": self.boq_item_no_code.id,
            "date": "2082-04-15", "lab_bill_amount": 800,
        })
        test.action_confirm()
        self.assertTrue(test.cm_cost_missing)
        lines = self.env["cm.cost.ledger"].costs([("cm_event_id", "=", test._cm_event())])
        self.assertEqual(len(lines), 0)

    def test_confirm_without_lab_bill_does_not_post(self):
        test = self.env["cm.quality.test"].create({
            "test_type": "rebar", "boq_item_id": self.boq_item.id, "date": "2082-04-15",
        })
        test.action_confirm()
        self.assertFalse(test.cm_cost_missing)
        lines = self.env["cm.cost.ledger"].costs([("cm_event_id", "=", test._cm_event())])
        self.assertEqual(len(lines), 0)

    def test_checklist_any_fail_computed_from_lines(self):
        checklist = self.env["cm.safety.checklist"].create({
            "project_id": self.project.id,
            "line_ids": [
                (0, 0, {"item": "Helmets worn", "status": "pass"}),
                (0, 0, {"item": "Scaffold tagged", "status": "fail"}),
            ],
        })
        self.assertTrue(checklist.any_fail)
        checklist.action_complete()
        self.assertEqual(checklist.state, "completed")

    def test_checklist_no_fail_when_all_pass(self):
        checklist = self.env["cm.safety.checklist"].create({
            "project_id": self.project.id,
            "line_ids": [(0, 0, {"item": "Helmets worn", "status": "pass"})],
        })
        self.assertFalse(checklist.any_fail)

    def test_incident_close_requires_corrective_action(self):
        incident = self.env["cm.safety.incident"].create({
            "project_id": self.project.id, "description": "Fall from height", "severity": "major",
        })
        with self.assertRaises(UserError):
            incident.action_close()
        incident.corrective_action = "Guard rails installed, toolbox talk held."
        incident.action_close()
        self.assertEqual(incident.status, "closed")

    def test_permit_expiry_alert_within_30_days(self):
        soon = self.env["cm.compliance.permit"].create({
            "project_id": self.project.id, "permit_type": "construction",
            "expiry_date": (self.env.cr.now().date()),
        })
        self.assertTrue(soon.expiry_alert)
        self.assertEqual(soon.days_until_expiry, 0)

    def test_permit_expiry_alert_false_when_far_out(self):
        far = self.env["cm.compliance.permit"].create({
            "project_id": self.project.id, "permit_type": "eia", "expiry_date": "2090-01-01",
        })
        self.assertFalse(far.expiry_alert)
