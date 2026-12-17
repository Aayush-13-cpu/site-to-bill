from odoo import api, fields, models


class CmCostCode(models.Model):
    _inherit = "cm.cost.code"

    is_overhead = fields.Boolean("Overhead", help="May be posted without a work item (camp, utilities, site office).")


class CmBoqItem(models.Model):
    _inherit = "cm.boq.item"

    # `rate` is what the client pays. Budget rate is what we plan to spend; the approved estimate (M02-06) sets it.
    # Empty means "not set": earned value then shows as unavailable instead of a guess.
    budget_rate = fields.Monetary(tracking=True)
    budget_amount = fields.Monetary(compute="_compute_budget_amount", store=True)

    _budget_rate_positive = models.Constraint("CHECK(budget_rate >= 0)", "Budget rate cannot be negative.")

    @api.depends("quantity", "budget_rate")
    def _compute_budget_amount(self):
        for item in self:
            item.budget_amount = item.quantity * item.budget_rate


class CmRecipeLine(models.Model):
    _inherit = "cm.recipe.line"

    allowance_qty = fields.Float("BOQ allowance", digits="Product Unit", compute="_compute_allowance", store=True)

    @api.depends("quantity", "wastage_pct", "boq_item_id.quantity")
    def _compute_allowance(self):
        for line in self:
            line.allowance_qty = line._cm_need(line.boq_item_id.quantity)

    def _cm_need(self, work_qty):
        """Material for `work_qty` of the work item, with wastage, in the recipe unit."""
        self.ensure_one()
        return work_qty * self.quantity * (1 + self.wastage_pct / 100)
