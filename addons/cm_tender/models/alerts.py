from datetime import timedelta

from odoo import _, api, fields, models

from odoo.addons.cm_finance.models.report import REPORTS

REPORTS["guarantees"] = ("Guarantees and insurance", "none", False)


class CmFinanceReport(models.AbstractModel):
    _inherit = "cm.finance.report"

    def _report_guarantees(self, first, last):
        c, today = self._col, fields.Date.context_today(self)
        kinds = dict(self.env["cm.guarantee"]._fields["kind"].selection)
        rows = [{"kind": kinds[g.kind], "number": g.name, "bank": g.partner_id.display_name, "for": g.contract_id.name or g.tender_id.name, "amount": g.amount, "expiry": f"{g.expiry} ({g.expiry_bs})",
                 "days": (g.expiry - today).days} for g in self.env["cm.guarantee"].search([("state", "=", "active")])]
        return [c("kind", _("Type"), "text"), c("number", _("Number"), "text"), c("bank", _("Bank or insurer"), "text"), c("for", _("For"), "text"), c("amount", _("Amount")),
                c("expiry", _("Expires"), "text"), c("days", _("Days left"), "qty")], rows, ""


class CmDashboard(models.AbstractModel):
    _inherit = "cm.dashboard"

    @api.model
    def _cm_alerts(self):
        alerts, today = super()._cm_alerts(), fields.Date.context_today(self)
        if not self.env["cm.guarantee"].has_access("read"):
            return alerts

        def add(risk, title, meta, record):
            alerts.append({"kind": "expiry", "risk": risk, "title": title, "meta": meta, "res_model": record._name, "res_id": record.id})

        kinds = dict(self.env["cm.guarantee"]._fields["kind"].selection)
        for g in self.env["cm.guarantee"].search([("state", "=", "active")]):
            left = (g.expiry - today).days
            if left <= g.warn_days:
                add("high" if left <= 7 else "medium", _("%(kind)s %(no)s expires", kind=kinds[g.kind], no=g.name) if left >= 0 else _("%(kind)s %(no)s has expired", kind=kinds[g.kind], no=g.name),
                    f"{g.expiry} · {g.partner_id.display_name}", g)
        for tender in self.env["cm.tender"].search([("state", "=", "preparing"), ("deadline", "<=", fields.Datetime.now() + timedelta(days=7))]):
            add("high", _("Tender closes: %s", tender.name), fields.Datetime.to_string(fields.Datetime.context_timestamp(tender, tender.deadline))[:16], tender)
        for contract in self.env["cm.contract"].search([("revised_completion", "<=", today + timedelta(days=30)), ("revised_completion", ">=", today)]):
            add("medium", _("Contract completion date: %s", contract.name), str(contract.revised_completion), contract)
        return alerts
