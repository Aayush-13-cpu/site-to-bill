from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_base.bikram_sambat import format_bs

from .activity import workdays_between


class CmBoqItem(models.Model):
    """BOQ tree screen: items under their section, with planned dates kept on the item's schedule activity."""

    _inherit = "cm.boq.item"

    def _cm_plan_row(self, acts, can_plan):
        self.ensure_one()
        starts, ends = [d for d in acts.mapped("date_start") if d], [d for d in acts.mapped("date_end") if d]
        start, end = min(starts, default=None), max(ends, default=None)
        return {
            "id": self.id, "code": self.code, "name": self.name, "unit": self.unit, "quantity": self.quantity,
            "rate": self.rate, "amount": self.amount, "activities": len(acts),
            "start": str(start) if start else "", "end": str(end) if end else "",
            "start_bs": format_bs(start), "end_bs": format_bs(end),
            "not_before": str(acts.not_before) if len(acts) == 1 and acts.not_before else "",
            # Several activities: their span is shown, dates are changed in the schedule.
            "editable": can_plan and len(acts) <= 1,
        }

    @api.model
    def cm_boq_tree(self, project_id):
        """Sections (in BOQ order) with their items and subtotals, read as the current user."""
        project = self.env["project.project"].browse(int(project_id))
        project.check_access("read")
        items = self.search([("project_id", "=", project.id)])
        Act = self.env["cm.activity"]
        acts = Act.search([("boq_item_id", "in", items.ids)]) if Act.has_access("read") else Act
        can_plan = Act.has_access("create") and Act.has_access("write")
        by_item, sections = {}, {}
        for act in acts:
            by_item[act.boq_item_id.id] = by_item.get(act.boq_item_id.id, Act) | act
        for item in items:
            group = sections.setdefault(item.section or "", {"name": item.section or "", "amount": 0.0, "items": []})
            group["amount"] += item.amount
            group["items"].append(item._cm_plan_row(by_item.get(item.id, Act), can_plan))
        start = project.date_start if project._has_field_access(project._fields["date_start"], "read") else None
        return {
            "id": project.id, "name": project.display_name, "can_plan": can_plan, "total": sum(items.mapped("amount")),
            "project_start": str(start) if start else "", "sections": list(sections.values()),
            "currency": {"symbol": project.currency_id.symbol, "position": project.currency_id.position},
        }

    @api.model
    def cm_plan_dates(self, item_id, start, end=None):
        """Plan one item from `start` to `end` (AD, 'YYYY-MM-DD'), as the current user: no sudo, so access rules apply.

        The item's single activity starts no earlier than `start` and lasts the working days up to `end`. The schedule
        may still move it (project start, activities it waits for). Returns the item's row as saved."""
        item = self.browse(int(item_id))
        item.check_access("read")
        start, end = fields.Date.to_date(start), fields.Date.to_date(end)
        if not start:
            raise UserError(_("Enter the planned start date."))
        if end and end < start:
            raise UserError(_("The finish date cannot be before the start date."))
        Act = self.env["cm.activity"]
        acts = Act.search([("boq_item_id", "=", item.id)])
        if len(acts) > 1:
            raise UserError(_("%s has several schedule activities. Change their dates in the schedule.", item.display_name))
        vals = {"not_before": start}
        if end:
            vals["duration"] = max(workdays_between(start, end), 1)  # start and end on the weekly holiday: one day
        if acts:
            acts.write(vals)
        else:
            acts = Act.create({"project_id": item.project_id.id, "boq_item_id": item.id, **vals})
        return item._cm_plan_row(acts, True)
