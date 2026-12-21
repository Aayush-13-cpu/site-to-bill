from odoo import api, fields, models

from .equipment import HIRE_BASIS


class CmEquipmentRental(models.Model):
    """Rental agreement for one hired machine. M06-02."""

    _name = "cm.equipment.rental"
    _description = "Equipment Rental Agreement"
    _order = "start_date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    equipment_id = fields.Many2one("maintenance.equipment", "Equipment", required=True, ondelete="restrict",
                                   domain="[('ownership_type', '=', 'hired')]", index=True)
    site_id = fields.Many2one(related="equipment_id.site_id", readonly=False, string="Working at")
    vendor_id = fields.Many2one("res.partner", "Rental vendor", required=True, ondelete="restrict")
    rental_type = fields.Char("Equipment type", help="E.g. 25-tonne excavator, 10-tonne tipper")
    basis = fields.Selection(HIRE_BASIS, "Billing basis", required=True, default="hour")
    rate = fields.Monetary("Rate (NPR)", currency_field="currency_id", required=True)
    wet_hire = fields.Boolean("Wet hire", help="If set, fuel and operator are included in the rate.")
    start_date = fields.Date("Start date", required=True)
    end_date = fields.Date("End date")
    min_guaranteed_hours = fields.Float("Minimum guaranteed hours", digits=(16, 2),
                                        help="Minimum billed even if fewer hours are worked.")
    advance_amount = fields.Monetary("Advance paid", currency_field="currency_id")
    document_id = fields.Many2one("ir.attachment", "Agreement document")
    state = fields.Selection([("active", "Active"), ("expired", "Expired"), ("cancelled", "Cancelled")],
                              default="active", required=True, tracking=True)
    currency_id = fields.Many2one("res.currency", related="equipment_id.company_id.currency_id")

    days_until_expiry = fields.Integer("Days until expiry", compute="_compute_days_until_expiry", store=False)
    expiry_alert = fields.Boolean("Expiry alert", compute="_compute_days_until_expiry", store=False)

    @api.depends("end_date")
    def _compute_days_until_expiry(self):
        today = fields.Date.today()
        for rec in self:
            if rec.end_date:
                delta = (rec.end_date - today).days
                rec.days_until_expiry = delta
                rec.expiry_alert = delta <= 30
            else:
                rec.days_until_expiry = 0
                rec.expiry_alert = False

    def billed_hours(self, worked_hours):
        """Return max(worked_hours, min_guaranteed_hours) for billing."""
        self.ensure_one()
        return max(worked_hours, self.min_guaranteed_hours)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.equipment.rental") or "/"
        return super().create(vals_list)
