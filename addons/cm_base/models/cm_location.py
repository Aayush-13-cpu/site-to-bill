from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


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
    # Top-level locations are sites (M01-02) or a crusher (M01-11); sub-locations have no type.
    site_type = fields.Selection(
        [("site", "Construction site"), ("crusher", "Crusher")],
        compute="_compute_site_type", store=True, readonly=False,
    )
    # Site assignment (M01-15). A store belongs to a site, so this is also who works in that site's stores.
    user_ids = fields.Many2many("res.users", string="Assigned users")

    def _cm_check_assigner(self, vals_list):
        """Being assigned to a site opens its project, so only the office assigns. A crusher manager may add their own crusher."""
        if self.env.su or self.env.user.has_group("cm_base.group_management"):
            return
        own = [(6, 0, [self.env.uid])] if self.env.user.has_group("cm_base.group_crusher") else None
        if any(vals.get("user_ids") and vals["user_ids"] != own for vals in vals_list):
            raise AccessError(_("Only the administrator assigns people to a site."))

    @api.model_create_multi
    def create(self, vals_list):
        self._cm_check_assigner(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._cm_check_assigner([vals])
        # Record rules are checked before write, so moving rows would let a user drop them into a hidden project.
        if "project_id" in vals and any(loc.project_id.id != vals["project_id"] for loc in self):
            raise UserError(_("A location cannot be moved to another project."))
        return super().write(vals)

    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for loc in self:
            loc.complete_name = f"{loc.parent_id.complete_name} / {loc.name}" if loc.parent_id else loc.name

    @api.depends("parent_id")
    def _compute_site_type(self):
        for loc in self:
            loc.site_type = False if loc.parent_id else (loc.site_type or "site")

    @api.constrains("parent_id", "site_type", "user_ids")
    def _check_site_fields(self):
        for loc in self:
            if loc.parent_id and (loc.site_type or loc.user_ids):
                raise ValidationError(_("Only a top-level location is a site: set its type and users there."))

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
