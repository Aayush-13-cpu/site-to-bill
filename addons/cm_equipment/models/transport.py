from odoo import api, fields, models
from odoo.addons.cm_base.bikram_sambat import bs_date_field


class CmTransportTrip(models.Model):
    """Transport trip record: route, tonnes, haul distance (M06 transport)."""

    _name = "cm.transport.trip"
    _description = "Transport Trip"
    _order = "date desc, id desc"

    date = fields.Date("Date", required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    project_id = fields.Many2one("project.project", "Project", required=True, ondelete="restrict", index=True)
    site_id = fields.Many2one("cm.location", "Site", ondelete="set null")
    equipment_id = fields.Many2one("maintenance.equipment", "Vehicle / Machine", required=True, ondelete="restrict")
    ownership_type = fields.Selection(related="equipment_id.ownership_type", string="Own / Hired")
    driver_id = fields.Many2one("hr.employee", "Driver", ondelete="set null")
    route = fields.Char("Route", required=True, help="E.g. Quarry → Crusher → Site B")
    haul_distance_km = fields.Float("Haul distance (km)", digits=(10, 2))
    tonnes = fields.Float("Tonnes hauled", digits=(16, 3), required=True, help="Total tonnes hauled, informational.")
    trip_count = fields.Integer("No. of trips", default=1, required=True)
    cost_per_trip = fields.Monetary("Cost per trip", currency_field="currency_id")
    total_cost = fields.Monetary("Total cost", currency_field="currency_id", compute="_compute_total_cost", store=True)
    currency_id = fields.Many2one("res.currency", related="project_id.company_id.currency_id")
    note = fields.Char()

    _positive_tonnes = models.Constraint("CHECK(tonnes > 0)", "Tonnes must be positive.")
    _positive_trip_count = models.Constraint("CHECK(trip_count > 0)", "Number of trips must be positive.")

    @api.depends("cost_per_trip", "trip_count")
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.cost_per_trip * rec.trip_count if rec.cost_per_trip else 0.0
