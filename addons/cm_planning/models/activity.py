from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

SATURDAY = 5  # weekly holiday, as in the dashboard and audit checks


def is_workday(day):
    return day.weekday() != SATURDAY


def next_workday(day):
    while not is_workday(day):
        day += timedelta(days=1)
    return day


def add_workdays(start, count):
    """The last of `count` working days beginning at `start` (a working day)."""
    day = start
    while count > 1:
        day = next_workday(day + timedelta(days=1))
        count -= 1
    return day


def workdays_between(first, last):
    """Working days from first to last, both included."""
    return sum(is_workday(first + timedelta(days=i)) for i in range((last - first).days + 1)) if last >= first else 0


class CmActivity(models.Model):
    """Schedule activity (M03-01). Dates come from the critical path method: finish-to-start links, Saturdays off."""

    _name = "cm.activity"
    _description = "Schedule Activity"
    _order = "project_id, date_start, id"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", index=True, ondelete="cascade", domain="[('project_id', '=', project_id)]")
    name = fields.Char(required=True, compute="_compute_defaults", store=True, readonly=False, precompute=True)
    planned_qty = fields.Float("Planned quantity", digits="Product Unit", compute="_compute_defaults", store=True, readonly=False, precompute=True)
    unit = fields.Char(related="boq_item_id.unit")
    duration = fields.Integer("Working days", required=True, default=1)
    not_before = fields.Date("Start no earlier than")
    predecessor_ids = fields.Many2many("cm.activity", "cm_activity_link", "activity_id", "predecessor_id", "After",
                                       domain="[('project_id', '=', project_id), ('id', '!=', id)]")
    date_start = fields.Date("Start", readonly=True, copy=False, index=True)
    date_end = fields.Date("Finish", readonly=True, copy=False, index=True)
    date_start_bs = bs_date_field("date_start", "date_start_bs", "Start (BS)")
    date_end_bs = bs_date_field("date_end", "date_end_bs", "Finish (BS)")
    slack = fields.Integer("Spare days", readonly=True, copy=False, help="Working days it can slip without moving the finish date.")
    is_critical = fields.Boolean("Critical", readonly=True, copy=False)
    actual_pct = fields.Float("Done %", compute="_compute_progress")
    planned_pct = fields.Float("Planned %", compute="_compute_progress")

    _duration_positive = models.Constraint("CHECK(duration > 0)", "An activity needs at least one working day.")
    _qty_positive = models.Constraint("CHECK(planned_qty >= 0)", "Planned quantity cannot be negative.")

    @api.depends("boq_item_id")
    def _compute_defaults(self):
        for act in self:
            act.name = act.name or (act.boq_item_id.name or "").split("\n")[0][:80]
            act.planned_qty = act.planned_qty or act.boq_item_id.quantity

    @api.constrains("predecessor_ids")
    def _check_links(self):
        if self._has_cycle("predecessor_ids"):
            raise ValidationError(_("These activities wait for each other in a circle."))
        if any(p.project_id != act.project_id for act in self for p in act.predecessor_ids):
            raise ValidationError(_("An activity can only wait for activities of the same project."))

    @api.depends("boq_item_id.done_quantity", "planned_qty", "date_start", "date_end")
    def _compute_progress(self):
        today = fields.Date.context_today(self)
        for act in self:
            total = sum(act.boq_item_id and self.search([("boq_item_id", "=", act.boq_item_id.id)]).mapped("planned_qty") or [0])
            act.actual_pct = min(act.boq_item_id.done_quantity / total * 100, 100) if total else 0.0
            done = workdays_between(act.date_start, min(today, act.date_end)) if act.date_start and today >= act.date_start else 0
            act.planned_pct = min(done / act.duration * 100, 100)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self._cm_schedule(records.project_id)
        return records

    def write(self, vals):
        result = super().write(vals)
        if {"duration", "not_before", "predecessor_ids", "project_id"} & set(vals):
            self._cm_schedule(self.project_id)
        return result

    def unlink(self):
        projects = self.project_id
        result = super().unlink()
        self._cm_schedule(projects)
        return result

    @api.model
    def _cm_schedule(self, projects):
        for project in projects:
            acts = self.search([("project_id", "=", project.id)])
            begin = project.date_start or min(acts.filtered("not_before").mapped("not_before"), default=None)
            if not begin:  # no start date is guessed
                super(CmActivity, acts).write({"date_start": False, "date_end": False, "slack": 0, "is_critical": False})
                continue
            order, seen = [], set()

            def visit(act):
                if act.id not in seen:
                    seen.add(act.id)
                    for p in act.predecessor_ids:
                        visit(p)
                    order.append(act)
            for act in acts:
                visit(act)
            start, end = {}, {}
            for act in order:
                earliest = max([begin, act.not_before or begin, *(end[p.id] + timedelta(days=1) for p in act.predecessor_ids)])
                start[act.id] = next_workday(earliest)
                end[act.id] = add_workdays(start[act.id], act.duration)
            finish = max(end.values(), default=begin)
            slack = {}
            for act in reversed(order):  # spare days = room before the earliest follower, plus that follower's own room
                followers = acts.filtered(lambda a, act=act: act in a.predecessor_ids)
                slack[act.id] = min(
                    (slack[f.id] + workdays_between(end[act.id] + timedelta(days=1), start[f.id] - timedelta(days=1)) for f in followers),
                    default=workdays_between(end[act.id] + timedelta(days=1), finish))
            for act in order:
                super(CmActivity, act).write({"date_start": start[act.id], "date_end": end[act.id], "slack": slack[act.id],
                                              "is_critical": slack[act.id] == 0})

    @api.model
    def _cm_planned(self, project, first, last):
        """[(boq item, day, quantity)] planned between two days, spread evenly over each activity's working days."""
        rows = {}
        for act in self.search([("project_id", "=", project.id), ("boq_item_id", "!=", False), ("planned_qty", ">", 0),
                                ("date_start", "<=", last), ("date_end", ">=", first)]):
            day = max(first, act.date_start)
            while day <= min(last, act.date_end):
                if is_workday(day):
                    key = (act.boq_item_id, day)
                    rows[key] = rows.get(key, 0.0) + act.planned_qty / act.duration
                day += timedelta(days=1)
        return [(item, day, qty) for (item, day), qty in rows.items()]

    @api.model
    def cm_gantt(self, project_id):
        """Rows for the schedule chart, read as the current user."""
        acts = self.search([("project_id", "=", int(project_id)), ("date_start", "!=", False)])
        return {"today": str(fields.Date.context_today(self)), "rows": [{
            "id": a.id, "name": a.name, "start": str(a.date_start), "end": str(a.date_end), "start_bs": a.date_start_bs, "end_bs": a.date_end_bs,
            "critical": a.is_critical, "slack": a.slack, "actual": round(a.actual_pct), "planned": round(a.planned_pct)} for a in acts]}


class ProjectProject(models.Model):
    _inherit = "project.project"

    cm_report_due = fields.Float("Daily report due", help="For example 18:00. Empty: no due time is shown.")

    def write(self, vals):
        result = super().write(vals)
        if "date_start" in vals:
            self.env["cm.activity"]._cm_schedule(self)
        return result

    def action_cm_schedule(self):
        self.ensure_one()
        return {"type": "ir.actions.client", "tag": "cm_planning.gantt", "name": _("Schedule: %s", self.name), "params": {"project_id": self.id}}
