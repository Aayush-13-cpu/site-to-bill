"""Developer B's part of the phone contract (docs/api/sync.md, contract 1.2.0): new masters keys and two actions."""
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_site_app.models.cm_site_log import SECTIONS
from odoo.addons.cm_site_app.models.cm_sync_operation import ACTIONS

from .site_log import WEATHER

SECTIONS["labour"][1].update(employee_id=int, subcontractor_id=int, boq_item_id=int, hours=float)
ACTIONS["requisition.upsert"] = lambda env, payload: env["cm.requisition"]._cm_sync_push(payload)
ACTIONS["approval.decide"] = lambda env, payload: env["cm.approval"].decide(payload)

PLAN_DAYS = 7  # plan kept on the phone, so a week without signal still shows targets


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    @api.model
    def _cm_sync_masters(self):
        masters = super()._cm_sync_masters()
        today, user = fields.Date.context_today(self), self.env.user
        projects = self.env["project.project"].browse([p["id"] for p in masters["projects"]])
        Plan, Activity = self.env["cm.material.plan"], self.env["cm.activity"]
        for row, project in zip(masters["projects"], projects):
            due = project.cm_report_due
            row["report_due"] = f"{int(due):02d}:{round(due % 1 * 60):02d}" if due else None
        masters["user"]["roles"] = [role for role, group in (
            ("manager", "cm_base.group_pm"), ("engineer", "cm_base.group_site_engineer"), ("store", "cm_base.group_storekeeper"),
            ("finance", "cm_ledger.group_accountant")) if user.has_group(group)]
        products = self.env["product.product"].browse([p["id"] for p in masters["products"]])
        workers = self.env["hr.employee"].sudo().search([("company_id", "in", self.env.companies.ids)])  # names and trade only
        done = self.env["cm.site.log.work"].search([("log_id.date", "=", today), ("log_id.project_id", "in", projects.ids)])
        requests = self.env["cm.requisition"].search([("project_id", "in", projects.ids), "|", ("state", "in", ("draft", "submitted", "approved")),
                                                      ("write_date", ">=", today - timedelta(days=14))], limit=100)
        return {
            **masters,
            "plan": [{"project_id": p.id, "boq_item_id": item.id, "date": str(day), "quantity": qty} for p in projects
                     for item, day, qty in Activity._cm_planned(p, today, today + timedelta(days=PLAN_DAYS - 1))],
            "done_today": [{"project_id": w.log_id.project_id.id, "boq_item_id": w.boq_item_id.id, "quantity": w.quantity} for w in done],
            "materials": [{"project_id": m.project_id.id, "product_id": m.product_id.id, "on_hand": m.on_hand,
                           "days_left": m.days_left if m.days_known else None, "lead_days": m.lead_days}
                          for m in Plan.search([("project_id", "in", projects.ids)])],
            "crusher": [{"product_id": pid, "quantity": qty} for pid, qty in self.env["cm.supply"].stock(products).items() if qty > 0],
            "overhead_codes": self.env["cm.cost.code"].search([("project_id", "in", projects.ids), ("is_overhead", "=", True)]).ids,
            "uoms": [{"id": u.id, "name": u.name} for u in self.env["cm.recipe.line"].search([("project_id", "in", projects.ids)]).uom_id],
            "workers": [{"id": w.id, "name": w.name, "trade": w.cm_trade or None} for w in workers],
            "requisitions": [{"id": r.id, "uuid": r.client_uuid or None, "name": r.name, "project_id": r.project_id.id,
                              "boq_item_id": r.boq_item_id.id, "needed_by": str(r.needed_by), "priority": r.priority, "state": r.state,
                              "reason": r.reject_reason or None,
                              "lines": [{"product_id": l.product_id.id, "quantity": l.quantity, "unit": l.uom_id.name, "route": l.route or None}
                                        for l in r.line_ids]} for r in requests],
            "approvals": self.env["cm.approval"].waiting(),
        }

    @api.model
    def _cm_sync_push(self, payload):
        weather = payload.get("weather") if isinstance(payload, dict) else None
        if weather not in dict(WEATHER):
            return super()._cm_sync_push(payload)
        # Submitting locks the log, so store the weather first and submit last.
        result = super()._cm_sync_push({**payload, "submit": False})
        log = self.browse(result["id"])
        if log.state != "draft":
            if log.weather != weather and "error" not in result:
                result["error"] = _("This log was already sent, so the weather was not changed.")
            return result
        log.weather = weather
        if payload.get("submit"):
            try:
                log.action_submit()
            except (UserError, AccessError) as error:  # data stays saved; the phone shows why it is not submitted
                result["warning"] = error.args[0]
            result["state"] = log.state
        return result
