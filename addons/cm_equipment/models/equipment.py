import math
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


OWNERSHIP = [
    ("owned", "Owned by company"),
    ("personal", "Personally owned"),
    ("hired", "Rental"),
    ("internal", "Internal transfer"),
]

HIRE_BASIS = [
    ("hour", "Per hour"),
    ("day", "Per day"),
    ("month", "Per month"),
    ("trip", "Per trip"),
]


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    ownership_type = fields.Selection(OWNERSHIP, default="owned", required=True, index=True)
    owner_id = fields.Many2one("res.partner", "Personal owner", ondelete="restrict")
    rental_ids = fields.One2many("cm.equipment.rental", "equipment_id", "Rental agreements")
    rental_rate = fields.Monetary("Rental rate", currency_field="company_currency_id", compute="_compute_rental")
    rental_basis = fields.Selection(HIRE_BASIS, "Rental basis", compute="_compute_rental")
    site_id = fields.Many2one("cm.location", "Assigned site", ondelete="set null", index=True,
                               domain="[('site_type', '!=', False)]")
    operator_id = fields.Many2one("hr.employee", "Assigned operator", ondelete="set null")
    hourly_cost = fields.Monetary("Hourly cost (NPR)", currency_field="company_currency_id",
                                  help="Charged to the site per working hour.")
    idle_alert_pct = fields.Float("Idle alert (%)", digits=(5, 1),
                                  help="Alert if idle/(worked+idle) exceeds this threshold. 0 = no alert.")
    maintenance_due_hours = fields.Float("Maintenance due (h)", digits=(16, 0),
                                         help="Running-hour interval between maintenance services.")
    maintenance_last_hours = fields.Float("Last service at (h)", digits=(16, 0),
                                          help="Total running hours at last service.")

    company_currency_id = fields.Many2one("res.currency", related="company_id.currency_id")

    # running hours = sum of all approved DPR equipment lines
    running_hours_total = fields.Float("Total running hours", digits=(16, 2), compute="_compute_running_hours", store=False)
    maintenance_hours_remaining = fields.Float("Hours until maintenance", digits=(16, 2), compute="_compute_running_hours", store=False)

    @api.constrains("ownership_type", "owner_id")
    def _check_owner(self):
        if any(eq.ownership_type == "personal" and not eq.owner_id for eq in self):
            raise ValidationError(_("Say who owns a personally owned machine."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and self.env.user.cm_limited and not all(vals.get("site_id") or self.env.context.get("default_site_id") for vals in vals_list):
            raise ValidationError(_("Choose the assigned site: you add machines to your own projects."))
        return super().create(vals_list)

    def _cm_active_rental(self):
        self.ensure_one()
        return self.env["cm.equipment.rental"].search([("equipment_id", "=", self._origin.id), ("state", "=", "active")], limit=1)

    @api.depends("ownership_type", "rental_ids.state", "rental_ids.rate", "rental_ids.basis")
    def _compute_rental(self):
        for eq in self:
            rental = eq._cm_active_rental() if eq.ownership_type == "hired" else False
            eq.rental_rate = rental.rate if rental else 0.0
            eq.rental_basis = rental.basis if rental else False

    @api.depends_context("company")
    def _compute_running_hours(self):
        for eq in self:
            total = sum(
                self.env["cm.site.log.equipment"].search([("equipment_id", "=", eq.id), ("log_id.state", "=", "approved")]).mapped("hours_worked")
            )
            eq.running_hours_total = total
            if eq.maintenance_due_hours and eq.maintenance_last_hours is not None:
                remaining = (eq.maintenance_last_hours + eq.maintenance_due_hours) - total
                eq.maintenance_hours_remaining = remaining
            else:
                eq.maintenance_hours_remaining = 0.0

    @staticmethod
    def equipment_needed(target_qty, daily_productivity, efficiency_factor):
        """Return ceiling(target / daily_productivity / efficiency_factor). Inputs must be positive."""
        if target_qty <= 0 or daily_productivity <= 0 or efficiency_factor <= 0:
            raise ValueError("All inputs must be positive")
        return math.ceil(target_qty / daily_productivity / efficiency_factor)

    @api.model
    def _cm_check_maintenance_due(self):
        """Preventive maintenance by running hours (deferred from M06 to P4): one open request per machine,
        never duplicated while one is already open. Scheduled daily by ir.cron."""
        due = self.search([("maintenance_due_hours", ">", 0)])
        for eq in due:
            if eq.maintenance_hours_remaining > 0:
                continue
            open_request = self.env["maintenance.request"].search([
                ("equipment_id", "=", eq.id), ("maintenance_type", "=", "preventive"), ("stage_id.done", "=", False),
            ], limit=1)
            if open_request:
                continue
            self.env["maintenance.request"].create({
                "name": _("Preventive maintenance: %(equipment)s is due (%(hours)s running hours since last service)",
                          equipment=eq.name, hours=int(eq.running_hours_total)),
                "equipment_id": eq.id,
                "maintenance_type": "preventive",
            })
