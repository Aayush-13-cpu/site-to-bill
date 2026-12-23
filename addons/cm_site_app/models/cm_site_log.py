import base64
import binascii
import math
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_dpr.models.cm_site_log import LOCKED_MSG

from .cm_sync_operation import CONTRACT_VERSION

# section -> (line model, {field: type}). Only these keys are ever written: this is the trust boundary.
SECTIONS = {
    "work": ("cm.site.log.work", {"boq_item_id": int, "location_id": int, "quantity": float, "note": str}),
    "labour": ("cm.site.log.labour", {"trade": str, "headcount": int, "ot_hours": float, "gang": str, "note": str}),
    "material": ("cm.site.log.material", {"product_id": int, "quantity": float, "uom_id": int, "note": str}),
    "equipment": ("cm.site.log.equipment", {"equipment_id": int, "hours_worked": float, "idle_hours": float,
                                            "fuel_litres": float, "note": str}),
    "delay": ("cm.site.log.delay", {"cause": str, "hours": float, "location_id": int, "note": str}),
}
PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_PHOTO_B64 = 8 * 1024 * 1024  # ~6 MB image


def _uuid(env, value):
    if not isinstance(value, str) or not 0 < len(value) <= 64:
        raise UserError(env._("Invalid sync id."))
    return value


def _clean(env, spec, data):
    vals = {}
    for key, kind in spec.items():
        if key not in data:
            continue
        value = data[key]
        if value is None or value == "":
            vals[key] = "" if kind is str else False
            continue
        try:
            vals[key] = str(value)[:500] if kind is str else kind(value)
        except (TypeError, ValueError):
            raise UserError(env._("Invalid value for %(field)s: %(value)s", field=key, value=value)) from None
        if kind is float and not math.isfinite(vals[key]):
            raise UserError(env._("Invalid value for %(field)s: %(value)s", field=key, value=value))
    return vals


def _differs(record, vals):
    for key, value in vals.items():
        current = record[key]
        if isinstance(current, models.BaseModel):
            current = current.id
        if isinstance(current, float) or isinstance(value, float):
            if not math.isclose(current or 0.0, value or 0.0, abs_tol=1e-6):
                return True
        elif (current or False) != (value or False):
            return True
    return False


def _check_image(env, mimetype, data):
    """Validate a base64 photo; trust the bytes, not the declared type. Returns the raw bytes."""
    if mimetype not in PHOTO_TYPES:
        raise UserError(env._("Only JPEG, PNG or WebP photos can be uploaded."))
    if not isinstance(data, str) or len(data) > MAX_PHOTO_B64:
        raise UserError(env._("Photo is too large (max 6 MB)."))
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise UserError(env._("Photo data is not valid.")) from None
    magic_ok = raw.startswith(b"\xff\xd8\xff") if mimetype == "image/jpeg" else \
        raw.startswith(b"\x89PNG\r\n\x1a\n") if mimetype == "image/png" else \
        raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if not magic_ok:
        raise UserError(env._("Photo data is not a valid image."))
    return raw


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    @api.model
    def _cm_sync_masters(self):
        user = self.env.user
        projects = self.env["project.project"].search([("is_template", "=", False)], order="name")
        pids = projects.ids
        locations = self.env["cm.location"].search_read([("project_id", "in", pids)],
                                                        ["complete_name", "project_id", "site_type"])
        items = self.env["cm.boq.item"].search_read(
            [("project_id", "in", pids)], ["project_id", "code", "name", "unit", "quantity", "photo_required", "cost_code_id"],
            order="project_id, sequence, id",
        )
        cost_codes = self.env["cm.cost.code"].search_read([("project_id", "in", pids)], ["project_id", "code", "name"])
        recipes = self.env["cm.recipe.line"].search_read(
            [("boq_item_id", "in", [r["id"] for r in items])],
            ["boq_item_id", "product_id", "quantity", "uom_id", "wastage_pct"],
        )
        # an assigned engineer is offered only their own locations and items
        for pid, rows in self.env["cm.site.assignment"]._cm_mine().items():
            rows = rows.sudo()
            own = set(self.env["cm.location"].search([("id", "child_of", rows.location_id.ids)]).ids)
            locations = [r for r in locations if r["project_id"][0] != pid or r["id"] in own]
            if all(row.boq_item_id for row in rows):
                items = [r for r in items if r["project_id"][0] != pid or r["id"] in rows.boq_item_id.ids]
                recipes = [r for r in recipes if r["boq_item_id"][0] in {i["id"] for i in items}]
        site_ids = self.env["cm.location"].search([("user_ids", "=", user.id), ("project_id", "in", pids)]).ids
        # shortcut: full download of products/equipment, fine for hundreds of rows; add `since=` deltas when larger.
        products = self.env["product.product"].search_read([], ["display_name", "uom_id"], limit=2000)
        equipment = self.env["maintenance.equipment"].search_read([], ["name"], limit=2000)
        since = fields.Date.context_today(self) - timedelta(days=7)
        logs = self.search_read([("date", ">=", since)], ["project_id", "date", "state"])
        return {
            "contract": CONTRACT_VERSION,
            "user": {"id": user.id, "name": user.name, "can_submit": user.has_group("cm_base.group_site_engineer"),
                     "site_ids": site_ids, "can_store": user.has_group("cm_base.group_storekeeper"), "desk_first": self.env["cm.desk"].opens_first()},
            "desk": self.env["cm.desk"].menu(),
            "projects": [{"id": p.id, "name": p.display_name} for p in projects],
            "locations": [{"id": r["id"], "project_id": r["project_id"][0], "name": r["complete_name"],
                           "site_type": r["site_type"]} for r in locations],
            "boq_items": [{"id": r["id"], "project_id": r["project_id"][0], "code": r["code"], "name": r["name"],
                           "unit": r["unit"], "quantity": r["quantity"], "photo_required": r["photo_required"],
                           "cost_code_id": r["cost_code_id"] and r["cost_code_id"][0]} for r in items],
            "cost_codes": [{"id": r["id"], "project_id": r["project_id"][0], "code": r["code"], "name": r["name"]}
                           for r in cost_codes],
            "recipes": [{"id": r["id"], "boq_item_id": r["boq_item_id"][0], "product_id": r["product_id"][0],
                         "quantity": r["quantity"], "uom_id": r["uom_id"] and r["uom_id"][0], "wastage_pct": r["wastage_pct"]}
                        for r in recipes],
            "stores": self._cm_sync_stores(pids),
            "products": [{"id": r["id"], "name": r["display_name"],
                          "uom_id": r["uom_id"][0] if r["uom_id"] else False,
                          "uom": r["uom_id"][1] if r["uom_id"] else ""} for r in products],
            "equipment": [{"id": r["id"], "name": r["name"]} for r in equipment],
            "trades": [list(t) for t in self.env["cm.site.log.labour"]._fields["trade"].selection],
            "delay_causes": [list(t) for t in self.env["cm.site.log.delay"]._fields["cause"].selection],
            "logs": [{"id": r["id"], "project_id": r["project_id"][0], "date": str(r["date"]), "state": r["state"]}
                     for r in logs],
        }

    @api.model
    def _cm_sync_stores(self, project_ids):
        """Stores the user may pick ({id, project_id, location_id, name}). Empty here; cm_store overrides it."""
        return []

    @api.model
    def _cm_sync_push(self, payload):
        if not isinstance(payload, dict):
            raise UserError(_("Invalid site log."))
        uuid = _uuid(self.env, payload.get("uuid"))
        try:
            project_id = int(payload.get("project_id"))
            date = fields.Date.to_date(payload.get("date"))
        except (TypeError, ValueError):
            raise UserError(_("Invalid project or date.")) from None
        if not date:
            raise UserError(_("Invalid project or date."))
        sections = {name: payload.get(name) or [] for name in SECTIONS}
        deleted = payload.get("deleted") or []
        if not all(isinstance(v, list) for v in [*sections.values(), deleted]) or \
                not all(isinstance(line, dict) for lines in sections.values() for line in lines):
            raise UserError(_("Invalid site log."))

        log = (self.search([("client_uuid", "=", uuid)], limit=1)
               or self.search([("project_id", "=", project_id), ("date", "=", date)], limit=1))
        if not log:
            project = self.env["project.project"].browse(project_id).exists()
            if not project or project.is_template or not project.active:
                raise UserError(_("Unknown project."))
            if date > fields.Date.context_today(self) + timedelta(days=1):
                raise UserError(_("The date is in the future."))
            log = self.create({"project_id": project_id, "date": date, "client_uuid": uuid})

        if log.state != "draft":
            # Re-sending what the server already has is fine; any real change must not vanish silently.
            result = {"id": log.id, "state": log.state}
            if self._cm_payload_changes(log, payload, sections, deleted):
                result["error"] = _("This log was already %(state)s in the office, so your changes were not "
                                    "saved. Ask for it to be sent back to draft.",
                                    state=dict(self._fields["state"].selection)[log.state].lower())
            return result
        if not log.client_uuid:
            log.client_uuid = uuid

        if isinstance(payload.get("remarks"), str):
            log.remarks = payload["remarks"][:5000]
        for name, lines in sections.items():
            model_name, spec = SECTIONS[name]
            Line = self.env[model_name]
            for line in lines:
                line_uuid = _uuid(self.env, line.get("uuid"))
                vals = _clean(self.env, spec, line)
                existing = Line.search([("client_uuid", "=", line_uuid)], limit=1)
                if existing and existing.log_id != log:
                    raise UserError(_("A synced line belongs to another site log."))
                if existing:
                    if _differs(existing, vals):  # a re-sent line is not an edit
                        existing.write(vals)
                else:
                    Line.create({**vals, "log_id": log.id, "client_uuid": line_uuid})
        if deleted:
            gone = [_uuid(self.env, u) for u in deleted]
            for model_name, _spec in SECTIONS.values():
                self.env[model_name].search([("log_id", "=", log.id), ("client_uuid", "in", gone)]).unlink()

        result = {"id": log.id}
        if payload.get("submit"):
            try:
                log.action_submit()
            except (UserError, AccessError) as error:  # data stays saved; the phone shows why it is not submitted
                result["warning"] = error.args[0]
        result["state"] = log.state
        return result

    @api.model
    def _cm_payload_changes(self, log, payload, sections, deleted):
        if deleted:
            return True
        if isinstance(payload.get("remarks"), str) and payload["remarks"] != (log.remarks or ""):
            return True
        for name, lines in sections.items():
            model_name, spec = SECTIONS[name]
            known = {r.client_uuid: r for r in self.env[model_name].search([("log_id", "=", log.id),
                                                                            ("client_uuid", "!=", False)])}
            for line in lines:
                record = known.get(_uuid(self.env, line.get("uuid")))
                if not record or _differs(record, _clean(self.env, spec, line)):
                    return True
        return False

    @api.model
    def _cm_sync_photo(self, log_id, uuid, name, mimetype, data):
        try:
            log = self.browse(int(log_id)).exists()
        except (TypeError, ValueError):
            log = self.browse()
        if not log:
            raise UserError(_("Site log not found."))
        log.check_access("write")
        uuid = _uuid(self.env, uuid)
        _check_image(self.env, mimetype, data)
        marker = f"cm-sync:{uuid}"
        Attachment = self.env["ir.attachment"]
        existing = Attachment.search([("res_model", "=", self._name), ("res_id", "=", log.id),
                                      ("description", "=", marker)], limit=1)
        if existing:
            return {"id": existing.id}
        if log.state != "draft":
            raise UserError(_(LOCKED_MSG))
        attachment = Attachment.create({
            "name": str(name or "photo.jpg")[:200], "datas": data, "mimetype": mimetype,
            "res_model": self._name, "res_id": log.id, "description": marker,
        })
        log.photo_ids = [(4, attachment.id)]
        return {"id": attachment.id}
