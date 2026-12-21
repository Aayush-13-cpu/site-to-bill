from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.cm_boq.models.cm_masters import check_unit_compatible

from .cm_site_log import LOCKED_MSG

HOURS = (16, 2)  # X-15: numeric column (exact decimals), not float8. Also used for litres.

TRADES = [
    ("mason", "Mason (Dakarmi)"), ("carpenter", "Carpenter"), ("bar_bender", "Bar Bender"),
    ("helper", "Helper / Labour"), ("electrician", "Electrician"), ("plumber", "Plumber"),
    ("painter", "Painter"), ("welder", "Welder"), ("operator", "Operator"), ("other", "Other"),
]
DELAY_CAUSES = [
    ("rain", "Rain / Weather"), ("material", "Material shortage"), ("equipment", "Equipment breakdown"),
    ("labour", "Labour shortage"), ("drawing", "Drawing / design issue"),
    ("instruction", "Client / consultant instruction"), ("power", "Power cut"),
    ("access", "Site access / local issue"), ("other", "Other"),
]


class CmSiteLogLine(models.AbstractModel):
    """Shared by all site log lines: belongs to one log and is locked with it."""
    _name = "cm.site.log.line"
    _description = "Site Log Line"

    log_id = fields.Many2one("cm.site.log", required=True, index=True, ondelete="cascade")
    project_id = fields.Many2one(related="log_id.project_id")
    note = fields.Char()
    client_uuid = fields.Char(copy=False, index=True, help="Set by the offline site app so a re-sent line is not duplicated.")

    _unique_client_uuid = models.Constraint("UNIQUE(client_uuid)", "This line was already synced.")

    def _check_logs_open(self, logs):
        # No bypass at all: lines change only while the log is a draft.
        if any(log.state != "draft" for log in logs):
            raise UserError(_(LOCKED_MSG))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_logs_open(self.env["cm.site.log"].browse({v["log_id"] for v in vals_list if v.get("log_id")}))
        return super().create(vals_list)

    def write(self, vals):
        if "log_id" in vals and any(line.log_id.id != vals["log_id"] for line in self):
            raise UserError(_("A line cannot be moved to another site log."))
        self._check_logs_open(self.log_id)
        return super().write(vals)

    def unlink(self):
        self._check_logs_open(self.log_id)
        return super().unlink()


class CmSiteLogWork(models.Model):
    _name = "cm.site.log.work"
    _inherit = "cm.site.log.line"
    _description = "Site Log: Work Done"

    boq_item_id = fields.Many2one("cm.boq.item", "BOQ Item", required=True, index=True, ondelete="restrict")
    location_id = fields.Many2one("cm.location", "Location", required=True, index=True, ondelete="restrict")
    quantity = fields.Float(digits="Product Unit", required=True)
    unit = fields.Char(related="boq_item_id.unit")

    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Work quantity must be greater than zero.")

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self.env["cm.site.assignment"]._cm_check(lines)
        return lines

    def write(self, vals):
        check = self.env["cm.site.assignment"]._cm_check
        check(self)  # not someone else's line...
        result = super().write(vals)
        check(self)  # ...and not moved out of one's own area
        return result

    def unlink(self):
        self.env["cm.site.assignment"]._cm_check(self)
        return super().unlink()

    @api.constrains("boq_item_id", "location_id", "log_id")
    def _check_item_and_location(self):
        for line in self:
            project = line.log_id.project_id
            if line.boq_item_id.project_id != project or line.location_id.project_id != project:
                raise ValidationError(_("BOQ item and location must belong to the site log's project."))
            if not line.boq_item_id.active:
                raise ValidationError(_("BOQ item %s is archived and cannot receive work.", line.boq_item_id.code))


class CmSiteLogLabour(models.Model):
    _name = "cm.site.log.labour"
    _inherit = "cm.site.log.line"
    _description = "Site Log: Labour"

    trade = fields.Selection(TRADES, required=True, default="helper")
    headcount = fields.Integer("Workers", required=True, default=1)
    ot_hours = fields.Float("Overtime (h)", digits=HOURS)
    gang = fields.Char("Gang / Mistri")

    _headcount_positive = models.Constraint("CHECK(headcount > 0)", "Number of workers must be greater than zero.")
    _ot_positive = models.Constraint("CHECK(ot_hours >= 0)", "Overtime cannot be negative.")


class CmSiteLogMaterial(models.Model):
    _name = "cm.site.log.material"
    _inherit = "cm.site.log.line"
    _description = "Site Log: Material Used"

    product_id = fields.Many2one("product.product", "Material", required=True, ondelete="restrict")
    quantity = fields.Float(digits="Product Unit", required=True)
    uom_id = fields.Many2one("uom.uom", "Unit", compute="_compute_uom_id", store=True, readonly=False)

    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Material quantity must be greater than zero.")

    @api.depends("product_id")
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.product_id.uom_id

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        check_unit_compatible(self)


class CmSiteLogEquipment(models.Model):
    _name = "cm.site.log.equipment"
    _inherit = "cm.site.log.line"
    _description = "Site Log: Equipment"

    equipment_id = fields.Many2one("maintenance.equipment", "Equipment", required=True, ondelete="restrict")
    hours_worked = fields.Float("Hours Worked", digits=HOURS)
    idle_hours = fields.Float("Idle (h)", digits=HOURS)
    fuel_litres = fields.Float("Fuel (L)", digits=HOURS)

    _not_negative = models.Constraint(
        "CHECK(hours_worked >= 0 AND idle_hours >= 0 AND fuel_litres >= 0)",
        "Equipment hours and fuel cannot be negative.",
    )


class CmSiteLogDelay(models.Model):
    _name = "cm.site.log.delay"
    _inherit = "cm.site.log.line"
    _description = "Site Log: Delay"

    cause = fields.Selection(DELAY_CAUSES, required=True)
    hours = fields.Float(required=True, digits=HOURS)
    location_id = fields.Many2one("cm.location", "Location", ondelete="set null")
    # Stored so the delay register can filter, group and pivot by project and date (A5).
    project_id = fields.Many2one(related="log_id.project_id", store=True, index=True)
    date = fields.Date(related="log_id.date", store=True, index=True)
    date_bs = fields.Char(related="log_id.date_bs", string="Date (BS)")
    log_state = fields.Selection(related="log_id.state", string="Log status")

    _hours_positive = models.Constraint("CHECK(hours > 0)", "Delay hours must be greater than zero.")
