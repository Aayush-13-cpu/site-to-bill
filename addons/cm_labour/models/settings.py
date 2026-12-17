from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    cm_hours_per_day = fields.Float("Working hours per day", default=8.0, digits=(16, 2),
                                    help="Turns part days into wages: 4 hours of an 8-hour day is half a day's pay.")
    cm_wage_expense_account_id = fields.Many2one("account.account", "Wages expense account")
    cm_wage_payable_account_id = fields.Many2one("account.account", "Wages payable account")
    cm_worker_advance_account_id = fields.Many2one("account.account", "Worker advances account")


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    cm_trade = fields.Selection(selection="_cm_trades", string="Trade", groups="hr.group_hr_user")
    cm_ssf_no = fields.Char("SSF number", groups="hr.group_hr_user")
    cm_pan_no = fields.Char("PAN", groups="hr.group_hr_user")

    def _cm_trades(self):
        return self.env["cm.site.log.labour"]._fields["trade"].selection
