from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProjectProject(models.Model):
    _inherit = "project.project"

    cm_plant_code_id = fields.Many2one("cm.cost.code", "Machine cost code", domain="[('project_id', '=', id), ('is_overhead', '=', True)]", tracking=True,
                                       help="Machine hours without a work item are charged here. While it is empty those hours wait under Needs attention.")

    @api.constrains("cm_plant_code_id")
    def _check_cm_plant_code(self):
        if any(p.cm_plant_code_id and (p.cm_plant_code_id.project_id != p or not p.cm_plant_code_id.is_overhead) for p in self):
            raise ValidationError(_("Choose an overhead cost code of this project."))

    def write(self, vals):
        result = super().write(vals)
        if vals.get("cm_plant_code_id"):
            self.env["cm.equipment.cost.entry"].sudo().search([("project_id", "in", self.ids)])._cm_post_missing()
        return result


class CmEquipmentCostEntry(models.Model):
    """Machine hours without a work item are charged to the project's machine cost code, with the same event id, so never twice."""

    _inherit = "cm.equipment.cost.entry"

    @api.model_create_multi
    def create(self, vals_list):
        entries = super().create(vals_list)
        entries._cm_post_missing()
        return entries

    def _cm_post_missing(self):
        for entry in self.filtered(lambda e: e.cm_cost_missing and e.state == "posted" and e.project_id.cm_plant_code_id):
            lock = entry.company_id._cm_lock_date()
            if lock and entry.date <= lock:
                continue  # its period was closed while it waited: it stays flagged
            self.env["cm.cost.ledger"].post({
                "event_id": entry._cm_event(), "project_id": entry.project_id.id, "cost_code_id": entry.project_id.cm_plant_code_id.id, "date": entry.date,
                "cost_type": "equipment", "amount": entry.amount, "name": _("Machine: %s", entry.equipment_id.name), "quantity": entry.billed_hours,
                "source_model": entry._name, "source_id": entry.id})
            entry.cm_cost_missing = False


class CmDashboard(models.AbstractModel):
    _inherit = "cm.dashboard"

    @api.model
    def _cm_alerts(self):
        alerts, today = super()._cm_alerts(), fields.Date.context_today(self)
        soon = today + timedelta(days=30)

        def add(kind, day, title, meta, record):
            alerts.append({"kind": kind, "risk": "high" if day and day <= today + timedelta(days=7) else "medium", "title": title, "meta": meta, "res_model": record._name, "res_id": record.id})

        for rental in self.env["cm.equipment.rental"].search([("state", "=", "active"), ("end_date", "!=", False), ("end_date", "<=", soon)]):
            add("expiry", rental.end_date, _("Rental ends: %s", rental.equipment_id.name), f"{rental.end_date} · {rental.vendor_id.display_name}", rental)
        for crusher in self.env["cm.location"].search([("permit_expiry", "!=", False), ("permit_expiry", "<=", soon)]):
            add("expiry", crusher.permit_expiry, _("Extraction permit expires: %s", crusher.name), str(crusher.permit_expiry), crusher)
        if self.env.user.has_group("cm_base.group_qs"):
            waiting = self.env["cm.equipment.cost.entry"].search([("state", "=", "posted"), ("cm_cost_missing", "=", True)])
            for project, entries in waiting.grouped("project_id").items():
                add("finance", None, _("Machine hours have no cost code: %s", project.name), _("%g hours are not in the project's cost", sum(entries.mapped("billed_hours"))), project)
        return alerts
