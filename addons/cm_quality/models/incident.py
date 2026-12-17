from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

SEVERITY = [("near_miss", "Near miss"), ("minor", "Minor"), ("major", "Major"), ("fatal", "Fatal")]


class CmSafetyIncident(models.Model):
    """Safety incident log, linked to work/site/date (M11-02)."""

    _name = "cm.safety.incident"
    _description = "Safety Incident"
    _order = "date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    project_id = fields.Many2one("project.project", required=True, ondelete="restrict", index=True)
    location_id = fields.Many2one("cm.location", "Site", domain="[('project_id', '=', project_id)]", ondelete="set null")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', project_id)]", ondelete="set null")
    date = fields.Date(required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    severity = fields.Selection(SEVERITY, required=True, default="minor", tracking=True)
    description = fields.Text(required=True)
    reported_by_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    corrective_action = fields.Text()
    status = fields.Selection([("open", "Open"), ("closed", "Closed")], default="open", required=True, tracking=True)

    def action_close(self):
        for rec in self:
            if not rec.corrective_action:
                raise UserError(self.env._("Record the corrective action before closing an incident."))
        self.write({"status": "closed"})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.safety.incident") or "/"
        return super().create(vals_list)
