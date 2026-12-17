from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CmCostCode(models.Model):
    """Contract model for M01 (owner: Developer A, who extends it with _inherit). See docs/contracts/cost-ledger.md."""

    _name = "cm.cost.code"
    _description = "Cost Code"
    _order = "code"
    _rec_names_search = ["code", "name"]

    code = fields.Char(required=True)
    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    is_overhead = fields.Boolean("Overhead", help="May be posted without a work item (camp, utilities, site office).")
    active = fields.Boolean(default=True)

    _unique_code = models.Constraint("UNIQUE(company_id, code)", "This cost code already exists.")

    @api.depends("code", "name")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.code or ''} {rec.name or ''}".strip()


class CmBoqItem(models.Model):
    _inherit = "cm.boq.item"

    cost_code_id = fields.Many2one("cm.cost.code", index=True, ondelete="restrict", tracking=True)
    # Contract rate (`rate`) is what the client pays. Budget rate is what we plan to spend: set by the approved
    # estimate (M02). Empty means "not set": earned value then shows as unavailable instead of a guess.
    budget_rate = fields.Monetary(tracking=True)
    budget_amount = fields.Monetary(compute="_compute_budget_amount", store=True)
    recipe_ids = fields.One2many("cm.material.recipe", "boq_item_id", "Material recipe")

    _budget_rate_positive = models.Constraint("CHECK(budget_rate >= 0)", "Budget rate cannot be negative.")

    @api.depends("quantity", "budget_rate")
    def _compute_budget_amount(self):
        for item in self:
            item.budget_amount = item.quantity * item.budget_rate


class CmMaterialRecipe(models.Model):
    """Contract model for M01 (owner: Developer A). Material needed per unit of a work item."""

    _name = "cm.material.recipe"
    _description = "Material Recipe Line"
    _order = "boq_item_id, id"

    boq_item_id = fields.Many2one("cm.boq.item", "Work item", required=True, index=True, ondelete="cascade")
    project_id = fields.Many2one(related="boq_item_id.project_id", store=True, index=True)
    product_id = fields.Many2one("product.product", "Material", required=True, ondelete="restrict")
    uom_id = fields.Many2one("uom.uom", "Unit", required=True, compute="_compute_uom_id", store=True,
                             readonly=False, precompute=True)
    qty_per_unit = fields.Float("Quantity per unit of work", digits=(16, 6), required=True)
    wastage_pct = fields.Float("Wastage allowance %", digits=(5, 2))
    allowance_qty = fields.Float("BOQ allowance", digits="Product Unit", compute="_compute_allowance", store=True)

    _unique_material = models.Constraint("UNIQUE(boq_item_id, product_id)", "This material is already in the recipe.")
    _qty_positive = models.Constraint("CHECK(qty_per_unit > 0)", "Quantity per unit must be more than zero.")
    _wastage_valid = models.Constraint("CHECK(wastage_pct >= 0 AND wastage_pct <= 100)", "Wastage must be 0 to 100%.")

    @api.depends("product_id")
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.uom_id or line.product_id.uom_id

    @api.depends("qty_per_unit", "wastage_pct", "boq_item_id.quantity")
    def _compute_allowance(self):
        for line in self:
            line.allowance_qty = line._cm_need(line.boq_item_id.quantity)

    @api.constrains("uom_id", "product_id")
    def _check_unit(self):
        for line in self:
            if not line.uom_id._has_common_reference(line.product_id.uom_id):
                raise ValidationError(_("%(unit)s cannot be converted to %(stock)s, the stock unit of %(product)s.",
                                        unit=line.uom_id.name, stock=line.product_id.uom_id.name,
                                        product=line.product_id.display_name))

    def _cm_need(self, work_qty):
        """Material for `work_qty` of the work item, with wastage, in the recipe unit."""
        self.ensure_one()
        return work_qty * self.qty_per_unit * (1 + self.wastage_pct / 100)
