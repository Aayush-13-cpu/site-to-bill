from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

D = "2026-12-10"


@tagged("post_install", "-at_install")
class TestToday(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.munshi = new_test_user(env, "today_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(env, "today_engineer", groups="cm_base.group_site_engineer")
        cls.qs = new_test_user(env, "today_qs", groups="cm_base.group_qs")
        cls.project = env["project.project"].create({"name": "Today Site", "privacy_visibility": "employees"})
        cls.hidden = env["project.project"].create({"name": "Hidden Site", "privacy_visibility": "followers"})
        cls.project.message_subscribe((cls.munshi | cls.engineer | cls.qs).partner_id.ids)
        cls.hari, cls.sita = env["hr.employee"].create([{"name": "Hari", "cm_trade": "mason"}, {"name": "Sita"}])
        cls.Log = env["cm.site.log"].with_user(cls.munshi)

    def _day(self):
        return self.Log.cm_today(self.project.id, D)

    def _row(self, data, worker):
        return next(r for r in data["workers"] if r["employee_id"] == worker.id)

    def test_empty_day(self):
        data = self._day()
        self.assertEqual((data["log_id"], data["day"], data["state"], data["can_edit"]), (False, D, "draft", True))
        self.assertEqual(data["figures"]["present"], 0)
        self.assertFalse(self._row(data, self.hari)["present"])

    def test_one_tap_present_and_absent(self):
        self.Log.cm_today_mark(self.project.id, D, [self.hari.id], True)
        self.Log.cm_today_mark(self.project.id, D, [self.hari.id, self.sita.id], True)  # bulk; Hari is not doubled
        log = self.env["cm.site.log"].search([("project_id", "=", self.project.id), ("date", "=", date(2026, 12, 10))])
        self.assertEqual(log.state, "draft")
        self.assertEqual(sorted(log.labour_ids.mapped("employee_id.name")), ["Hari", "Sita"])
        self.assertEqual(log.labour_ids.filtered(lambda l: l.employee_id == self.hari).trade, "mason", "trade comes from the worker")
        self.Log.cm_today_mark(self.project.id, D, [self.sita.id], False)
        data = self._day()
        self.assertEqual(data["figures"]["present"], 1)
        self.assertTrue(self._row(data, self.hari)["present"])
        self.assertFalse(self._row(data, self.sita)["present"])
        self.assertEqual(data["figures"]["absent"], sum(not r["present"] for r in data["workers"]))

    def test_locked_day_cannot_be_changed(self):
        self.Log.cm_today_mark(self.project.id, D, [self.hari.id], True)
        log = self.env["cm.site.log"].browse(self._day()["log_id"])
        log.with_user(self.engineer).action_submit()
        self._assert_locked(log)
        log.with_user(self.qs).action_approve()
        self._assert_locked(log)
        self.assertEqual(log.labour_ids.employee_id, self.hari)
        self.assertFalse(log.labour_ids.ot_hours)

    def _assert_locked(self, log):
        data = self._day()
        self.assertEqual(data["state"], log.state)
        self.assertFalse(data["can_edit"] or data["can_submit"])
        with self.assertRaises(UserError):
            self.Log.cm_today_mark(self.project.id, D, [self.sita.id], True)
        with self.assertRaises(UserError):
            self.Log.cm_today_mark(self.project.id, D, [self.hari.id], False)
        with self.assertRaises(UserError):
            log.labour_ids.with_user(self.munshi).write({"ot_hours": 2, "note": "late"})
        with self.assertRaises(UserError):
            log.with_user(self.munshi).write({"remarks": "changed"})

    def test_hidden_project(self):
        with self.assertRaises(AccessError):
            self.Log.cm_today(self.hidden.id, D)
        with self.assertRaises(AccessError):
            self.Log.cm_today_mark(self.hidden.id, D, [self.hari.id], True)
