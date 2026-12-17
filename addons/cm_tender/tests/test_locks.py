from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.cm_finance.tests.test_finance import FinanceCase


@tagged("post_install", "-at_install")
class TestLocks(FinanceCase):
    """Nobody can skip an approval by writing records directly through the API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.boss = new_test_user(cls.env, "lock_boss", groups="cm_base.group_pm,cm_ledger.group_accountant,cm_procurement.group_procurement")
        contract = cls.env["cm.contract"].create({"name": "C-1", "project_id": cls.project.id, "partner_id": cls.client.id})
        work, change = {"project_id": cls.project.id}, {"contract_id": contract.id, "name": "X"}
        cls.vals = {
            "cm.site.log": work,
            "cm.measurement": {**work, "boq_item_id": cls.item.id, "location_id": cls.loc.id, "date": cls.today, "manual_qty": 1},
            "cm.bill": {**work, "period_to": cls.today},
            "cm.requisition": {**work, "boq_item_id": cls.item.id, "needed_by": cls.today},
            "cm.wage.rate": {"trade": "mason", "daily_rate": 1},
            "cm.payroll": {"date_from": cls.today, "date_to": cls.today},
            "cm.site.expense": {**work, "name": "X", "amount": 1},
            "cm.subcontract": {**work, "name": "WO-L", "partner_id": cls.vendors[0].id, "work_type": "other"},
            "cm.estimate": {"name": "X"},
            "cm.variation": {**change, "quantity": 1},
            "cm.claim": change,
        }

    def test_records_always_start_as_drafts(self):
        for model, vals in self.vals.items():
            Model, done = self.env[model].with_user(self.boss), "certified" if model == "cm.bill" else "approved"
            for name, create in (("value", lambda: Model.create({**vals, "state": done})), ("context", lambda: Model.with_context(default_state=done).create(vals))):
                with self.subTest(model=model, by=name), self.assertRaises(UserError), self.cr.savepoint():
                    create()
            with self.subTest(model=model, by="normal"):
                self.assertEqual(Model.create(vals).state, "draft")

    def test_workflow_fields_cannot_be_set_on_create(self):
        for model, field in (("cm.payroll", "approved_by_id"), ("cm.wage.rate", "approved_by_id"), ("cm.requisition", "approved_by_id")):
            with self.subTest(model=model), self.assertRaises(UserError), self.cr.savepoint():
                self.env[model].with_user(self.boss).with_context(**{f"default_{field}": self.boss.id}).create(self.vals[model])

    def test_lines_of_approved_records_are_locked(self):
        order = self.env["cm.subcontract"].create({**self.vals["cm.subcontract"], "line_ids": [(0, 0, {"boq_item_id": self.item.id, "quantity": 1, "rate": 1})]})
        estimate = self.env["cm.estimate"].create({"name": "E", "line_ids": [(0, 0, {"code": "1", "name": "X", "unit": "cum", "quantity": 1, "cost_ids": [(0, 0, {"name": "C", "quantity": 1, "rate": 1})]})]})
        request = self.env["cm.requisition"].create({**self.vals["cm.requisition"], "needed_by": self.today + timedelta(days=1), "line_ids": [(0, 0, {"product_id": self.cement.id, "quantity": 1})]})
        request.action_submit()
        order.action_approve()
        estimate.action_approve()
        steel = self.env["product.product"].create({"name": "Steel", "is_storable": True})
        new = {
            order: ("cm.subcontract.line", {"subcontract_id": order.id, "boq_item_id": self.item.id, "quantity": 9, "rate": 9}),
            estimate: ("cm.estimate.line", {"estimate_id": estimate.id, "code": "2", "name": "Y", "unit": "cum", "quantity": 1}),
            estimate.line_ids: ("cm.estimate.cost", {"line_id": estimate.line_ids.id, "name": "Y", "quantity": 1, "rate": 1}),
            request: ("cm.requisition.line", {"requisition_id": request.id, "product_id": steel.id, "quantity": 9}),
        }
        for parent, (model, vals) in new.items():
            lines = parent.cost_ids if model == "cm.estimate.cost" else parent.line_ids
            for action in (lambda: self.env[model].with_user(self.boss).create(vals), lambda: lines.with_user(self.boss).unlink()):
                with self.subTest(model=model), self.assertRaises(UserError), self.cr.savepoint():
                    action()

    def test_paid_instalments_are_locked(self):
        loan = self.env["cm.loan"].create({"name": "L", "partner_id": self.vendors[0].id, "principal": 100, "annual_rate": 0, "months": 2, "first_due": self.today})
        loan.action_plan()
        first, second = loan.line_ids
        first.with_user(self.boss).action_pay()
        for action in (first.with_user(self.boss).unlink, lambda: second.with_user(self.boss).write({"move_id": first.move_id.id})):
            with self.assertRaises(UserError), self.cr.savepoint():
                action()

    def test_approval_marks_cannot_be_written_directly(self):
        bill = self.env["account.move"].create({"move_type": "in_invoice", "partner_id": self.vendors[0].id})
        order = self.env["purchase.order"].create({"partner_id": self.vendors[0].id})
        for record, field, value in ((bill, "cm_pay_approved_by_id", self.boss.id), (order, "cm_chosen", True), (self.item, "cm_variation_approved", True)):
            mine = record.with_user(self.boss)
            for action in (lambda: mine.write({field: value}), lambda: mine.with_context(**{f"default_{field}": value}).copy({"code": "COPY"} if record == self.item else {})):
                with self.subTest(field=field), self.assertRaises(UserError), self.cr.savepoint():
                    action()
