from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

WEATHER = [("clear", "Clear"), ("cloudy", "Cloudy"), ("rain", "Rain")]


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    weather = fields.Selection(WEATHER, tracking=True)
    report_late = fields.Boolean(compute="_compute_report_late", help="Sent after the project's due time.")

    @api.depends("submitted_on", "date", "project_id.cm_report_due")
    def _compute_report_late(self):
        for log in self:
            due = log.project_id.cm_report_due
            sent = log.submitted_on and fields.Datetime.context_timestamp(log, log.submitted_on)
            log.report_late = bool(due and sent and (sent.date() > log.date or sent.hour + sent.minute / 60 > due))

    def action_create_issue_request(self):
        """Material this work needs, from the configured recipes, as draft issue requests. Issues nothing (M03-07)."""
        self.ensure_one()
        requests = self.env["cm.requisition"]
        for item, lines in self.work_ids.grouped("boq_item_id").items():
            qty = sum(lines.mapped("quantity"))
            if item.recipe_line_ids:
                requests += requests.create({
                    "project_id": self.project_id.id, "boq_item_id": item.id, "kind": "issue", "needed_by": self.date + timedelta(days=1),
                    "note": _("For work on %s", self.date),
                    "line_ids": [(0, 0, {"product_id": r.product_id.id, "quantity": r._cm_need(qty), "uom_id": r.uom_id.id})
                                 for r in item.recipe_line_ids]})
        if not requests:
            raise UserError(_("No material recipe is set for this work. Add one on the BOQ item first."))
        return {"type": "ir.actions.act_window", "name": _("Issue requests"), "res_model": "cm.requisition", "view_mode": "list,form",
                "domain": [("id", "in", requests.ids)]}


class CmSiteLogWork(models.Model):
    _inherit = "cm.site.log.work"

    planned_qty = fields.Float("Planned today", digits="Product Unit", compute="_compute_planned")
    is_variation = fields.Boolean("Variation", related="boq_item_id.is_extra")

    def _compute_planned(self):
        for log, lines in self.grouped("log_id").items():
            plan = {item.id: qty for item, _day, qty in self.env["cm.activity"]._cm_planned(log.project_id, log.date, log.date)} if log.date else {}
            for line in lines:
                line.planned_qty = plan.get(line.boq_item_id.id, 0.0)
