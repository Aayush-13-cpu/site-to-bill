from collections import Counter
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.cm_base.bikram_sambat import format_bs

SATURDAY = 5  # Nepal's weekly holiday
RISK_ORDER = {"high": 0, "medium": 1, "low": 2}


class CmDashboard(models.AbstractModel):
    _name = "cm.dashboard"
    _description = "Construction Overview"

    @api.model
    def get_overview(self):
        """Everything the home screen shows, read as the current user (record rules apply)."""
        today = fields.Date.context_today(self)
        week = [today - timedelta(days=i) for i in range(6, -1, -1)]
        Log, Finding = self.env["cm.site.log"], self.env["cm.audit.finding"]
        items = self.env["cm.boq.item"].search([])
        recent = Log.search([("date", ">=", week[0])])
        # Every project has a card, also a new one that still waits for its BOQ.
        projects = self.env["project.project"].search([], order="name")
        by_day = {(log.project_id.id, log.date): log for log in recent}
        # A day only counts as "missing" once the site has started logging (same rule as the audit).
        first_log = {p.id: d for p, d in Log._read_group([("project_id", "in", projects.ids)], ["project_id"], ["date:min"])}
        findings = Finding.search([("state", "!=", "closed")])
        open_by_project = Counter(findings.project_id.ids)
        high_by_project = Counter(findings.filtered(lambda f: f.risk == "high").project_id.ids)
        submitted = Log.search([("state", "=", "submitted")], order="date asc")
        todays = recent.filtered(lambda log: log.date == today)

        cards = []
        for project in projects:
            p_items = items.filtered(lambda i: i.project_id == project)
            boq_value = sum(p_items.mapped("amount"))
            done_value = sum(i.done_quantity * i.rate for i in p_items)
            days = []
            for day in week:
                log = by_day.get((project.id, day))
                started = first_log.get(project.id)
                state = log.state if log else ("holiday" if day.weekday() == SATURDAY else
                                               "missing" if started and started <= day < today else "none")
                days.append({"date": str(day), "bs": format_bs(day), "weekday": day.strftime("%a"), "state": state,
                             "log_id": log.id if log else False})
            today_log = by_day.get((project.id, today))
            cards.append({
                "id": project.id, "name": project.display_name, "items": len(p_items),
                "boq_value": boq_value, "done_value": done_value,
                "progress": round(done_value / boq_value * 100, 1) if boq_value else 0.0,
                "today_state": today_log.state if today_log else False,
                "today_log_id": today_log.id if today_log else False,
                "open_findings": open_by_project[project.id], "high_findings": high_by_project[project.id],
                "days": days,
            })

        attention = []
        for f in sorted(findings, key=lambda f: (not f.is_overdue, RISK_ORDER[f.risk]))[:5]:
            if f.risk == "high" or f.is_overdue:
                attention.append({"kind": "finding", "risk": f.risk, "title": f.name,
                                  "meta": "Overdue" if f.is_overdue else (f.project_id.display_name or ""),
                                  "res_model": "cm.audit.finding", "res_id": f.id})
        # Bills are office-only (QS and above); site roles simply don't see money.
        Bill = self.env["cm.bill"]
        show_billing = Bill.has_access("read")
        receivables = Bill.cm_receivables() if show_billing else []
        overdue_bills = Bill.search([("is_overdue", "=", True)], order="due_date asc") if show_billing else Bill
        for bill in overdue_bills[:5]:
            attention.append({"kind": "bill", "risk": "high", "title": f"Payment overdue: {bill.display_name}",
                              "meta": f"{(today - bill.due_date).days} days late · "
                                      f"{bill.partner_id.display_name or 'No client set'}",
                              "res_model": "cm.bill", "res_id": bill.id})
        for log in submitted[:5]:
            attention.append({"kind": "approval", "risk": "medium", "title": f"Approve daily log: {log.display_name}",
                              "meta": f"Waiting since {log.submitted_on.date() if log.submitted_on else log.date}",
                              "res_model": "cm.site.log", "res_id": log.id})
        revisions = self.env["cm.revision"].search([("state", "=", "draft")], order="id")
        if self.env.user.has_group("cm_base.group_pm"):
            for rev in revisions[:5]:
                attention.append({"kind": "revision", "risk": "medium", "title": f"Revision asked: {rev.name}",
                                  "meta": f"{rev.requested_by_id.name} · {rev.reason.strip().partition(chr(10))[0][:80]}",
                                  "res_model": "cm.revision", "res_id": rev.id})
        if today.weekday() != SATURDAY:
            for card in cards:
                if not card["today_state"] and card["items"]:
                    attention.append({"kind": "missing", "risk": "low", "title": f"No daily log yet today: {card['name']}",
                                      "meta": "Today", "res_model": "project.project", "res_id": card["id"]})

        company = self.env.company
        risks = Counter(findings.mapped("risk"))
        return {
            "today": str(today),
            "today_bs": format_bs(today),
            "week_start": str(week[0]),
            "user": {"name": self.env.user.name, "is_auditor": self.env.user.has_group("cm_audit.group_auditor")},
            "currency": {"symbol": company.currency_id.symbol, "position": company.currency_id.position},
            "kpis": {
                "projects": len(projects), "logs_today": len(todays),
                "to_approve": len(submitted), "revisions": len(revisions), "workers_today": sum(todays.mapped("labour_total")),
                "delay_week": sum(recent.mapped("delay_hours")),
                "findings": {r: risks.get(r, 0) for r in ("high", "medium", "low")},
                "overdue": len(findings.filtered("is_overdue")),
                "show_billing": show_billing,
                "receivable": sum(r["total"] for r in receivables),
                "overdue_amount": sum(r["overdue"] for r in receivables),
                "overdue_bills": len(overdue_bills),
            },
            "projects": cards,
            "attention": attention[:10],
            "receivables": receivables,
        }
