from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    cm_limited = fields.Boolean("Sees assigned projects only", compute="_compute_cm_limited", compute_sudo=True)

    @api.model
    def _cm_office_groups(self):
        """Roles that work for the whole company. Modules add theirs. A crusher manager sends loads to every site."""
        return ["cm_base.group_crusher"]

    @api.depends("all_group_ids")
    def _compute_cm_limited(self):
        office = self._cm_office_groups()
        for user in self:
            # A project manager stays limited even with an office role on top: they may approve, so only on their own projects.
            user.cm_limited = user._is_internal() and not user.has_group("cm_base.group_management") and (
                user.has_group("cm_base.group_pm") or not any(user.has_group(g) for g in office))
