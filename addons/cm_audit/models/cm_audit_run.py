import json
from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from odoo.addons.cm_base.bikram_sambat import bs_date_field

from .cm_audit_finding import CHECKS, RISK_RANK, RISKS, _ALWAYS_WRITABLE

SATURDAY = 5  # Nepal's weekly holiday: no daily log expected


class CmAuditRun(models.Model):
    _name = "cm.audit.run"
    _description = "Audit Run"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(default=lambda self: self.env._("New"), readonly=True, copy=False)
    date_from = fields.Date("From", required=True)
    date_to = fields.Date("To", required=True)
    date_from_bs = bs_date_field("date_from", "date_from_bs", "From (BS)")
    date_to_bs = bs_date_field("date_to", "date_to_bs", "To (BS)")
    project_ids = fields.Many2many("project.project", string="Projects",
                                   help="Leave empty to audit every project with site data.")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    state = fields.Selection([("draft", "Draft"), ("done", "Done")], default="draft", required=True,
                             readonly=True, copy=False, tracking=True)
    run_by_id = fields.Many2one("res.users", "Run by", readonly=True, copy=False)
    run_on = fields.Datetime("Run on", readonly=True, copy=False)
    finding_ids = fields.Many2many("cm.audit.finding", "cm_audit_finding_run_rel", "run_id", "finding_id",
                                   "Findings", readonly=True, copy=False)
    line_ids = fields.One2many("cm.audit.run.line", "run_id", "Results (frozen)", readonly=True, copy=False)
    trail_ok = fields.Boolean("Audit trail intact", readonly=True, copy=False)
    trail_checked = fields.Integer("Trail entries verified", readonly=True, copy=False)
    trail_last_hash = fields.Char("Trail fingerprint", readonly=True, copy=False)
    count_high = fields.Integer("High", compute="_compute_counts")
    count_medium = fields.Integer("Medium", compute="_compute_counts")
    count_low = fields.Integer("Low", compute="_compute_counts")

    _period = models.Constraint("CHECK(date_from <= date_to)", "The period must start before it ends.")

    @api.depends("line_ids.risk")
    def _compute_counts(self):
        for run in self:
            risks = run.line_ids.mapped("risk")
            run.count_high, run.count_medium, run.count_low = (risks.count(r) for r in ("high", "medium", "low"))

    def write(self, vals):
        if (not self.env.su and any(r.state == "done" for r in self)
                and any(not k.startswith(_ALWAYS_WRITABLE) for k in vals)):
            raise UserError(_("A finished audit run is a frozen record and cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(r.state == "done" for r in self):
            raise UserError(_("A finished audit run cannot be deleted."))

    def action_run(self):
        if not self.env.su and not self.env.user.has_group("cm_audit.group_auditor"):
            raise AccessError(_("Only auditors can run an audit."))
        for run in self:
            if run.state != "draft":
                raise UserError(_("This audit run has already been done."))
            run._execute()

    def _execute(self):
        self.ensure_one()
        integrity = self.env["cm.audit.log"]._cm_verify_chain()
        Finding = self.env["cm.audit.finding"]
        lines = []
        for result in self._cm_checks(integrity):
            numbers = {k: result[k] for k in ("name", "quantity", "amount", "detail")}
            finding = Finding.search([("fingerprint", "=", result["fingerprint"]), ("state", "!=", "closed")], limit=1)
            if finding:
                finding.write({**numbers, "run_ids": [(4, self.id)]})  # same issue: keep one finding, refresh numbers
            else:
                finding = Finding.create({**result, "company_id": self.company_id.id, "run_ids": [(4, self.id)]})
            lines.append({"finding_id": finding.id, **{k: result[k] for k in (
                "check_code", "risk", "name", "project_id", "evidence_name", "quantity", "amount", "detail")}})
        self.sudo().write({
            "state": "done", "run_by_id": self.env.uid, "run_on": fields.Datetime.now(),
            "name": self.env["ir.sequence"].sudo().next_by_code("cm.audit.run") or self.name,
            "line_ids": [(0, 0, vals) for vals in lines],
            "trail_ok": integrity["ok"], "trail_checked": integrity["checked"],
            "trail_last_hash": integrity.get("last_hash") or "",
        })

    # Checks ----------------------------------------------------------------
    def _cm_checks(self, integrity):
        """Yield one dict per issue. Reads with sudo so results do not depend on who runs the audit."""
        env = self.sudo().env
        date_from, date_to = self.date_from, self.date_to
        today = fields.Date.context_today(self)
        projects = self.project_ids.sudo() or (
            env["cm.site.log"].search([]).project_id | env["cm.boq.item"].search([]).project_id)
        pids = projects.ids
        currency = self.company_id.currency_id
        period = [("log_id.project_id", "in", pids), ("log_id.date", ">=", date_from), ("log_id.date", "<=", date_to),
                  ("log_id.state", "!=", "draft")]

        def issue(code, risk, name, record, project, fingerprint, quantity=0.0, amount=0.0, detail="", day=False):
            return {"check_code": code, "risk": risk, "name": name, "project_id": project.id if project else False,
                    "res_model": record._name if record else False, "res_id": record.id if record else False,
                    "evidence_name": record.display_name if record else False, "fingerprint": fingerprint,
                    "quantity": quantity, "amount": amount, "detail": detail, "detail_date": day}

        # 1. Approved work beyond the BOQ quantity: unbilled variation or wrong measurement.
        for item in env["cm.boq.item"].search([("project_id", "in", pids)]):
            excess = item.done_quantity - item.quantity
            if float_compare(excess, 0.0, precision_digits=6) > 0:
                yield issue("boq_overrun", "high", _("Work beyond BOQ quantity: %s", item.display_name), item,
                            item.project_id, f"boq_overrun:{item.id}", quantity=excess,
                            amount=currency.round(excess * item.rate),
                            detail=_("Approved work %(done)s %(unit)s against a BOQ quantity of %(qty)s %(unit)s. "
                                     "Raise a variation or correct the measurement.",
                                     done=item.done_quantity, qty=item.quantity, unit=item.unit))

        # 2. Working days with no log at all (from the project's first log, never in the future).
        logged = defaultdict(set)
        for row in env["cm.site.log"].search_read([("project_id", "in", pids)], ["project_id", "date"]):
            logged[row["project_id"][0]].add(row["date"])
        for project in projects:
            days = logged.get(project.id)
            if not days:
                continue
            day, end = max(date_from, min(days)), min(date_to, today)
            while day <= end:
                if day.weekday() != SATURDAY and day not in days:
                    yield issue("missing_log", "medium", _("No daily log for %(project)s on %(day)s",
                                                           project=project.display_name, day=day),
                                project, project, f"missing_log:{project.id}:{day}", day=day,
                                detail=_("No site log was recorded for this working day."))
                day += timedelta(days=1)

        # 3. Logs first submitted more than one day after the work date.
        for log in env["cm.site.log"].search([("project_id", "in", pids), ("date", ">=", date_from),
                                              ("date", "<=", date_to), ("submitted_on", "!=", False)]):
            days_late = (fields.Datetime.context_timestamp(self, log.submitted_on).date() - log.date).days
            if days_late > 1:
                yield issue("late_log", "low", _("Daily log submitted %(days)s days late: %(log)s",
                                                 days=days_late, log=log.display_name),
                            log, log.project_id, f"late_log:{log.id}", quantity=days_late, day=log.date,
                            detail=_("Work date %(day)s, first submitted %(when)s.", day=log.date, when=log.submitted_on))

        # 4. Approved logs reopened for editing (found in the tamper-evident trail).
        start = datetime.combine(date_from, time.min)
        stop = datetime.combine(date_to + timedelta(days=1), time.min)
        for entry in env["cm.audit.log"].search([("model", "=", "cm.site.log"), ("operation", "=", "write"),
                                                 ("logged_at", ">=", start), ("logged_at", "<", stop)]):
            if json.loads(entry.changes or "{}").get("state") != ["approved", "draft"]:
                continue
            log = env["cm.site.log"].browse(entry.res_id).exists()
            if log and log.project_id in projects:
                yield issue("reopened_log", "medium", _("Approved log reopened: %s", log.display_name), log,
                            log.project_id, f"reopened_log:{entry.id}", day=log.date,
                            detail=_("Reopened by %(user)s on %(when)s (audit trail #%(seq)s). Check what changed "
                                     "after approval.", user=entry.user_id.name, when=entry.logged_at, seq=entry.sequence))

        # 5-7. Equipment: fuel without hours, fuel above the equipment's limit, high idle time.
        idle_limit = float(env["ir.config_parameter"].get_param("cm_audit.idle_ratio", "0.3"))
        for line in env["cm.site.log.equipment"].search(period):
            log, eq = line.log_id, line.equipment_id
            label = f"{eq.name} · {log.display_name}"
            if line.fuel_litres > 0 and line.hours_worked <= 0:
                yield issue("fuel_no_hours", "high", _("Fuel with no working hours: %s", label), log, log.project_id,
                            f"fuel_no_hours:{line.id}", quantity=line.fuel_litres, day=log.date,
                            detail=_("%(fuel)s L issued while the equipment worked 0 hours.", fuel=line.fuel_litres))
            elif line.hours_worked > 0 and eq.cm_max_fuel_per_hour > 0:
                excess = line.fuel_litres - line.hours_worked * eq.cm_max_fuel_per_hour
                if float_compare(excess, 0.0, precision_digits=2) > 0:
                    yield issue("fuel_rate", "medium", _("Fuel use above limit: %s", label), log, log.project_id,
                                f"fuel_rate:{line.id}", quantity=excess, day=log.date,
                                detail=_("%(fuel)s L for %(hours)s h = %(rate).2f L/h; limit %(limit)s L/h.",
                                         fuel=line.fuel_litres, hours=line.hours_worked,
                                         rate=line.fuel_litres / line.hours_worked, limit=eq.cm_max_fuel_per_hour))
            total = line.hours_worked + line.idle_hours
            if total >= 1 and line.idle_hours / total > idle_limit:
                yield issue("idle_high", "low", _("High idle time: %s", label), log, log.project_id,
                            f"idle_high:{line.id}", quantity=line.idle_hours, day=log.date,
                            detail=_("Idle %(idle)s h of %(total)s h (%(pct)d%%).", idle=line.idle_hours,
                                     total=total, pct=round(line.idle_hours / total * 100)))

        # 8. Approved logs with work on photo-required items but no photos.
        for log in env["cm.site.log"].search([("project_id", "in", pids), ("date", ">=", date_from),
                                              ("date", "<=", date_to), ("state", "=", "approved")]):
            needs = log.work_ids.boq_item_id.filtered("photo_required")
            if needs and not log.photo_ids:
                yield issue("missing_photo", "medium", _("Approved without required photos: %s", log.display_name),
                            log, log.project_id, f"missing_photo:{log.id}", day=log.date,
                            detail=_("BOQ item(s) %s require photo evidence.", ", ".join(needs.mapped("code"))))

        # 9. The trail itself.
        if not integrity["ok"]:
            yield issue("trail_integrity", "high", _("Audit trail integrity broken at entry #%s", integrity["broken_at"]),
                        None, None, f"trail_integrity:{integrity['broken_at']}",
                        detail=_("Recomputed fingerprints do not match. The trail was changed outside the application."))


class CmAuditRunLine(models.Model):
    """What a run found, frozen at run time: later fixes never rewrite an old audit report."""

    _name = "cm.audit.run.line"
    _description = "Audit Run Result"
    _order = "risk_rank, id"

    run_id = fields.Many2one("cm.audit.run", required=True, index=True, ondelete="cascade")
    finding_id = fields.Many2one("cm.audit.finding", "Live finding", ondelete="set null")
    check_code = fields.Selection(CHECKS, "Check")
    risk = fields.Selection(RISKS)
    risk_rank = fields.Integer(compute="_compute_risk_rank", store=True)
    name = fields.Char("Finding")
    project_id = fields.Many2one("project.project")
    evidence_name = fields.Char("Evidence")
    quantity = fields.Float(digits="Product Unit")
    currency_id = fields.Many2one(related="run_id.company_id.currency_id")
    amount = fields.Monetary()
    detail = fields.Text()

    @api.depends("risk")
    def _compute_risk_rank(self):
        for line in self:
            line.risk_rank = RISK_RANK.get(line.risk, 9)
