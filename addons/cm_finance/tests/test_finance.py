from datetime import date, timedelta

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.cm_procurement.tests.common import ProcurementCase

NAMES = {"income": "income", "vat": "liability_current", "tds": "asset_current", "retention": "asset_current", "advance": "liability_current", "sub_retention": "liability_current",
         "sub_expense": "expense", "site_expense": "expense", "loan": "liability_non_current", "interest": "expense", "worker_advance": "asset_current"}


class FinanceCase(ProcurementCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env["account.account"]
        cls.acc = {n: Account.create({"code": f"CMF{i:02d}", "name": f"Test {n}", "account_type": t}) for i, (n, t) in enumerate(NAMES.items())}
        cls.env.company.write({f"cm_{n}_account_id": a.id for n, a in cls.acc.items()})
        cls.client = cls.env["res.partner"].create({"name": "Department of Roads"})
        cls.project.write({"partner_id": cls.client.id, "cm_retention_pct": 5, "cm_tds_pct": 1.5, "cm_vat_pct": 13, "cm_advance_amount": 100000, "cm_advance_recovery_pct": 10,
                           "cm_payment_days": 30, "cm_billing_terms_confirmed": True})  # test figures only
        cls.loc = cls.env["cm.location"].create({"name": "Pier P2", "project_id": cls.project.id})

    def balance(self, name):
        return sum(self.env["account.move.line"].search([("account_id", "=", self.acc[name].id), ("parent_state", "=", "posted")]).mapped("balance"))

    def costs(self):
        return self.env["cm.cost.ledger"].costs([("cm_project_id", "=", self.project.id)])

    def certified_bill(self, qty=30):
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": self.today - timedelta(days=1),
                                              "work_ids": [(0, 0, {"boq_item_id": self.item.id, "location_id": self.loc.id, "quantity": qty})]})
        log.action_submit()
        log.action_approve()
        self.env["cm.measurement"].cm_generate_from_site_work(self.project.id).action_approve()
        bill = self.env["cm.bill"].create({"project_id": self.project.id, "period_to": self.today})
        bill.action_submit()
        bill.action_certify()
        return bill

    def pay(self, move):
        self.env["account.payment.register"].with_context(active_model="account.move", active_ids=move.ids).create({}).action_create_payments()


@tagged("post_install", "-at_install")
class TestFinance(FinanceCase):
    def test_daily_report_to_paid_ra_invoice(self):
        """DPR, measurement, RA bill, invoice, payment: the quantity is typed once and every amount reconciles."""
        bill = self.certified_bill()
        self.assertEqual(bill.line_ids.current_qty, 30)
        with self.assertRaises(AccessError):
            bill.with_user(self.engineer).sudo(False).action_post_invoice()
        bill.with_user(self.accountant).action_post_invoice()
        # 450,000 + 13% VAT − 5% retention − 10% advance − 1.5% TDS
        self.assertEqual([self.balance(n) for n in ("income", "vat", "retention", "advance", "tds")], [-450000, -58500, 22500, 45000, 6750])
        self.assertEqual((bill.invoice_id.amount_total, bill.net_payable, bill.invoice_id.invoice_date_due), (434250, 434250, bill.due_date))
        with self.assertRaises(UserError):
            bill.action_post_invoice()
        with self.assertRaises(UserError):
            bill.action_mark_paid()  # the payment decides, not a click
        self.pay(bill.invoice_id)
        self.assertEqual((bill.state, bill.invoice_id.amount_residual), ("paid", 0))

    def test_missing_account_is_named_and_nothing_is_posted(self):
        bill = self.certified_bill()
        self.env.company.cm_tds_account_id = False
        with self.assertRaisesRegex(UserError, "TDS deducted by clients"):
            bill.action_post_invoice()
        self.assertFalse(bill.invoice_id)

    def test_retention_release_never_exceeds_what_is_held(self):
        self.certified_bill().action_post_invoice()
        with self.assertRaises(UserError):
            self.project.cm_release_retention(30000, self.today)
        self.project.cm_release_retention(22500, self.today)
        self.assertEqual((self.project._cm_retention_held(), self.balance("retention")), (0, 0))

    def _work_order(self):
        order = self.env["cm.subcontract"].create({"name": "WO-1", "project_id": self.project.id, "partner_id": self.vendors[0].id, "work_type": "piling", "retention_pct": 10,
                                                   "line_ids": [(0, 0, {"boq_item_id": self.item.id, "quantity": 100, "rate": 500})]})
        order.with_user(self.pm).action_approve()
        return order

    def _measure(self, order, qty):
        m = self.env["cm.subcontract.measure"].create({"subcontract_id": order.id, "line_id": order.line_ids.id, "quantity": qty, "date": self.today})
        m.action_approve()
        return m

    def test_subcontract_measure_bill_retention_payment(self):
        order = self._work_order()
        self._measure(order, 40)
        with self.assertRaises(UserError):
            self._measure(order, 61)  # more than agreed
        bill = order.action_create_bill()
        with self.assertRaises(UserError):
            order.action_create_bill()  # a measurement is billed once
        self.assertEqual((bill.amount_total, bill.cm_match_state), (18000, "matched"))
        bill.action_post()
        self.assertEqual((self.costs(), self.balance("sub_retention")), ({"subcontract": 20000}, -2000))
        with self.assertRaises(UserError):
            self.pay(bill)  # not approved
        bill.with_user(self.pm).action_cm_approve_payment()
        self.pay(bill)
        order.invalidate_recordset()
        self.assertEqual((order.billed, order.paid, order.to_pay, order.retention_held), (20000, 18000, 0, 2000))
        release = order.with_user(self.pm).action_release_retention()
        release.action_post()
        order.invalidate_recordset()
        self.assertEqual((order.retention_held, order.to_pay, self.costs()), (0, 2000, {"subcontract": 20000}))

    def test_changed_subcontract_bill_is_a_mismatch(self):
        order = self._work_order()
        self._measure(order, 40)
        bill = order.action_create_bill()
        bill.invoice_line_ids.filtered("cm_subcontract_measure_ids").quantity = 45
        bill.action_post()
        with self.assertRaises(UserError):
            bill.with_user(self.pm).action_cm_approve_payment()

    def _expense(self, user=None, **vals):
        return self.env["cm.site.expense"].with_user(user or self.engineer).create({"project_id": self.project.id, "date": self.today, "name": "Binding wire", "amount": 1500, "boq_item_id": self.item.id, **vals})

    def test_site_expense_posts_once_and_balances(self):
        rec = self._expense()
        rec.action_submit()
        with self.assertRaises(AccessError):
            rec.action_post()
        rec.with_user(self.accountant).action_post()
        self.assertEqual((self.balance("site_expense"), self.costs()), (1500, {"expense": 1500}))
        with self.assertRaises(UserError):
            rec.with_user(self.accountant).action_post()
        advance = self._expense(kind="advance", boq_item_id=False, name="Advance to Ram")
        advance.action_submit()
        advance.with_user(self.accountant).action_post()
        self.assertEqual((self.balance("worker_advance"), self.costs()), (1500, {"expense": 1500}))  # an advance is not a cost
        bill = self._expense(kind="bill", partner_id=self.vendors[0].id)
        bill.action_submit()
        bill.with_user(self.accountant).action_post()
        self.assertEqual(self.costs(), {"expense": 1500})  # a draft bill is not a cost yet
        bill.sudo().move_id.action_post()
        self.assertEqual((self.costs(), bill.sudo().move_id.cm_is_construction), ({"expense": 3000}, True))

    def test_phone_expense_is_idempotent_private_and_respects_closed_periods(self):
        Op = self.env["cm.sync.operation"].with_user(self.engineer)
        data = {"uuid": "ex-1", "project_id": self.project.id, "date": str(self.today), "kind": "cash", "amount": 900, "description": "Tea and water", "boq_item_id": self.item.id, "submit": True}
        push = lambda i, d=data: Op._cm_push([{"op_id": i, "action": "expense.upsert", "payload": d}])["results"][0]
        self.assertEqual([push("e1")["status"], push("e1")["status"], push("e2")["status"]], ["applied", "duplicate", "conflict"])
        self.assertEqual(self.env["cm.site.expense"].search_count([("client_uuid", "=", "ex-1")]), 1)
        other = self.env["res.users"].create({"login": "fin_other", "name": "Other", "group_ids": [(6, 0, [self.env.ref("cm_base.group_site_engineer").id])]})
        self.assertFalse(self.env["cm.site.expense"].with_user(other).search([("client_uuid", "=", "ex-1")]))
        self.env.company.sudo().fiscalyear_lock_date = self.today
        self.assertEqual(push("e3", {**data, "uuid": "ex-2"})["error"]["code"], "closed_period")

    def test_loan_plan_clears_exactly_and_posts_interest(self):
        loan = self.env["cm.loan"].create({"name": "Excavator loan", "partner_id": self.vendors[0].id, "principal": 1000000, "annual_rate": 12, "months": 12, "first_due": date(2027, 1, 15)})
        loan.action_plan()
        self.assertEqual(len(loan.line_ids), 12)
        self.assertAlmostEqual(sum(loan.line_ids.mapped("principal")), 1000000, 2)
        self.assertAlmostEqual(loan.line_ids[0].total, 88848.79, 2)  # standard reducing-balance instalment
        loan.line_ids[0].action_pay()
        self.assertEqual((self.balance("interest"), self.balance("loan")), (10000, loan.line_ids[0].principal))
        with self.assertRaises(UserError):
            loan.line_ids[0].action_pay()
