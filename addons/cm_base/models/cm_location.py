from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CmLocation(models.Model):
    _name = "cm.location"
    _description = "Site Location"
    _parent_name = "parent_id"
    _rec_name = "complete_name"
    _order = "complete_name"

    name = fields.Char(required=True)
    complete_name = fields.Char(compute="_compute_complete_name", recursive=True, store=True)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="project_id.company_id", store=True, index=True)
    # restrict: deleting a block must not silently delete its floors (archive instead).
    parent_id = fields.Many2one(
        "cm.location", string="Inside", index=True, ondelete="restrict",
        domain="[('project_id', '=', project_id)]",
    )
    child_ids = fields.One2many("cm.location", "parent_id", string="Sub-locations")
    active = fields.Boolean(default=True)

    def write(self, vals):
        # Record rules are checked before write, so moving rows would let a user drop them into a hidden project.
        if "project_id" in vals and any(loc.project_id.id != vals["project_id"] for loc in self):
            raise UserError(_("A location cannot be moved to another project."))
        return super().write(vals)

    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for loc in self:
            loc.complete_name = f"{loc.parent_id.complete_name} / {loc.name}" if loc.parent_id else loc.name

    @api.constrains("parent_id", "project_id")
    def _check_parent(self):
        if self._has_cycle():
            raise ValidationError(_("A location cannot be inside itself."))
        for loc in self:
            if loc.parent_id and loc.parent_id.project_id != loc.project_id:
                raise ValidationError(_("A location and its parent must belong to the same project."))

    @api.constrains("name", "parent_id", "project_id")
    def _check_unique_sibling_name(self):
        for loc in self:
            siblings = self.with_context(active_test=False).search([
                ("project_id", "=", loc.project_id.id),
                ("parent_id", "=", loc.parent_id.id),
                ("id", "!=", loc.id),
            ])
            key = loc.name.strip().lower()
            if any(s.name.strip().lower() == key for s in siblings):
                raise ValidationError(_("Location “%s” already exists here.", loc.name.strip()))
