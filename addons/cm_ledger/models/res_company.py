from odoo import _, fields, models
from odoo.exceptions import UserError


class ClosedPeriodError(UserError):
    """Sync error code `closed_period` (docs/api/sync.md)."""

    cm_code = "closed_period"


class ResCompany(models.Model):
    _inherit = "res.company"

    def _cm_lock_date(self):
        """Last closed day. Odoo's own lock dates are the single switch for accounting and site records."""
        self.ensure_one()
        return max(filter(None, (self.sudo().fiscalyear_lock_date, self.sudo().hard_lock_date)), default=None)

    def _cm_check_open(self, *dates):
        for company in self:
            lock = company._cm_lock_date()
            for day in filter(None, dates):
                if lock and fields.Date.to_date(day) <= lock:
                    raise ClosedPeriodError(_("%(day)s is in a closed period (closed up to %(lock)s). Post a correction in the "
                                      "current period instead.", day=day, lock=lock))
