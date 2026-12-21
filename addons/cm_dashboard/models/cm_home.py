from datetime import timedelta

from odoo import _, api, fields, models

from odoo.addons.cm_base.bikram_sambat import format_bs

# Inbox: type -> (model, waiting domain, group that decides, verb). cm.approval (procurement) adds its own kinds.
INBOX = {
    "Daily log": ("cm.site.log", [("state", "=", "submitted")], "cm_base.group_qs", "Approve or send back"),
    "RA bill": ("cm.bill", [("state", "=", "submitted")], "cm_base.group_pm", "Certify or send back"),
    "Revision request": ("cm.revision", [("state", "=", "draft")], "cm_base.group_pm", None),
    "Site expense": ("cm.site.expense", [("state", "=", "submitted")], "cm_ledger.group_accountant", "Check and post"),
}
APPROVAL_KINDS = {"requisition": ("Material request", "Approve or reject"), "purchase_order": ("Purchase order", "Approve the order"),
                  "bill": ("Supplier bill", "Approve payment")}
AMOUNT_FIELDS = ("net_payable", "amount_residual", "amount_total", "estimated_cost", "amount")
WHO_FIELDS = ("requested_by_id", "submitted_by_id", "create_uid")


def _project(record):
    """The project a record belongs to, or an empty recordset."""
    if record._name == "project.project":
        return record
    found = (record[name] for name in ("project_id", "cm_project_id", "destination_project_id") if name in record._fields)
    return next((p for p in found if p), record.env["project.project"])


class CmDashboard(models.AbstractModel):
    _inherit = "cm.dashboard"

    @api.model
    def _cm_alerts(self):
        """Alerts other modules add (stock, budget, prices, ...). Each opens its record."""
        return []

    # Inbox --------------------------------------------------------------
    @api.model
    def _cm_inbox_sources(self):
        """[(type, model, domain, verb)] the current user may decide. Read as the user: record rules apply."""
        env, user = self.env, self.env.user
        sources = [(kind, model, domain, verb) for kind, (model, domain, group, verb) in INBOX.items()
                   if model in env and user.has_group(group)]
        # Procurement already says what waits for the manager (cm.approval.waiting checks the same group).
        if "cm.approval" in env and user.has_group("cm_base.group_pm"):
            for kind, (model, domain, _ok, _no) in env["cm.approval"]._kinds().items():
                label, verb = APPROVAL_KINDS.get(kind, (env[model]._description, _("Decide")))
                sources.append((label, model, domain, verb))
        return [s for s in sources if env[s[1]].has_access("read")]

    @api.model
    def get_inbox(self):
        """Everything waiting for this user's decision, oldest first."""
        now, rows = fields.Datetime.now(), []
        for kind, model, domain, verb in self._cm_inbox_sources():
            for rec in self.env[model].search(domain, limit=200):
                since = ("submitted_on" in rec._fields and rec.submitted_on) or rec.write_date
                who = next((rec[f] for f in WHO_FIELDS if f in rec._fields and rec[f]), None)
                why = (rec.reason or "").strip().partition("\n")[0][:120] if model == "cm.revision" else verb
                amount = next((f for f in AMOUNT_FIELDS if f in rec._fields), None)
                project = _project(rec)
                rows.append({
                    "key": f"{model}-{rec.id}", "type": kind, "name": rec.display_name, "why": why,
                    "by": who.name if who else "", "project": project.display_name or "", "project_id": project.id or False,
                    "days": (now - since).days if since else 0, "amount": (rec[amount] or None) if amount else None,
                    "res_model": model, "res_id": rec.id,
                })
        rows.sort(key=lambda r: -r["days"])
        return {"rows": rows, "currency": self._cm_currency()}

    @api.model
    def _cm_currency(self):
        currency = self.env.company.currency_id
        return {"symbol": currency.symbol, "position": currency.position}

    # Project home -------------------------------------------------------
    @api.model
    def _cm_attention(self, domain):
        """Base "Needs attention" lines for records matching `domain` (a project filter)."""
        today, out = fields.Date.context_today(self), []
        Finding = self.env["cm.audit.finding"]
        findings = Finding.search([("state", "!=", "closed"), *domain]) if Finding.has_access("read") else Finding
        for f in sorted(findings, key=lambda f: (not f.is_overdue, {"high": 0, "medium": 1, "low": 2}[f.risk])):
            if f.risk == "high" or f.is_overdue:
                out.append({"kind": "finding", "risk": f.risk, "title": f.name, "meta": _("Overdue") if f.is_overdue else _("Open finding"),
                            "action": _("Close finding"), "res_model": "cm.audit.finding", "res_id": f.id})
        Bill = self.env["cm.bill"]
        if Bill.has_access("read"):
            for bill in Bill.search([("is_overdue", "=", True), *domain], order="due_date asc"):
                out.append({"kind": "bill", "risk": "high", "title": _("Payment overdue: %s", bill.display_name),
                            "meta": _("%s days late", (today - bill.due_date).days), "action": _("Follow up"),
                            "res_model": "cm.bill", "res_id": bill.id})
        if self.env.user.has_group("cm_base.group_qs"):
            for log in self.env["cm.site.log"].search([("state", "=", "submitted"), *domain], order="date asc"):
                out.append({"kind": "approval", "risk": "medium", "title": _("Approve daily log: %s", log.display_name),
                            "meta": _("Waiting since %s", log.submitted_on.date() if log.submitted_on else log.date),
                            "action": _("Review"), "res_model": "cm.site.log", "res_id": log.id})
        if self.env.user.has_group("cm_base.group_pm"):
            for rev in self.env["cm.revision"].search([("state", "=", "draft"), *domain], order="id"):
                out.append({"kind": "revision", "risk": "medium", "title": _("Revision asked: %s", rev.name),
                            "meta": rev.requested_by_id.name, "action": _("Decide"), "res_model": "cm.revision", "res_id": rev.id})
        return out

    @api.model
    def _cm_assignments(self, project_id):
        """One row per engineer and location: how much of the planned value is done."""
        if not self.env["cm.site.assignment"].has_access("read"):
            return []
        groups = {}
        for a in self.env["cm.site.assignment"].search([("project_id", "=", project_id)]):
            row = groups.setdefault((a.user_id, a.location_id), {"items": 0, "all": False, "planned": 0.0, "done": 0.0})
            row["items"] += bool(a.boq_item_id)
            row["all"] |= not a.boq_item_id
            rate = a.boq_item_id.rate
            row["planned"] += a.planned_qty * rate
            row["done"] += min(a.done_qty, a.planned_qty) * rate  # over-running one item does not finish another
        return [{"id": f"{user.id}-{loc.id}", "engineer": user.name, "location": loc.complete_name,
                 "items": "All items" if row["all"] else row["items"], "planned": row["planned"], "done": row["done"],
                 "progress": round(row["done"] / row["planned"] * 100, 1) if row["planned"] else None}
                for (user, loc), row in groups.items()]

    @api.model
    def _cm_equipment(self, project_id):
        """The machines working on the project with their rental terms, for who runs equipment (None: no card)."""
        if "cm.equipment.rental" not in self.env or not self.env.user.has_group("cm_base.group_qs"):
            return None
        machines = self.env["maintenance.equipment"].search([("site_id.project_id", "=", project_id)])
        types = dict(machines._fields["ownership_type"]._description_selection(self.env))
        bases = dict(self.env["cm.equipment.rental"]._fields["basis"]._description_selection(self.env))
        out = []
        for m in machines:
            rental = m._cm_active_rental() if m.ownership_type == "hired" else None
            out.append({"id": m.id, "name": m.name, "site": m.site_id.complete_name, "ownership": types[m.ownership_type],
                        "vendor": rental.vendor_id.name if rental else "", "rate": rental.rate if rental else 0,
                        "basis": bases[rental.basis] if rental else "",
                        "until": format_bs(rental.end_date) if rental and rental.end_date else "",
                        "expiring": bool(rental and rental.expiry_alert),
                        "no_agreement": m.ownership_type == "hired" and not rental})
        return out

    @api.model
    def _cm_flow(self, project_id):
        """The project's steps in work order, for the steps this user may read. Done = something is recorded."""
        steps = [("locations", _("Site locations"), "cm.location"), ("contract", _("Contract"), "cm.contract"),
                 ("boq", _("BOQ"), "cm.boq.item"),
                 ("schedule", _("Schedule"), "cm.activity"), ("materials", _("Material requests"), "cm.requisition"),
                 ("logs", _("Daily logs"), "cm.site.log"), ("measure", _("Measurement book"), "cm.measurement"),
                 ("bills", _("RA bills"), "cm.bill")]
        return [{"key": key, "label": label, "model": model, "can_create": self.env[model].has_access("create"),
                 "count": self.env[model].search_count([("project_id", "=", project_id)])}
                for key, label, model in steps if model in self.env and self.env[model].has_access("read")]

    @api.model
    def get_project_home(self, project_id):
        """One project's home screen, read as the current user. Raises if the user may not read the project."""
        project = self.env["project.project"].browse(int(project_id))
        project.check_access("read")
        env, user, pid = self.env, self.env.user, project.id
        today = fields.Date.context_today(self)
        week_start = today - timedelta(days=6)
        on_project = [("project_id", "=", pid)]
        items = env["cm.boq.item"].search(on_project)
        boq_value = sum(items.mapped("amount"))
        Log = env["cm.site.log"]
        today_logs = Log.search([*on_project, ("date", "=", today)])
        week_logs = Log.search([*on_project, ("date", ">=", week_start)])

        def pct(value):
            return round(value / boq_value * 100, 1) if boq_value else None

        figures = {
            "reported": pct(sum(i.done_quantity * i.rate for i in items)),
            "workers_today": sum(today_logs.mapped("labour_total")),
            "delay_week": sum(week_logs.mapped("delay_hours")),
        }
        Measure, Bill, Finding = env["cm.measurement"], env["cm.bill"], env["cm.audit.finding"]
        if Measure.has_access("read"):
            figures["measured"] = pct(sum(m.quantity * m.boq_item_id.rate for m in Measure.search([*on_project, ("state", "=", "approved")])))
        if Bill.has_access("read"):
            certified = Bill.search([*on_project, ("state", "in", ("certified", "paid"))])
            figures["certified"] = pct(max(certified.mapped("cumulative_amount"), default=0.0))
            figures["unpaid"] = sum(Bill.search([*on_project, ("state", "in", ("submitted", "certified"))]).mapped("net_payable"))
        if Finding.has_access("read"):
            figures["findings"] = Finding.search_count([*on_project, ("state", "!=", "closed")])
        # Budget = budget rate x BOQ quantity (cm_ledger); cost = the project cost ledger. Same group as the over-budget alert.
        if "cm.cost.ledger" in env and user.has_group("cm_base.group_qs"):
            budget = sum(items.mapped("budget_amount"))
            if budget:
                cost = sum(env["cm.cost.ledger"].costs([("cm_project_id", "=", pid)]).values())
                figures["budget"] = {"pct": round(cost / budget * 100, 1), "cost": cost, "budget": budget,
                                     "unset": len(items.filtered(lambda i: not i.budget_rate))}

        schedule = []
        if "cm.activity" in env and env["cm.activity"].has_access("read"):
            acts = env["cm.activity"].search([*on_project, ("date_start", "!=", False)])
            for act in acts.filtered(lambda a: a.date_end >= today or a.actual_pct < 100)[:12]:
                schedule.append({"id": act.id, "name": act.name, "start": str(act.date_start), "start_bs": act.date_start_bs,
                                 "end": str(act.date_end), "end_bs": act.date_end_bs, "done": round(act.actual_pct),
                                 "planned": round(act.planned_pct), "critical": act.is_critical,
                                 # Behind plan = less done than planned by today. No tolerance is invented.
                                 "delayed": round(act.actual_pct) < round(act.planned_pct)})

        attention = self._cm_attention(on_project)
        attention += [a for a in self._cm_alerts() if _project(env[a["res_model"]].browse(a["res_id"])) == project]
        if not today_logs and today.weekday() != 5 and Log.has_access("create"):
            attention.append({"kind": "missing", "risk": "low", "title": _("No daily log yet today"), "meta": format_bs(today),
                              "action": _("Start it"), "res_model": "cm.site.log", "res_id": False})
        order = {"high": 0, "medium": 1, "low": 2}
        attention.sort(key=lambda a: order[a["risk"]])

        # Some project fields are for project users only; site roles get what they may read.
        head = {name: project[name] for name in ("stage_id", "partner_id", "date_start", "date", "cm_location_ids")
                if project._has_field_access(project._fields[name], "read")}
        start, end = head.get("date_start"), head.get("date")
        return {
            "id": pid, "name": project.display_name, "stage": head["stage_id"].name if head.get("stage_id") else "",
            "client": head["partner_id"].display_name if head.get("partner_id") else "",
            "locations": ", ".join(head["cm_location_ids"].mapped("name")) if "cm_location_ids" in head else "",
            "start": str(start) if start else "", "start_bs": format_bs(start), "end": str(end) if end else "", "end_bs": format_bs(end),
            "today": str(today), "week_start": str(week_start), "today_log_id": today_logs[:1].id or False,
            "can_log": Log.has_access("create"), "flow": self._cm_flow(pid), "boq_value": boq_value,
            "needs_boq": not items and env["cm.boq.import"].has_access("create"),
            "assignments": self._cm_assignments(pid),
            "equipment": self._cm_equipment(pid),
            "figures": figures, "schedule": schedule, "attention": attention, "currency": self._cm_currency(),
        }
