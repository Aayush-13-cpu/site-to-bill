from datetime import timedelta

from odoo import _, api, fields, models


class CmDashboard(models.AbstractModel):
    """Alerts, not reports (M13-04): one short list, each line opens the record that needs work."""

    _inherit = "cm.dashboard"

    @api.model
    def _cm_alerts(self):
        today, alerts, env = fields.Date.context_today(self), [], self.env
        user, money = env.user, env.company.currency_id

        def add(kind, risk, title, meta, record, model=None):
            alerts.append({"kind": kind, "risk": risk, "title": title, "meta": meta, "res_model": model or record._name, "res_id": record.id})

        for plan in env["cm.material.plan"].search([]):
            if plan.alert:
                add("stock", "medium", _("%s needs attention", plan.product_id.display_name), f"{plan.project_id.name} · {plan.alert}", plan.project_id)
        if user.has_group("cm_procurement.group_procurement"):
            for order in env["purchase.order"].search([("cm_project_id", "!=", False), ("state", "in", ("draft", "sent", "to approve"))]).filtered("cm_price_warning"):
                add("price", "medium", _("Price jump on %s", order.name), order.partner_id.display_name, order)
            late = env["purchase.order"].search([("cm_project_id", "!=", False), ("state", "=", "purchase"), ("date_planned", "<", today + timedelta(days=1))])
            for order in late.filtered(lambda o: any(l.qty_received < l.product_qty for l in o.order_line)):
                add("delivery", "medium", _("Delivery due: %s", order.name), f"{order.partner_id.display_name} · {order.date_planned.date()}", order)
            for req in env["cm.requisition"].search([("state", "=", "approved"), ("line_ids.qty_purchase", ">", 0), ("order_ids", "=", False)]):
                add("request", "low", _("Approved, ready to buy: %s", req.name), req.boq_item_id.display_name, req)
        if user.has_group("cm_base.group_qs"):
            for item in env["cm.boq.item"].search([("budget_rate", ">", 0)]):
                left = item._cm_budget_left()
                if left < 0:
                    add("budget", "high", _("Over budget: %s", item.display_name), _("%(project)s · by %(amount)s", project=item.project_id.name, amount=f"{money.round(-left):,.0f}"), item)
        if user.has_group("cm_ledger.group_accountant"):
            for bill in env["account.move"].search([("cm_is_construction", "=", True), ("state", "in", ("draft", "posted")), ("payment_state", "!=", "paid")]).filtered(lambda m: m.cm_match_state == "mismatch"):
                add("mismatch", "high", _("Bill does not match: %s", bill.ref or bill.partner_id.display_name), bill.cm_match_note.split("\n")[0], bill)
            for model, domain, text in (("cm.wage.entry", [("state", "=", "missing")], _("attendance lines have no wage yet")), ("cm.site.expense", [("state", "=", "submitted")], _("site expenses to check"))):
                rows = env[model].search(domain, limit=100)
                if rows:
                    add("finance", "medium", f"{len(rows)} {text}", rows[:1].project_id.name, rows[:1])
            if "cm_cost_missing" in env["stock.move"]._fields:
                rows = env["stock.move"].sudo().search([("cm_cost_missing", "=", True)], limit=100)
                for product in rows.product_id:
                    add("finance", "medium", _("Issued without a cost: %s", product.display_name), _("Set its cost, then post it"), product)
            for project in env["project.project"].search([("cm_retention_due", "<=", today + timedelta(days=30))]):
                held = project._cm_retention_held()
                if held > 0:
                    add("retention", "low", _("Retention due from %s", project.partner_id.display_name or project.name), f"{project.cm_retention_due} · {held:,.0f}", project)
        idle = env["cm.site.log.equipment"].search([("log_id.date", ">=", today - timedelta(days=3)), ("idle_hours", ">", 0)])
        for machine, lines in idle.grouped("equipment_id").items():
            if len(set(lines.log_id.mapped("date"))) >= 3:
                add("idle", "medium", _("%s is idle", machine.name), _("Idle on three of the last days"), machine)
        return alerts

    @api.model
    def get_overview(self):
        data = super().get_overview()
        Report = self.env["cm.finance.report"]
        order = {"high": 0, "medium": 1, "low": 2}
        data["attention"] = sorted(data["attention"] + self._cm_alerts(), key=lambda a: order[a["risk"]])[:25]
        if self.env.user.has_group("cm_base.group_qs"):
            today = Report.run("daily")
            data["today_value"] = {"rows": today["rows"], "total": today["total"], "note": today["note"]}
        if self.env.user.has_group("cm_ledger.group_accountant"):
            data["kpis"]["cash"] = Report._cash_now()
        return data
