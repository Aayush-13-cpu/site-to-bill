from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

LOCKED_MSG = ("This site log is no longer a draft, so it cannot be changed. Send it back to draft first "
              "(an approved log is reopened by the project manager).")
# Chatter/activity machinery may write these on any record, even a locked one.
_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")
# Only the workflow buttons may set these. They write through sudo(); a client can send any
# context over RPC but can never make env.su true, so su is the only trustworthy bypass.
_WORKFLOW_FIELDS = {"state", "checked_by_id", "approved_by_id", "submitted_on"}


class CmSiteLog(models.Model):
    _name = "cm.site.log"
    _description = "Daily Site Log"
    _inherit = ["cm.draft.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict", tracking=True)
    company_id = fields.Many2one(related="project_id.company_id", store=True, index=True)
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    date_bs = bs_date_field("date", "date_bs")
    state = fields.Selection(
        [("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved")],
        default="draft", required=True, tracking=True, copy=False,
    )
    prepared_by_id = fields.Many2one("res.users", "Prepared by", default=lambda self: self.env.user, tracking=True)
    checked_by_id = fields.Many2one("res.users", "Checked by", readonly=True, copy=False, tracking=True)
    approved_by_id = fields.Many2one("res.users", "Approved by", readonly=True, copy=False, tracking=True)
    submitted_on = fields.Datetime("First submitted on", readonly=True, copy=False,
                                   help="Kept when a log is sent back and resubmitted; used to spot late reporting.")
    remarks = fields.Text()
    client_uuid = fields.Char(copy=False, index=True, help="Set by the offline site app so a re-sent log is not duplicated.")

    work_ids = fields.One2many("cm.site.log.work", "log_id", "Work Done")
    labour_ids = fields.One2many("cm.site.log.labour", "log_id", "Labour")
    material_ids = fields.One2many("cm.site.log.material", "log_id", "Materials Used")
    equipment_ids = fields.One2many("cm.site.log.equipment", "log_id", "Equipment")
    delay_ids = fields.One2many("cm.site.log.delay", "log_id", "Delays")
    photo_ids = fields.Many2many("ir.attachment", "cm_site_log_photo_rel", "log_id", "attachment_id", "Photos")

    labour_total = fields.Integer("Workers", compute="_compute_totals", store=True)
    delay_hours = fields.Float("Delay (h)", compute="_compute_totals", store=True)

    _unique_day = models.Constraint("UNIQUE(project_id, date)", "This project already has a site log for that date.")
    _unique_client_uuid = models.Constraint("UNIQUE(client_uuid)", "This site log was already synced.")

    @api.depends("labour_ids.headcount", "delay_ids.hours")
    def _compute_totals(self):
        for log in self:
            log.labour_total = sum(log.labour_ids.mapped("headcount"))
            log.delay_hours = sum(log.delay_ids.mapped("hours"))

    @api.depends("project_id", "date")
    def _compute_display_name(self):
        for log in self:
            log.display_name = f"{log.project_id.name or ''} – {log.date or ''}"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(
            vals.get("state", "draft") != "draft" or any(vals.get(f) for f in _WORKFLOW_FIELDS - {"state"})
            for vals in vals_list
        ):
            raise UserError(_("A new site log always starts as a draft."))
        return super().create(vals_list)

    def write(self, vals):
        # Record rules are checked before write, so moving would let a user drop logs into a hidden project.
        if "project_id" in vals and any(log.project_id.id != vals["project_id"] for log in self):
            raise UserError(_("A site log cannot be moved to another project."))
        if not self.env.su:
            if _WORKFLOW_FIELDS & set(vals):
                raise UserError(_("Use the Submit, Approve or Reopen buttons to change the status."))
            if any(log.state != "draft" for log in self) and any(
                not key.startswith(_ALWAYS_WRITABLE) for key in vals
            ):
                raise UserError(_(LOCKED_MSG))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(log.state != "draft" for log in self):
            raise UserError(_("Only draft site logs can be deleted."))

    # Workflow --------------------------------------------------------------
    def _require_group(self, xmlid):
        if not self.env.su and not self.env.user.has_group(xmlid):
            raise AccessError(_("Your role is not allowed to do this on site logs."))

    def _set_state(self, vals):
        # Callers have already checked the role and current state; sudo keeps the user as author in the chatter.
        self.sudo().write(vals)

    def action_submit(self):
        self._require_group("cm_base.group_site_engineer")
        for log in self:
            if log.state != "draft":
                raise UserError(_("Only draft logs can be submitted."))
            log._check_ready_to_submit()
        now = fields.Datetime.now()
        for log in self:
            log._set_state({"state": "submitted", "checked_by_id": self.env.user.id,
                            "submitted_on": log.submitted_on or now})

    def _check_ready_to_submit(self):
        self.ensure_one()
        if not (self.work_ids or self.labour_ids or self.material_ids or self.equipment_ids or self.delay_ids):
            raise UserError(_("The site log for %s is empty.", self.date))
        keys = [(w.boq_item_id, w.location_id) for w in self.work_ids]
        dups = {k for k in keys if keys.count(k) > 1}
        if dups:
            raise UserError(_("Work is entered twice for %s. Combine the lines.",
                              ", ".join(f"{item.code} @ {loc.complete_name}" for item, loc in dups)))
        needs_photo = self.work_ids.boq_item_id.filtered("photo_required")
        if needs_photo and not self.photo_ids:
            raise UserError(_("Attach photos: BOQ item(s) %s need photo evidence.", ", ".join(needs_photo.mapped("code"))))

    def action_approve(self):
        self._require_group("cm_base.group_qs")
        if any(log.state != "submitted" for log in self):
            raise UserError(_("Only submitted logs can be approved."))
        self._set_state({"state": "approved", "approved_by_id": self.env.user.id})

    def action_reset_draft(self):
        # Sending back a submitted log is a site decision; reopening an approved one is a PM decision.
        self._require_group("cm_base.group_pm" if "approved" in self.mapped("state") else "cm_base.group_site_engineer")
        self._set_state({"state": "draft", "checked_by_id": False, "approved_by_id": False})
