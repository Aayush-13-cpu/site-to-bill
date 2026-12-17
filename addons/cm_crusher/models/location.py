from odoo import fields, models


class CmLocation(models.Model):
    """Extend crusher locations with permit and royalty info (M07)."""

    _inherit = "cm.location"

    def _cm_store(self):
        """The store linked to this site or crusher (cm_store), or to the top-level site it is in."""
        top = self
        while top.parent_id:
            top = top.parent_id
        return self.env["stock.warehouse"].sudo().search([("cm_location_id", "=", top.id)], limit=1) if top else self.env["stock.warehouse"]

    permit_number = fields.Char("Extraction permit No.")
    permit_expiry = fields.Date("Permit expiry date")
    royalty_rate = fields.Monetary("Royalty rate (NPR/t)", currency_field="company_currency_id",
                                   help="Per-tonne royalty fee paid on raw material extraction.")
    company_currency_id = fields.Many2one("res.currency", compute="_compute_currency")

    def _compute_currency(self):
        for rec in self:
            rec.company_currency_id = (rec.company_id or self.env.company).currency_id

    permit_expiry_alert = fields.Boolean("Permit expiry alert", compute="_compute_permit_alert", store=False)
    days_until_permit_expiry = fields.Integer("Days until permit expiry", compute="_compute_permit_alert", store=False)

    def _compute_permit_alert(self):
        today = fields.Date.today()
        for loc in self:
            if loc.permit_expiry:
                delta = (loc.permit_expiry - today).days
                loc.days_until_permit_expiry = delta
                loc.permit_expiry_alert = delta <= 30
            else:
                loc.days_until_permit_expiry = 0
                loc.permit_expiry_alert = False
