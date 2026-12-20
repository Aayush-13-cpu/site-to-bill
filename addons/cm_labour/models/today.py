"""Today screen: one project's day, built from its daily site log. Read and written as the user, so record rules,
roles and the log's lock apply exactly as in the log form."""
from odoo import api, fields, models

from odoo.addons.cm_base.bikram_sambat import format_bs


def _label(record, name):
    return dict(record._fields[name]._description_selection(record.env)).get(record[name], "")


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    @api.model
    def _cm_day(self, project_id, day, create=False):
        project = self.env["project.project"].browse(int(project_id))
        project.check_access("read")
        day = fields.Date.to_date(day) or fields.Date.context_today(self)
        log = self.search([("project_id", "=", project.id), ("date", "=", day)], limit=1)
        if not log and create:
            log = self.create({"project_id": project.id, "date": day})
        return project, day, log

    @api.model
    def cm_today(self, project_id, day=None):
        project, day, log = self._cm_day(project_id, day)
        lines = log.labour_ids
        by_worker = {line.employee_id.id: line for line in lines if line.employee_id}
        # hr.employee.public: names any internal user may read, no HR rights needed
        Public = self.env["hr.employee.public"]
        workers = Public.search([], order="name") | Public.with_context(active_test=False).search([("id", "in", list(by_worker))])
        rows = []
        for worker in workers.sorted("name"):
            line = by_worker.get(worker.id)
            rows.append({"employee_id": worker.id, "name": worker.name, "line_id": line.id if line else False,
                         "present": bool(line), "trade": _label(line, "trade") if line else "",
                         "ot_hours": line.ot_hours if line else 0.0, "note": (line.note or "") if line else ""})
        gangs = [{"id": line.id, "name": line.gang or _label(line, "trade"), "trade": _label(line, "trade"),
                  "headcount": line.headcount, "ot_hours": line.ot_hours, "note": line.note or ""}
                 for line in lines if not line.employee_id]
        draft = not log or log.state == "draft"
        return {
            "project": {"id": project.id, "name": project.name},
            "day": fields.Date.to_string(day), "day_bs": format_bs(day),
            "today": fields.Date.to_string(fields.Date.context_today(self)),
            "log_id": log.id, "state": log.state or "draft", "state_label": _label(log, "state") if log else "",
            "can_edit": draft and self.has_access("write"),
            "can_submit": bool(log) and log.state == "draft" and self.env.user.has_group("cm_base.group_site_engineer"),
            "figures": {"present": log.labour_total, "absent": sum(not r["present"] for r in rows),
                        "work": len(log.work_ids), "materials": len(log.material_ids)},
            "workers": rows, "gangs": gangs,
            "materials": [{"id": m.id, "name": m.product_id.display_name, "quantity": m.quantity, "unit": m.uom_id.name or "",
                           "note": m.note or ""} for m in log.material_ids],
            "work": [{"id": w.id, "item": f"{w.boq_item_id.code} {w.boq_item_id.name}", "location": w.location_id.complete_name,
                      "quantity": w.quantity, "unit": w.unit or "", "note": w.note or ""} for w in log.work_ids],
            "equipment": [{"id": e.id, "name": e.equipment_id.display_name, "hours": e.hours_worked, "idle": e.idle_hours,
                           "fuel": e.fuel_litres} for e in log.equipment_ids],
            "delays": [{"id": d.id, "cause": _label(d, "cause"), "hours": d.hours, "note": d.note or ""} for d in log.delay_ids],
            "photos": len(log.photo_ids),
            "remarks": log.remarks or "",
        }

    @api.model
    def cm_today_mark(self, project_id, day, employee_ids, present):
        """Mark workers present (one attendance line each) or absent (no line). The log's own lock decides."""
        _project, _day, log = self._cm_day(project_id, day, create=present)
        ids = set(self.env["hr.employee.public"].search([("id", "in", [int(i) for i in employee_ids])]).ids)
        have = set(log.labour_ids.employee_id.ids)
        if present:
            new = sorted(ids - have)
            # trade only, the same read the phone's worker list makes (cm_planning sync)
            trades = {e.id: e.cm_trade for e in self.env["hr.employee"].sudo().browse(new)}
            self.env["cm.site.log.labour"].create([
                {"log_id": log.id, "employee_id": e, **({"trade": trades[e]} if trades[e] else {})} for e in new])
        else:
            log.labour_ids.filtered(lambda line: line.employee_id.id in ids).unlink()
        return True
