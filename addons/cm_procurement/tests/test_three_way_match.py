from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ProcurementCase


@tagged("post_install", "-at_install")
class TestThreeWayMatch(ProcurementCase):
    def _pay(self, bill, user=None):
        wizard = self.env["account.payment.register"].with_user(user or self.accountant).with_context(
            active_model="account.move", active_ids=bill.ids).create({})
        wizard.action_create_payments()

    def test_matching_bill_is_approved_then_paid(self):
        order = self._order()
        self._receive(order, 200)
        bill = self._bill(order)
        self.assertEqual((bill.cm_is_construction, bill.cm_match_state), (True, "matched"))
        with self.assertRaises(UserError):
            self._pay(bill)  # matched, but not approved yet
        with self.assertRaises(AccessError):
            bill.with_user(self.accountant).action_cm_approve_payment()
        bill.with_user(self.pm).action_cm_approve_payment()
        self._pay(bill)
        self.assertIn(bill.payment_state, ("paid", "in_payment"))
        self.assertEqual(bill.amount_residual, 0)

    def test_billed_more_than_received_blocks_until_resolved(self):
        order = self._order()
        self._receive(order, 200)
        bill = self._bill(order, qty=300)
        self.assertEqual(bill.cm_match_state, "mismatch")
        self.assertIn("received 200", bill.cm_match_note)
        with self.assertRaises(UserError):
            bill.with_user(self.pm).action_cm_approve_payment()
        self._receive(order, 100)  # the rest arrives: resolved
        bill.invalidate_recordset()
        bill.with_user(self.pm).action_cm_approve_payment()
        self.assertTrue(bill.cm_pay_approved_by_id)

    def test_price_must_agree_with_the_order(self):
        order = self._order(price=800)
        self._receive(order, 300)
        self.assertIn("billed at 850.00, ordered at 800.00", self._bill(order, price=850).cm_match_note)

    def test_two_bills_cannot_claim_the_same_receipt(self):
        order = self._order()
        self._receive(order, 200)
        self._bill(order)
        self._receive(order, 100)
        second = self._bill(order, qty=200)
        self.assertEqual(second.cm_match_state, "mismatch")

    def test_changing_a_bill_cancels_its_approval(self):
        order = self._order()
        self._receive(order, 300)
        bill = self._bill(order)
        bill.with_user(self.pm).action_cm_approve_payment()
        bill.button_draft()
        self.assertFalse(bill.cm_pay_approved_by_id)

    def test_stock_purchase_is_not_a_project_cost_until_issued(self):
        order = self._order()
        self._receive(order, 300)
        self._bill(order)
        self.assertEqual(self.env["cm.cost.ledger"].costs([("cm_project_id", "=", self.project.id)]), {})
