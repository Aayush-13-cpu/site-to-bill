from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.cm_finance.tests.test_finance import FinanceCase


@tagged("post_install", "-at_install")
class TestTender(FinanceCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.qs = new_test_user(cls.env, "ten_qs", groups="cm_base.group_qs")
        cls.project.message_subscribe(cls.qs.partner_id.ids)
        cls.contract = cls.env["cm.contract"].create({"name": "RD-12/2083", "project_id": cls.project.id, "partner_id": cls.client.id, "amount": 1500000, "completion": date(2027, 6, 1)})

    def _estimate(self, **vals):
        return self.env["cm.estimate"].with_user(self.qs).create({
            "name": "Estimate", "overhead_pct": 10, "profit_pct": 20, **vals,
            "line_ids": [(0, 0, {"code": "2.1", "name": "M25 concrete", "unit": "cum", "quantity": 100, "cost_ids": [
                (0, 0, {"kind": "material", "name": "Cement", "quantity": 7.5, "rate": 800}), (0, 0, {"kind": "labour", "name": "Mason", "quantity": 0.5, "rate": 1300})]})]})

    def test_rate_analysis_and_approved_estimate_supplies_budget_rates(self):
        estimate = self._estimate(project_id=self.project.id)
        line = estimate.line_ids
        self.assertEqual((line.cost_rate, line.rate, estimate.price), (7315, 8778, 877800))  # (6000 + 650) + 10%, then + 20%
        with self.assertRaises(AccessError):
            estimate.action_approve()
        self.assertEqual(self.item.budget_rate, 12000)  # a draft changes nothing
        estimate.with_user(self.boss).action_approve()
        self.assertEqual((self.item.budget_rate, self.item.rate), (7315, 15000))  # the contract rate stays
        with self.assertRaises(UserError):
            line.quantity = 5

    def test_won_bid_opens_project_contract_and_boq(self):
        tender = self.env["cm.tender"].with_user(self.qs).create({"name": "Karnali Bridge", "partner_id": self.client.id, "reference": "EGP-77", "deadline": fields.Datetime.now() + timedelta(days=3)})
        estimate = self._estimate(tender_id=tender.id)
        estimate.with_user(self.boss).action_approve()
        with self.assertRaises(UserError):
            tender.action_submitted()
        tender.bid_amount = 877800
        tender.action_submitted()
        tender.action_won()
        item = self.env["cm.boq.item"].search([("project_id", "=", tender.project_id.id)])
        contract = self.env["cm.contract"].search([("tender_id", "=", tender.id)])
        self.assertEqual((item.code, item.rate, item.budget_rate, contract.amount, contract.name), ("2.1", 8778, 7315, 877800, "EGP-77"))

    def test_expiry_and_deadline_reach_the_attention_list(self):
        Guarantee = self.env["cm.guarantee"]
        soon, later, returned = (Guarantee.create({"name": n, "kind": "performance", "partner_id": self.vendors[0].id, "contract_id": self.contract.id, "amount": 75000, "issue_date": self.today,
                                                   "expiry": self.today + timedelta(days=d)}) for n, d in (("PG-1", 5), ("PG-2", 90), ("PG-3", 3)))
        returned.action_release()
        tender = self.env["cm.tender"].create({"name": "T", "partner_id": self.client.id, "deadline": fields.Datetime.now() + timedelta(days=2)})
        found = {(a["res_model"], a["res_id"]): a["risk"] for a in self.env["cm.dashboard"].with_user(self.boss)._cm_alerts() if a["kind"] == "expiry"}
        self.assertEqual((found.get(("cm.guarantee", soon.id)), found.get(("cm.tender", tender.id))), ("high", "high"))
        self.assertFalse({("cm.guarantee", later.id), ("cm.guarantee", returned.id)} & set(found))
        rows = {r["number"] for r in self.env["cm.finance.report"].run("guarantees")["rows"]}
        self.assertLessEqual({"PG-1", "PG-2"}, rows)
        self.assertNotIn("PG-3", rows)

    def test_guarantee_charge_reaches_both_ledgers_once(self):
        overhead = self.env["cm.cost.code"].create({"project_id": self.project.id, "code": "OH-BG", "name": "Bank charges", "is_overhead": True})
        g = self.env["cm.guarantee"].create({"name": "BG-1", "kind": "bid", "partner_id": self.vendors[0].id, "amount": 50000, "issue_date": self.today, "expiry": self.today + timedelta(days=60),
                                             "charge": 750, "cost_code_id": overhead.id})
        g.with_user(self.accountant).action_post_charge()
        self.assertEqual((self.balance("interest"), self.costs()), (750, {"finance": 750}))
        with self.assertRaises(UserError):
            g.action_post_charge()

    def _variation(self, **vals):
        return self.env["cm.variation"].with_user(self.qs).create({"contract_id": self.contract.id, "name": "Extra retaining wall", "quantity": 10, "rate": 9000, "code": "V1", "unit": "cum", **vals})

    def _approve(self, change):
        change.instruction_ref = change.instruction_ref or "SI-14"
        change.action_submit()
        change.decision_ref = "DoR/442"
        change.with_user(self.pm).action_approve()

    def test_variation_is_traceable_and_billable_only_after_approval(self):
        var = self._variation()
        with self.assertRaises(UserError):
            var.action_submit()  # no instruction, no claim
        extra = self.env["cm.boq.item"].create({"project_id": self.project.id, "code": "X9", "name": "Unapproved", "unit": "cum", "quantity": 5, "rate": 100, "is_extra": True})
        self._approve(var)
        item = var.boq_item_id
        self.assertEqual((item.is_extra, item.cm_variation_approved, item.rate, self.contract.revised_amount), (True, True, 9000, 1590000))
        self.assertIn("SI-14", "".join(item.message_ids.mapped("body")))
        for boq, qty in ((item, 4), (extra, 2)):
            self.env["cm.measurement"].create({"project_id": self.project.id, "boq_item_id": boq.id, "location_id": self.loc.id, "date": self.today, "manual_qty": qty}).action_approve()
        bill = self.env["cm.bill"].create({"project_id": self.project.id, "period_to": self.today})
        bill.action_submit()
        self.assertEqual((bill.line_ids.boq_item_id, bill.gross_amount), (item, 36000))

    def test_variation_of_an_existing_item_changes_its_quantity(self):
        self._approve(self._variation(boq_item_id=self.item.id, quantity=25))
        self.assertEqual(self.item.quantity, 125)
        rejected = self._variation(boq_item_id=self.item.id, quantity=50, instruction_ref="SI-15")
        rejected.action_submit()
        rejected.decision_ref = "DoR/443"
        rejected.with_user(self.pm).action_reject()
        self.assertEqual(self.item.quantity, 125)

    def test_granted_extension_moves_the_completion_date(self):
        claim = self.env["cm.claim"].with_user(self.qs).create({"contract_id": self.contract.id, "name": "Monsoon", "days_claimed": 40, "days_granted": 25})
        self.assertEqual(self.contract.revised_completion, date(2027, 6, 1))
        self._approve(claim)
        self.assertEqual(self.contract.revised_completion, date(2027, 6, 26))
        with self.assertRaises(UserError):
            claim.days_granted = 90
