import base64
import logging
import subprocess
import time

import cv2

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .. import boq_reader
from .cm_boq_item import find_uom

_logger = logging.getLogger(__name__)
REQUEST_SECONDS = 45  # a web request is stopped after 120 s; the cron reads what is left


class CmBoqImport(models.Model):
    """One uploaded contract BOQ (PDF, photo, Excel or CSV). Reviewed and corrected here, then saved to the project's BOQ."""

    _name = "cm.boq.import"
    _description = "BOQ Upload"
    _inherit = ["mail.thread"]
    _order = "id desc"
    _rec_name = "file_name"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="project_id.currency_id")
    file = fields.Binary("BOQ file", required=True, attachment=True)
    file_name = fields.Char()
    state = fields.Selection(
        [("draft", "New"), ("reading", "Reading"), ("review", "Review"), ("done", "In the BOQ"), ("failed", "Could not read")],
        default="draft", required=True, readonly=True, copy=False, tracking=True)
    page_count = fields.Integer("Pages", readonly=True)
    pages_read = fields.Integer(readonly=True)
    error = fields.Char(readonly=True)
    line_ids = fields.One2many("cm.boq.import.line", "import_id", "Items")
    total = fields.Monetary("Total of the items", compute="_compute_checks")
    problem_count = fields.Integer("Lines to check", compute="_compute_checks")
    message = fields.Text(compute="_compute_checks")
    # carried from one page to the next
    layout = fields.Json()
    printed_totals = fields.Json()
    section = fields.Char()
    section_code = fields.Char()

    @api.depends("line_ids.problem", "line_ids.quantity", "line_ids.rate", "line_ids.code", "printed_totals")
    def _compute_checks(self):
        for rec in self:
            rec.total = sum(line.quantity * line.rate for line in rec.line_ids)
            rec.problem_count = len(rec.line_ids.filtered("problem"))
            rec.message = "\n".join(rec._cm_document_problems())

    def _cm_document_problems(self):
        """What the lines cannot show: items the reader never saw."""
        self.ensure_one()
        problems, before = [], 0
        for line in self.line_ids:
            if (line.code or "").isdigit():
                here = int(line.code)
                if here > before + 1:
                    problems.append(_("Item %s is not in the file or was not read.", before + 1) if here == before + 2
                                    else _("Items %(first)s to %(last)s are not in the file or were not read.", first=before + 1, last=here - 1))
                before = here
        totals = [t["amount"] for t in self.printed_totals or []]
        if not totals:
            problems.append(_("No printed total was found to compare with."))
        elif not any(abs(t - self.total) <= 1 for t in totals):
            problems.append(_("The items do not add up to a total printed in the file: %s.",
                              ", ".join(f"{t['name']} {t['amount']:,.2f}" for t in self.printed_totals)))
        return problems

    # Reading -----------------------------------------------------------------
    def action_read(self):
        self.ensure_one()
        self.lock_for_update()
        if self.state not in ("draft", "failed"):
            raise UserError(_("This file has already been read."))
        data = self._cm_data()
        try:
            pages = boq_reader.page_count(data)
        except boq_reader.ReadError as e:
            raise UserError(str(e)) from e
        self.line_ids.unlink()
        self.write({"state": "reading", "page_count": pages, "pages_read": 0, "error": False,
                    "layout": False, "printed_totals": False, "section": False, "section_code": False})
        stop = time.monotonic() + REQUEST_SECONDS
        while self.state == "reading" and time.monotonic() < stop:
            self._cm_read_next(data)
        if self.state == "reading":
            self.env.ref("cm_boq.cron_read_boq").sudo()._trigger()
        return self._cm_next_action()

    def _cm_data(self):
        return base64.b64decode(self.with_context(bin_size=False).file)

    def _cm_next_action(self):
        if self.state == "done":
            return {
                "type": "ir.actions.act_window", "name": _("BOQ"), "res_model": "cm.boq.item", "view_mode": "list,form",
                "domain": [("project_id", "=", self.project_id.id)], "context": {"default_project_id": self.project_id.id}}
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id, "view_mode": "form", "views": [(False, "form")]}

    @api.model
    def _cm_cron_read(self):
        waiting = self.search([("state", "=", "reading")], order="id")
        for rec in waiting:
            data = rec._cm_data()
            while rec.state == "reading":
                rec.lock_for_update()
                rec.with_user(rec.create_uid)._cm_read_next(data)
                if not self.env["ir.cron"]._commit_progress(1, remaining=sum(r.page_count - r.pages_read for r in waiting if r.state == "reading")):
                    return
            rec.message_post(body=_("The BOQ file has been read."), partner_ids=rec.create_uid.partner_id.ids)

    def _cm_read_next(self, data):
        page = self.pages_read + 1
        try:
            rows, layout = boq_reader.read_page(data, page, self.layout or None)
        except boq_reader.ReadError as e:
            self.write({"state": "failed", "error": str(e)})
            return
        except (subprocess.SubprocessError, cv2.error):
            _logger.exception("BOQ upload %s, page %s", self.id, page)
            self.write({"state": "failed", "error": _("Page %s could not be read.", page)})
            return
        self._cm_add_rows(rows, page)
        self.write({"layout": layout or self.layout, "pages_read": page})
        if page == self.page_count:
            self._cm_finish()

    def _cm_add_rows(self, rows, page):
        codes = set(self.line_ids.mapped("code"))
        totals, values, before = self.printed_totals or [], [], len(self.line_ids)
        section, section_code = self.section, self.section_code
        for row in rows:
            if row["kind"] == "total":
                if row["amount"] is not None:
                    totals.append({"name": row["name"], "amount": row["amount"]})
                continue
            if row["kind"] == "heading":
                section, section_code = row["name"], row["code"]
                continue
            code, note = row["code"], row["problem"]
            if code and section_code and (code in codes or code.isalpha()):
                code = f"{section_code}.{code}"  # item "a" under heading 5, or numbers that start again in part B
            if code in codes:
                number = next(n for n in range(2, 10000) if f"{code} ({n})" not in codes)
                code, note = f"{code} ({number})", note or _("Item No. %s is used twice in the file", code)
            codes.add(code)
            words = [row["unit"], *row["unit"].split()]
            values.append({
                "import_id": self.id, "page": page, "sequence": before + len(values) + 1, "code": code, "section": section, "name": row["name"],
                "unit": next((w for w in words if find_uom(self.env, w)), row["unit"]),  # drop dirt read next to the unit
                "quantity": row["quantity"] or 0, "rate": row["rate"] or 0, "printed_amount": row["amount"] or 0, "note": note,
            })
        self.env["cm.boq.import.line"].create(values)
        self.write({"printed_totals": totals, "section": section, "section_code": section_code})

    def _cm_finish(self):
        if not self.line_ids:
            self.write({"state": "failed", "error": _(
                "No BOQ table was found. It needs a heading row with description, unit, quantity and rate, "
                "and in a PDF or photo the table needs ruled lines.")})
            return
        self.state = "review"  # a person always looks before anything reaches the BOQ

    def action_tick_all(self):
        self.ensure_one()
        self.line_ids.filtered("problem").checked = True

    # Into the BOQ --------------------------------------------------------------
    def action_load(self):
        """Create the BOQ and everything it needs that does not exist yet: units, cost codes, the first site."""
        self.ensure_one()
        self.lock_for_update()
        if self.state != "review":
            raise UserError(_("This file is not ready to load."))
        wrong = self.line_ids.filtered("problem")
        if wrong:
            raise UserError(_("Correct these lines, or tick Checked if they are right:\n%s",
                              "\n".join(f"{line.code or '?'}: {line.problem}" for line in wrong[:15])))
        project = self.project_id
        Item, Code = self.env["cm.boq.item"], self.env["cm.cost.code"]
        for unit in dict.fromkeys(line.unit.strip() for line in self.line_ids):
            if not find_uom(self.env, unit):
                self.env["uom.uom"].sudo().create({"name": unit})
        existing = set(Item.with_context(active_test=False).search([("project_id", "=", project.id)]).mapped("code"))
        new = self.line_ids.filtered(lambda line: line.code.strip() not in existing)
        cost_codes = {c.code: c for c in Code.with_context(active_test=False).search([("project_id", "=", project.id)])}
        missing = [line for line in new if line.code.strip() not in cost_codes]
        for code in Code.create([{"project_id": project.id, "code": line.code, "name": line.name[:80]} for line in missing]):
            cost_codes[code.code] = code
        Item.create([{
            "project_id": project.id, "sequence": 10 * index, "code": line.code, "section": line.section, "name": line.name,
            "unit": line.unit, "quantity": line.quantity, "rate": line.rate, "cost_code_id": cost_codes[line.code.strip()].id,
        } for index, line in enumerate(new, start=len(existing) + 1)])
        if not self.env["cm.location"].with_context(active_test=False).search_count([("project_id", "=", project.id)], limit=1):
            self.env["cm.location"].create({"project_id": project.id, "name": project.name})
        self.state = "done"
        self.message_post(body=_("%(new)s items added to the BOQ. %(old)s were already there and were not changed.",
                                 new=len(new), old=len(self.line_ids) - len(new)))
        return self._cm_next_action()


class CmBoqImportLine(models.Model):
    _name = "cm.boq.import.line"
    _description = "BOQ Upload Line"
    _order = "import_id, sequence, id"

    import_id = fields.Many2one("cm.boq.import", required=True, index=True, ondelete="cascade")
    currency_id = fields.Many2one(related="import_id.currency_id")
    sequence = fields.Integer(default=100000)  # an added line goes to the end; drag it into place
    page = fields.Integer(readonly=True)
    code = fields.Char("Item No.")
    section = fields.Char()
    name = fields.Text("Description")
    unit = fields.Char()
    quantity = fields.Float(digits="Product Unit")
    rate = fields.Monetary()
    amount = fields.Monetary(compute="_compute_amount")
    printed_amount = fields.Monetary("Amount in the file", readonly=True)
    note = fields.Char(readonly=True)
    checked = fields.Boolean(help="You compared this line with the file and it is right.")
    problem = fields.Text(compute="_compute_problem")

    _not_negative = models.Constraint("CHECK(quantity >= 0 AND rate >= 0)", "Quantity and rate cannot be negative.")

    @api.depends("quantity", "rate")
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.rate

    @api.depends("code", "name", "unit", "quantity", "rate", "printed_amount", "note", "checked", "page", "import_id.line_ids.code")
    def _compute_problem(self):
        for line in self:
            same = line.import_id.line_ids.filtered(lambda other: (other.code or "").strip() == (line.code or "").strip())
            if not all((line[f] or "").strip() for f in ("code", "name", "unit")):
                line.problem = _("Item No., description and unit are needed")
            elif len(same) > 1:
                line.problem = _("This Item No. is used twice")
            elif line.checked:
                line.problem = False
            else:
                problems = []
                if line.page and not boq_reader._agree(line.quantity, line.rate, line.printed_amount):  # an added line has no page
                    problems.append(_("Quantity x rate is not the amount in the file"))
                elif line.note:
                    problems.append(line.note)
                if not find_uom(self.env, line.unit):
                    problems.append(_("New unit %s: tick Checked to create it", line.unit))
                line.problem = ". ".join(problems)

    def write(self, vals):
        if any(line.import_id.state == "done" for line in self):
            raise UserError(_("This file is already in the BOQ. Change the BOQ item instead."))
        if {"code", "quantity", "rate"} & set(vals):
            vals = {**vals, "note": False}  # a person corrected it
        return super().write(vals)
