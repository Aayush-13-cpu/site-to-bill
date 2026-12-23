from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHomeAndInbox(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.munshi = new_test_user(cls.env, "home_munshi", groups="cm_base.group_munshi")
        cls.qs = new_test_user(cls.env, "home_qs", groups="cm_base.group_qs")
        cls.auditor = new_test_user(cls.env, "home_auditor", groups="cm_base.group_qs,cm_audit.group_auditor")
        cls.pm = new_test_user(cls.env, "home_pm", groups="cm_base.group_pm")
        Project = cls.env["project.project"]
        cls.site = Project.create({"name": "Home Site", "privacy_visibility": "employees"})
        cls.private = Project.create({"name": "Private Site", "privacy_visibility": "followers"})
        cls.site.user_id = cls.pm
        cls.site.message_subscribe((cls.munshi | cls.qs).partner_id.ids)
        Log = cls.env["cm.site.log"]
        today = fields.Date.today()
        cls.waiting = Log.create({"project_id": cls.site.id, "date": today,
                                  "labour_ids": [(0, 0, {"trade": "mason", "headcount": 4})],
                                  "delay_ids": [(0, 0, {"cause": "rain", "hours": 3})]})
        cls.waiting.action_submit()
        cls.hidden = Log.create({"project_id": cls.private.id, "date": today, "labour_ids": [(0, 0, {"trade": "helper", "headcount": 1})]})
        cls.hidden.action_submit()
        cls.env["cm.boq.item"].create({"project_id": cls.site.id, "code": "1", "name": "Slab", "unit": "cum", "quantity": 10, "rate": 100})
        cls.finding = cls.env["cm.audit.finding"].create({"name": "Home high finding", "risk": "high", "project_id": cls.site.id})

    def _keys(self, user):
        return {r["key"] for r in self.env["cm.dashboard"].with_user(user).get_inbox()["rows"]}

    def test_inbox_lists_what_the_user_decides(self):
        row = next(r for r in self.env["cm.dashboard"].with_user(self.qs).get_inbox()["rows"] if r["res_id"] == self.waiting.id)
        self.assertEqual((row["type"], row["res_model"], row["project_id"]), ("Daily log", "cm.site.log", self.site.id))
        self.assertGreaterEqual(row["days"], 0)

    def test_inbox_access(self):
        self.assertFalse(self._keys(self.munshi), "a site clerk approves nothing")
        qs = self._keys(self.qs)
        self.assertIn(f"cm.site.log-{self.waiting.id}", qs)
        self.assertNotIn(f"cm.site.log-{self.hidden.id}", qs, "a project the user cannot see stays hidden")
        pm = self._keys(self.pm)
        self.assertIn(f"cm.site.log-{self.waiting.id}", pm)
        self.assertNotIn(f"cm.site.log-{self.hidden.id}", pm, "the manager sees only their own projects")
        owner = new_test_user(self.env, "home_owner", groups="cm_base.group_management")
        self.assertIn(f"cm.site.log-{self.hidden.id}", self._keys(owner), "management sees every project")
        self.assertFalse([k for k in qs if k.startswith("cm.revision")], "only the manager decides revisions")

    def test_project_home(self):
        data = self.env["cm.dashboard"].with_user(self.qs).get_project_home(self.site.id)
        self.assertEqual((data["name"], data["figures"]["workers_today"], data["figures"]["delay_week"]), ("Home Site", 4, 3))
        self.assertEqual(data["figures"]["reported"], 0.0)
        opened = {(a["res_model"], a["res_id"]) for a in data["attention"]}
        self.assertIn(("cm.site.log", self.waiting.id), opened)
        self.assertNotIn(("cm.audit.finding", self.finding.id), opened, "findings are for auditors")
        audit = self.env["cm.dashboard"].with_user(self.auditor).get_project_home(self.site.id)
        self.assertIn(("cm.audit.finding", self.finding.id), {(a["res_model"], a["res_id"]) for a in audit["attention"]})
        self.assertNotIn(("cm.site.log", self.hidden.id), opened, "other projects stay out")

    def test_project_home_access(self):
        with self.assertRaises(AccessError):
            self.env["cm.dashboard"].with_user(self.qs).get_project_home(self.private.id)
        clerk = self.env["cm.dashboard"].with_user(self.munshi).get_project_home(self.site.id)
        self.assertNotIn("unpaid", clerk["figures"], "site roles do not see money")
        self.assertNotIn("budget", clerk["figures"])
        self.assertFalse([a for a in clerk["attention"] if a["kind"] == "approval"], "nothing to approve for a clerk")
