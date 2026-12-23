import base64
import re
from datetime import datetime

import pytz
from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.service.model import get_public_method
from odoo.tools import html2plaintext
from odoo.tools.safe_eval import safe_eval, time as safe_time

# The features /site offers besides its own offline screens: (heading, office menus). A user gets those their role may
# open, exactly as in the office. The dashboard, settings and Odoo's own apps are left out on purpose.
FEATURES = (
    ("Daily work", ("cm_dpr.menu_cm_site_log", "cm_labour.menu_cm_attendance", "cm_dpr.menu_cm_delay_register", "cm_dpr.menu_cm_eot_pack",
                    "cm_dashboard.menu_cm_revisions", "cm_planning.menu_cm_schedule", "cm_dpr.menu_cm_site_assignment", "cm_base.menu_cm_locations")),
    ("BOQ and billing", ("cm_boq.menu_cm_boq_import", "cm_boq.menu_cm_boq", "cm_boq.menu_cm_cost_code", "cm_billing.menu_cm_measurement", "cm_billing.menu_cm_bill")),
    ("Contracts", ("cm_tender.menu_cm_tender", "cm_tender.menu_cm_estimate", "cm_tender.menu_cm_contract", "cm_tender.menu_cm_guarantee",
                   "cm_tender.menu_cm_variation", "cm_tender.menu_cm_claim", "cm_finance.menu_cm_subcontract")),
    ("Purchasing", ("cm_procurement.menu_cm_requisition", "cm_procurement.menu_cm_orders", "cm_procurement.menu_cm_material_plan", "cm_procurement.menu_cm_vendors")),
    ("Finance", ("cm_finance.menu_cm_reports", "cm_procurement.menu_cm_vendor_bills", "cm_finance.menu_cm_expense", "cm_finance.menu_cm_loan",
                 "cm_finance.menu_cm_retention", "cm_ledger.menu_cm_cost_ledger", "cm_finance.menu_cm_entries")),
    ("Labour and payroll", ("cm_labour.menu_cm_workers", "cm_labour.menu_cm_wage_rates", "cm_labour.menu_cm_wage_entries", "cm_labour.menu_cm_payroll", "cm_labour.menu_cm_payroll_rules")),
    ("Crusher", ("cm_crusher.menu_crusher_list", "cm_crusher.menu_crusher_batches", "cm_crusher.menu_crusher_dispatches", "cm_crusher.menu_crusher_stock")),
    ("Equipment", ("cm_equipment.menu_cm_machines", "cm_equipment.menu_cm_rentals", "cm_equipment.menu_cm_transport_trips")),
    ("Quality and documents", ("cm_quality.menu_quality_tests", "cm_quality.menu_safety_checklists", "cm_quality.menu_safety_incidents",
                               "cm_quality.menu_compliance_permits", "cm_documents.menu_cm_document_root")),
    ("Audit", ("cm_audit.menu_cm_audit_findings", "cm_audit.menu_cm_audit_runs", "cm_audit.menu_cm_audit_trail")),
)
SITE_ONLY = ("Daily work", "Quality and documents")
# Menus that run code before opening their list.
REAL_ACTION = {"cm_procurement.menu_cm_material_plan": "cm_procurement.cm_material_plan_action"}
# Odoo's own forms carry far more than a phone needs: only these fields and buttons are shown.
SHORT = {
    "purchase.order": ("partner_id cm_project_id cm_requisition_id date_order date_planned cm_quote_count cm_price_warning cm_chosen cm_choice_reason amount_untaxed amount_tax amount_total state "
                       "order_line product_id name product_qty product_uom_id price_unit tax_ids cm_boq_item_id cm_cost_type cm_last_price qty_received qty_invoiced price_subtotal",
                       "button_confirm button_approve action_choose action_reject action_create_invoice button_cancel button_draft"),
    "account.move": ("partner_id ref invoice_date invoice_date_due date journal_id cm_subcontract_id cm_match_state cm_match_note cm_pay_approved_by_id amount_untaxed amount_tax amount_total amount_residual payment_state state "
                     "invoice_line_ids product_id name quantity price_unit tax_ids cm_project_id cm_boq_item_id cm_cost_code_id cm_cost_type price_subtotal line_ids account_id debit credit",
                     "action_post action_cm_approve_payment action_register_payment button_draft button_cancel"),
    "account.payment.register": ("journal_id payment_method_line_id amount payment_date communication", "action_create_payments"),
    "res.partner": ("name vat phone email street city supplier_rank", ""),
    "hr.employee": ("name cm_trade cm_ssf_no cm_pan_no work_phone department_id active", ""),
    "maintenance.equipment": ("name ownership_type owner_id vendor_id rental_rate rental_basis hourly_cost site_id operator_id idle_alert_pct cm_max_fuel_per_hour maintenance_due_hours "
                              "running_hours_total maintenance_hours_remaining serial_no category_id rental_ids basis rate start_date end_date min_guaranteed_hours wet_hire state note", ""),
}
TOTALS = {"purchase.order": ("amount_untaxed", "amount_tax", "amount_total"), "account.move": ("amount_untaxed", "amount_tax", "amount_total", "amount_residual")}
ASK_REVISION = "cm_ask_revision"
LIMIT = 40
MAX_LINES = 500
NOT_SHOWN = ("message_", "activity_", "website_message", "rating_")
TEXT_TYPES = ("char", "text", "html")


class CmDesk(models.AbstractModel):
    """The office screens of each role, as plain data for the phone app.

    Nothing here grants a right: fields and buttons come from the view Odoo builds for this user, and every read and write
    runs as the user, so access rights, record rules and the models' own checks decide. A `ref` says which screen:
    {model, id, view, context, domain, title}.
    """

    _name = "cm.desk"
    _description = "Work Screens in the Phone App"

    # Menu -------------------------------------------------------------------
    @api.model
    def menu(self):
        Menu, out = self.env["ir.ui.menu"], []
        visible, user = Menu._visible_menu_ids(), self.env.user
        # Quality and documents sit under Odoo's Project app, which site roles do not have: their own rights decide instead.
        project_app = self.env.ref("project.menu_main_pm").id
        # Finance, purchasing, audit and the crusher also hold the lowest site role, but the daily site work is not theirs.
        site = user.has_group("cm_base.group_site_engineer") or not any(user.has_group(g) for g in user._cm_office_groups())
        for heading, xmlids in FEATURES:
            if heading in SITE_ONLY and not site:
                continue
            items = []
            for xmlid in xmlids:
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                chain = menu and menu.sudo()
                while chain and chain.id in visible and chain.id != project_app:
                    chain = chain.parent_id
                if chain and chain.id == project_app and menu.sudo().action.res_model in self.env:
                    chain = not self.env[menu.sudo().action.res_model].has_access("create") and chain
                if not menu or chain:
                    continue
                action = self.env.ref(REAL_ACTION[xmlid]).sudo() if xmlid in REAL_ACTION else menu.sudo().action
                if action._name == "ir.actions.client":
                    items.append({"title": menu.name, "report": True})
                elif action._name == "ir.actions.act_window" and action.res_model in self.env and self.env[action.res_model].has_access("read"):
                    items.append({"title": menu.name, "ref": self._ref_of(action._get_action_dict())})
            if items:
                out.append({"title": heading, "items": items})
        return out

    @api.model
    def opens_first(self):
        """Do the work pages come first after login? Yes for office work and quantity surveyors; site roles, managers and crushers have their own home."""
        user = self.env.user
        if user.has_group("cm_base.group_management"):
            return True
        if user.has_group("cm_base.group_pm") or user.has_group("cm_base.group_crusher"):
            return False
        return user.has_group("cm_base.group_qs") or any(user.has_group(g) for g in user._cm_office_groups())

    @api.model
    def _ref_of(self, action):
        """The screen an Odoo action opens; None when it opens nothing (a closed dialog, a page only the office has)."""
        if not isinstance(action, dict) or action.get("type") != "ir.actions.act_window":
            return None
        names = {"uid": self.env.uid, "active_id": False, "active_ids": [], "time": safe_time, "context_today": lambda: fields.Date.context_today(self)}
        read = lambda value, empty: safe_eval(value, dict(names)) if isinstance(value, str) and value.strip() else (value or empty)
        views = {kind: vid for vid, kind in action.get("views") or []}
        form = action.get("res_id") or action.get("target") == "new" or not {"list", "kanban"} & set((action.get("view_mode") or "").split(","))
        return {"model": action["res_model"], "id": action.get("res_id") or False, "kind": "form" if form else "list", "dialog": action.get("target") == "new",
                "list": views.get("list") or False, "view": self._form_view(action, views, form),
                "domain": [list(t) if isinstance(t, tuple) else t for t in read(action.get("domain"), [])],
                "context": {k: v for k, v in read(action.get("context"), {}).items() if not k.startswith("search_default_")}, "title": action.get("name") or ""}

    @staticmethod
    def _form_view(action, views, form):
        """The form's view id. "list": the office edits this one in its table, so the table's fields and buttons are the form."""
        if views.get("form"):
            return views["form"]
        if form:
            view = action.get("view_id")
            return (view[0] if isinstance(view, (list, tuple)) else view) or False
        return False if "form" in (action.get("view_mode") or "") else "list"

    def _open(self, ref):
        if not isinstance(ref, dict) or ref.get("model") not in self.env:
            raise UserError(_("This page is not available."))
        context = ref.get("context") if isinstance(ref.get("context"), dict) else {}
        Model = self.env[ref["model"]].with_context(**{k: v for k, v in context.items() if k not in ("uid", "su", "lang", "tz")})
        Model.check_access("read")
        record = Model.browse(int(ref["id"])).exists() if ref.get("id") else Model
        if ref.get("id"):
            if not record:
                raise UserError(_("This was deleted in the meantime."))
            record.check_access("read")
        return Model, record

    # Views ------------------------------------------------------------------
    def _arch(self, Model, kind, view):
        if view == "list":
            kind, view = "list", False
        return etree.fromstring(Model.get_view(int(view) if view else False, kind)["arch"])

    @staticmethod
    def _test(expression, names, default=False):
        if not expression:
            return default
        if expression in ("1", "True", "true"):
            return True
        if expression in ("0", "False", "false"):
            return False
        return bool(safe_eval(expression, dict(names)))

    @staticmethod
    def _wanted(Model, arch):
        """The fields that the view's conditions mention: reading others could ask for rights this user does not need."""
        text = " ".join(v for n in arch.iter() if isinstance(n.tag, str) for k, v in n.attrib.items() if k in ("invisible", "column_invisible", "readonly", "required", "domain", "context"))
        return CmDesk._mentioned(Model, text)

    @staticmethod
    def _mentioned(Model, text):
        return [name for name in dict.fromkeys(re.findall(r"[A-Za-z_]\w*", text)) if name in Model._fields and name != "id"]

    def _names(self, record, wanted, parent=None):
        """What a view's invisible/readonly/required expressions may use, in the form Odoo's client gives them."""
        out = {"uid": self.env.uid, "context": dict(record.env.context), "id": record._origin.id or False, "active_id": record._origin.id or False,
               "today": str(fields.Date.context_today(self)), "current_date": str(fields.Date.context_today(self)), "parent": parent}
        for name in wanted:
            field, value = record._fields[name], record[name]
            if field.type == "many2one":
                value = value._origin.id or value.id or False
            elif field.type in ("one2many", "many2many"):
                value = [r._origin.id or 0 for r in value]
            elif field.type in ("date", "datetime"):
                value = fields.Date.to_string(value) if field.type == "date" else fields.Datetime.to_string(value)
            elif field.type == "binary":
                value = bool(value)
            out[name] = value
        return out

    def _nodes(self, Model, arch):
        """The view's fields and buttons in reading order, with their heading and every condition that can hide them."""
        short = SHORT.get(Model._name)
        allowed = short and [set(part.split()) for part in short]
        found = []

        def walk(node, heading, hidden):
            for child in node:
                if not isinstance(child.tag, str) or child.tag in ("chatter", "templates", "searchpanel", "control"):
                    continue
                here = [*hidden, *(child.get(k) for k in ("invisible", "column_invisible") if child.get(k))]
                if child.tag == "field":
                    name = child.get("name")
                    if name in Model._fields and not name.startswith(NOT_SHOWN) and (not allowed or name in allowed[0]):
                        found.append(("field", child, heading, here))
                elif child.tag == "button":
                    if child.get("type") == "object" and (not allowed or child.get("name") in allowed[1]):
                        found.append(("button", child, heading, here))
                    if child.get("class") and "oe_stat_button" in child.get("class"):
                        continue
                    walk(child, heading, here)
                else:
                    title = child.get("string") if child.tag in ("page", "group") else None
                    walk(child, title or heading, here)
        walk(arch, "", [])
        if Model._name in TOTALS and arch.tag == "form":  # Odoo draws these with a widget of its own
            shown = {n.get("name") for kind, n, _heading, _hidden in found if kind == "field"}
            found += [("field", etree.Element("field", name=name, readonly="1"), "", []) for name in TOTALS[Model._name] if name not in shown]
        return found

    @staticmethod
    def _label(node, field, env):
        return node.get("string") or field._description_string(env) or node.get("name")

    def _text(self, record, name):
        field, value = record._fields[name], record[name]
        if field.type == "boolean":
            return _("Yes") if value else _("No")
        if field.type in ("many2one", "reference"):
            return value.sudo().display_name if value else ""  # the name of a link, as Odoo's own screens show it
        if field.type in ("many2many", "one2many"):
            return ", ".join(value.sudo().mapped("display_name"))
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, "") if value else ""
        if field.type == "date":
            return value.strftime("%d %b %Y") if value else ""
        if field.type == "datetime":
            return fields.Datetime.context_timestamp(self, value).strftime("%d %b %Y %H:%M") if value else ""
        if field.type == "monetary":
            return f"{value or 0:,.2f}"
        if field.type == "float":
            return f"{value or 0:,.3f}".rstrip("0").rstrip(".")
        if field.type == "integer":
            return str(value or 0)
        if field.type == "html":
            return html2plaintext(value) if value else ""
        return "" if field.type == "binary" else str(value or "")

    def _value(self, record, name):
        field, value = record._fields[name], record[name]
        if field.type == "many2one":
            return value._origin.id or value.id or False
        if field.type == "many2many":
            return [{"id": r._origin.id, "text": r.sudo().display_name} for r in value]
        if field.type == "date":
            return fields.Date.to_string(value) or False
        if field.type == "datetime":
            return fields.Datetime.context_timestamp(self, value).strftime("%Y-%m-%dT%H:%M") if value else False
        if field.type == "binary":
            return bool(value)
        return value if field.type in ("boolean", "integer", "float", "monetary", "selection", *TEXT_TYPES) else False

    def _cell(self, record, node, names, locked):
        name = node.get("name")
        field = record._fields[name]
        readonly = locked or node.get("widget") == "statusbar" or self._test(node.get("readonly"), names, field.readonly) or field.type in ("html", "reference", "json", "properties")
        cell = {"name": name, "label": self._label(node, field, self.env), "type": field.type, "value": self._value(record, name), "text": self._text(record, name),
                "readonly": readonly, "required": not readonly and self._test(node.get("required"), names, field.required), "help": field._description_help(self.env) or ""}
        if field.type == "selection" and not readonly:
            cell["options"] = [list(o) for o in field._description_selection(self.env)]
        if field.type == "binary":
            cell["filename"] = node.get("filename") or ""
        return cell

    def _line_view(self, Model, field, node):
        """Columns and row buttons of a table inside a form."""
        inner = next((c for c in node if c.tag in ("list", "tree")), None)
        Line = Model.env[Model._fields[field].comodel_name]
        if inner is None:
            inner = self._arch(Line, "list", False)
        keep = SHORT.get(Model._name)
        allowed = keep and set(keep[0].split())
        columns, buttons = [], []
        for c in inner.iter("field", "button"):
            if c.tag == "button":
                if c.get("type") == "object" and not keep:
                    buttons.append(c)
            elif c.get("name") in Line._fields and (not allowed or c.get("name") in allowed):
                columns.append(c)
        return Line, inner, columns, buttons

    def _form(self, Model, record, view, changes=None):
        """The whole form as data. `changes` are unsaved entries, so conditions and totals follow what is typed."""
        arch = self._arch(Model, "form", view)
        nodes = self._nodes(Model, arch)
        used = list(dict.fromkeys(n.get("name") for n in arch.iter("field") if n.get("name") in Model._fields and not any(p.tag == "field" for p in n.iterancestors())))
        if record:
            shown = record.new(changes, origin=record) if changes else record
        else:
            shown = Model.new({**Model.default_get(used), **(changes or {})})
        wizard = Model._transient
        editable = not (arch.get("edit") in ("0", "false") and record) and (record.has_access("write") if record else Model.has_access("create"))
        names, seen, sections, buttons = self._names(shown, self._wanted(Model, arch)), set(), [], []
        for kind, node, heading, hidden in nodes:
            if any(self._test(h, names) for h in hidden):
                continue
            name = node.get("name")
            if kind == "button":
                if (record or wizard) and name not in [b["name"] for b in buttons]:
                    buttons.append({"name": name, "label": node.get("string") or "".join(node.itertext()).strip() or name, "primary": "primary" in (node.get("class") or "") or "highlight" in (node.get("class") or ""),
                                    "confirm": node.get("confirm") or ""})
                continue
            if name in seen:
                continue
            seen.add(name)
            field = Model._fields[name]
            if field.type == "one2many" or field.type == "many2many" and any(c.tag in ("list", "tree") for c in node):
                cell = self._lines(Model, shown, node, names, not editable)
            else:
                cell = self._cell(shown, node, names, not editable)
            if not sections or sections[-1]["title"] != heading:
                sections.append({"title": heading, "fields": []})
            sections[-1]["fields"].append(cell)
        if record and self._can_ask_revision(record):
            buttons.append({"name": ASK_REVISION, "label": _("Ask for a revision"), "primary": False, "confirm": ""})
        state = next((f for s in sections for f in s["fields"] if f["name"] in ("state", "status") and f["readonly"]), None)
        sections = [{**s, "fields": kept} for s in sections if (kept := [f for f in s["fields"] if f is not state])]
        return {"title": record.display_name if record else "", "id": record.id or False, "wizard": wizard, "sections": sections, "buttons": buttons, "state": state and state["text"],
                "editable": editable, "deletable": bool(record) and not wizard and arch.get("delete") not in ("0", "false") and record.has_access("unlink"),
                "prints": [] if wizard or not record else self._prints(record)}

    def _can_ask_revision(self, record):
        """Approved records are locked; the office asks for a change on its dashboard, which the roles do not have (cm_dashboard)."""
        Revision = self.env.get("cm.revision")
        return Revision is not None and record._name in Revision._revisable() and record.state in Revision._revisable()[record._name] and Revision.has_access("create")

    def _lines(self, Model, shown, node, names, locked):
        name = node.get("name")
        field = Model._fields[name]
        Line, inner, columns, row_buttons = self._line_view(Model, name, node)
        locked = locked or self._test(node.get("readonly"), names, field.readonly)
        no = lambda key: inner.get(key) in ("0", "false")
        columns = [c for c in columns if not self._test(c.get("column_invisible"), {**names, "parent": _Parent(names)}) and c.get("optional") != "hide" and c.get("widget") != "handle"]
        wanted = self._wanted(Line, inner)
        parent, rows = _Parent(names), []
        saved, unsaved = shown[name].filtered("id")[:MAX_LINES], shown[name].filtered(lambda line: not line._origin)
        blank = Line.new({field.inverse_name: shown} if field.type == "one2many" and field.inverse_name else {})
        for row in [*saved, *unsaved, blank]:
            mine = self._names(row, wanted, parent)
            cells = [{**self._cell(row, c, mine, locked), "hidden": self._test(c.get("invisible"), mine)} for c in columns]
            rows.append({"id": row._origin.id or False, "cells": cells, "buttons": [{"name": b.get("name"), "label": b.get("string") or b.get("title") or b.get("name")} for b in row_buttons
                                                                                      if row._origin.id and not self._test(b.get("invisible"), mine)]})
        return {"name": name, "label": self._label(node, field, self.env), "type": "lines", "readonly": locked, "required": False, "value": False, "text": "", "help": "",
                "model": Line._name, "blank": rows.pop(), "rows": rows, "add": not locked and not no("create") and Line.has_access("create"),
                "remove": not locked and not no("delete") and Line.has_access("unlink")}

    def _prints(self, record):
        reports = self.env["ir.actions.report"].sudo().search([("binding_model_id.model", "=", record._name), ("report_name", "=like", "cm\\_%")])
        return [{"label": r.name, "url": f"/report/pdf/{r.report_name}/{record.id}"} for r in reports if not r.group_ids or r.group_ids & self.env.user.all_group_ids]

    # Calls ------------------------------------------------------------------
    @api.model
    def rows(self, ref, term="", offset=0):
        Model, _record = self._open({**ref, "id": False})
        arch = self._arch(Model, "list", ref.get("list"))
        domain = Domain(ref.get("domain") or [])
        if (term or "").strip():
            domain &= Domain("display_name", "ilike", term.strip())
        records = Model.search(domain, limit=LIMIT + 1, offset=max(int(offset), 0), order=arch.get("default_order"))
        short = SHORT.get(Model._name) and {"name", *SHORT[Model._name][0].split()}
        columns = [n for n in arch.iter("field") if n.get("name") in Model._fields and (not short or n.get("name") in short) and n.get("optional") != "hide" and n.get("widget") != "handle"
                   and Model._fields[n.get("name")].type != "binary" and not n.get("name").startswith(NOT_SHOWN) and not self._test(n.get("column_invisible"), {"context": {}, "uid": self.env.uid, "parent": None})]
        out = []
        for record in records[:LIMIT]:
            cells = [{"label": self._label(n, Model._fields[n.get("name")], self.env), "text": self._text(record, n.get("name")), "name": n.get("name")} for n in columns]
            state = next((c["text"] for c in cells if c["name"] in ("state", "cm_match_state")), "")
            out.append({"id": record.id, "title": record.display_name or f"#{record.id}", "state": state,
                        "cells": [c for c in cells if c["text"] and c["name"] not in ("state", "name", "display_name", "complete_name")][:6]})
        return {"rows": out, "more": len(records) > LIMIT, "create": Model._name != "cm.revision" and arch.get("create") not in ("0", "false") and Model.has_access("create")}

    @api.model
    def form(self, ref, changes=None):
        Model, record = self._open(ref)
        return self._form(Model, record, ref.get("view"), self._clean(Model, record, ref, changes) if changes else None)

    def _clean(self, Model, record, ref, changes, only_editable=False):
        """Phone entries as ORM values. Only fields on the user's form are taken."""
        nodes = {n.get("name"): n for kind, n, _h, _i in self._nodes(Model, self._arch(Model, "form", ref.get("view"))) if kind == "field"}
        out = {}
        for name, value in (changes or {}).items():
            if name not in nodes:
                raise AccessError(_("This field cannot be changed here."))
            field = Model._fields[name]
            if isinstance(value, dict) and "rows" in value:
                Line, _inner, columns, _buttons = self._line_view(Model, name, nodes[name])
                known = {c.get("name") for c in columns}
                commands = [(2, int(i)) for i in value.get("removed") or []]
                for row in value["rows"]:
                    vals = {k: self._convert(Line._fields[k], v) for k, v in (row.get("values") or {}).items() if k in known}
                    if row.get("id"):
                        if vals:
                            commands.append((1, int(row["id"]), vals))
                    else:
                        commands.append((0, 0, vals))
                out[name] = commands
            else:
                out[name] = self._convert(field, value)
        return out

    def _convert(self, field, value):
        if field.type == "many2many":
            return [(6, 0, [int(v["id"]) for v in value or []])]
        if value in (None, ""):
            return False
        if field.type == "datetime":
            zone = pytz.timezone(self.env.user.tz or "Asia/Kathmandu")
            return fields.Datetime.to_string(zone.localize(datetime.fromisoformat(value)).astimezone(pytz.utc).replace(tzinfo=None))
        if field.type == "many2one":
            return int(value)
        if field.type == "binary":
            base64.b64decode(value, validate=True)
        return value

    @api.model
    def save(self, ref, changes):
        Model, record = self._open(ref)
        vals = self._clean(Model, record, ref, changes)
        if record:
            if vals:
                record.write(vals)
        else:
            record = Model.create(vals)
        return self._form(Model, record, ref.get("view"))

    @api.model
    def delete(self, ref):
        self._open(ref)[1].unlink()
        return True

    @api.model
    def press(self, ref, name, line=None):
        """Press a button of the form, or of one row in it. Returns the next screen, a PDF address, or nothing to refresh."""
        Model, record = self._open(ref)
        if not record:
            raise UserError(_("Save this first."))
        form = self._form(Model, record, ref.get("view"))
        if line:
            table = next((f for s in form["sections"] for f in s["fields"] if f["name"] == line.get("field") and f["type"] == "lines"), None)
            row = table and next((r for r in table["rows"] if r["id"] == line.get("id")), None)
            offered, target = (row or {}).get("buttons") or [], row and Model.env[table["model"]].browse(row["id"])
        else:
            offered, target = form["buttons"], record
        if name not in [b["name"] for b in offered]:
            raise AccessError(_("This is not possible now. Open the page again."))
        if name == ASK_REVISION:
            return {"ref": {"model": "cm.revision", "id": False, "kind": "form", "title": _("Ask for a revision"), "context": {"default_record_ref": f"{record._name},{record.id}"}}, "closed": False}
        result = get_public_method(target, name)(target)
        if isinstance(result, dict) and result.get("type") == "ir.actions.report":
            ids = result.get("context", {}).get("active_ids") or target.ids
            return {"pdf": f"/report/pdf/{result['report_name']}/{','.join(map(str, ids))}"}
        return {"ref": self._ref_of(result), "closed": Model._transient}

    @api.model
    def options(self, ref, field, term="", changes=None, line=None):
        """Choices for a link field, limited as on the office form."""
        Model, record = self._open(ref)
        arch = self._arch(Model, "form", ref.get("view"))
        nodes = {n.get("name"): n for kind, n, _h, _i in self._nodes(Model, arch) if kind == "field"}
        vals = self._clean(Model, record, ref, changes) if changes else {}
        shown = record.new(vals, origin=record) if record else Model.new({**Model.default_get([n for n in nodes]), **vals})
        names, source, node = self._names(shown, self._wanted(Model, arch)), shown, nodes.get(field)
        if line:
            table = nodes.get(line.get("field"))
            if table is None:
                raise AccessError(_("This field cannot be changed here."))
            Line, inner, columns, _b = self._line_view(Model, line["field"], table)
            node = next((c for c in columns if c.get("name") == field), None)
            inverse = Model._fields[line["field"]].inverse_name if Model._fields[line["field"]].type == "one2many" else None
            row = {k: self._convert(Line._fields[k], v) for k, v in (line.get("values") or {}).items() if k in Line._fields}
            source = Line.new({**row, **({inverse: shown} if inverse else {})}, origin=Line.browse(line["id"]) if line.get("id") else None)
            names = self._names(source, self._wanted(Line, inner), _Parent(names))
        if node is None:
            raise AccessError(_("This field cannot be changed here."))
        definition = source._fields[field]
        domain = node.get("domain") or definition._description_domain(source.env)
        if isinstance(domain, str):  # a domain written on the field itself may use fields the view never mentions
            names = {**self._names(source, self._mentioned(source, domain), names["parent"]), **names}
        domain = safe_eval(domain, dict(names)) if isinstance(domain, str) and domain.strip() else domain or []
        Target = source.env[definition.comodel_name]
        if node.get("context"):
            Target = Target.with_context(**safe_eval(node.get("context"), dict(names)))
        return [{"id": i, "text": text} for i, text in Target.name_search(term or "", domain=domain, limit=30)]

    @api.model
    def reports(self):
        return self.env["cm.finance.report"].menu() if "cm.finance.report" in self.env else []

    @api.model
    def report(self, name, date_from=None, date_to=None):
        return self.env["cm.finance.report"].run(name, date_from, date_to)


class _Parent(dict):
    """`parent.state` in a table's conditions."""

    def __getattr__(self, name):
        return self.get(name, False)
