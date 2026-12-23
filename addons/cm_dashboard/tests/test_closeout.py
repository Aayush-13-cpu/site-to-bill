from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCloseout(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "close_engineer", groups="cm_base.group_site_engineer")
        cls.pm = new_test_user(cls.env, "close_pm", groups="cm_base.group_pm,cm_audit.group_auditor")
        Project = cls.env["project.project"]
        cls.site = Project.create({"name": "Close Site", "privacy_visibility": "employees"})
        cls.private = Project.create({"name": "Close Private", "privacy_visibility": "followers"})
        cls.site.user_id = cls.pm
        cls.site.message_subscribe(cls.engineer.partner_id.ids)
        cls.log = cls.env["cm.site.log"].create({"project_id": cls.site.id, "date": fields.Date.today(),
                                                 "labour_ids": [(0, 0, {"trade": "mason", "headcount": 2})]})
        cls.finding = cls.env["cm.audit.finding"].create({"name": "Close finding", "risk": "low", "project_id": cls.site.id})

    def _rows(self, user, project=None):
        return {r["key"]: r for r in self.env["cm.dashboard"].with_user(user).get_closeout((project or self.site).id)["rows"]}

    def test_lines_follow_the_records(self):
        rows = self._rows(self.pm)
        log = rows["logs"]
        self.assertEqual((log["status"], log["open"], log["total"]), ("review", 1, 1))
        self.assertEqual(self.env["cm.site.log"].search(log["domain"]), self.log, "the link opens exactly the open records")
        self.assertEqual(rows["findings"]["status"], "review")
        self.assertEqual(rows["bills"]["status"], "empty", "no bills: said plainly, not called ready")
        self.assertEqual(rows["documents"]["status"], "empty" if "cm.document" in self.env else "missing")
        # Once the records are settled the line turns ready; the screen itself changes nothing.
        self.log.with_user(self.pm).action_submit()
        self.log.with_user(self.pm).action_approve()
        self.finding.write({"state": "closed"})
        rows = self._rows(self.pm)
        self.assertEqual((rows["logs"]["status"], rows["findings"]["status"]), ("ready", "ready"))
        self.assertEqual(self.log.state, "approved")

    def test_every_line_has_an_honest_status(self):
        rows = self._rows(self.pm)
        self.assertTrue({"measurements", "bills", "logs", "quality", "schedule", "milestones", "documents"} <= set(rows))
        self.assertTrue(all(r["status"] in {"ready", "review", "empty", "missing", "denied"} for r in rows.values()))
        for key in ("subcontracts", "expenses"):  # cm_finance is not a dependency: installed or said so
            self.assertEqual(rows[key]["status"] == "missing", "cm.subcontract" not in self.env)
        engineer = self._rows(self.engineer)
        self.assertEqual(engineer["findings"]["status"], "empty", "a non-auditor sees only findings assigned to them")
        self.assertIn("you can see", engineer["findings"]["detail"])

    def test_project_access(self):
        with self.assertRaises(AccessError):
            self.env["cm.dashboard"].with_user(self.engineer).get_closeout(self.private.id)
