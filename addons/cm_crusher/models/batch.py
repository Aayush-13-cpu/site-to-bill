from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.addons.cm_base.bikram_sambat import bs_date_field

STAGES = [
    ("quarry", "Quarry / Raw haul"),
    ("primary", "Primary jaw"),
    ("secondary", "Secondary cone / impact"),
    ("screening", "Screening"),
    ("stockpile", "Stockpile / Loading"),
    ("washing", "Washing / Grading"),
    ("support", "Support / Maintenance"),
]


class CmCrusherBatch(models.Model):
    """Daily production batch at a crusher (M07-01)."""

    _name = "cm.crusher.batch"
    _description = "Crusher Production Batch"
    _order = "date desc, id desc"
    _inherit = ["cm.draft.mixin", "mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    location_id = fields.Many2one("cm.location", "Crusher", required=True, ondelete="restrict",
                                  domain="[('site_type', '=', 'crusher')]", index=True)
    date = fields.Date("Date", required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    state = fields.Selection([("draft", "Draft"), ("confirmed", "Confirmed")],
                              default="draft", required=True, tracking=True)

    unit = fields.Selection(related="location_id.crusher_unit")

    # Input
    raw_tonnes = fields.Float("Raw material", digits=(16, 3))

    # Production by grade
    production_line_ids = fields.One2many("cm.crusher.production.line", "batch_id", "Production by grade")
    total_produced_tonnes = fields.Float("Total produced", digits=(16, 3), compute="_compute_totals", store=True)

    # Operating data
    run_hours = fields.Float("Run hours", digits=(16, 2))
    breakdown_hours = fields.Float("Breakdown hours", digits=(16, 2))
    power_kwh = fields.Float("Power (kWh)", digits=(16, 2))
    diesel_litres = fields.Float("Diesel (L)", digits=(16, 2))

    # Costs (all entered — not computed from child records; policy pending Q6)
    wear_parts_cost = fields.Monetary("Wear parts (NPR)", currency_field="currency_id")
    labour_cost = fields.Monetary("Labour (NPR)", currency_field="currency_id")
    overhead_cost = fields.Monetary("Overhead (NPR)", currency_field="currency_id")
    royalty_cost = fields.Monetary("Royalty (NPR)", currency_field="currency_id",
                                    compute="_compute_royalty", store=True)
    total_cost = fields.Monetary("Total cost (NPR)", currency_field="currency_id", compute="_compute_totals", store=True)
    cost_per_tonne = fields.Monetary("Cost per unit (NPR)", currency_field="currency_id", compute="_compute_totals", store=True)

    currency_id = fields.Many2one("res.currency", related="location_id.company_currency_id")
    # Fuel + power cost requires documented rate — left as 0 until policy configured (Q6)
    fuel_power_cost = fields.Monetary("Fuel + power cost (NPR)", currency_field="currency_id",
                                      help="Enter when fuel/power cost rate is configured.")

    @api.depends("raw_tonnes", "location_id.royalty_rate")
    def _compute_royalty(self):
        for rec in self:
            rate = rec.location_id.royalty_rate or 0
            rec.royalty_cost = rec.raw_tonnes * rate

    @api.depends("production_line_ids.tonnes", "wear_parts_cost", "labour_cost", "overhead_cost",
                 "royalty_cost", "fuel_power_cost")
    def _compute_totals(self):
        for rec in self:
            produced = sum(rec.production_line_ids.mapped("tonnes"))
            rec.total_produced_tonnes = produced
            total = (rec.wear_parts_cost + rec.labour_cost + rec.overhead_cost +
                     rec.royalty_cost + rec.fuel_power_cost)
            rec.total_cost = total
            rec.cost_per_tonne = total / produced if produced else 0.0

    def action_confirm(self):
        """Confirm batch: adds produced tonnes to grade stock."""
        for batch in self.filtered(lambda b: b.state == "draft"):
            batch.sudo()._add_to_grade_stock()  # operators confirm batches; they do not edit stock
            batch.sudo().state = "confirmed"

    def _add_to_grade_stock(self):
        store, ton = self.location_id._cm_store(), self.location_id._cm_uom()
        for line in self.production_line_ids:
            stock = self.env["cm.crusher.grade.stock"].search(
                [("location_id", "=", self.location_id.id), ("grade", "=", line.grade)], limit=1
            ) or self.env["cm.crusher.grade.stock"].create({"location_id": self.location_id.id, "grade": line.grade})
            stock.qty_on_hand += line.tonnes
            if store:  # the same tonnes in the yard's store, so requests and transfers see them
                product = stock._cm_product()
                self.env["stock.move"]._cm_post({
                    "product_id": product.id, "product_uom_qty": line.tonnes, "product_uom": ton.id,
                    "location_id": product.with_company(store.company_id).property_stock_production.id,
                    "location_dest_id": store.lot_stock_id.id, "warehouse_id": store.id, "origin": self.name,
                }, line.tonnes)

    def write(self, vals):
        if not self.env.su and ("state" in vals or (any(not k.startswith("message_") for k in vals) and any(r.state != "draft" for r in self))):
            raise UserError(_("A confirmed batch is locked."))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.crusher.batch") or "/"
        return super().create(vals_list)

    _positive_raw = models.Constraint("CHECK(raw_tonnes >= 0)", "Raw tonnes cannot be negative.")
    _positive_hours = models.Constraint("CHECK(run_hours >= 0 AND breakdown_hours >= 0)", "Hours cannot be negative.")


class CmCrusherProductionLine(models.Model):
    """One grade produced in a crusher batch (M07-01)."""

    _name = "cm.crusher.production.line"
    _description = "Crusher Production Line"
    _inherit = ["cm.line.lock.mixin"]

    batch_id = fields.Many2one("cm.crusher.batch", required=True, ondelete="cascade", index=True)
    grade = fields.Char("Size / grade", required=True, help="E.g. 40 mm, 20 mm, 10 mm, stone dust, base (CRM), sub-base")
    tonnes = fields.Float("Quantity", digits=(16, 3), required=True)

    _positive = models.Constraint("CHECK(tonnes > 0)", "Production must be positive.")

    def _cm_lock_reason(self):
        return any(l.batch_id.state != "draft" for l in self) and _("A confirmed batch is locked.")


class CmCrusherGradeStock(models.Model):
    """Current on-hand stock by crusher + grade (M07-01). Updated by batches and dispatches."""

    _name = "cm.crusher.grade.stock"
    _description = "Crusher Grade Stock"
    _inherit = ["cm.button.only.mixin"]
    _cm_button_only = ("qty_on_hand",)
    _rec_name = "grade"

    location_id = fields.Many2one("cm.location", "Crusher", required=True, ondelete="restrict", index=True)
    grade = fields.Char("Grade", required=True)
    qty_on_hand = fields.Float("On hand", digits=(16, 3))
    product_id = fields.Many2one("product.product", "Material", domain=[("is_storable", "=", True)], ondelete="restrict",
                                 help="The stock material this size is, kept in the crusher's unit. Empty: one is created.")
    unit = fields.Selection(related="location_id.crusher_unit")

    _uniq = models.Constraint("UNIQUE(location_id, grade)", "Each grade must be unique per crusher.")
    _not_negative = models.Constraint("CHECK(qty_on_hand >= 0)", "Stock cannot go negative.")

    @api.constrains("product_id")
    def _check_unit(self):
        for rec in self:
            uom = rec.location_id._cm_uom()
            if rec.product_id and not uom._has_common_reference(rec.product_id.uom_id):
                raise ValidationError(_("%(material)s is kept in %(unit)s, but the crusher works in %(mine)s. Choose a material kept in %(mine)s.",
                                        material=rec.product_id.display_name, unit=rec.product_id.uom_id.name, mine=uom.name))

    def write(self, vals):
        if "product_id" in vals and any(rec.product_id and rec.qty_on_hand and rec.product_id.id != vals["product_id"] for rec in self):
            raise UserError(_("This grade still has stock. Its material can change once the stock is used up."))
        return super().write(vals)

    def action_cm_new_dispatch(self):
        self.ensure_one()
        return self.location_id._cm_new_record("cm.crusher.dispatch", _("Dispatch truck"),
                                               location_id=self.location_id.id, grade=self.grade)

    def _cm_product(self):
        """The grade's material. Never matched on a similar name: grade 10mm must not move Rebar 10mm."""
        self.ensure_one()
        if not self.product_id:
            uom = self.location_id._cm_uom()
            suffix = " (m³)" if self.location_id.crusher_unit == "m3" else ""
            Product, name = self.env["product.product"], f"Aggregate — {self.grade}{suffix}"
            self.product_id = Product.search([("name", "=", name), ("is_storable", "=", True)], limit=1) or Product.create(
                {"name": name, "type": "consu", "is_storable": True, "uom_id": uom.id})
        return self.product_id
