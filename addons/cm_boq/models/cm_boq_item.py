from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# Unit text as written in Nepali BOQs (lower-case, spaces and dots removed) -> Odoo unit xml id.
UNIT_ALIASES = {
    **dict.fromkeys(["m3", "m³", "cum", "cumt", "cubicmeter", "cubicmetre"], "uom.product_uom_cubic_meter"),
    **dict.fromkeys(["m2", "m²", "sqm", "sqmt", "squaremeter", "squaremetre"], "uom.product_uom_square_meter"),
    **dict.fromkeys(["m", "rm", "rmt", "lm", "mtr", "metre", "meter", "runningmetre"], "uom.product_uom_meter"),
    **dict.fromkeys(["cft", "cuft", "ft3", "ft³"], "uom.product_uom_cubic_foot"),
    **dict.fromkeys(["sft", "sqft", "ft2", "ft²"], "uom.product_uom_square_foot"),
    **dict.fromkeys(["rft", "ft", "runningfoot"], "uom.product_uom_foot"),
    **dict.fromkeys(["kg", "kgs"], "uom.product_uom_kgm"),
    **dict.fromkeys(["mt", "ton", "tons", "tonne"], "uom.product_uom_ton"),
    **dict.fromkeys(["qtl", "quintal"], "cm_base.uom_quintal"),
    **dict.fromkeys(["bag", "bags"], "cm_base.uom_bag"),
    **dict.fromkeys(["no", "nos", "each", "pcs", "set", "sets"], "uom.product_uom_unit"),
    **dict.fromkeys(["ls", "lumpsum", "job", "ps", "provisionalsum"], "cm_base.uom_lump_sum"),
    **dict.fromkeys(["l", "lit", "lits", "ltr", "ltrs", "litre", "liter"], "uom.product_uom_litre"),
    **dict.fromkeys(["hr", "hrs", "hour", "hours"], "uom.product_uom_hour"),
    **dict.fromkeys(["day", "days", "md", "manday", "mandays"], "uom.product_uom_day"),
}


def find_uom(env, text):
    """The Odoo unit for a unit as written in a BOQ; empty when it is not known."""
    key = "".join((text or "").lower().split()).replace(".", "")
    xmlid = UNIT_ALIASES.get(key)
    if xmlid:
        return env.ref(xmlid, raise_if_not_found=False) or env["uom.uom"]
    clean = (text or "").strip()
    return env["uom.uom"].search([("name", "=ilike", clean.replace("%", r"\%").replace("_", r"\_"))], limit=1) if clean else env["uom.uom"]


class CmBoqItem(models.Model):
    _name = "cm.boq.item"
    _description = "BOQ Item"
    _inherit = ["mail.thread"]
    _order = "project_id, sequence, id"
    _rec_names_search = ["code", "name"]

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="project_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="project_id.currency_id")
    sequence = fields.Integer(default=10)
    code = fields.Char("Item No.", required=True, tracking=True)
    section = fields.Char(help="BOQ part or heading, e.g. 'Earthwork' or 'Part B: Concrete'.")
    name = fields.Text("Description", required=True, tracking=True)
    unit = fields.Char(required=True, tracking=True, help="Unit exactly as written in the contract BOQ.")
    uom_id = fields.Many2one(
        "uom.uom", "Odoo Unit", compute="_compute_uom_id", store=True, readonly=False,
        help="Worked out from the unit text. Empty means the unit was not recognised: set it by hand.",
    )
    quantity = fields.Float("BOQ Quantity", digits="Product Unit", tracking=True)
    rate = fields.Monetary(tracking=True)
    amount = fields.Monetary(compute="_compute_amount", store=True)
    cost_code_id = fields.Many2one(
        "cm.cost.code", tracking=True, index="btree_not_null",
        domain="[('project_id', '=', project_id)]", help="Every cost posted against this item is charged here.",
    )
    recipe_line_ids = fields.One2many("cm.recipe.line", "boq_item_id", "Material recipe")
    is_extra = fields.Boolean("Extra / Variation Item", tracking=True)
    active = fields.Boolean(default=True)

    _quantity_positive = models.Constraint("CHECK(quantity >= 0)", "BOQ quantity cannot be negative.")
    _rate_positive = models.Constraint("CHECK(rate >= 0)", "Rate cannot be negative.")
    # DB-enforced: O(1) per row on big imports and safe under concurrent imports. Codes are stripped on save.
    _unique_code = models.Constraint("UNIQUE(project_id, code)", "This Item No. already exists in the project.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip()
        return super().create(vals_list)

    def write(self, vals):
        # Record rules are checked before write, so moving rows would let a user drop them into a hidden project.
        if "project_id" in vals and any(item.project_id.id != vals["project_id"] for item in self):
            raise UserError(_("A BOQ item cannot be moved to another project."))
        if vals.get("code"):
            vals["code"] = vals["code"].strip()
        return super().write(vals)

    @api.constrains("cost_code_id", "project_id")
    def _check_cost_code_project(self):
        if any(item.cost_code_id and item.cost_code_id.project_id != item.project_id for item in self):
            raise ValidationError(_("The cost code must belong to the BOQ item's project."))

    @api.depends("unit")
    def _compute_uom_id(self):
        for item in self:
            item.uom_id = find_uom(self.env, item.unit)

    @api.depends("quantity", "rate")
    def _compute_amount(self):
        for item in self:
            item.amount = item.quantity * item.rate

    @api.depends("code", "name")
    def _compute_display_name(self):
        for item in self:
            lines = (item.name or "").strip().splitlines()
            item.display_name = f"{item.code or ''} {lines[0][:60] if lines else ''}".strip()
