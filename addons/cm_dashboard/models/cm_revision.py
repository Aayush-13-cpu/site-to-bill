from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_BUTTON_ONLY = {"state", "approved_by_id", "decided_on", "record_ref", "requested_by_id"}
_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")


class CmRevision(models.Model):
    """A request to reopen an approved (locked) record, with the reason. Only the project manager decides."""

    _name = "cm.revision"
    _description = "Revision Request"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "state_rank, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    record_ref = fields.Reference(selection="_selection_record", string="Record to change", required=True)
    project_id = fields.Many2one("project.project", compute="_compute_name", store=True, index=True)
    reason = fields.Text("What is wrong and why", required=True, tracking=True)
    state = fields.Selection([("draft", "Waiting for manager"), ("approved", "Reopened"), ("rejected", "Rejected")],
                             default="draft", required=True, readonly=True, copy=False, tracking=True)
    state_rank = fields.Integer(compute="_compute_name", store=True)
    requested_by_id = fields.Many2one("res.users", "Asked by", default=lambda self: self.env.user, readonly=True)
    decision_note = fields.Text("Manager's note", tracking=True)
    approved_by_id = fields.Many2one("res.users", "Decided by", readonly=True, copy=False)
    decided_on = fields.Datetime(readonly=True, copy=False)

    @api.model
    def _revisable(self):
        """Model -> locked states that reopen with the record's own `action_reset_draft`. Other modules extend this."""
        return {"cm.site.log": ("approved",), "cm.measurement": ("approved",), "cm.bill": ("submitted",)}

    @api.model
    def _selection_record(self):
        return [(model, self.env[model]._description) for model in self._revisable() if self.env[model].has_access("read")]

    @api.depends("record_ref", "state")
    def _compute_name(self):
        for rev in self:
            record = rev.record_ref
            rev.name = record.display_name if record else _("New")
            rev.project_id = record.project_id if record else False
            rev.state_rank = 0 if rev.state == "draft" else 1

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                vals["requested_by_id"] = self.env.uid
        revisions = super().create(vals_list)
        for rev in revisions:
            record = rev.record_ref
            if not record.exists():
                raise UserError(_("Choose the record to change."))
            record.check_access("read")  # as the person asking: no requests about records they cannot see
            if record.state not in self._revisable()[record._name]:
                raise UserError(_("%s is not locked. Change it directly; a revision is only for approved records.",
                                  record.display_name))
            if self.sudo().search_count([("record_ref", "=", f"{record._name},{record.id}"), ("state", "=", "draft"), ("id", "!=", rev.id)]):
                raise UserError(_("A revision of %s is already waiting for the manager.", record.display_name))
        return revisions

    def write(self, vals):
        if not self.env.su:
            if _BUTTON_ONLY & set(vals):
                raise UserError(_("Use the Approve or Reject buttons."))
            if "decision_note" in vals and not self.env.user.has_group("cm_base.group_pm"):
                raise AccessError(_("Only the project manager writes the manager's note."))
            if any(rev.state != "draft" for rev in self) and any(not k.startswith(_ALWAYS_WRITABLE) for k in vals):
                raise UserError(_("A decided revision cannot be changed. Ask for a new one."))
        return super().write(vals)

    def _decide(self):
        if not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can decide a revision."))
        if any(rev.state != "draft" for rev in self):
            raise UserError(_("This revision was already decided."))

    def action_approve(self):
        self._decide()
        for rev in self:
            record = rev.record_ref
            if record.state not in self._revisable()[record._name]:
                raise UserError(_("%s changed since the request. Check it and ask again if needed.", record.display_name))
            record.action_reset_draft()  # the record's own rules: who may reopen it, what gets reversed
            record.message_post(body=Markup("%s<br/>%s") % (
                _("Reopened for revision by %(user)s, asked by %(asker)s.", user=self.env.user.name, asker=rev.requested_by_id.name),
                rev.reason))
            rev.sudo().write({"state": "approved", "approved_by_id": self.env.uid, "decided_on": fields.Datetime.now()})

    def action_reject(self):
        self._decide()
        if any(not rev.decision_note for rev in self):
            raise UserError(_("Write in the manager's note why the record stays as it is."))
        self.sudo().write({"state": "rejected", "approved_by_id": self.env.uid, "decided_on": fields.Datetime.now()})
