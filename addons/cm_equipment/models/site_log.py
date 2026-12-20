from odoo import fields, models


class CmSiteLogEquipment(models.Model):
    """Extend DPR equipment line with cost posting and idle/wet-hire checks (M06)."""

    _inherit = "cm.site.log.equipment"

    # project's first site — informational only; cost entries carry project_id which is enough
    site_id = fields.Many2one("cm.location", string="Site", compute="_compute_site", store=False)
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', project_id)]",
                                  ondelete="restrict",
                                  help="Charges the shared cost ledger. Left empty, the cost is flagged for the office.")

    def _compute_site(self):
        for line in self:
            line.site_id = line.log_id.project_id.cm_location_ids[:1] if line.log_id.project_id.cm_location_ids else False

    idle_alert = fields.Boolean("Idle alert", compute="_compute_idle_alert", store=False)

    def _compute_idle_alert(self):
        for line in self:
            eq = line.equipment_id
            total = (line.hours_worked or 0) + (line.idle_hours or 0)
            if total and eq.idle_alert_pct:
                pct = (line.idle_hours or 0) / total * 100
                line.idle_alert = pct > eq.idle_alert_pct
            else:
                line.idle_alert = False


class CmEquipmentCostEntry(models.Model):
    """One posted cost entry per approved DPR equipment line. Pattern mirrors cm.wage.entry."""

    _name = "cm.equipment.cost.entry"
    _description = "Equipment Cost Entry"
    _order = "date desc, id desc"

    log_line_id = fields.Many2one("cm.site.log.equipment", required=True, index=True, ondelete="restrict")
    version = fields.Integer(required=True, default=1)
    company_id = fields.Many2one("res.company", required=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    project_id = fields.Many2one("project.project", required=True, index=True)
    date = fields.Date(required=True, index=True)
    equipment_id = fields.Many2one("maintenance.equipment", required=True, index=True)
    # For hired: billed hours = max(worked, min_guaranteed); for owned: worked hours
    billed_hours = fields.Float("Billed hours", digits=(16, 2))
    hourly_cost = fields.Monetary()
    # Fuel cost only if dry hire or owned (wet hire → 0, fuel in rate)
    fuel_cost = fields.Monetary("Fuel cost")
    amount = fields.Monetary()
    state = fields.Selection([("posted", "Posted"), ("reversed", "Reversed")], required=True, index=True)
    cm_cost_missing = fields.Boolean(
        "No work item", help="No work item on the log line, so this did not reach the project cost ledger.")

    def _cm_event(self):
        self.ensure_one()
        return f"equipment:{self.log_line_id.id}:v{self.version}"

    def _cm_from_lines(self, lines):
        """Create cost entries from approved DPR equipment lines and post them to the shared cost ledger."""
        for line in lines:
            eq = line.equipment_id
            rental = eq._cm_active_rental() if eq.ownership_type == "hired" else False
            # An hourly rental rate is the charge when no hourly cost is set; day/month/trip rates are not converted.
            rate = eq.hourly_cost or (rental.rate if rental and rental.basis == "hour" else 0.0)
            if not rate:
                continue
            if rental:
                billed = rental.billed_hours(line.hours_worked or 0)
                fuel_cost = 0.0  # wet hire: fuel in rate; dry hire: rate requires config (Q6)
            else:
                billed = line.hours_worked or 0
                fuel_cost = 0.0  # ponytail: fuel cost rate requires business config (Q6)
            amount = billed * rate + fuel_cost
            if not amount:
                continue
            previous = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line.id)], order="version desc", limit=1)
            entry = self.env["cm.equipment.cost.entry"].create({
                "log_line_id": line.id,
                "version": previous.version + 1,  # a reopened report posts a new event; the old one stays reversed
                "company_id": (line.log_id.company_id or self.env.company).id,
                "project_id": line.log_id.project_id.id,
                "date": line.log_id.date,
                "equipment_id": eq.id,
                "billed_hours": billed,
                "hourly_cost": rate,
                "fuel_cost": fuel_cost,
                "amount": amount,
                "state": "posted",
                "cm_cost_missing": not (line.boq_item_id and line.boq_item_id.cost_code_id),
            })
            if line.boq_item_id and line.boq_item_id.cost_code_id:
                self.env["cm.cost.ledger"].post({
                    "event_id": entry._cm_event(), "project_id": line.log_id.project_id.id,
                    "boq_item_id": line.boq_item_id.id, "date": line.log_id.date,
                    "cost_type": "equipment", "amount": amount,
                    "name": f"Equipment: {eq.name}", "quantity": billed,
                    "source_model": "cm.equipment.cost.entry", "source_id": entry.id,
                })

    def _cm_reverse(self, lines):
        entries = self.env["cm.equipment.cost.entry"].search(
            [("log_line_id", "in", lines.ids), ("state", "=", "posted")]
        )
        for entry in entries:
            if not entry.cm_cost_missing:
                self.env["cm.cost.ledger"].reverse(entry._cm_event())
        entries.write({"state": "reversed"})


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    def _set_state(self, vals):
        reopening = self.filtered(lambda log: log.state == "approved") if vals.get("state") == "draft" else self.browse()
        if reopening:
            equipment_lines = reopening.mapped("equipment_ids")
            self.env["cm.equipment.cost.entry"].sudo()._cm_reverse(equipment_lines)
        super()._set_state(vals)
        if vals.get("state") == "approved":
            equipment_lines = self.mapped("equipment_ids")
            self.env["cm.equipment.cost.entry"].sudo()._cm_from_lines(equipment_lines)
