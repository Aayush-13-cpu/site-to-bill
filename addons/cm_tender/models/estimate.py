from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class CmEstimate(models.Model):
    """BOQ build-up with rate analysis (M02-01). Once approved, it supplies the project's budget rates (M02-06)."""

    _name = "cm.estimate"
    _description = "Estimate"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "id desc"

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    tender_id = fields.Many2one("cm.tender")
    project_id = fields.Many2one("project.project")
    overhead_pct = fields.Float("Overhead %", digits=(5, 2), tracking=True)
    profit_pct = fields.Float("Profit %", digits=(5, 2), tracking=True)
    line_ids = fields.One2many("cm.estimate.line", "estimate_id", "Items", copy=True)
    cost = fields.Monetary("Cost with overhead", compute="_compute_totals", store=True)
    price = fields.Monetary("Bid price", compute="_compute_totals", store=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved")], default="draft", readonly=True, copy=False, tracking=True)

    _valid = models.Constraint("CHECK(overhead_pct >= 0 AND profit_pct >= 0)", "Percentages cannot be negative.")

    @api.depends("line_ids.cost_amount", "line_ids.amount")
    def _compute_totals(self):
        for rec in self:
            rec.cost, rec.price = sum(rec.line_ids.mapped("cost_amount")), sum(rec.line_ids.mapped("amount"))

    def write(self, vals):
        if not self.env.su and ("state" in vals or (any(not k.startswith("message_") for k in vals) and "approved" in self.mapped("state"))):
            raise UserError(_("An approved estimate is locked. Copy it to make a new version."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if "approved" in self.mapped("state"):
            raise UserError(_("An approved estimate cannot be deleted."))

    def action_approve(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve an estimate."))
        for rec in self:
            if rec.state != "draft" or not rec.line_ids or any(line.cost_rate <= 0 for line in rec.line_ids):
                raise UserError(_("Every item needs a rate analysis before approval."))
            rec.sudo().write({"state": "approved"})
            if rec.project_id:
                rec._cm_apply(rec.project_id)

    def _cm_apply(self, project):
        """Budget rate = cost with overhead, without profit. Missing BOQ items are added with the bid rate."""
        for rec in self:
            items = {item.code: item for item in self.env["cm.boq.item"].sudo().search([("project_id", "=", project.id)])}
            for line in rec.line_ids:
                if line.code in items:
                    items[line.code].budget_rate = line.cost_rate
                else:
                    self.env["cm.boq.item"].sudo().create({"project_id": project.id, "code": line.code, "name": line.name, "unit": line.unit, "quantity": line.quantity,
                                                           "rate": line.rate, "budget_rate": line.cost_rate, "section": line.section})
            rec.sudo().write({"project_id": project.id})


class CmEstimateLine(models.Model):
    _name = "cm.estimate.line"
    _description = "Estimate Item"
    _inherit = ["cm.line.lock.mixin"]
    _order = "sequence, id"

    estimate_id = fields.Many2one("cm.estimate", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="estimate_id.currency_id")
    sequence = fields.Integer(default=10)
    code = fields.Char("Item No.", required=True)
    section = fields.Char()
    name = fields.Char("Description", required=True)
    unit = fields.Char(required=True)
    quantity = fields.Float(digits="Product Unit", required=True)
    cost_ids = fields.One2many("cm.estimate.cost", "line_id", "Rate analysis", copy=True)
    cost_rate = fields.Monetary("Cost per unit", compute="_compute_rates", store=True, help="Direct cost plus overhead.")
    rate = fields.Monetary("Bid rate", compute="_compute_rates", store=True)
    cost_amount = fields.Monetary(compute="_compute_rates", store=True)
    amount = fields.Monetary(compute="_compute_rates", store=True)

    _unique_code = models.Constraint("UNIQUE(estimate_id, code)", "This Item No. is already in the estimate.")
    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Quantity must be more than zero.")

    @api.depends("cost_ids.amount", "quantity", "estimate_id.overhead_pct", "estimate_id.profit_pct")
    def _compute_rates(self):
        for line in self:
            money = (line.currency_id or self.env.company.currency_id).round
            line.cost_rate = money(sum(line.cost_ids.mapped("amount")) * (1 + line.estimate_id.overhead_pct / 100))
            line.rate = money(line.cost_rate * (1 + line.estimate_id.profit_pct / 100))
            line.cost_amount, line.amount = money(line.cost_rate * line.quantity), money(line.rate * line.quantity)

    def _cm_lock_reason(self):
        return "approved" in self.estimate_id.mapped("state") and _("An approved estimate is locked. Copy it to make a new version.")


class CmEstimateCost(models.Model):
    """What one unit of the item needs: material, labour, machine."""

    _name = "cm.estimate.cost"
    _description = "Rate Analysis Line"
    _inherit = ["cm.line.lock.mixin"]

    line_id = fields.Many2one("cm.estimate.line", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="line_id.currency_id")
    kind = fields.Selection([("material", "Material"), ("labour", "Labour"), ("equipment", "Equipment"), ("other", "Other")], required=True, default="material")
    name = fields.Char("What", required=True)
    quantity = fields.Float("Per unit of work", digits=(16, 6), required=True)
    unit = fields.Char()
    rate = fields.Monetary(required=True)
    amount = fields.Monetary(compute="_compute_amount", store=True)

    _valid = models.Constraint("CHECK(quantity > 0 AND rate >= 0)", "Check the quantity and rate.")

    @api.depends("quantity", "rate")
    def _compute_amount(self):
        for cost in self:
            cost.amount = cost.quantity * cost.rate

    def _cm_lock_reason(self):
        return self.line_id._cm_lock_reason()
