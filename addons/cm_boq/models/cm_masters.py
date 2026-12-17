from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CmCostCode(models.Model):
    """M01-05. Free code per project until the structure is agreed (PROGRESS.md Q10)."""
    _name = "cm.cost.code"
    _description = "Cost Code"
    _order = "project_id, code"
    _rec_names_search = ["code", "name"]

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="project_id.company_id", store=True, index=True)
    code = fields.Char(required=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _unique_code = models.Constraint("UNIQUE(project_id, code)", "This cost code already exists in the project.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip()
        return super().create(vals_list)

    def write(self, vals):
        if "project_id" in vals and any(cc.project_id.id != vals["project_id"] for cc in self):
            raise UserError(_("A cost code cannot be moved to another project."))
        if vals.get("code"):
            vals["code"] = vals["code"].strip()
        return super().write(vals)

    @api.depends("code", "name")
    def _compute_display_name(self):
        for cc in self:
            cc.display_name = f"{cc.code} {cc.name or ''}".strip()


class CmRecipeLine(models.Model):
    """M01-14. Material needed per BOQ unit. Values are configured by the contractor, never seeded (Q4)."""
    _name = "cm.recipe.line"
    _description = "BOQ Material Recipe Line"
    _order = "boq_item_id, id"

    boq_item_id = fields.Many2one("cm.boq.item", required=True, index=True, ondelete="cascade")
    project_id = fields.Many2one(related="boq_item_id.project_id", store=True, index=True)
    company_id = fields.Many2one(related="boq_item_id.company_id", store=True)
    product_id = fields.Many2one("product.product", "Material", required=True, ondelete="restrict")
    quantity = fields.Float("Qty per BOQ unit", digits="Product Unit", required=True)
    uom_id = fields.Many2one("uom.uom", "Unit", compute="_compute_uom_id", store=True, readonly=False)
    wastage_pct = fields.Float("Wastage allowance (%)", digits=(5, 2))

    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Recipe quantity must be greater than zero.")
    _wastage_positive = models.Constraint("CHECK(wastage_pct >= 0)", "Wastage allowance cannot be negative.")

    @api.depends("product_id")
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.product_id.uom_id

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        check_unit_compatible(self)


def check_unit_compatible(lines):
    """M01-17: a quantity's unit must convert to its product's unit (Odoo 19: common reference unit)."""
    for line in lines:
        if line.uom_id and line.product_id.uom_id and not line.uom_id._has_common_reference(line.product_id.uom_id):
            raise ValidationError(lines.env._(
                "%(unit)s cannot be used for %(product)s (its unit is %(product_unit)s).",
                unit=line.uom_id.name, product=line.product_id.display_name, product_unit=line.product_id.uom_id.name,
            ))
