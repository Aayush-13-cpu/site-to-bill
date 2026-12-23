from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

D1, D2, D3 = date(2026, 10, 5), date(2026, 10, 20), date(2026, 11, 5)


@tagged("post_install", "-at_install")
class TestBilling(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "bill_engineer", groups="cm_base.group_site_engineer")
        cls.qs = new_test_user(cls.env, "bill_qs", groups="cm_base.group_qs")
        cls.pm = new_test_user(cls.env, "bill_pm", groups="cm_base.group_pm")
        cls.project = cls.env["project.project"].create({
            "name": "Bill Site", "user_id": cls.pm.id, "privacy_visibility": "employees",
            "cm_retention_pct": 5, "cm_tds_pct": 1.5, "cm_vat_pct": 13,
            "cm_advance_amount": 100000, "cm_advance_recovery_pct": 10, "cm_billing_terms_confirmed": True,
        })
        cls.loc = cls.env["cm.location"].create({"name": "Block A", "project_id": cls.project.id})
        cls.project.message_subscribe((cls.engineer | cls.qs).partner_id.ids)
        Boq = cls.env["cm.boq.item"]
        cls.concrete = Boq.create({"project_id": cls.project.id, "code": "2.1", "name": "M20 concrete",
                                   "unit": "cum", "quantity": 100, "rate": 15000})
        cls.extra = Boq.create({"project_id": cls.project.id, "code": "V1", "name": "Extra retaining wall",
                                "unit": "cum", "quantity": 10, "rate": 9000, "is_extra": True})

    def _mb(self, qty, day=D1, item=None, approve=True, **dims):
        m = self.env["cm.measurement"].with_user(self.qs).create({
            "project_id": self.project.id, "boq_item_id": (item or self.concrete).id, "location_id": self.loc.id,
            "date": day, "mb_no": "MB-1", "mb_page": "12", "manual_qty": qty, **dims})
        if approve:
            m.action_approve()
        return m

    def _bill(self, period_to=D1):
        bill = self.env["cm.bill"].with_user(self.qs).create({"project_id": self.project.id, "period_to": period_to})
        bill.action_compute()
        return bill

    # Measurement Book ------------------------------------------------------
    def test_quantity_from_dimensions_or_manual(self):
        m = self._mb(0, approve=False, nos=2, length=10, breadth=0.5, depth=0.15)
        self.assertAlmostEqual(m.quantity, 1.5)
        self.assertEqual(self._mb(7.25, approve=False).quantity, 7.25)

    def test_generate_from_approved_site_work_once(self):
        log = self.env["cm.site.log"].create({
            "project_id": self.project.id, "date": D1,
            "work_ids": [(0, 0, {"boq_item_id": self.concrete.id, "location_id": self.loc.id, "quantity": 18})]})
        log.action_submit()
        log.action_approve()
        Measurement = self.env["cm.measurement"].with_user(self.qs)
        made = Measurement.cm_generate_from_site_work(self.project.id)
        self.assertEqual((len(made), made.quantity, made.state, made.source_work_id), (1, 18.0, "draft", log.work_ids))
        self.assertFalse(Measurement.cm_generate_from_site_work(self.project.id))

    def test_approved_measurement_is_locked(self):
        m = self._mb(5)
        with self.assertRaises(UserError):
            m.with_user(self.qs).write({"manual_qty": 6})
        with self.assertRaises(UserError):
            m.with_user(self.qs).write({"state": "draft"})  # only through the buttons
        with self.assertRaises(AccessError):
            self.env["cm.measurement"].with_user(self.engineer).create(
                {"project_id": self.project.id, "boq_item_id": self.concrete.id, "location_id": self.loc.id,
                 "date": D1, "manual_qty": 1})

    # RA / IPC bill ---------------------------------------------------------
    def test_first_bill_math_to_the_paisa(self):
        self._mb(30)
        bill = self._bill()
        line = bill.line_ids
        self.assertEqual((line.previous_qty, line.current_qty, line.cumulative_qty), (0.0, 30.0, 30.0))
        # 30 x 15,000 = 450,000; retention 5% = 22,500; VAT 13% = 58,500; TDS 1.5% = 6,750;
        # advance recovery 10% = 45,000 (100,000 available)  ->  net = 450,000 + 58,500 - 22,500 - 45,000 - 6,750
        self.assertEqual((bill.gross_amount, bill.retention_amount, bill.vat_amount, bill.tds_amount,
                          bill.advance_recovery_amount, bill.net_payable),
                         (450000.0, 22500.0, 58500.0, 6750.0, 45000.0, 434250.0))

    def test_rounding_to_the_paisa(self):
        self.concrete.rate = 333.33
        self._mb(3.333)
        bill = self._bill()
        self.assertEqual(bill.line_ids.current_amount, 1110.99)  # 3.333 x 333.33 = 1110.98889
        self.assertEqual(bill.retention_amount, 55.55)            # 5% of 1110.99 = 55.5495

    def test_previous_current_cumulative_and_no_double_billing(self):
        self._mb(30, day=D1)
        first = self._bill(D1)
        first.with_user(self.qs).action_submit()
        self.assertEqual(first.name, "RA-01")
        self._mb(20, day=D2)
        second = self._bill(D2)
        line = second.line_ids
        self.assertEqual((line.previous_qty, line.current_qty, line.cumulative_qty), (30.0, 20.0, 50.0))
        self.assertEqual((line.previous_amount, line.current_amount, line.cumulative_amount),
                         (450000.0, 300000.0, 750000.0))
        second.with_user(self.qs).action_submit()
        self.assertEqual(second.name, "RA-02")

    def test_advance_recovery_is_capped_at_what_is_left(self):
        self._mb(30, day=D1)
        self._bill(D1).with_user(self.qs).action_submit()          # recovers 45,000
        self._mb(20, day=D2)
        second = self._bill(D2)
        self.assertEqual(second.advance_recovery_amount, 30000.0)  # 10% of 300,000
        second.with_user(self.qs).action_submit()
        self._mb(40, day=D3)
        third = self._bill(D3)
        self.assertEqual(third.advance_recovery_amount, 25000.0)   # 10% would be 60,000; only 25,000 left

    def test_only_approved_unbilled_contract_measurements_count(self):
        self._mb(10)
        self._mb(5, approve=False)                       # not approved
        self._mb(3, item=self.extra)                      # variation item: kept out of the BOQ bill
        self._mb(7, day=D3)                               # after the period
        bill = self._bill(D1)
        self.assertEqual(bill.line_ids.mapped("current_qty"), [10.0])

    def test_cumulative_beyond_boq_blocks_submit(self):
        self._mb(120)
        bill = self._bill()
        with self.assertRaises(UserError):
            bill.with_user(self.qs).action_submit()

    def test_bill_lines_cannot_be_typed_in(self):
        self._mb(10)
        bill = self._bill()
        with self.assertRaises(UserError):
            bill.line_ids.with_user(self.qs).write({"current_qty": 99})
        with self.assertRaises(UserError):
            bill.with_user(self.qs).write({"state": "certified"})

    def test_workflow_roles_and_locks(self):
        m = self._mb(30)
        bill = self._bill()
        with self.assertRaises(AccessError):
            self.env["cm.bill"].with_user(self.engineer).create({"project_id": self.project.id, "period_to": D1})
        bill.with_user(self.qs).action_submit()
        self.assertEqual(m.bill_id, bill)
        with self.assertRaises(UserError):
            bill.with_user(self.qs).write({"cm_vat_pct": 0})
        with self.assertRaises(UserError):
            m.with_user(self.pm).action_reset_draft()  # billed measurements stay locked
        with self.assertRaises(AccessError):
            bill.with_user(self.qs).action_certify()
        bill.with_user(self.pm).action_certify()
        bill.with_user(self.pm).write({"payment_ref": "Cheque 4471"})
        bill.with_user(self.pm).action_mark_paid()
        self.assertEqual(bill.state, "paid")

    def test_sending_back_releases_measurements(self):
        m = self._mb(30)
        bill = self._bill()
        bill.with_user(self.qs).action_submit()
        bill.with_user(self.qs).action_reset_draft()
        self.assertFalse(m.bill_id)
        self.assertEqual(bill.state, "draft")

    def test_bill_report(self):
        self._mb(30)
        bill = self._bill()
        bill.with_user(self.qs).action_submit()
        html = self.env["ir.actions.report"]._render_qweb_html("cm_billing.action_report_bill", bill.ids)[0].decode()
        for text in (bill.date_bs, "Running Account Bill", "RA-01", "M20 concrete", "434,250.00", "MB-1", "Retention"):
            self.assertIn(text, html)

    def test_billing_terms_have_no_invented_defaults(self):
        # PRD v2: tax/retention/payment terms are approved business policy, never a code default.
        p = self.env["project.project"].create({"name": "New Contract"})
        self.assertEqual((p.cm_retention_pct, p.cm_tds_pct, p.cm_vat_pct, p.cm_payment_days), (0, 0, 0, 0))
        self.assertFalse(p.cm_billing_terms_confirmed)

    def test_submit_requires_confirmed_billing_terms(self):
        self._mb(30)
        self.project.cm_billing_terms_confirmed = False
        bill = self._bill()
        with self.assertRaisesRegex(UserError, "billing terms"):
            bill.action_submit()
        self.project.cm_billing_terms_confirmed = True
        bill.action_submit()
        self.assertEqual(bill.state, "submitted")

