from odoo import api, fields, models

_SKIP_PREFIXES = ("message_", "activity_", "website_message", "rating_")
_SKIP = {"create_date", "create_uid", "write_date", "write_uid", "display_name"}


def _plain(field, value):
    """A JSON-safe, comparable form of a field value."""
    if field.type == "many2one":
        return [value.id, value.display_name] if value else None
    if field.type in ("one2many", "many2many"):
        return sorted(value.ids)
    if field.type == "date":
        return fields.Date.to_string(value) if value else None
    if field.type == "datetime":
        return fields.Datetime.to_string(value) if value else None
    if field.type == "binary":
        return bool(value)  # content stays out of the trail
    return value if value is not False or field.type == "boolean" else None


class CmAuditMixin(models.AbstractModel):
    """Writes every create / change / delete of the inheriting model to the audit trail."""

    _name = "cm.audit.mixin"
    _description = "Audited Record"

    def _cm_audit_fields(self, names):
        return [n for n in names if n in self._fields and self._fields[n].store
                and n not in _SKIP and not n.startswith(_SKIP_PREFIXES)]

    def _cm_audit_values(self, names):
        # sudo: the trail must capture related names even when the user cannot open them.
        return {rec.id: {n: _plain(rec._fields[n], rec[n]) for n in names} for rec in self.sudo()}

    def _cm_audit_entry(self, record, operation, changes, name=None):
        return {"model": self._name, "res_id": record.id, "record_name": name or record.sudo().display_name,
                "operation": operation, "changes": changes}

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        names = self._cm_audit_fields({key for vals in vals_list for key in vals})
        values = records._cm_audit_values(names)
        self.env["cm.audit.log"]._cm_append([
            self._cm_audit_entry(rec, "create", {n: [None, v] for n, v in values[rec.id].items()})
            for rec in records
        ])
        return records

    def write(self, vals):
        names = self._cm_audit_fields(vals)
        before = self._cm_audit_values(names) if names else {}
        result = super().write(vals)
        if names:
            after = self._cm_audit_values(names)
            entries = []
            for rec in self:
                diff = {n: [before[rec.id][n], after[rec.id][n]] for n in names if before[rec.id][n] != after[rec.id][n]}
                if diff:
                    entries.append(self._cm_audit_entry(rec, "write", diff))
            self.env["cm.audit.log"]._cm_append(entries)
        return result

    def unlink(self):
        names = self._cm_audit_fields(self._fields)
        snapshot = self._cm_audit_values(names)
        entries = [self._cm_audit_entry(rec, "unlink", {n: [v, None] for n, v in snapshot[rec.id].items()})
                   for rec in self]
        result = super().unlink()
        self.env["cm.audit.log"]._cm_append(entries)
        return result
