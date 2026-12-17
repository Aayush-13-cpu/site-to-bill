from odoo import api, fields, models

from odoo.addons.cm_base.bikram_sambat import bs_date_field

CHECKLIST_TYPES = [("inspection", "Inspection"), ("safety", "Safety")]
LINE_STATUS = [("pending", "Pending"), ("pass", "Pass"), ("fail", "Fail"), ("na", "N/A")]


class CmSafetyChecklist(models.Model):
    """Inspection and safety checklist, linked to work/site/date (M11-02)."""

    _name = "cm.safety.checklist"
    _description = "Inspection / Safety Checklist"
    _order = "date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    checklist_type = fields.Selection(CHECKLIST_TYPES, required=True, default="safety", index=True)
    project_id = fields.Many2one("project.project", required=True, ondelete="restrict", index=True)
    location_id = fields.Many2one("cm.location", "Site", domain="[('project_id', '=', project_id)]", ondelete="set null")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', project_id)]", ondelete="set null")
    date = fields.Date(required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    inspector_id = fields.Many2one("res.users", "Inspector", default=lambda self: self.env.user)
    line_ids = fields.One2many("cm.safety.checklist.line", "checklist_id", "Items")
    state = fields.Selection([("draft", "Draft"), ("completed", "Completed")], default="draft", required=True, tracking=True)
    any_fail = fields.Boolean("Has a failed item", compute="_compute_any_fail", store=True)

    @api.depends("line_ids.status")
    def _compute_any_fail(self):
        for rec in self:
            rec.any_fail = any(line.status == "fail" for line in rec.line_ids)

    def action_complete(self):
        self.write({"state": "completed"})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.safety.checklist") or "/"
        return super().create(vals_list)


class CmSafetyChecklistLine(models.Model):
    _name = "cm.safety.checklist.line"
    _description = "Checklist Item"
    _order = "sequence, id"

    checklist_id = fields.Many2one("cm.safety.checklist", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    item = fields.Char("Item", required=True)
    status = fields.Selection(LINE_STATUS, default="pending", required=True)
    note = fields.Char()
