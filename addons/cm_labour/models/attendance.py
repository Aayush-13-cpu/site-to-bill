from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_dpr.models.cm_site_log_lines import TRADES


class CmSiteLogLabour(models.Model):
    """Attendance is the labour step of the daily log: by worker, by trade or by subcontract gang (M08-01)."""

    _inherit = "cm.site.log.labour"

    project_id = fields.Many2one(related="log_id.project_id", store=True, index=True)
    date = fields.Date(related="log_id.date", store=True, index=True)
    date_bs = fields.Char(related="log_id.date_bs", string="Date (BS)")
    log_state = fields.Selection(related="log_id.state", string="Log status")
    employee_id = fields.Many2one("hr.employee", "Worker", index=True, ondelete="restrict")
    subcontractor_id = fields.Many2one("res.partner", "Subcontractor", help="Paid through their work order, not as wages.")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', project_id)]", ondelete="restrict")
    hours = fields.Float("Hours each", digits=(16, 2), help="Normal hours per person. Empty means a full day.")
    ot_hours = fields.Float(help="Total overtime hours of this line.")

    _hours_valid = models.Constraint("CHECK(hours >= 0 AND hours <= 24)", "Hours must be between 0 and 24.")
    _one_person = models.Constraint("CHECK(employee_id IS NULL OR headcount = 1)", "A named worker counts as one person.")
    _worker_once = models.Constraint("UNIQUE(log_id, employee_id)", "This worker is already in today's attendance.")


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    def _set_state(self, vals):
        reopening = self.filtered(lambda log: log.state == "approved") if vals.get("state") == "draft" else self.browse()
        if reopening:
            self.env["cm.wage.entry"]._cm_reverse(reopening.labour_ids)
        super()._set_state(vals)
        if vals.get("state") == "approved":
            self.env["cm.wage.entry"]._cm_from_lines(self.labour_ids)


class CmWageEntry(models.Model):
    """The wage earned by one attendance line, and its posting to the cost ledger. One live entry per line."""

    _name = "cm.wage.entry"
    _description = "Wage Entry"
    _order = "date desc, id desc"

    labour_id = fields.Many2one("cm.site.log.labour", "Attendance line", required=True, index=True, ondelete="restrict")
    version = fields.Integer(required=True, default=1)
    company_id = fields.Many2one("res.company", required=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    project_id = fields.Many2one("project.project", required=True, index=True)
    date = fields.Date(required=True, index=True)
    employee_id = fields.Many2one("hr.employee", "Worker", index=True)
    trade = fields.Selection(TRADES)
    payee = fields.Char(help="Worker, or the gang paid together.")
    days = fields.Float(digits=(16, 3))
    ot_hours = fields.Float("Overtime (h)", digits=(16, 2))
    rate_id = fields.Many2one("cm.wage.rate", "Rate used")
    amount = fields.Monetary()
    state = fields.Selection([("missing", "Needs attention"), ("posted", "Posted"), ("reversed", "Reversed")], required=True, index=True)
    problem = fields.Char()
    payroll_line_id = fields.Many2one("cm.payroll.line", index=True, ondelete="set null")

    _unique_version = models.Constraint("UNIQUE(labour_id, version)", "This attendance was already turned into wages.")

    def _cm_event(self):
        self.ensure_one()
        return f"labour:{self.labour_id.id}:v{self.version}"

    @api.model
    def _cm_from_lines(self, lines):
        # sudo throughout: approving a daily log must create wages even though its approver may not see wage rates.
        Entry = self.sudo()
        for line in lines.sudo().filtered(lambda l: not l.subcontractor_id):
            previous = Entry.search([("labour_id", "=", line.id)], order="version desc", limit=1)
            if previous.state in ("posted", "missing"):
                continue  # already done: repeated sync or approval never doubles wages
            log = line.log_id
            entry = Entry.create({
                "labour_id": line.id, "version": previous.version + 1, "project_id": log.project_id.id, "date": log.date,
                "company_id": (log.company_id or self.env.company).id, "employee_id": line.employee_id.id, "trade": line.trade,
                "payee": line.employee_id.name or line.gang or dict(TRADES)[line.trade], "state": "missing"})
            entry._cm_post()

    def _cm_post(self):
        """Price the attendance and post the cost. What is missing is written down, and never blocks the daily log."""
        for entry in self:
            line, company = entry.labour_id, entry.company_id
            rate = self.env["cm.wage.rate"]._cm_find(line.employee_id, line.trade, entry.project_id, entry.date)
            problem = (_("No approved wage rate for %s.", entry.payee) if not rate else
                       _("No approved overtime rate for %s.", entry.payee) if line.ot_hours and not rate.ot_rate else
                       _("Choose the work item on the attendance line.") if not line.boq_item_id else
                       _("%s has no cost code.", line.boq_item_id.display_name) if not line.boq_item_id.cost_code_id else False)
            if problem:
                entry.write({"problem": problem})
                continue
            share = line.hours / company.cm_hours_per_day if line.hours and company.cm_hours_per_day else 1.0
            days = line.headcount * share
            amount = company.currency_id.round(days * rate.daily_rate + line.ot_hours * rate.ot_rate)
            self.env["cm.cost.ledger"].post({
                "event_id": entry._cm_event(), "project_id": entry.project_id.id, "boq_item_id": line.boq_item_id.id, "date": entry.date,
                "cost_type": "labour", "amount": amount, "name": _("Wages: %s", entry.payee), "quantity": days,
                "source_model": self._name, "source_id": entry.id})
            entry.write({"days": days, "ot_hours": line.ot_hours, "rate_id": rate.id, "amount": amount, "state": "posted", "problem": False})

    @api.model
    def _cm_retry_missing(self):
        """After a rate is approved, price the attendance that was waiting for it. Closed periods stay untouched."""
        for entry in self.sudo().search([("state", "=", "missing")]):
            lock = entry.company_id._cm_lock_date()
            if not lock or entry.date > lock:
                entry._cm_post()

    @api.model
    def _cm_reverse(self, lines):
        entries = self.sudo().search([("labour_id", "in", lines.ids), ("state", "!=", "reversed")])
        paid = entries.filtered(lambda e: e.payroll_line_id.payroll_id.state not in (False, "draft"))
        if paid:
            raise UserError(_("This attendance is already in payroll %s.", paid[0].payroll_line_id.payroll_id.name))
        for entry in entries:
            self.env["cm.cost.ledger"].reverse(entry._cm_event())
        entries.write({"state": "reversed", "payroll_line_id": False})
