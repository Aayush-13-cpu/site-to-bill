from odoo import _, api, models
from odoo.tools import float_compare


def _has_path(Model, path):
    """True when a dotted field path (e.g. line_ids.cm_project_id) exists, so a check of a missing module is skipped."""
    for name in path.split("."):
        field = Model._fields.get(name)
        if not field:
            return False
        Model = Model.env[field.comodel_name] if field.relational else Model
    return True


class CmDashboard(models.AbstractModel):
    _inherit = "cm.dashboard"

    @api.model
    def _cm_closeout_checks(self, pid):
        """[(key, label, model, records of the project, still open, what 'open' means)]. Domains only: no thresholds.

        Each check is the plain state of existing records; nothing here approves or closes anything."""
        on = [("project_id", "=", pid)]
        vendor = [("move_type", "in", ("in_invoice", "in_refund")), ("state", "=", "posted"), ("line_ids.cm_project_id", "=", pid)]
        return [
            ("measurements", _("Measurement book billed"), "cm.measurement", on, [("bill_id", "=", False)],
             _("%(open)s of %(total)s measurements not yet in a bill (draft or approved)")),
            ("extra_items", _("Extra items approved"), "cm.boq.item", [*on, ("is_extra", "=", True)], [("cm_variation_approved", "=", False)],
             _("%(open)s of %(total)s extra items without an approved variation")),
            ("bills", _("RA / IPC bills paid"), "cm.bill", on, [("state", "!=", "paid")],
             _("%(open)s of %(total)s bills not paid yet (draft, submitted or certified)")),
            ("vendor_bills", _("Supplier bills paid"), "account.move", vendor, [("payment_state", "not in", ("paid", "in_payment", "reversed"))],
             _("%(open)s of %(total)s posted supplier bills not paid")),
            ("subcontracts", _("Subcontracts closed"), "cm.subcontract", on, [("state", "!=", "closed")],
             _("%(open)s of %(total)s work orders not closed")),
            ("expenses", _("Site expenses settled"), "cm.site.expense", on, [("state", "in", ("draft", "submitted"))],
             _("%(open)s of %(total)s expenses still draft or with finance")),
            ("logs", _("Daily logs approved"), "cm.site.log", on, [("state", "!=", "approved")],
             _("%(open)s of %(total)s daily logs not approved")),
            ("quality", _("Quality tests passed"), "cm.quality.test", on, ["|", ("state", "=", "draft"), ("result", "!=", "pass")],
             _("%(open)s of %(total)s tests unconfirmed, pending or failed")),
            ("incidents", _("Safety incidents closed"), "cm.safety.incident", on, [("status", "=", "open")],
             _("%(open)s of %(total)s incidents open")),
            ("checklists", _("Safety checklists completed"), "cm.safety.checklist", on, [("state", "=", "draft")],
             _("%(open)s of %(total)s checklists not completed")),
            ("findings", _("Audit findings closed"), "cm.audit.finding", on, [("state", "!=", "closed")],
             _("%(open)s of %(total)s findings not closed")),
            ("revisions", _("Revision requests decided"), "cm.revision", on, [("state", "=", "draft")],
             _("%(open)s of %(total)s revision requests waiting")),
            ("milestones", _("Milestones reached"), "project.milestone", on, [("is_reached", "=", False)],
             _("%(open)s of %(total)s milestones not reached")),
        ]

    @api.model
    def _cm_closeout_base(self, key, label, model, domain):
        """Row for `model`, or a finished 'missing' / 'denied' / 'empty' row. Returns (row, total)."""
        row = {"key": key, "label": label, "model": model, "domain": domain, "open": 0, "total": 0}
        paths = {term[0] for term in domain if isinstance(term, tuple)}
        if model not in self.env or not all(_has_path(self.env[model], p) for p in paths):
            return {**row, "status": "missing", "detail": _("The module for this check is not installed.")}, 0
        if not self.env[model].has_access("read"):
            return {**row, "status": "denied", "detail": _("You cannot see these records.")}, 0
        total = self.env[model].search_count(domain)
        if not total:
            return {**row, "status": "empty", "detail": _("No records on this project that you can see.")}, 0
        return {**row, "total": total}, total

    @api.model
    def _cm_closeout_row(self, key, label, model, domain, open_domain, detail):
        row, total = self._cm_closeout_base(key, label, model, domain)
        if not total:
            return row
        opened = self.env[model].search_count([*domain, *open_domain])
        return {**row, "open": opened, "domain": [*domain, *open_domain] if opened else domain,
                "status": "review" if opened else "ready", "detail": detail % {"open": opened, "total": total}}

    @api.model
    def get_closeout(self, project_id):
        """Read-only closeout checklist of one project, as the current user. Each line: ready, review, empty, missing
        (module not installed) or denied (no access). A line only reports what the records say; it decides nothing."""
        project = self.env["project.project"].browse(int(project_id))
        project.check_access("read")
        pid = project.id
        rows = [self._cm_closeout_row(*check) for check in self._cm_closeout_checks(pid)]

        # Schedule progress is computed, not stored, so it is filtered here: done below 100% is open.
        sched, total = self._cm_closeout_base("schedule", _("Schedule activities done"), "cm.activity", [("project_id", "=", pid)])
        if total:
            todo = self.env["cm.activity"].search(sched["domain"]).filtered(
                lambda a: float_compare(a.actual_pct, 100, precision_digits=2) < 0)
            sched.update(open=len(todo), status="review" if todo else "ready",
                         detail=_("%(open)s of %(total)s activities below 100%% done", open=len(todo), total=total))
            if todo:
                sched["domain"] = [("id", "in", todo.ids)]
        rows.insert(next(i for i, r in enumerate(rows) if r["key"] == "milestones"), sched)

        # Documents: there is no handover category, so only a person can say the set is complete.
        docs, total = self._cm_closeout_base("documents", _("Handover documents"), "cm.document",
                                             [("project_id", "=", pid), ("is_latest", "=", True)])
        if total:
            docs.update(status="review", detail=_("%s documents on file. There is no handover category: check the set by hand.", total))
        rows.append(docs)
        return {"id": pid, "name": project.display_name, "rows": rows}
