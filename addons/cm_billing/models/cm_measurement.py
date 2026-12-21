import math

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

QTY = (16, 3)  # measurement books keep 3 decimals (m³)
_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")
_WORKFLOW_FIELDS = {"state", "approved_by_id", "approved_on", "bill_id"}


class CmMeasurement(models.Model):
    _name = "cm.measurement"
    _description = "Measurement Book Entry"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "date desc, id desc"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict", tracking=True)
    company_id = fields.Many2one(related="project_id.company_id", store=True, index=True)
    boq_item_id = fields.Many2one("cm.boq.item", "BOQ Item", required=True, index=True, ondelete="restrict", tracking=True)
    unit = fields.Char(related="boq_item_id.unit")
    location_id = fields.Many2one("cm.location", "Location", required=True, ondelete="restrict")
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    date_bs = bs_date_field("date", "date_bs")
    mb_no = fields.Char("MB No.", tracking=True)
    mb_page = fields.Char("MB Page", tracking=True)
    description = fields.Char()
    nos = fields.Float("Nos", digits=QTY)
    length = fields.Float("L", digits=QTY)
    breadth = fields.Float("B", digits=QTY)
    depth = fields.Float("D / H", digits=QTY)
    manual_qty = fields.Float("Quantity (no dimensions)", digits=QTY)
    quantity = fields.Float(digits=QTY, compute="_compute_quantity", store=True, tracking=True)
    joint_measured = fields.Boolean("Joint measurement")
    consultant_name = fields.Char("Consultant / client representative")
    source_work_id = fields.Many2one("cm.site.log.work", "From daily log line", index=True, ondelete="set null",
                                     copy=False, readonly=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved")], default="draft", required=True,
                             readonly=True, tracking=True, copy=False)
    approved_by_id = fields.Many2one("res.users", "Approved by", readonly=True, copy=False)
    approved_on = fields.Datetime(readonly=True, copy=False)
    bill_id = fields.Many2one("cm.bill", "Billed in", index=True, readonly=True, copy=False, ondelete="restrict")

    _unique_source = models.Constraint("UNIQUE(source_work_id)", "This daily log line already has a measurement.")

    @api.depends("nos", "length", "breadth", "depth", "manual_qty")
    def _compute_quantity(self):
        for m in self:
            dims = [d for d in (m.nos, m.length, m.breadth, m.depth) if d]
            m.quantity = math.prod(dims) if dims else m.manual_qty

    @api.depends("mb_no", "mb_page", "boq_item_id", "quantity")
    def _compute_display_name(self):
        for m in self:
            ref = " p.".join(filter(None, [m.mb_no, m.mb_page])) or _("MB")
            m.display_name = f"{ref} · {m.boq_item_id.code or ''} · {m.quantity:g} {m.unit or ''}"

    @api.constrains("boq_item_id", "location_id", "project_id")
    def _check_same_project(self):
        for m in self:
            if m.boq_item_id.project_id != m.project_id or m.location_id.project_id != m.project_id:
                raise ValidationError(_("BOQ item and location must belong to the measurement's project."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(vals.get("state", "draft") != "draft" or vals.get("bill_id") or
                                   vals.get("approved_by_id") for vals in vals_list):
            raise UserError(_("A new measurement always starts as a draft."))
        records = super().create(vals_list)
        self.env["cm.site.assignment"]._cm_check(records)
        return records

    def write(self, vals):
        if not self.env.su:
            if "project_id" in vals and any(m.project_id.id != vals["project_id"] for m in self):
                raise UserError(_("A measurement cannot be moved to another project."))
            keys = {k for k in vals if not k.startswith(_ALWAYS_WRITABLE)}
            if keys & _WORKFLOW_FIELDS:
                raise UserError(_("Use the Approve / Reset buttons to change the status."))
            if keys and any(m.state != "draft" or m.bill_id for m in self):
                raise UserError(_("An approved measurement is locked. Reset it to draft first "
                                  "(not possible once it is in a bill)."))
        area = any(not k.startswith(_ALWAYS_WRITABLE) for k in vals)
        check = self.env["cm.site.assignment"]._cm_check
        if area:
            check(self)
        result = super().write(vals)
        if area:
            check(self)
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        self.env["cm.site.assignment"]._cm_check(self)
        if any(m.state != "draft" for m in self):
            raise UserError(_("Only draft measurements can be deleted."))

    def _require_qs(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_qs"):
            raise AccessError(_("Only a quantity surveyor can do this."))

    def action_approve(self):
        self._require_qs()
        for m in self:
            if m.state != "draft":
                raise UserError(_("Only draft measurements can be approved."))
            if m.quantity <= 0:
                raise UserError(_("The measured quantity must be greater than zero."))
        self.sudo().write({"state": "approved", "approved_by_id": self.env.uid, "approved_on": fields.Datetime.now()})

    def action_reset_draft(self):
        self._require_qs()
        billed = self.filtered("bill_id")
        if billed:
            raise UserError(_("Measurement %(mb)s is in bill %(bill)s. Send the bill back to draft first.",
                              mb=billed[0].display_name, bill=billed[0].bill_id.name))
        self.sudo().write({"state": "draft", "approved_by_id": False, "approved_on": False})

    @api.model
    def cm_generate_from_site_work(self, project_id):
        """Draft MB entries for approved daily-log work that has none yet (never twice)."""
        self._require_qs()
        project = self.env["project.project"].browse(int(project_id)).exists()
        if not project:
            raise UserError(_("Project not found."))
        project.check_access("read")
        lines = self.env["cm.site.log.work"].search([("log_id.project_id", "=", project.id),
                                                     ("log_id.state", "=", "approved")])
        done = self.sudo().search([("source_work_id", "in", lines.ids)]).source_work_id
        return self.create([{
            "project_id": project.id, "boq_item_id": line.boq_item_id.id, "location_id": line.location_id.id,
            "date": line.log_id.date, "manual_qty": line.quantity, "source_work_id": line.id,
            "description": _("From daily log %s", line.log_id.display_name),
        } for line in lines - done])
