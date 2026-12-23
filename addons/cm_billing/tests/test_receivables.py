from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestReceivables(TransactionCase):
    """A4: bills submitted → certified → received, with due dates, ageing and overdue reminders."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.qs = new_test_user(cls.env, "ar_qs", groups="cm_base.group_qs")
        cls.pm = new_test_user(cls.env, "ar_pm", groups="cm_base.group_pm")
        cls.client = cls.env["res.partner"].create({"name": "Municipality A"})
        cls.project = cls.env["project.project"].create({
            "name": "AR Site", "privacy_visibility": "employees", "partner_id": cls.client.id, "user_id": cls.pm.id,
            "cm_retention_pct": 5, "cm_tds_pct": 0, "cm_vat_pct": 0, "cm_payment_days": 42,
            "cm_billing_terms_confirmed": True,
        })
        cls.project.message_subscribe(cls.qs.partner_id.ids)
        cls.loc = cls.env["cm.location"].create({"name": "Block A", "project_id": cls.project.id})
        cls.item = cls.env["cm.boq.item"].create({"project_id": cls.project.id, "code": "1", "name": "Slab",
                                                 "unit": "cum", "quantity": 100, "rate": 1000})
        cls.today = fields.Date.context_today(cls.env["cm.bill"])

    def _submitted_bill(self, qty, days_ago=0):
        """A submitted bill for `qty` m³ at Rs 1,000, back-dated as if submitted `days_ago` days ago."""
        m = self.env["cm.measurement"].with_user(self.qs).create({
            "project_id": self.project.id, "boq_item_id": self.item.id, "location_id": self.loc.id,
            "date": self.today, "manual_qty": qty})
        m.action_approve()
        bill = self.env["cm.bill"].with_user(self.qs).create({"project_id": self.project.id, "period_to": self.today})
        bill.action_submit()
        if days_ago:
            submitted = fields.Datetime.now() - timedelta(days=days_ago)
            bill.sudo().write({"submitted_on": submitted, "due_date": bill.due_date - timedelta(days=days_ago)})
        return bill

    def test_submit_fixes_due_date_from_contract_terms(self):
        bill = self._submitted_bill(10)
        self.assertEqual(bill.due_date, self.today + timedelta(days=42))
        self.assertEqual((bill.days_outstanding, bill.ageing, bill.is_overdue), (0, "0-30", False))
        self.project.cm_payment_days = 90  # later changes never move an existing bill's due date
        self.assertEqual(bill.due_date, self.today + timedelta(days=42))
        bill.with_user(self.qs).action_reset_draft()
        self.assertEqual((bill.due_date, bill.ageing), (False, False))

    def test_ageing_buckets_and_overdue_search(self):
        bill = self._submitted_bill(10, days_ago=75)
        self.assertEqual((bill.days_outstanding, bill.ageing, bill.is_overdue), (75, "61-90", True))
        Bill = self.env["cm.bill"]
        self.assertIn(bill, Bill.search([("is_overdue", "=", True)]))
        self.assertNotIn(bill, Bill.search([("is_overdue", "=", False)]))
        self.assertEqual(self._submitted_bill(1, days_ago=31).ageing, "31-60")
        self.assertEqual(self._submitted_bill(1, days_ago=91).ageing, "90+")

    def test_paid_bill_is_never_overdue(self):
        bill = self._submitted_bill(10, days_ago=100)
        bill.with_user(self.pm).action_certify()
        self.assertTrue(bill.is_overdue)  # certified is not paid
        bill.with_user(self.pm).action_mark_paid()
        self.assertEqual((bill.is_overdue, bill.ageing, bill.days_outstanding), (False, False, 100))
        self.assertNotIn(bill, self.env["cm.bill"].search([("is_overdue", "=", True)]))

    def test_due_date_only_changes_through_buttons(self):
        bill = self._submitted_bill(10)
        with self.assertRaises(UserError):
            bill.with_user(self.pm).write({"due_date": self.today + timedelta(days=365)})
        with self.assertRaises(UserError):
            self.env["cm.bill"].with_user(self.qs).create({"project_id": self.project.id, "due_date": self.today})

    def test_overdue_reminder_once_to_project_manager(self):
        late = self._submitted_bill(10, days_ago=60)
        self._submitted_bill(5)  # not due yet: no reminder
        Bill = self.env["cm.bill"]
        Bill._cron_overdue_reminders()
        Bill._cron_overdue_reminders()  # a second run must not pile up reminders
        mine = Bill.search([("project_id", "=", self.project.id)])
        reminders = self.env["mail.activity"].search([("res_model", "=", "cm.bill"), ("res_id", "in", mine.ids)])
        self.assertEqual((len(reminders), reminders.res_id, reminders.user_id), (1, late.id, self.pm))

    def test_receivables_by_client_to_the_paisa(self):
        self._submitted_bill(10, days_ago=10)  # gross 10,000 − 5% retention = 9,500 net, not yet due
        self._submitted_bill(20, days_ago=95)  # gross 20,000 − 1,000 retention = 19,000 net, overdue
        row = next(r for r in self.env["cm.bill"].cm_receivables() if r["partner_id"] == self.client.id)
        self.assertEqual(row["name"], "Municipality A")
        self.assertEqual(row["buckets"], {"0-30": 9500.0, "31-60": 0.0, "61-90": 0.0, "90+": 19000.0})
        self.assertEqual((row["total"], row["overdue"], row["retention"]), (28500.0, 19000.0, 1500.0))
