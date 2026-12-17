from odoo import _, fields, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = "res.company"

    cm_income_account_id = fields.Many2one("account.account", "Contract income account")
    cm_vat_account_id = fields.Many2one("account.account", "VAT payable account")
    cm_tds_account_id = fields.Many2one("account.account", "TDS deducted by clients account")
    cm_retention_account_id = fields.Many2one("account.account", "Retention held by clients account")
    cm_advance_account_id = fields.Many2one("account.account", "Advances received from clients account")
    cm_sub_retention_account_id = fields.Many2one("account.account", "Retention held from subcontractors account")
    cm_sub_expense_account_id = fields.Many2one("account.account", "Subcontract expense account")
    cm_site_expense_account_id = fields.Many2one("account.account", "Site expense account")
    cm_loan_account_id = fields.Many2one("account.account", "Loans payable account")
    cm_interest_account_id = fields.Many2one("account.account", "Interest and bank charges account")

    def _cm_need(self, *names):
        """Accounts are business settings. Say which one is missing instead of guessing (PRD rule 14)."""
        self.ensure_one()
        missing = [self._fields[n].string for n in names if not self[n]]
        if missing:
            raise UserError(_("Set these in Configuration > Finance Setup first: %s.", ", ".join(missing)))

    def _cm_entry(self, day, ref, lines, journal=None):
        """Post one balanced journal entry. `lines`: (account, label, signed amount, partner or None)."""
        self.ensure_one()
        journal = journal or self.env["account.journal"].search([("type", "=", "general"), ("company_id", "=", self.id)], limit=1)
        move = self.env["account.move"].create({
            "move_type": "entry", "date": day, "journal_id": journal.id, "ref": ref, "company_id": self.id,
            "line_ids": [(0, 0, {"account_id": account.id, "name": label, "partner_id": partner.id if partner else False,
                                 "debit": max(amount, 0), "credit": max(-amount, 0)}) for account, label, amount, partner in lines if amount]})
        move.action_post()
        return move

    def _cm_bank(self, kind=("bank", "cash")):
        journal = self.env["account.journal"].search([("type", "in", kind), ("company_id", "=", self.id)], limit=1)
        if not journal.default_account_id:
            raise UserError(_("Set up a bank or cash journal first."))
        return journal
