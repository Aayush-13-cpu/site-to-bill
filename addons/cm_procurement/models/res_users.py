from odoo import api, models


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def _cm_office_groups(self):
        return [*super()._cm_office_groups(), "cm_procurement.group_procurement"]
