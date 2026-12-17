from odoo import api, models


class CmSiteLog(models.Model):
    """Closed periods protect site records as well as accounting (PRD §2)."""

    _inherit = "cm.site.log"

    def _cm_companies_open(self):
        for log in self:
            (log.company_id or self.env.company)._cm_check_open(log.date)

    @api.model_create_multi
    def create(self, vals_list):
        logs = super().create(vals_list)
        logs._cm_companies_open()
        return logs

    def _set_state(self, vals):
        self._cm_companies_open()
        return super()._set_state(vals)


class CmMeasurement(models.Model):
    _inherit = "cm.measurement"

    def _cm_companies_open(self):
        for m in self:
            (m.company_id or self.env.company)._cm_check_open(m.date)

    def action_approve(self):
        self._cm_companies_open()
        return super().action_approve()

    def action_reset_draft(self):
        self._cm_companies_open()
        return super().action_reset_draft()
