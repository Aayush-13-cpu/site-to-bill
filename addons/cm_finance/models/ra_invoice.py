from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class CmBill(models.Model):
    """A certified RA bill becomes one customer invoice (M10-02, M10-03). Its figures come from the bill, never retyped."""

    _inherit = "cm.bill"

    invoice_id = fields.Many2one("account.move", "Invoice", readonly=True, copy=False, index=True)

    def action_post_invoice(self):
        if not self.env.su and not self.env.user.has_group("cm_ledger.group_accountant"):
            raise AccessError(_("Only finance can post bills to the accounts."))
        for bill in self:
            if bill.state != "certified":
                raise UserError(_("Only a certified bill can be posted to the accounts."))
            if bill.invoice_id:
                raise UserError(_("%s is already posted.", bill.name))
            if not bill.partner_id:
                raise UserError(_("Set the client on the project first."))
            company = bill.company_id
            needed = {"cm_income_account_id": bill.gross_amount, "cm_vat_account_id": bill.vat_amount, "cm_retention_account_id": bill.retention_amount,
                      "cm_advance_account_id": bill.advance_recovery_amount, "cm_tds_account_id": bill.tds_amount}
            company._cm_need(*[name for name, amount in needed.items() if amount])
            labels = {"cm_income_account_id": _("Work done, %s", bill.name), "cm_vat_account_id": _("VAT"), "cm_retention_account_id": _("Retention"),
                      "cm_advance_account_id": _("Advance recovered"), "cm_tds_account_id": _("TDS deducted by client")}
            sign = {"cm_income_account_id": 1, "cm_vat_account_id": 1}
            move = self.env["account.move"].create({
                "move_type": "out_invoice", "partner_id": bill.partner_id.id, "company_id": company.id, "ref": f"{bill.name} · {bill.project_id.name}",
                "invoice_date": fields.Date.context_today(bill, bill.certified_on), "invoice_date_due": bill.due_date, "invoice_payment_term_id": False,
                "invoice_line_ids": [(0, 0, {"name": labels[name], "quantity": 1, "price_unit": amount * sign.get(name, -1), "account_id": company[name].id,
                                             "cm_project_id": bill.project_id.id, "tax_ids": [(5,)]}) for name, amount in needed.items() if amount]})
            if company.currency_id.compare_amounts(move.amount_total, bill.net_payable):
                raise UserError(_("The invoice does not equal the bill. Nothing was posted."))
            move.action_post()
            bill.sudo().write({"invoice_id": move.id})  # the bill itself is locked; only this link is added

    def write(self, vals):
        if not self.env.su and "invoice_id" in vals:
            raise UserError(_("Use the bill's buttons to change its status."))
        return super().write(vals)

    def action_mark_paid(self):
        open_bills = self.filtered(lambda b: b.invoice_id and b.invoice_id.payment_state not in ("paid", "in_payment"))
        if open_bills:
            raise UserError(_("Register the client's payment on invoice %s. The bill is then marked as paid by itself.", open_bills[0].invoice_id.name))
        return super().action_mark_paid()


class AccountMove(models.Model):
    _inherit = "account.move"

    def _invoice_paid_hook(self):
        result = super()._invoice_paid_hook()
        bills = self.env["cm.bill"].sudo().search([("invoice_id", "in", self.ids), ("state", "=", "certified")])
        bills.write({"state": "paid", "paid_on": fields.Date.context_today(self)})
        return result


class ProjectProject(models.Model):
    _inherit = "project.project"

    cm_retention_released = fields.Monetary("Retention released by client", readonly=True, copy=False)
    cm_retention_due = fields.Date("Retention due on", help="End of the defects liability period, from the contract.")

    def _cm_retention_held(self):
        self.ensure_one()
        bills = self.env["cm.bill"].sudo().search([("project_id", "=", self.id), ("state", "in", ("certified", "paid"))])
        return sum(bills.mapped("retention_amount")) - self.sudo().cm_retention_released

    def cm_release_retention(self, amount, day):
        """The client releases retention: it moves from 'held' to a normal receivable."""
        self.ensure_one()
        company = self.company_id or self.env.company
        company._cm_need("cm_retention_account_id")
        if amount <= 0 or company.currency_id.compare_amounts(amount, self._cm_retention_held()) > 0:
            raise UserError(_("The client holds %s.", self._cm_retention_held()))
        move = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.partner_id.id, "invoice_date": day, "ref": _("Retention release · %s", self.name),
            "invoice_line_ids": [(0, 0, {"name": _("Retention released"), "quantity": 1, "price_unit": amount, "tax_ids": [(5,)],
                                         "account_id": company.cm_retention_account_id.id, "cm_project_id": self.id})]})
        move.action_post()
        self.sudo().cm_retention_released += amount
        return move


class CmRetentionWizard(models.TransientModel):
    _name = "cm.retention.wizard"
    _description = "Release Retention"

    project_id = fields.Many2one("project.project", required=True)
    held = fields.Monetary(compute="_compute_held")
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    amount = fields.Monetary(required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)

    @api.depends("project_id")
    def _compute_held(self):
        for rec in self:
            rec.held = rec.project_id._cm_retention_held() if rec.project_id else 0

    def action_confirm(self):
        move = self.project_id.cm_release_retention(self.amount, self.date)
        return {"type": "ir.actions.act_window", "res_model": "account.move", "res_id": move.id, "view_mode": "form"}
