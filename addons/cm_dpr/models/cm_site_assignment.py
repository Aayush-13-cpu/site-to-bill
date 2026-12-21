from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class CmSiteAssignment(models.Model):
    """Who covers which part of a project. An engineer with rows here records work only inside them;
    someone with none is not restricted."""
    _name = "cm.site.assignment"
    _description = "Engineer Assignment"
    _order = "project_id, user_id, location_id, boq_item_id"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", "Engineer", required=True, index=True, ondelete="cascade",
                              domain=[("share", "=", False)])
    location_id = fields.Many2one("cm.location", "Site location", required=True, ondelete="cascade",
                                  domain="[('project_id', '=', project_id)]", help="Includes its sub-locations.")
    boq_item_id = fields.Many2one("cm.boq.item", "BOQ Item", ondelete="cascade",
                                  domain="[('project_id', '=', project_id)]", help="Empty = every item there.")
    unit = fields.Char(related="boq_item_id.unit")
    boq_quantity = fields.Float("BOQ Qty", related="boq_item_id.quantity")
    planned_qty = fields.Float("Planned Qty", digits="Product Unit")
    done_qty = fields.Float("Done (approved)", digits="Product Unit", compute="_compute_done")
    progress = fields.Float("Progress %", digits=(16, 1), compute="_compute_done")

    _planned_positive = models.Constraint("CHECK(planned_qty >= 0)", "Planned quantity cannot be negative.")
    _unique_row = models.Constraint("UNIQUE(project_id, user_id, location_id, boq_item_id)",
                                    "This engineer already has that item at that location.")

    @api.constrains("project_id", "location_id", "boq_item_id")
    def _check_same_project(self):
        for a in self:
            if a.location_id.project_id != a.project_id or (a.boq_item_id and a.boq_item_id.project_id != a.project_id):
                raise models.ValidationError(_("Location and BOQ item must belong to the project."))

    @api.depends("location_id", "boq_item_id", "planned_qty")
    def _compute_done(self):
        for a in self:
            done = 0.0
            if a.boq_item_id and a.location_id:
                [[done]] = self.env["cm.site.log.work"]._read_group(
                    [("boq_item_id", "=", a.boq_item_id.id), ("location_id", "child_of", a.location_id.id),
                     ("log_id.state", "=", "approved")], aggregates=["quantity:sum"])
            a.done_qty = done
            a.progress = done / a.planned_qty * 100 if a.planned_qty else 0.0

    def _cm_follow(self):
        # an assigned engineer must be able to open the project
        for a in self:
            a.project_id.sudo().message_subscribe(a.user_id.partner_id.ids)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._cm_follow()
        return records

    def write(self, vals):
        result = super().write(vals)
        if {"user_id", "project_id"} & set(vals):
            self._cm_follow()
        return result

    @api.model
    def _cm_mine(self):
        """{project_id: assignments} for the current user; empty for a project manager (never restricted)."""
        mine = {}
        if not self.env.user.has_group("cm_base.group_pm"):
            for a in self.sudo().search([("user_id", "=", self.env.uid)]):
                mine.setdefault(a.project_id.id, self.browse())
                mine[a.project_id.id] |= a
        return mine

    @api.model
    def _cm_check(self, records):
        """Raise unless each record's (location, BOQ item) is inside the current user's assignments."""
        if self.env.su:
            return
        mine = self._cm_mine()
        for record in records:
            rows = mine.get(record.project_id.id)
            if not rows:
                continue
            chain, loc = self.env["cm.location"], record.location_id
            while loc:
                chain |= loc
                loc = loc.parent_id
            if not any(a.location_id in chain.sudo() and (not a.boq_item_id or a.boq_item_id == record.boq_item_id.sudo())
                       for a in rows.sudo()):
                raise AccessError(_("%(item)s at %(location)s is not assigned to you. Ask the project manager.",
                                    item=record.boq_item_id.code, location=record.location_id.complete_name))


class CmSiteAssignmentSplit(models.TransientModel):
    _name = "cm.site.assignment.split"
    _description = "Assign all BOQ items to an engineer"

    project_id = fields.Many2one("project.project", required=True, default=lambda self: self._cm_only_project())
    user_id = fields.Many2one("res.users", "Engineer", required=True, domain=[("share", "=", False)])
    location_id = fields.Many2one("cm.location", "Site location", required=True, domain="[('project_id', '=', project_id)]")
    share = fields.Float("Share of each BOQ quantity (%)", default=100, required=True, digits=(5, 2))

    @api.model
    def _cm_only_project(self):
        """The project when there is no choice to make: only one has a BOQ."""
        groups = self.env["cm.boq.item"]._read_group([], ["project_id"], limit=2)
        return groups[0][0].id if len(groups) == 1 else False

    def action_split(self):
        self.ensure_one()
        if not 0 < self.share <= 100:
            raise models.ValidationError(_("The share must be between 0 and 100 %."))
        Assignment = self.env["cm.site.assignment"]
        have = Assignment.search([("project_id", "=", self.project_id.id), ("user_id", "=", self.user_id.id),
                                  ("location_id", "=", self.location_id.id)]).boq_item_id
        items = self.env["cm.boq.item"].search([("project_id", "=", self.project_id.id)]) - have
        Assignment.create([{"project_id": self.project_id.id, "user_id": self.user_id.id, "location_id": self.location_id.id,
                            "boq_item_id": i.id, "planned_qty": i.quantity * self.share / 100} for i in items])
        return {"type": "ir.actions.act_window_close"}
