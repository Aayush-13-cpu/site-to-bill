from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.cm_procurement.tests.common import ProcurementCase


@tagged("post_install", "-at_install")
class TestRoles(ProcurementCase):
    """A project manager runs their own projects and nothing else."""

    def test_every_project_record_is_limited(self):
        """Fails when a model with a project is added without a rule in its module's cm_project_rules.xml."""
        rules, missing = self.env["ir.rule"].sudo(), []
        for name, Model in self.env.items():
            if Model._abstract or Model._transient or not name.startswith("cm.") or not Model.with_user(self.pm).has_access("read"):
                continue
            if any(f.type == "many2one" and f.comodel_name == "project.project" for f in Model._fields.values()):
                found = rules.search([("model_id.model", "=", name), ("groups", "=", False)])
                if not any("cm_limited" in (r.domain_force or "") for r in found):
                    missing.append(name)
        self.assertFalse(missing)

    def test_no_company_rights(self):
        for group in ("cm_ledger.group_accountant", "cm_procurement.group_procurement", "cm_audit.group_auditor", "account.group_account_invoice",
                      "purchase.group_purchase_user", "stock.group_stock_manager", "hr.group_hr_user", "project.group_project_manager", "base.group_system"):
            if self.env.ref(group, raise_if_not_found=False):
                self.assertFalse(self.pm.has_group(group), group)
        for model in ("cm.payroll", "cm.payroll.rule", "cm.wage.rate", "cm.wage.entry", "cm.loan", "account.payment", "cm.audit.log"):
            if model in self.env:
                self.assertFalse(self.env[model].with_user(self.pm).has_access("read"), model)
        for model in ("project.project", "account.move", "res.users", "res.partner", "product.product"):
            self.assertFalse(self.env[model].with_user(self.pm).has_access("create"), model)

    def test_orders_and_bills_of_other_projects(self):
        order = self._order()
        self._receive(order, 100)
        bill = self._bill(order, qty=100)
        entry = self.env["account.move"].create({"move_type": "entry"})
        pm = self.env(user=self.pm)
        self.assertEqual((pm["purchase.order"].search([("id", "=", order.id)]), pm["account.move"].search([("id", "in", (bill | entry).ids)])), (order, bill))
        kinds = lambda: {(c["kind"], c["id"]) for c in pm["cm.approval"].waiting()}
        self.assertIn(("bill", bill.id), kinds())
        self.assertEqual({r["project"] for r in pm["cm.finance.report"].run("monthly")["rows"]} - {self.project.name}, set())
        with self.assertRaises(AccessError):
            pm["cm.finance.report"].run("cash")
        self.project.user_id = self.boss  # somebody else runs it now
        self.assertFalse(pm["purchase.order"].search([("id", "=", order.id)]) or pm["account.move"].search([("id", "=", bill.id)]))
        self.assertNotIn(("bill", bill.id), kinds())
        for call in (lambda: bill.with_user(self.pm).action_cm_approve_payment(), lambda: order.with_user(self.pm).write({"notes": "x"}),
                     lambda: pm["cm.approval"].decide({"kind": "bill", "id": bill.id, "approve": True})):
            with self.assertRaises(AccessError):
                call()
