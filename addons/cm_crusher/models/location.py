from odoo import _, api, fields, models


class CmLocation(models.Model):
    """Extend crusher locations with permit and royalty info (M07)."""

    _inherit = "cm.location"

    def _cm_store(self):
        """The store linked to this site or crusher (cm_store), or to the top-level site it is in."""
        top = self
        while top.parent_id:
            top = top.parent_id
        return self.env["stock.warehouse"].sudo().search([("cm_location_id", "=", top.id)], limit=1) if top else self.env["stock.warehouse"]

    grade_stock_ids = fields.One2many("cm.crusher.grade.stock", "location_id", "Stock by grade")
    batch_ids = fields.One2many("cm.crusher.batch", "location_id", "Production")
    dispatch_ids = fields.One2many("cm.crusher.dispatch", "location_id", "Dispatches")
    crusher_stock_tonnes = fields.Float("Stock (t)", digits=(16, 3), compute="_compute_crusher_stock")

    @api.depends("grade_stock_ids.qty_on_hand")
    def _compute_crusher_stock(self):
        for loc in self:
            loc.crusher_stock_tonnes = sum(loc.grade_stock_ids.mapped("qty_on_hand"))

    def _cm_new_record(self, model, title, **defaults):
        return {"type": "ir.actions.act_window", "name": title, "res_model": model, "view_mode": "form",
                "context": {f"default_{k}": v for k, v in defaults.items()}}

    def action_cm_new_batch(self):
        self.ensure_one()
        return self._cm_new_record("cm.crusher.batch", _("Record production"), location_id=self.id)

    def action_cm_new_dispatch(self):
        self.ensure_one()
        return self._cm_new_record("cm.crusher.dispatch", _("Dispatch truck"), location_id=self.id)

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
