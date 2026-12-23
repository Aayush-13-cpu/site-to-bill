from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestRevision(TransactionCase):
    """Approved records are locked; a revision request with a reason is the way to change one."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "rev_engineer", groups="cm_base.group_site_engineer")
        cls.munshi = new_test_user(cls.env, "rev_munshi", groups="cm_base.group_munshi")
        cls.pm = new_test_user(cls.env, "rev_pm", groups="cm_base.group_pm")
        project = cls.env["project.project"].create({"name": "Revision Site", "privacy_visibility": "employees"})
        project.user_id = cls.pm
        project.message_subscribe((cls.engineer | cls.munshi).partner_id.ids)
        item = cls.env["cm.boq.item"].create({"project_id": project.id, "code": "1", "name": "Slab", "unit": "cum",
                                              "quantity": 10, "rate": 100})
        loc = cls.env["cm.location"].create({"name": "Block A", "project_id": project.id})
        cls.log = cls.env["cm.site.log"].create({
            "project_id": project.id, "date": fields.Date.today(),
            "work_ids": [(0, 0, {"boq_item_id": item.id, "location_id": loc.id, "quantity": 2})]})
        cls.log.action_submit()
        cls.log.action_approve()
        cls.bill = cls.env["cm.bill"].create({"project_id": project.id})

    def _request(self, user, record, reason="Quantity typed wrong: 2 should be 3"):
        return self.env["cm.revision"].with_user(user).create({"record_ref": f"{record._name},{record.id}", "reason": reason})

    def test_manager_approves_and_the_record_reopens_with_the_reason_kept(self):
        rev = self._request(self.engineer, self.log)
        self.assertEqual((rev.state, rev.project_id, rev.requested_by_id), ("draft", self.log.project_id, self.engineer))
        rev.with_user(self.pm).action_approve()
        self.assertEqual(self.log.state, "draft", "the log is open for correction again")
        self.assertEqual((rev.state, rev.approved_by_id), ("approved", self.pm))
        self.assertTrue(any("2 should be 3" in m.body for m in self.log.message_ids), "the reason is kept on the record's history")

    def test_only_locked_records_need_a_revision(self):
        self.log.with_user(self.pm).action_reset_draft()
        with self.assertRaises(UserError):
            self._request(self.engineer, self.log)

    def test_only_the_manager_decides_and_nobody_skips_the_buttons(self):
        rev = self._request(self.engineer, self.log)
        with self.assertRaises(AccessError):
            rev.with_user(self.engineer).action_approve()
        with self.assertRaises(UserError):
            rev.with_user(self.engineer).write({"state": "approved"})
        with self.assertRaises(UserError):
            self.env["cm.revision"].with_user(self.engineer).create(
                {"record_ref": f"cm.site.log,{self.log.id}", "reason": "x", "state": "approved"})
        self.assertEqual(self.log.state, "approved")

    def test_reject_needs_a_note_and_then_everything_is_locked(self):
        rev = self._request(self.engineer, self.log)
        with self.assertRaises(UserError):
            rev.with_user(self.pm).action_reject()
        rev.with_user(self.pm).write({"decision_note": "Quantity was right; see photo."})
        rev.with_user(self.pm).action_reject()
        self.assertEqual((rev.state, self.log.state), ("rejected", "approved"))
        with self.assertRaises(UserError):
            rev.with_user(self.pm).write({"reason": "changed later"})

    def test_one_waiting_request_per_record(self):
        self._request(self.engineer, self.log)
        with self.assertRaises(UserError):
            self._request(self.pm, self.log)

    def test_cannot_ask_to_revise_what_you_cannot_see(self):
        # Bills are office-only: the type is not offered to site roles (ValueError) and the record is unreadable (AccessError).
        try:
            with self.env.cr.savepoint():
                self._request(self.munshi, self.bill)
        except (AccessError, ValueError):
            pass
        else:
            self.fail("a site role asked to revise an office-only bill")

    def test_requests_show_on_the_managers_overview(self):
        rev = self._request(self.engineer, self.log)
        data = self.env["cm.dashboard"].with_user(self.pm).get_overview()
        self.assertEqual(data["kpis"]["revisions"], 1)
        self.assertIn(("revision", rev.id), [(a["kind"], a["res_id"]) for a in data["attention"]])
        mine = self.env["cm.dashboard"].with_user(self.engineer).get_overview()
        self.assertEqual(mine["kpis"]["revisions"], 1, "the requester sees their own request waiting")
        self.assertNotIn("revision", [a["kind"] for a in mine["attention"]], "only the manager is asked to act")
