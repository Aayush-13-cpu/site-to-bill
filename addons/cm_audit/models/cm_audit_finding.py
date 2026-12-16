from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

CHECKS = [
    ("boq_overrun", "Work beyond BOQ quantity"),
    ("missing_log", "No daily log"),
    ("late_log", "Daily log submitted late"),
    ("reopened_log", "Approved log reopened"),
    ("fuel_no_hours", "Fuel with no working hours"),
    ("fuel_rate", "Fuel use above equipment limit"),
    ("idle_high", "High equipment idle time"),
    ("missing_photo", "Approved without required photos"),
    ("trail_integrity", "Audit trail integrity broken"),
    ("manual", "Manual finding"),
]
RISKS = [("high", "High"), ("medium", "Medium"), ("low", "Low")]
RISK_RANK = {"high": 1, "medium": 2, "low": 3}
_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")
_RESPONSIBLE_FIELDS = {"corrective_action"}


class CmAuditFinding(models.Model):
    _name = "cm.audit.finding"
    _description = "Audit Finding"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "state_rank, risk_rank, due_date, id desc"

    name = fields.Char("Finding", required=True, tracking=True)
    check_code = fields.Selection(CHECKS, "Check", required=True, default="manual")
    risk = fields.Selection(RISKS, required=True, default="medium", tracking=True)
    risk_rank = fields.Integer(compute="_compute_ranks", store=True)
    state_rank = fields.Integer(compute="_compute_ranks", store=True)
    project_id = fields.Many2one("project.project", index=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    res_model = fields.Char("Evidence model", readonly=True)
    res_id = fields.Many2oneReference("Evidence record", model_field="res_model", readonly=True)
    evidence_name = fields.Char("Evidence", readonly=True)
    detail = fields.Text(readonly=True)
    detail_date = fields.Date("Date concerned", readonly=True)
    detail_date_bs = bs_date_field("detail_date", "detail_date_bs", "Date concerned (BS)")
    quantity = fields.Float(digits="Product Unit", readonly=True)
    amount = fields.Monetary(readonly=True)
    fingerprint = fields.Char(index=True, readonly=True, copy=False)
    run_ids = fields.Many2many("cm.audit.run", "cm_audit_finding_run_rel", "finding_id", "run_id",
                               "Raised by runs", readonly=True, copy=False)
    state = fields.Selection([("open", "Open"), ("resolved", "Resolved"), ("closed", "Closed")],
                             default="open", required=True, readonly=True, tracking=True, copy=False)
    responsible_id = fields.Many2one("res.users", "Responsible", tracking=True, index=True)
    due_date = fields.Date(tracking=True)
    due_date_bs = bs_date_field("due_date", "due_date_bs", "Due (BS)")
    corrective_action = fields.Text(tracking=True)
    resolved_on = fields.Datetime(readonly=True, copy=False)
    closed_by_id = fields.Many2one("res.users", "Signed off by", readonly=True, copy=False)
    closed_on = fields.Datetime("Signed off on", readonly=True, copy=False)
    is_overdue = fields.Boolean("Overdue", compute="_compute_is_overdue", search="_search_is_overdue")

    @api.depends("risk", "state")
    def _compute_ranks(self):
        for f in self:
            f.risk_rank = RISK_RANK.get(f.risk, 9)
            f.state_rank = {"open": 1, "resolved": 2, "closed": 3}[f.state]

    @api.depends("due_date", "state")
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for f in self:
            f.is_overdue = bool(f.due_date and f.due_date < today and f.state != "closed")

    def _search_is_overdue(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise UserError(_("Unsupported search on overdue findings."))
        overdue = ["&", ("due_date", "<", fields.Date.context_today(self)), ("state", "!=", "closed")]
        return overdue if (operator == "=") == value else ["!", *overdue]

    def _is_auditor(self):
        return self.env.su or self.env.user.has_group("cm_audit.group_auditor")

    def write(self, vals):
        if not self.env.su:
            keys = {k for k in vals if not k.startswith(_ALWAYS_WRITABLE)}
            if keys and any(f.state == "closed" for f in self):
                raise UserError(_("A signed-off finding cannot be changed. An auditor can reopen it."))
            if keys - _RESPONSIBLE_FIELDS and not self._is_auditor():
                raise UserError(_("Only an auditor can change this finding. You can describe the corrective action."))
        return super().write(vals)

    def action_resolve(self):
        for f in self:
            if f.state != "open":
                raise UserError(_("Only open findings can be marked resolved."))
            if not (f.corrective_action or "").strip():
                raise UserError(_("Describe the corrective action first."))
            if not self._is_auditor() and self.env.user != f.responsible_id:
                raise AccessError(_("Only the responsible person or an auditor can resolve this finding."))
        self.sudo().write({"state": "resolved", "resolved_on": fields.Datetime.now()})

    def action_close(self):
        if not self._is_auditor():
            raise AccessError(_("Only an auditor can sign off a finding."))
        if any(f.state != "resolved" for f in self):
            raise UserError(_("A finding is signed off only after it is resolved."))
        self.sudo().write({"state": "closed", "closed_by_id": self.env.uid, "closed_on": fields.Datetime.now()})

    def action_reopen(self):
        if not self._is_auditor():
            raise AccessError(_("Only an auditor can reopen a finding."))
        self.sudo().write({"state": "open", "closed_by_id": False, "closed_on": False, "resolved_on": False})

    def action_open_evidence(self):
        self.ensure_one()
        if not self.res_model or not self.res_id:
            raise UserError(_("This finding has no linked record."))
        return {"type": "ir.actions.act_window", "res_model": self.res_model, "res_id": self.res_id,
                "view_mode": "form", "target": "current"}

    @api.model
    def _cm_raise_integrity(self, result):
        fingerprint = f"trail_integrity:{result['broken_at']}"
        if not self.search_count([("fingerprint", "=", fingerprint), ("state", "!=", "closed")]):
            self.create({
                "name": _("Audit trail integrity broken at entry #%s", result["broken_at"]),
                "check_code": "trail_integrity", "risk": "high", "fingerprint": fingerprint,
                "detail": _("Recomputed fingerprints do not match from entry #%s. The trail was changed outside "
                            "the application. Investigate database access and restore from backup.", result["broken_at"]),
            })
