from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_dpr.models.cm_site_log_lines import TRADES


class CmApprovedPolicy(models.AbstractModel):
    """A business rate or rule that only counts once a manager approved it, and is then locked."""

    _name = "cm.approved.policy"
    _description = "Approved Policy"

    state = fields.Selection([("draft", "Draft"), ("approved", "Approved")], default="draft", readonly=True, copy=False)
    approved_by_id = fields.Many2one("res.users", readonly=True, copy=False)

    def action_approve(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve this."))
        self.sudo().write({"state": "approved", "approved_by_id": self.env.uid})

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any({"state", "approved_by_id"} & set(vals) for vals in vals_list):
            raise UserError(_("New rates and rules start as drafts."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and ({"state", "approved_by_id"} & set(vals) or (set(vals) - {"date_to"} and "approved" in self.mapped("state"))):
            raise UserError(_("An approved rate or rule is locked. End it with a date and create a new one."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if "approved" in self.mapped("state"):
            raise UserError(_("An approved rate or rule cannot be deleted."))


class CmWageRate(models.Model):
    """Daily wage and overtime rate, for a worker or for a trade (M08-02). No rate is ever assumed."""

    _name = "cm.wage.rate"
    _description = "Wage Rate"
    _inherit = ["cm.approved.policy", "cm.audit.mixin"]
    _order = "date_from desc, id desc"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    employee_id = fields.Many2one("hr.employee", "Worker", help="Empty: the rate applies to everyone in the trade.")
    trade = fields.Selection(TRADES)
    project_id = fields.Many2one("project.project", help="Empty: all projects.")
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date()
    daily_rate = fields.Monetary("Per day", required=True)
    ot_rate = fields.Monetary("Per overtime hour")

    _who = models.Constraint("CHECK(employee_id IS NOT NULL OR trade IS NOT NULL)", "Choose a worker or a trade.")
    _positive = models.Constraint("CHECK(daily_rate > 0 AND ot_rate >= 0)", "The daily rate must be more than zero.")

    @api.model
    def _cm_find(self, employee, trade, project, day):
        """Most specific approved rate: worker, then trade on this project, then trade. Latest start date wins."""
        rates = self.sudo().search([
            ("state", "=", "approved"), ("company_id", "=", (project.company_id or self.env.company).id), ("date_from", "<=", day),
            "|", ("date_to", "=", False), ("date_to", ">=", day), "|", ("project_id", "=", False), ("project_id", "=", project.id),
            "|", ("employee_id", "=", employee.id or -1), "&", ("employee_id", "=", False), ("trade", "=", trade)])
        return rates.sorted(lambda r: (bool(r.employee_id), bool(r.project_id), r.date_from, r.id), reverse=True)[:1]

    def action_approve(self):
        result = super().action_approve()
        self.env["cm.wage.entry"]._cm_retry_missing()
        return result
