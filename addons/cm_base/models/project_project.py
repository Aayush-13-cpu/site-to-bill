from odoo import api, fields, models
from odoo.fields import Domain


class ProjectProject(models.Model):
    _inherit = "project.project"

    cm_location_ids = fields.One2many("cm.location", "project_id", string="Site Locations")
    # Every "own projects only" record rule asks this field (security/cm_project_rules.xml in each module).
    cm_is_mine = fields.Boolean("My project", compute="_compute_cm_is_mine", search="_search_cm_is_mine")

    @api.model
    def _cm_mine_domain(self):
        """The projects the current user is assigned to. Decided in the office, never by the user."""
        user = self.env.user
        if not user.cm_limited:
            return Domain.TRUE
        if user.has_group("cm_base.group_pm"):
            return Domain("user_id", "=", user.id)
        return Domain("user_id", "=", user.id) | Domain("message_partner_ids", "in", user.partner_id.ids) | Domain("cm_location_ids.user_ids", "in", user.ids)

    @api.depends("user_id", "message_follower_ids", "cm_location_ids.user_ids")
    @api.depends_context("uid")
    def _compute_cm_is_mine(self):
        mine = self.sudo().with_context(active_test=False).search(Domain("id", "in", self._origin.ids) & self._cm_mine_domain())
        for project in self:
            project.cm_is_mine = project._origin in mine

    def _search_cm_is_mine(self, operator, value):
        if operator != "in":
            return NotImplemented
        return self._cm_mine_domain() if True in value else ~self._cm_mine_domain()
