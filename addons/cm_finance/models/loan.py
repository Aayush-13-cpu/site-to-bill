from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CmLoan(models.Model):
    """Machine and working-capital loans with their instalments (M10-07)."""

    _name = "cm.loan"
    _description = "Loan"
    _inherit = ["mail.thread", "cm.audit.mixin"]

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", "Lender", required=True)
    principal = fields.Monetary(required=True)
    annual_rate = fields.Float("Interest % per year", digits=(6, 3), required=True)
    months = fields.Integer("Monthly instalments", required=True)
    first_due = fields.Date("First instalment", required=True)
    line_ids = fields.One2many("cm.loan.line", "loan_id", "Instalments")
    balance = fields.Monetary("Still owed", compute="_compute_balance")

    _valid = models.Constraint("CHECK(principal > 0 AND annual_rate >= 0 AND months > 0)", "Check the amount, interest and number of instalments.")

    @api.depends("line_ids.principal", "line_ids.move_id", "principal")
    def _compute_balance(self):
        for loan in self:
            loan.balance = loan.principal - sum(loan.line_ids.filtered("move_id").mapped("principal"))

    def action_plan(self):
        """Equal monthly instalments on the reducing balance. Edit any line to match the bank's own schedule."""
        for loan in self:
            if loan.line_ids.filtered("move_id"):
                raise UserError(_("Instalments were already paid, so the plan cannot be rebuilt."))
            r, n, left, money = loan.annual_rate / 1200, loan.months, loan.principal, loan.currency_id.round
            emi = money(loan.principal * r * (1 + r) ** n / ((1 + r) ** n - 1)) if r else money(loan.principal / n)
            rows = []
            for i in range(n):
                interest = money(left * r)
                part = left if i == n - 1 else money(emi - interest)  # the last one clears rounding
                left = money(left - part)
                rows.append((0, 0, {"date": loan.first_due + relativedelta(months=i), "principal": part, "interest": interest}))
            loan.line_ids = [(5,)] + rows


class CmLoanLine(models.Model):
    _name = "cm.loan.line"
    _description = "Loan Instalment"
    _order = "date, id"

    loan_id = fields.Many2one("cm.loan", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="loan_id.currency_id")
    date = fields.Date("Due", required=True)
    principal = fields.Monetary(required=True)
    interest = fields.Monetary(required=True)
    total = fields.Monetary(compute="_compute_total")
    move_id = fields.Many2one("account.move", "Paid in", readonly=True, copy=False)

    @api.depends("principal", "interest")
    def _compute_total(self):
        for line in self:
            line.total = line.principal + line.interest

    def write(self, vals):
        if not self.env.su and ("move_id" in vals or any(l.move_id for l in self)):
            raise UserError(_("A paid instalment is locked."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_unpaid(self):
        if any(l.move_id for l in self):
            raise UserError(_("A paid instalment is locked."))

    def action_pay(self):
        for line in self:
            if line.move_id:
                raise UserError(_("This instalment is already paid."))
            company, loan = line.loan_id.company_id, line.loan_id
            company._cm_need("cm_loan_account_id", "cm_interest_account_id")
            bank = company._cm_bank(("bank",))
            line.sudo().move_id = company._cm_entry(fields.Date.context_today(line), _("Instalment %(loan)s, due %(date)s", loan=loan.name, date=line.date), [
                (company.cm_loan_account_id, _("Principal"), line.principal, loan.partner_id), (company.cm_interest_account_id, _("Interest"), line.interest, loan.partner_id),
                (bank.default_account_id, loan.name, -line.total, loan.partner_id)], bank)
