from odoo import fields, models


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    cm_max_fuel_per_hour = fields.Float(
        "Max fuel (L/h)", help="Audit flags site log lines that use more fuel per working hour. 0 = no check.")
