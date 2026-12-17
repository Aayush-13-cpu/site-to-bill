from odoo import api, fields, models

PERMIT_TYPES = [
    ("eia", "EIA / IEE"),
    ("construction", "Construction licence"),
    ("labour", "Labour / safety licence"),
    ("environment", "Environmental clearance"),
    ("other", "Other"),
]


class CmCompliancePermit(models.Model):
    """Permits, licences and EIA dates, fees and renewals; expiry visible (M11-05)."""

    _name = "cm.compliance.permit"
    _description = "Compliance Permit / Licence"
    _order = "expiry_date"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    permit_type = fields.Selection(PERMIT_TYPES, required=True, default="other", index=True)
    project_id = fields.Many2one("project.project", required=True, ondelete="restrict", index=True)
    issuing_authority = fields.Char()
    permit_number = fields.Char()
    issue_date = fields.Date()
    expiry_date = fields.Date(index=True)
    fee = fields.Monetary("Fee (NPR)", currency_field="currency_id")
    currency_id = fields.Many2one(related="project_id.currency_id")
    state = fields.Selection([("active", "Active"), ("expired", "Expired"), ("renewed", "Renewed")],
                              default="active", required=True, tracking=True)

    days_until_expiry = fields.Integer(compute="_compute_expiry_alert", store=False)
    expiry_alert = fields.Boolean("Expiry alert", compute="_compute_expiry_alert", store=False)

    def _compute_expiry_alert(self):
        today = fields.Date.today()
        for rec in self:
            if rec.expiry_date:
                delta = (rec.expiry_date - today).days
                rec.days_until_expiry = delta
                rec.expiry_alert = delta <= 30
            else:
                rec.days_until_expiry = 0
                rec.expiry_alert = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.compliance.permit") or "/"
        return super().create(vals_list)
