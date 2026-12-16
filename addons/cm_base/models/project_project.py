from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    cm_location_ids = fields.One2many("cm.location", "project_id", string="Site Locations")
