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
        data = self.env["cm.dashboard"].with_user(self.pm).get_overview()
        found = {(a["kind"], a["res_id"]) for a in data["attention"]}
        self.assertLessEqual({("mismatch", bill.id), ("stock", self.project.id), ("budget", self.item.id)}, found)
        self.assertEqual([a["risk"] for a in data["attention"]], sorted((a["risk"] for a in data["attention"]), key=["high", "medium", "low"].index))
        self.assertIn("cash", data["kpis"])
        site = self.env["cm.dashboard"].with_user(self.engineer).get_overview()
        self.assertFalse({"cash"} & set(site["kpis"]) or [a for a in site["attention"] if a["kind"] in ("mismatch", "budget", "price")])
