from datetime import date

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

D = date(2026, 12, 10)


@tagged("post_install", "-at_install")
class TestLabour(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.munshi = new_test_user(env, "lab_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(env, "lab_engineer", groups="cm_base.group_site_engineer")
        cls.qs = new_test_user(env, "lab_qs", groups="cm_base.group_qs")
        cls.accountant = new_test_user(env, "lab_accountant", groups="cm_ledger.group_accountant")
        cls.pm = new_test_user(env, "lab_pm", groups="cm_base.group_pm")
        cls.project = env["project.project"].create({"name": "Bridge B-7", "privacy_visibility": "employees"})
        cls.project.user_id = cls.pm
        cls.project.message_subscribe((cls.munshi | cls.engineer | cls.qs).partner_id.ids)
        cls.boss = new_test_user(env, "lab_boss", groups="cm_base.group_management")
        code = env["cm.cost.code"].create({"project_id": cls.project.id, "code": "L", "name": "Labour"})
        cls.item = env["cm.boq.item"].create({"project_id": cls.project.id, "code": "1", "name": "Footing", "unit": "cum",
                                              "quantity": 10, "rate": 1, "cost_code_id": code.id})
        cls.hari, cls.sita = env["hr.employee"].create([{"name": "Hari"}, {"name": "Sita"}])
        Account = env["account.account"]
        cls.acc = {k: Account.create({"code": f"CML{i}", "name": k, "account_type": t}) for i, (k, t) in enumerate(
            (("wages", "expense"), ("payable", "liability_current"), ("ssf", "liability_current"), ("advance", "asset_current")))}
        env.company.write({"cm_hours_per_day": 8, "cm_wage_expense_account_id": cls.acc["wages"].id,
                           "cm_wage_payable_account_id": cls.acc["payable"].id, "cm_worker_advance_account_id": cls.acc["advance"].id})

    def _rate(self, approve=True, **vals):
        rate = self.env["cm.wage.rate"].with_user(self.accountant).create({"date_from": date(2026, 12, 1), "daily_rate": 1000, "ot_rate": 200, **vals})
        if approve:
            rate.with_user(self.boss).action_approve()
        return rate

    def _log(self, *lines, day=D, approve=True):
        log = self.env["cm.site.log"].with_user(self.munshi).create({
            "project_id": self.project.id, "date": day,
            "labour_ids": [(0, 0, {"trade": "mason", "boq_item_id": self.item.id, **line}) for line in lines]})
        log.with_user(self.engineer).action_submit()
        if approve:
            log.with_user(self.qs).action_approve()
        return log

    def _entries(self, log):
        return self.env["cm.wage.entry"].search([("labour_id", "in", log.labour_ids.ids)], order="id")

    def _cost(self):
        return self.env["cm.cost.ledger"].costs([("cm_project_id", "=", self.project.id)]).get("labour", 0)

    def test_approved_attendance_becomes_labour_cost_once(self):
        self._rate(trade="mason")
        log = self._log({"employee_id": self.hari.id, "ot_hours": 2}, {"headcount": 6, "gang": "Ram", "hours": 4})
        self.assertEqual(self._entries(log).mapped("amount"), [1400, 3000])  # 1000 + 2×200; 6 people × half a day
        self.assertEqual(self._cost(), 4400)
        self.env["cm.wage.entry"]._cm_from_lines(log.labour_ids)  # repeated
        self.assertEqual(self._cost(), 4400)

    def test_nothing_is_charged_before_approval_and_reopening_reverses(self):
        self._rate(trade="mason")
        log = self._log({"headcount": 2}, approve=False)
        self.assertEqual(self._cost(), 0)
        log.with_user(self.qs).action_approve()
        self.assertEqual(self._cost(), 2000)
        log.with_user(self.pm).action_reset_draft()
        self.assertEqual(self._cost(), 0)
        log.labour_ids.headcount = 3
        log.with_user(self.engineer).action_submit()
        log.with_user(self.qs).action_approve()
        self.assertEqual(self._cost(), 3000)
        self.assertEqual(self._entries(log).mapped("state"), ["reversed", "posted"])

    def test_missing_rate_never_blocks_the_site_and_is_priced_later(self):
        rate = self._rate(approve=False, trade="mason")
        log = self._log({"headcount": 2})
        self.assertEqual((log.state, self._entries(log).state), ("approved", "missing"))
        self.assertIn("No approved wage rate", self._entries(log).problem)
        rate.with_user(self.boss).action_approve()
        self.assertEqual((self._entries(log).state, self._cost()), ("posted", 2000))

    def test_most_specific_rate_wins(self):
        self._rate(trade="mason", daily_rate=1000)
        self._rate(trade="mason", project_id=self.project.id, daily_rate=1100)
        self._rate(employee_id=self.hari.id, daily_rate=1500)
        self._rate(employee_id=self.hari.id, daily_rate=9999, date_from=date(2026, 12, 20))  # not valid yet
        log = self._log({"employee_id": self.hari.id}, {"headcount": 1})
        self.assertEqual(self._entries(log).mapped("amount"), [1500, 1100])

    def test_subcontract_gang_is_not_paid_as_wages(self):
        self._rate(trade="mason")
        gang = self.env["res.partner"].create({"name": "Piling contractor"})
        self.assertFalse(self._entries(self._log({"headcount": 8, "subcontractor_id": gang.id})))

    @mute_logger("odoo.sql_db")
    def test_worker_listed_once_per_day(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._log({"employee_id": self.hari.id}, {"employee_id": self.hari.id})

    def _payroll(self, compute=True):
        payroll = self.env["cm.payroll"].with_user(self.accountant).create({"date_from": date(2026, 12, 1), "date_to": date(2026, 12, 15)})
        if compute:
            payroll.action_compute()
        return payroll

    def test_payroll_uses_only_approved_rules_and_balances(self):
        self._rate(trade="mason")
        self._log({"employee_id": self.hari.id}, {"employee_id": self.sita.id, "ot_hours": 1}, {"headcount": 5, "gang": "Ram"})
        Rule = self.env["cm.payroll.rule"].with_user(self.accountant)
        values = {"account_id": self.acc["ssf"].id, "date_from": date(2026, 1, 1)}  # test figures only
        rules = Rule.create([{"name": "Worker share", "side": "worker", "percent": 10, **values},
                             {"name": "Company share", "side": "employer", "percent": 20, **values},
                             {"name": "Not approved", "side": "worker", "percent": 50, **values}])
        rules[:2].with_user(self.boss).action_approve()
        payroll = self._payroll()
        hari, gang = (payroll.line_ids.filtered(lambda l: l.payee == n) for n in ("Hari", "Ram"))
        self.assertEqual((hari.gross, hari.deducted, hari.net), (1000, 100, 900))
        self.assertEqual((gang.gross, gang.deducted), (5000, 0))
        hari.advance = 300
        with self.assertRaises(AccessError):
            payroll.action_approve()
        payroll.with_user(self.boss).action_approve()
        with self.assertRaises(UserError):
            hari.advance = 0
        payroll.action_post()
        balance = {name: sum(payroll.move_id.line_ids.filtered(lambda l: l.account_id == a).mapped("balance")) for name, a in self.acc.items()}
        self.assertEqual(balance, {"wages": 7200 + 440, "ssf": -(220 + 440), "advance": -300, "payable": -(7200 - 220 - 300)})
        payroll.action_register_payment()
        self.assertEqual(payroll.state, "paid")
        paid = self.env["account.move.line"].search([("account_id", "=", self.acc["payable"].id)])
        self.assertEqual(sum(paid.mapped("balance")), 0)
        self.assertEqual(self._cost(), 7200)  # posting payroll adds no second project cost

    def test_attendance_is_paid_once(self):
        self._rate(trade="mason")
        log = self._log({"employee_id": self.hari.id})
        first = self._payroll()
        first.with_user(self.boss).action_approve()
        self.assertFalse(self._payroll().line_ids)
        with self.assertRaises(UserError):
            log.with_user(self.pm).action_reset_draft()  # already in an approved payroll

    def test_approved_rates_are_locked_and_site_roles_see_no_wages(self):
        rate = self._rate(trade="mason")
        with self.assertRaises(UserError):
            rate.daily_rate = 5000
        rate.date_to = date(2026, 12, 31)  # ending it is allowed
        with self.assertRaises(AccessError):
            self.env["cm.wage.rate"].with_user(self.engineer).search([]).mapped("daily_rate")

    def test_missing_accounts_are_named(self):
        self._rate(trade="mason")
        self._log({"employee_id": self.hari.id})
        payroll = self._payroll()
        payroll.with_user(self.boss).action_approve()
        self.env.company.cm_wage_payable_account_id = False
        with self.assertRaisesRegex(UserError, "Wages payable account"):
            payroll.action_post()
