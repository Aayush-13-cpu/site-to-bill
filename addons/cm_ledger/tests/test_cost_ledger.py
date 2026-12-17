from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.cm_base.bikram_sambat import fiscal_year

D = date(2026, 12, 10)


@tagged("post_install", "-at_install")
class TestCostLedger(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "led_engineer", groups="cm_base.group_site_engineer")
        cls.project = cls.env["project.project"].create({"name": "Bridge B-7", "privacy_visibility": "employees"})
        cls.code = cls.env["cm.cost.code"].create({"project_id": cls.project.id, "code": "BR-P2-STL", "name": "Pier P2 steel"})
        cls.camp = cls.env["cm.cost.code"].create({"project_id": cls.project.id, "code": "OH-CAMP", "name": "Camp",
                                                    "is_overhead": True})
        cls.item = cls.env["cm.boq.item"].create({
            "project_id": cls.project.id, "code": "2.1", "name": "Pier P2 footing", "unit": "cum", "quantity": 100,
            "rate": 15000, "budget_rate": 12000, "cost_code_id": cls.code.id})
        cls.ledger = cls.env["cm.cost.ledger"]

    def _event(self, **vals):
        return {"event_id": "issue:1", "project_id": self.project.id, "boq_item_id": self.item.id, "date": D,
                "cost_type": "material", "amount": 600.0, "name": "Rebar 16 mm", **vals}

    def _cost(self):
        return self.ledger.costs([("cm_project_id", "=", self.project.id)])

    def test_work_item_resolves_its_cost_code(self):
        line = self.ledger.post(self._event())
        self.assertEqual((line.cm_cost_code_id, line.amount, line.account_id), (self.code, -600.0, self.project.account_id))

    def test_same_event_posts_once_and_changed_values_are_refused(self):
        first = self.ledger.post(self._event())
        self.assertEqual(self.ledger.post(self._event()), first)
        self.assertEqual(self._cost(), {"material": 600.0})
        with self.assertRaises(UserError):
            self.ledger.post(self._event(amount=900))

    def test_reversal_not_deletion(self):
        line = self.ledger.post(self._event())
        with self.assertRaises(UserError):
            line.unlink()
        with self.assertRaises(UserError):
            line.write({"amount": -1})
        reversal = self.ledger.reverse("issue:1")
        self.assertEqual(self.ledger.reverse("issue:1"), reversal)  # repeat is harmless
        self.assertEqual(self._cost(), {"material": 0.0})
        self.assertFalse(self.ledger.reverse("never-posted"))

    def test_invalid_events_are_rejected(self):
        for bad in ({"amount": -5}, {"cost_type": "magic"}, {"date": None}, {"surprise": 1}):
            with self.assertRaises(UserError):
                self.ledger.post(self._event(**bad))
        self.item.cost_code_id = False
        with self.assertRaises(UserError):  # every posting needs a cost code
            self.ledger.post(self._event())
        with self.assertRaises(UserError):  # only overhead codes may skip the work item
            self.ledger.post(self._event(boq_item_id=None, cost_code_id=self.code.id))
        self.assertTrue(self.ledger.post(self._event(boq_item_id=None, cost_code_id=self.camp.id, cost_type="overhead")))

    def test_closed_period_blocks_costs_and_site_records(self):
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": D,
                                              "delay_ids": [(0, 0, {"cause": "rain", "hours": 1})]})
        self.env.company.sudo().fiscalyear_lock_date = D
        with self.assertRaises(UserError):
            self.ledger.post(self._event())
        with self.assertRaises(UserError):
            log.action_submit()
        with self.assertRaises(UserError):
            self.env["cm.site.log"].create({"project_id": self.project.id, "date": date(2026, 12, 9)})

    def test_recipe_allowance_includes_wastage(self):
        steel = self.env["product.product"].create({"name": "Rebar", "uom_id": self.env.ref("uom.product_uom_kgm").id})
        recipe = self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": steel.id,
                                                    "quantity": 50, "wastage_pct": 4})
        self.assertAlmostEqual(recipe.allowance_qty, 5200.0)  # 100 m³ × 50 kg + 4%

    def test_direct_bill_cost_reaches_the_same_ledger(self):
        vendor = self.env["res.partner"].create({"name": "Soil lab"})
        bill = self.env["account.move"].create({
            "move_type": "in_invoice", "partner_id": vendor.id, "invoice_date": D, "date": D,
            "invoice_line_ids": [(0, 0, {"name": "Cube test", "quantity": 1, "price_unit": 2500, "tax_ids": [(5,)],
                                         "cm_project_id": self.project.id, "cm_boq_item_id": self.item.id,
                                         "cm_cost_type": "testing"})]})
        bill.action_post()
        self.assertEqual(self._cost(), {"testing": 2500.0})

    def test_site_roles_cannot_write_the_ledger(self):
        with self.assertRaises(AccessError):
            self.env["account.analytic.line"].with_user(self.engineer).create(
                {"name": "x", "account_id": self.project.account_id.id, "amount": -1})

    def test_installing_accounting_keeps_the_companys_currency(self):
        """Odoo's generic chart is American. On a database that already works in rupees it must not relabel every amount."""
        npr = self.env.ref("base.NPR")
        npr.active = True
        company = self.env["res.company"].create({"name": "Existing contractor", "currency_id": npr.id})
        self.env["account.chart.template"].try_loading("generic_coa", company)
        self.assertEqual((company.chart_template, company.currency_id, company.country_id.code), ("generic_coa", npr, False))
        self.assertFalse(company.account_sale_tax_id | company.account_purchase_tax_id)

    def test_office_roles_can_export_and_site_roles_cannot(self):
        can = {role: new_test_user(self.env, f"exp_{role}", groups=group).has_group("base.group_allow_export") for role, group in (
            ("engineer", "cm_base.group_site_engineer"), ("keeper", "cm_base.group_storekeeper"), ("qs", "cm_base.group_qs"), ("finance", "cm_ledger.group_accountant"), ("pm", "cm_base.group_pm"))}
        self.assertEqual(can, {"engineer": False, "keeper": False, "qs": True, "finance": True, "pm": True})

    def test_no_invented_default_tax(self):
        self.assertFalse(self.env.company.account_sale_tax_id | self.env.company.account_purchase_tax_id)

    def test_nepali_fiscal_year(self):
        label, first, last = fiscal_year(D)
        self.assertEqual((label, str(first), str(last)), ("2083/84", "2026-07-17", "2027-07-16"))
        self.assertEqual(fiscal_year(first)[0], "2083/84")
        self.assertEqual(fiscal_year(date(2026, 7, 16))[0], "2082/83")
