from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_base.bikram_sambat import fiscal_year, format_bs
from odoo.addons.cm_ledger.models.cost_line import COST_TYPES

REPORTS = {  # name: (title, default period, finance only)
    "daily": ("Daily: value earned and cost", "today", False), "weekly": ("Weekly: schedule and cost variance", "week", False),
    "monthly": ("Project profit and loss", "month", True), "items": ("Cost per unit of work", "all", False),
    "materials": ("Material needed and issued", "all", False), "machines": ("Machine use", "week", False),
    "cash": ("Cash forecast", "none", True), "trial": ("Trial balance", "year", True),
    "income": ("Income statement", "year", True), "balance": ("Balance sheet", "year", True),
    "cashflow": ("Cash flow statement", "year", True), "equity": ("Changes in equity", "year", True),
}


class CmFinanceReport(models.AbstractModel):
    """Every figure is read from posted records when the report opens. Nothing is stored or hardcoded (M13-05).

    A figure that cannot be worked out is None and shows as "Not available", never as zero (PRD §5).
    """

    _name = "cm.finance.report"
    _description = "Finance Reports"

    # Building blocks --------------------------------------------------------
    @api.model
    def _projects(self):
        return self.env["project.project"].search([("id", "in", self.env["cm.boq.item"].search([]).project_id.ids)], order="name")

    @api.model
    def _value(self, projects, first, last):
        """{project id: (earned value, planned value, items without a budget rate)}. Earned = approved quantity × budget rate."""
        result = {}
        work = self.env["cm.site.log.work"].search([("log_id.project_id", "in", projects.ids), ("log_id.state", "=", "approved"), ("log_id.date", ">=", first), ("log_id.date", "<=", last)])
        for project in projects:
            mine = work.filtered(lambda w: w.log_id.project_id == project)
            missing = mine.boq_item_id.filtered(lambda i: not i.budget_rate)
            planned = [(item, qty) for item, _day, qty in self.env["cm.activity"]._cm_planned(project, first, last)] if (last - first).days <= 400 else []
            result[project.id] = (sum(w.quantity * w.boq_item_id.budget_rate for w in mine), sum(qty * item.budget_rate for item, qty in planned), missing)
        return result

    @api.model
    def _cost(self, projects, first, last):
        rows = self.env["account.analytic.line"].sudo()._read_group(
            [("cm_cost_type", "!=", False), ("cm_project_id", "in", projects.ids), ("date", ">=", first), ("date", "<=", last)], ["cm_project_id", "cm_cost_type"], ["amount:sum"])
        result = {p.id: {} for p in projects}
        for project, kind, total in rows:
            result[project.id][kind] = -total
        return result

    @api.model
    def _cash_accounts(self):
        """Bank and cash, plus the "outstanding" accounts: Odoo Community leaves every registered payment there."""
        company = [("company_id", "=", self.env.company.id)]
        banks = self.env["account.journal"].sudo().search([("type", "in", ("bank", "cash")), *company]).default_account_id
        return banks.union(*[a for a, in self.env["account.payment"].sudo()._read_group(company, ["outstanding_account_id"])])

    @api.model
    def _cash_now(self, *domain):
        return sum(b for _a, _d, _c, b in self._accounts([("account_id", "in", self._cash_accounts().ids), *domain]))

    @api.model
    def _cash_events(self):
        """[(date, amount, kind)]: what should come in and go out, from open records."""
        Move, today, company = self.env["account.move"].sudo(), fields.Date.context_today(self), self.env.company
        base = [("company_id", "=", company.id), ("state", "=", "posted"), ("payment_state", "in", ("not_paid", "partial"))]
        events = [(m.invoice_date_due or m.invoice_date, m.amount_residual, "clients") for m in Move.search([*base, ("move_type", "=", "out_invoice")])]
        bills = self.env["cm.bill"].sudo().search([("company_id", "=", company.id), ("state", "in", ("submitted", "certified")), ("invoice_id", "=", False)])
        events += [(b.due_date or today, b.net_payable, "clients") for b in bills]
        events += [(m.invoice_date_due or m.invoice_date, -m.amount_residual, "suppliers") for m in Move.search([*base, ("move_type", "=", "in_invoice")])]
        events += [(p.date_to, -p.net, "wages") for p in self.env["cm.payroll"].sudo().search([("company_id", "=", company.id), ("state", "in", ("approved", "posted"))])]
        events += [(l.date, -l.total, "loans") for l in self.env["cm.loan.line"].sudo().search([("loan_id.company_id", "=", company.id), ("move_id", "=", False)])]
        return events

    # Screens ----------------------------------------------------------------
    @api.model
    def menu(self):
        return [{"name": name, "title": title, "period": period} for name, (title, period, _private) in REPORTS.items() if self._cm_may_open(name)]

    @api.model
    def _cm_may_open(self, name):
        user = self.env.user
        return (self.env.su or not REPORTS[name][2] or user.has_group("cm_ledger.group_accountant")
                or name == "monthly" and user.has_group("cm_base.group_pm"))  # one row per project, own projects only

    @api.model
    def run(self, name, date_from=None, date_to=None):
        if name not in REPORTS:
            raise UserError(_("Unknown report."))
        title, period, _private = REPORTS[name]
        if not self._cm_may_open(name):
            raise AccessError(_("Only finance and management can open this report."))
        today = fields.Date.context_today(self)
        year = fiscal_year(today)
        first, last = {"today": (today, today), "week": (today - timedelta(days=6), today), "month": (today.replace(day=1), today),
                       "year": (year[1] if year else today.replace(month=1, day=1), today), "all": (fields.Date.to_date("2000-01-01"), today), "none": (today, today)}[period]
        first, last = fields.Date.to_date(date_from) or first, fields.Date.to_date(date_to) or last
        columns, rows, note = getattr(self, f"_report_{name}")(first, last)
        money = self.env.company.currency_id
        total = {c["key"]: money.round(sum(r.get(c["key"]) or 0.0 for r in rows)) for c in columns if c.get("sum")} if rows else {}
        return {"name": name, "title": title, "period": period, "date_from": str(first), "date_to": str(last), "note": note, "columns": columns, "rows": rows, "total": total,
                "label": "" if period in ("all", "none") else f"{format_bs(first)} to {format_bs(last)} BS", "fiscal_year": year[0] if year else "", "currency": money.symbol,
                "updated": fields.Datetime.to_string(fields.Datetime.context_timestamp(self, fields.Datetime.now()))[:16]}

    @staticmethod
    def _col(key, label, kind="money", total=True):
        return {"key": key, "label": label, "type": kind, "sum": total and kind == "money"}

    def _missing_note(self, value):
        items = self.env["cm.boq.item"].union(*[v[2] for v in value.values()]) if value else self.env["cm.boq.item"]
        return _("No budget rate, so not counted as earned: %s.", ", ".join(items.mapped("code"))) if items else ""

    def _report_daily(self, first, last, weekly=False):
        projects, c = self._projects(), self._col
        value, cost = self._value(projects, first, last), self._cost(projects, first, last)
        rows = []
        for p in projects:
            earned, planned, missing = value[p.id]
            spent = sum(cost[p.id].values())
            if not (earned or planned or spent or missing):
                continue
            rows.append({"project": p.name, "planned": planned, "earned": earned, "cost": spent, "result": earned - spent, "schedule": earned - planned,
                         "progress": earned / planned * 100 if planned else None, "incomplete": bool(missing)})
        columns = [c("project", _("Project"), "text"), c("planned", _("Planned value")), c("earned", _("Earned value")), c("cost", _("Actual cost"))]
        columns += [c("schedule", _("Ahead or behind plan")), c("result", _("Earned minus cost"))] if weekly else [c("result", _("Earned minus cost")), c("progress", _("Of today's plan"), "pct")]
        return columns, rows, " ".join(filter(None, [_("A daily guide for the site, not the company's profit."), self._missing_note(value)]))

    def _report_weekly(self, first, last):
        return self._report_daily(first, last, weekly=True)

    def _report_monthly(self, first, last):
        projects, c = self._projects(), self._col
        cost, rows = self._cost(projects, first, last), []
        used = [k for k, _l in COST_TYPES if any(cost[p.id].get(k) for p in projects)]
        for p in projects:
            bills = self.env["cm.bill"].sudo().search([("project_id", "=", p.id), ("state", "in", ("certified", "paid")), ("certified_on", ">=", first), ("certified_on", "<", last + timedelta(days=1))])
            revenue, spent = sum(bills.mapped("gross_amount")), sum(cost[p.id].values())
            if revenue or spent:
                rows.append({"project": p.name, "revenue": revenue, **{k: cost[p.id].get(k, 0.0) for k in used}, "cost": spent, "profit": revenue - spent,
                             "margin": (revenue - spent) / revenue * 100 if revenue else None, "retention": p._cm_retention_held()})
        labels = dict(COST_TYPES)
        return [c("project", _("Project"), "text"), c("revenue", _("Certified work")), *[c(k, labels[k]) for k in used], c("cost", _("Total cost")), c("profit", _("Profit or loss")),
                c("margin", _("Margin"), "pct"), c("retention", _("Retention held by client"))], rows, _("Revenue is the gross value of certified RA bills, without VAT. Costs come from the cost ledger.")

    def _report_items(self, first, last):
        c, rows = self._col, []
        items = self.env["cm.boq.item"].search([])
        spent = {i.id: -t for i, t in self.env["account.analytic.line"].sudo()._read_group([("cm_cost_type", "!=", False), ("cm_boq_item_id", "in", items.ids)], ["cm_boq_item_id"], ["amount:sum"])}
        for i in items:
            cost, done = spent.get(i.id, 0.0), i.done_quantity
            if cost or done:
                left = i._cm_budget_left()
                rows.append({"project": i.project_id.name, "item": i.display_name, "unit": i.unit, "done": done, "cost": cost, "unit_cost": cost / done if done else None,
                             "budget_rate": i.budget_rate or None, "left": left})
        return [c("project", _("Project"), "text"), c("item", _("Work item"), "text"), c("done", _("Done"), "qty"), c("unit", _("Unit"), "text"), c("cost", _("Actual cost")),
                c("unit_cost", _("Cost per unit"), "rate", False), c("budget_rate", _("Budget rate"), "rate", False), c("left", _("Budget left"), "money", False)], rows, ""

    def _report_materials(self, first, last):
        c, rows = self._col, []
        for project in self._projects():
            self.env["cm.material.plan"]._cm_ensure(project)
            for plan in self.env["cm.material.plan"].search([("project_id", "=", project.id)]):
                needed = sum(r.uom_id._compute_quantity(r.boq_item_id.done_quantity * r.quantity, plan.uom_id) for r in self.env["cm.recipe.line"].search(
                    [("project_id", "=", project.id), ("product_id", "=", plan.product_id.id)]))
                if needed or plan.issued_qty or plan.purchased_qty:
                    rows.append({"project": project.name, "material": plan.product_id.display_name, "unit": plan.uom_id.name, "boq": plan.required_qty, "ordered": plan.purchased_qty,
                                 "needed": needed, "issued": plan.issued_qty, "waste": (plan.issued_qty - needed) / needed * 100 if needed and plan.issued_qty else None})
        return [c("project", _("Project"), "text"), c("material", _("Material"), "text"), c("unit", _("Unit"), "text"), c("boq", _("BOQ needs"), "qty"), c("ordered", _("Ordered"), "qty"),
                c("needed", _("Needed for work done"), "qty"), c("issued", _("Issued"), "qty"), c("waste", _("Issued above need"), "pct")], rows, _("Issued material that is still unused on site also shows as above need.")

    def _report_machines(self, first, last):
        c = self._col
        lines = self.env["cm.site.log.equipment"].search([("log_id.date", ">=", first), ("log_id.date", "<=", last), ("log_id.state", "=", "approved")])
        rows = []
        for machine, mine in lines.grouped("equipment_id").items():
            worked, idle = sum(mine.mapped("hours_worked")), sum(mine.mapped("idle_hours"))
            rows.append({"machine": machine.name, "worked": worked, "idle": idle, "fuel": sum(mine.mapped("fuel_litres")), "use": worked / (worked + idle) * 100 if worked + idle else None})
        return [c("machine", _("Machine"), "text"), c("worked", _("Hours worked"), "qty"), c("idle", _("Hours idle"), "qty"), c("fuel", _("Fuel (L)"), "qty"), c("use", _("Working share"), "pct")], rows, _("From approved daily reports.")

    def _report_cash(self, first, last, weeks=8):
        today, c = fields.Date.context_today(self), self._col
        events, balance = self._cash_events(), self._cash_now()
        rows, start = [], today
        for i in range(-1, weeks + 1):
            begin, end = (None, today - timedelta(days=1)) if i < 0 else (start + timedelta(weeks=i), start + timedelta(weeks=i, days=6))
            if i == weeks:
                end = None
            mine = [(a, k) for d, a, k in events if (begin is None or d >= begin) and (end is None or d <= end)]
            row = {k: sum(a for a, kind in mine if kind == k) for k in ("clients", "suppliers", "wages", "loans")}
            balance += sum(row.values())
            rows.append({"week": _("Overdue") if i < 0 else _("Later") if i == weeks else f"{begin:%d %b} – {end:%d %b}", **row, "balance": balance})
        return [c("week", _("Due"), "text"), c("clients", _("From clients")), c("suppliers", _("To suppliers")), c("wages", _("Wages")), c("loans", _("Loan instalments")),
                c("balance", _("Balance after"), "money", False)], rows, _("Starts from %s in bank and cash. Fuel counts under suppliers.", f"{self._cash_now():,.2f}")

    def _accounts(self, domain):
        return self.env["account.move.line"].sudo()._read_group([("parent_state", "=", "posted"), ("company_id", "=", self.env.company.id), *domain], ["account_id"], ["debit:sum", "credit:sum", "balance:sum"])

    def _report_trial(self, first, last):
        c = self._col
        rows = [{"code": a.code, "account": a.name, "debit": max(b, 0), "credit": max(-b, 0)} for a, _d, _c, b in sorted(self._accounts([("date", "<=", last)]), key=lambda r: r[0].code or "")
                if not self.env.company.currency_id.is_zero(b)]
        return [c("code", _("Code"), "text"), c("account", _("Account"), "text"), c("debit", _("Debit")), c("credit", _("Credit"))], rows, _("Balances up to the end date.")

    def _report_income(self, first, last):
        c, rows = self._col, []
        data = self._accounts([("date", ">=", first), ("date", "<=", last), ("account_id.internal_group", "in", ("income", "expense"))])
        for group, label in (("income", _("Income")), ("expense", _("Expense"))):
            rows += [{"group": label, "account": a.name, "amount": -b} for a, _d, _c, b in data if a.internal_group == group]
        return [c("group", "", "text"), c("account", _("Account"), "text"), c("amount", _("Amount"))], rows, _("The total is the profit for the period before closing entries. Have it checked by your auditor before statutory use.")

    def _report_balance(self, first, last):
        c, rows, result = self._col, [], 0.0
        for a, _d, _c, b in sorted(self._accounts([("date", "<=", last)]), key=lambda r: (r[0].internal_group or "", r[0].code or "")):
            if a.internal_group in ("income", "expense"):
                result += b
            else:
                rows.append({"group": dict(asset=_("Assets"), liability=_("Liabilities"), equity=_("Equity")).get(a.internal_group, _("Other")), "account": a.name, "amount": b})
        rows.append({"group": _("Equity"), "account": _("Result so far, not yet closed"), "amount": result})
        return [c("group", "", "text"), c("account", _("Account"), "text"), c("amount", _("Amount"))], rows, _("Liabilities and equity are shown as negative, so the total must be zero.")

    def _report_cashflow(self, first, last):
        """Direct method: what stands on the other side of every bank and cash entry."""
        c, cash = self._col, self._cash_accounts()
        moves = self.env["account.move.line"].sudo()._search([("account_id", "in", cash.ids), ("parent_state", "=", "posted"), ("date", ">=", first), ("date", "<=", last)])
        labels, rows = [_("Operating"), _("Investing"), _("Financing")], []
        for a, _d, _c, b in self._accounts([("move_id.line_ids", "in", moves), ("account_id", "not in", cash.ids)]):
            financing = a == self.env.company.cm_loan_account_id or a.account_type == "liability_non_current" or a.internal_group == "equity"
            kind = 2 if financing else 1 if a.account_type in ("asset_fixed", "asset_non_current") else 0
            if not self.env.company.currency_id.is_zero(b):
                rows.append({"order": (kind, a.code or ""), "group": labels[kind], "account": a.name, "amount": -b})
        rows.sort(key=lambda r: r.pop("order"))
        start, end = self._cash_now(("date", "<", first)), self._cash_now(("date", "<=", last))
        return [c("group", _("Activity"), "text"), c("account", _("Account"), "text"), c("amount", _("Money in or out"))], rows, _(
            "Bank and cash: %(start)s at the start, %(end)s at the end. Interest counts as operating.", start=f"{start:,.2f}", end=f"{end:,.2f}")

    def _report_equity(self, first, last):
        c = self._col
        opening, closing = ({a: -b for a, _d, _c, b in self._accounts([("account_id.internal_group", "in", ("equity", "income", "expense")), day])} for day in (("date", "<", first), ("date", "<=", last)))
        rows, result = [], [0.0, 0.0]
        for a in sorted({*opening, *closing}, key=lambda a: a.code or ""):
            pair = opening.get(a, 0.0), closing.get(a, 0.0)
            if a.internal_group == "equity":
                rows.append({"account": a.name, "opening": pair[0], "change": pair[1] - pair[0], "closing": pair[1]})
            else:
                result = [x + y for x, y in zip(result, pair)]
        rows.append({"account": _("Result not yet closed"), "opening": result[0], "change": result[1] - result[0], "closing": result[1]})
        return [c("account", "", "text"), c("opening", _("At the start")), c("change", _("Change")), c("closing", _("At the end"))], rows, _("The change in the last row is the profit or loss for the period.")
