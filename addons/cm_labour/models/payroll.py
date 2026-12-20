from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class CmPayrollRule(models.Model):
    """SSF, tax and other payroll rules (M08-03). Only approved rules are used; none are supplied with the software."""

    _name = "cm.payroll.rule"
    _description = "Payroll Rule"
    _inherit = ["cm.approved.policy", "cm.audit.mixin"]
    _order = "date_from desc, id"

    name = fields.Char(required=True, help="For example: SSF, worker's share.")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    side = fields.Selection([("worker", "Deducted from the worker"), ("employer", "Paid by the company on top")], required=True)
    basis = fields.Selection([("percent", "% of gross wages"), ("fixed", "Fixed amount per payroll")], default="percent", required=True)
    percent = fields.Float(digits=(5, 2))
    fixed = fields.Monetary()
    account_id = fields.Many2one("account.account", "Payable to account", required=True)
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date()

    _valid = models.Constraint("CHECK(percent >= 0 AND percent <= 100 AND fixed >= 0)", "Use 0 to 100%, or a positive amount.")


class CmPayroll(models.Model):
    _name = "cm.payroll"
    _description = "Payroll"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "date_to desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    project_id = fields.Many2one("project.project", help="Empty: all projects.")
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved"), ("posted", "Posted"), ("paid", "Paid")], default="draft",
                             readonly=True, copy=False, tracking=True)
    line_ids = fields.One2many("cm.payroll.line", "payroll_id", "Workers")
    gross = fields.Monetary(compute="_compute_totals", store=True)
    net = fields.Monetary(compute="_compute_totals", store=True)
    warning = fields.Char(compute="_compute_warning")
    approved_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    move_id = fields.Many2one("account.move", "Journal entry", readonly=True, copy=False)
    payment_move_id = fields.Many2one("account.move", "Payment entry", readonly=True, copy=False)

    _dates = models.Constraint("CHECK(date_from <= date_to)", "The period must start before it ends.")

    @api.depends("date_from", "date_to", "project_id")
    def _compute_name(self):
        for rec in self:
            rec.name = " · ".join(filter(None, [_("Wages"), rec.project_id.name,
                                          rec.date_from and rec.date_to and f"{rec.date_from} – {rec.date_to}"]))

    @api.depends("line_ids.gross", "line_ids.net")
    def _compute_totals(self):
        for rec in self:
            rec.gross, rec.net = sum(rec.line_ids.mapped("gross")), sum(rec.line_ids.mapped("net"))

    @api.depends("state", "line_ids")
    def _compute_warning(self):
        for rec in self:
            missing = self.env["cm.wage.entry"].search_count(rec._cm_entry_domain("missing")) if rec.date_to else 0
            notes = [_("%s attendance lines have no wage yet.", missing)] if missing else []
            if rec.line_ids and not rec.line_ids.deduction_ids:
                notes.append(_("No approved SSF or tax rules: nothing is deducted."))
            rec.warning = " ".join(notes) if rec.state == "draft" else False

    def _cm_entry_domain(self, state):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id), ("state", "=", state), ("date", ">=", self.date_from), ("date", "<=", self.date_to)]
        return domain + ([("project_id", "=", self.project_id.id)] if self.project_id else [])

    def write(self, vals):
        if not self.env.su and ({"state", "approved_by_id", "move_id", "payment_move_id"} & set(vals)
                                or (any(k for k in vals if not k.startswith("message_")) and any(r.state != "draft" for r in self))):
            raise UserError(_("An approved payroll is locked."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(rec.state != "draft" for rec in self):
            raise UserError(_("Only a draft payroll can be deleted."))

    def _cm_need(self, *names):
        missing = [self.company_id._fields[n].string for n in names if not self.company_id[n]]
        if missing:
            raise UserError(_("Set these in Configuration > Finance Setup first: %s.", ", ".join(missing)))

    def action_compute(self):
        Entry = self.env["cm.wage.entry"].sudo()  # entries are read-only for users; this only links them to the payroll
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("An approved payroll is locked."))
            kept = {line.payee: (line.advance, line.advance_note) for line in rec.line_ids}
            rec.sudo().line_ids.unlink()
            entries = Entry.search([*rec._cm_entry_domain("posted"), ("payroll_line_id", "=", False)])
            rules = self.env["cm.payroll.rule"].search([
                ("company_id", "=", rec.company_id.id), ("state", "=", "approved"), ("date_from", "<=", rec.date_to),
                "|", ("date_to", "=", False), ("date_to", ">=", rec.date_to)])
            for (employee, payee), mine in entries.grouped(lambda e: (e.employee_id, e.payee)).items():
                gross = sum(mine.mapped("amount"))
                line = self.env["cm.payroll.line"].sudo().create({
                    "payroll_id": rec.id, "employee_id": employee.id, "payee": payee, "days": sum(mine.mapped("days")),
                    "ot_hours": sum(mine.mapped("ot_hours")), "gross": gross, "advance": kept.get(payee, (0, ""))[0],
                    "advance_note": kept.get(payee, (0, ""))[1],
                    # SSF and income tax belong to named workers, not to a gang paid as a group.
                    "deduction_ids": [(0, 0, {"rule_id": r.id, "amount": rec.currency_id.round(gross * r.percent / 100) if r.basis == "percent"
                                              else r.fixed}) for r in rules] if employee else []})
                mine.write({"payroll_line_id": line.id})

    def action_approve(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve payroll."))
        for rec in self:
            if rec.state != "draft" or not rec.line_ids:
                raise UserError(_("Calculate the payroll first."))
            if any(line.net < 0 for line in rec.line_ids):
                raise UserError(_("Deductions are larger than the wages of %s.", rec.line_ids.filtered(lambda l: l.net < 0)[0].payee))
        self.sudo().write({"state": "approved", "approved_by_id": self.env.uid})

    def _cm_move(self, day, ref, lines, journal=None):
        journal = journal or self.env["account.journal"].search([("type", "=", "general"), ("company_id", "=", self.company_id.id)], limit=1)
        move = self.env["account.move"].create({
            "move_type": "entry", "date": day, "journal_id": journal.id, "ref": ref,
            "line_ids": [(0, 0, {"account_id": a.id, "name": n, "debit": max(v, 0), "credit": max(-v, 0)}) for a, n, v in lines if v]})
        move.action_post()
        return move

    def action_post(self):
        """Wages to the general ledger. Project cost is already in the cost ledger, so this entry carries none."""
        for rec in self:
            if rec.state != "approved":
                raise UserError(_("The payroll must be approved first."))
            company = rec.company_id
            rec._cm_need("cm_wage_expense_account_id", "cm_wage_payable_account_id")
            advance = sum(rec.line_ids.mapped("advance"))
            if advance:
                rec._cm_need("cm_worker_advance_account_id")
            deductions = rec.line_ids.deduction_ids
            employer = sum(deductions.filtered(lambda d: d.rule_id.side == "employer").mapped("amount"))
            lines = [(company.cm_wage_expense_account_id, _("Wages"), rec.gross),
                     (company.cm_wage_expense_account_id, _("Employer contributions"), employer),
                     *((rule.account_id, rule.name, -sum(ds.mapped("amount"))) for rule, ds in deductions.grouped("rule_id").items()),
                     (company.cm_worker_advance_account_id, _("Advances recovered"), -advance),
                     (company.cm_wage_payable_account_id, _("Net wages payable"), -rec.net)]
            rec.sudo().write({"state": "posted", "move_id": rec._cm_move(rec.date_to, rec.name, lines).id})

    def action_register_payment(self):
        """Net wages paid from the bank or cash journal chosen in the context, or the first one."""
        for rec in self:
            if rec.state != "posted":
                raise UserError(_("Post the payroll before paying it."))
            journal = self.env["account.journal"].browse(self.env.context.get("cm_journal_id")) or self.env["account.journal"].search(
                [("type", "in", ("bank", "cash")), ("company_id", "=", rec.company_id.id)], limit=1)
            if not journal.default_account_id:
                raise UserError(_("Set up a bank or cash journal first."))
            move = rec._cm_move(fields.Date.context_today(rec), _("Paid: %s", rec.name), [
                (rec.company_id.cm_wage_payable_account_id, _("Net wages"), rec.net), (journal.default_account_id, rec.name, -rec.net)], journal)
            rec.sudo().write({"state": "paid", "payment_move_id": move.id})


class CmPayrollLine(models.Model):
    _name = "cm.payroll.line"
    _description = "Payroll Line"
    _order = "payee"

    payroll_id = fields.Many2one("cm.payroll", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="payroll_id.currency_id")
    employee_id = fields.Many2one("hr.employee", "Worker", readonly=True)
    payee = fields.Char(readonly=True)
    days = fields.Float(digits=(16, 3), readonly=True)
    ot_hours = fields.Float("Overtime (h)", digits=(16, 2), readonly=True)
    gross = fields.Monetary(readonly=True)
    deduction_ids = fields.One2many("cm.payroll.deduction", "line_id", "SSF, tax and other rules", readonly=True)
    deducted = fields.Monetary(compute="_compute_net", store=True)
    advance = fields.Monetary("Advance recovered")
    advance_note = fields.Char("Note")
    net = fields.Monetary("To pay", compute="_compute_net", store=True)
    entry_ids = fields.One2many("cm.wage.entry", "payroll_line_id", "Attendance")

    @api.depends("gross", "advance", "deduction_ids.amount", "deduction_ids.rule_id.side")
    def _compute_net(self):
        for line in self:
            line.deducted = sum(line.deduction_ids.filtered(lambda d: d.rule_id.side == "worker").mapped("amount"))
            line.net = line.gross - line.deducted - line.advance

    @api.constrains("advance")
    def _check_advance(self):
        if any(line.advance < 0 for line in self):
            raise ValidationError(_("An advance cannot be negative."))

    def write(self, vals):
        if not self.env.su and (set(vals) - {"advance", "advance_note"} or any(l.payroll_id.state != "draft" for l in self)):
            raise UserError(_("Only the advance can be changed, and only while the payroll is a draft."))
        return super().write(vals)


class CmPayrollDeduction(models.Model):
    _name = "cm.payroll.deduction"
    _description = "Payroll Deduction"

    line_id = fields.Many2one("cm.payroll.line", required=True, index=True, ondelete="cascade")
    rule_id = fields.Many2one("cm.payroll.rule", required=True, ondelete="restrict")
    currency_id = fields.Many2one(related="line_id.currency_id")
    amount = fields.Monetary(required=True)
