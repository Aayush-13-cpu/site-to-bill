from datetime import timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .test_finance import FinanceCase


@tagged("post_install", "-at_install")
class TestReports(FinanceCase):
    def run_report(self, name, *args):
        return self.env["cm.finance.report"].run(name, *args)

    def mine(self, report, key="project"):
        return next(r for r in report["rows"] if r[key] == "Bridge B-7")

    def test_earned_value_cost_and_profit_reconcile_to_source(self):
        bill = self.certified_bill()  # 30 m³ yesterday at a budget rate of 12,000
        self.env["cm.cost.ledger"].post({"event_id": "t:1", "project_id": self.project.id, "boq_item_id": self.item.id, "date": self.today - timedelta(days=1), "cost_type": "labour", "amount": 300000, "name": "x"})
        week = self.mine(self.run_report("weekly"))
        self.assertEqual((week["earned"], week["cost"], week["result"]), (360000, 300000, 60000))
        item = next(r for r in self.run_report("items")["rows"] if r["item"] == self.item.display_name)
        self.assertEqual((item["unit_cost"], item["left"]), (10000, 900000))
        month = self.run_report("monthly", self.today - timedelta(days=20), self.today)
        self.assertEqual((self.mine(month)["revenue"], self.mine(month)["profit"], self.mine(month)["retention"]), (bill.gross_amount, 150000, 22500))
        ledger = sum(self.env["cm.cost.ledger"].costs([("date", ">=", self.today - timedelta(days=20)), ("date", "<=", self.today)]).values())
        self.assertAlmostEqual(month["total"]["cost"], ledger, 2)

    def test_unknown_figures_are_not_zero(self):
        self.env["cm.cost.ledger"].post({"event_id": "t:2", "project_id": self.project.id, "boq_item_id": self.item.id, "date": self.today, "cost_type": "labour", "amount": 100, "name": "x"})
        item = next(r for r in self.run_report("items")["rows"] if r["item"] == self.item.display_name)
        self.assertIsNone(item["unit_cost"])  # nothing done yet: no division by zero, no fake number
        self.item.budget_rate = 0
        self.certified_bill()
        report = self.run_report("weekly")
        self.assertIn("2.1", report["note"])
        self.assertTrue(self.mine(report)["incomplete"])

    def test_statements_balance(self):
        self.certified_bill().action_post_invoice()
        trial = self.run_report("trial")
        self.assertAlmostEqual(trial["total"]["debit"], trial["total"]["credit"], 2)
        self.assertAlmostEqual(self.run_report("balance")["total"]["amount"], 0, 2)
        self.assertGreaterEqual(self.run_report("income")["total"]["amount"], 450000)
        self.assertRegex(trial["fiscal_year"], r"^\d{4}/\d{2}$")

    def test_cash_flow_and_equity_agree_with_the_other_statements(self):
        """M10-09: every bank and cash entry is in one activity, and the closing figures equal the balance sheet."""
        bank = self.env["account.journal"].search([("type", "=", "bank"), ("company_id", "=", self.env.company.id)], limit=1).default_account_id
        machine, capital = self.env["account.account"].create([{"code": "CMT01", "name": "Test excavator", "account_type": "asset_fixed"}, {"code": "CMT02", "name": "Test capital", "account_type": "equity"}])
        before = {n: self.run_report(n) for n in ("cashflow", "equity")}

        def post(day, *lines):
            self.env["account.move"].create({"date": day, "line_ids": [(0, 0, {"account_id": a.id, "debit": max(x, 0), "credit": max(-x, 0)}) for a, x in lines]}).action_post()
        post(self.today, (bank, 5000000), (capital, -5000000))
        post(self.today, (machine, 3000000), (bank, -3000000))
        post(self.today, (self.acc["loan"], 100000), (self.acc["interest"], 20000), (bank, -120000))
        post(self.today, (self.acc["site_expense"], 40000), (bank, -40000))
        post(self.today - timedelta(days=800), (bank, 700), (capital, -700))  # before this year: opening balance only
        self.certified_bill().action_post_invoice()  # no cash yet

        flow = self.run_report("cashflow")
        rows = {r["account"]: (r["group"], r["amount"]) for r in flow["rows"]}
        self.assertEqual(rows["Test capital"], ("Financing", 5000000))
        self.assertEqual(rows["Test loan"], ("Financing", -100000))
        self.assertEqual(rows["Test excavator"], ("Investing", -3000000))
        self.assertEqual((rows["Test interest"], rows["Test site_expense"]), (("Operating", -20000), ("Operating", -40000)))
        self.assertNotIn("Test income", rows)
        self.assertAlmostEqual(flow["total"]["amount"] - before["cashflow"]["total"].get("amount", 0), 1840000, 2)

        equity = self.run_report("equity")
        capital_row = next(r for r in equity["rows"] if r["account"] == "Test capital")
        self.assertEqual((capital_row["opening"], capital_row["change"], capital_row["closing"]), (700, 5000000, 5000700))
        self.assertAlmostEqual(equity["rows"][-1]["change"], self.run_report("income")["total"]["amount"], 2)
        sheet = sum(r["amount"] for r in self.run_report("balance")["rows"] if r["group"] == "Equity")
        self.assertAlmostEqual(equity["total"]["closing"], -sheet, 2)
        with self.assertRaises(AccessError):
            self.env["cm.finance.report"].with_user(self.engineer).run("cashflow")

    def test_registered_payments_reach_cash_and_never_change_the_forecast(self):
        """Odoo Community keeps registered payments on "outstanding" accounts; that money must not disappear."""
        invoice = self.certified_bill()
        invoice.action_post_invoice()
        order = self._order()
        self._receive(order, 300)
        bill = self._bill(order)
        Report = self.env["cm.finance.report"]

        def figures():
            return Report._cash_now(), self.run_report("cashflow")["total"].get("amount", 0), self.run_report("cash")["rows"][-1]["balance"]
        bill.with_user(self.pm).action_cm_approve_payment()
        for move, amount in ((invoice.invoice_id, 434250), (bill, -240000)):
            before = figures()
            self.pay(move)
            for was, now, change in zip(before, figures(), (amount, amount, 0)):
                self.assertAlmostEqual(now - was, change, 2)

    def test_cash_forecast_lists_every_expected_payment_once(self):
        before = self.run_report("cash")["total"]
        bill = self.certified_bill()
        submitted = self.run_report("cash")["total"]
        bill.action_post_invoice()
        invoiced = self.run_report("cash")["total"]
        self.assertAlmostEqual(submitted["clients"] - before["clients"], 434250, 2)
        self.assertAlmostEqual(invoiced["clients"], submitted["clients"], 2)  # the bill and its invoice are not both counted
        loan = self.env["cm.loan"].create({"name": "L", "partner_id": self.client.id, "principal": 1200, "annual_rate": 0, "months": 12, "first_due": self.today})
        loan.action_plan()
        self.assertAlmostEqual(self.run_report("cash")["total"]["loans"] - before["loans"], -1200, 2)

    def test_rights(self):
        Report = self.env["cm.finance.report"]
        with self.assertRaises(AccessError):
            Report.with_user(self.engineer).run("trial")
        self.assertNotIn("trial", [m["name"] for m in Report.with_user(self.engineer).menu()])
        self.assertIn("trial", [m["name"] for m in Report.with_user(self.accountant).menu()])

    def test_alerts_open_the_right_records(self):
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 5})
        order = self._order()
        self._receive(order, 100)
        bill = self._bill(order, qty=300)
        plan = self.env["cm.material.plan"].search([("project_id", "=", self.project.id), ("product_id", "=", self.cement.id)])
        plan.write({"daily_use": 100, "lead_days": 7})
        self.env["cm.cost.ledger"].post({"event_id": "t:3", "project_id": self.project.id, "boq_item_id": self.item.id, "date": self.today, "cost_type": "labour", "amount": 2000000, "name": "x"})
        data = self.env["cm.dashboard"].with_user(self.boss).get_overview()
        found = {(a["kind"], a["res_id"]) for a in data["attention"]}
        self.assertLessEqual({("mismatch", bill.id), ("stock", self.project.id), ("budget", self.item.id)}, found)
        self.assertEqual([a["risk"] for a in data["attention"]], sorted((a["risk"] for a in data["attention"]), key=["high", "medium", "low"].index))
        self.assertIn("cash", data["kpis"])
        site = self.env["cm.dashboard"].with_user(self.engineer).get_overview()
        self.assertFalse({"cash"} & set(site["kpis"]) or [a for a in site["attention"] if a["kind"] in ("mismatch", "budget", "price")])
