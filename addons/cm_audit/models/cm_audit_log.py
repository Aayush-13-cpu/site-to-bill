import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_CHAIN_LOCK = 5310119  # pg advisory lock key: one writer extends the chain at a time
_ANCHOR = "cm_audit.anchor"  # "sequence:hash" of the last verified entry, to catch a truncated tail


def _digest(sequence, prev_hash, logged_at, user_id, model, res_id, operation, changes):
    payload = "\x1f".join(str(v) for v in (sequence, prev_hash or "", logged_at, user_id, model, res_id, operation, changes))
    return hashlib.sha256(payload.encode()).hexdigest()


class CmAuditLog(models.Model):
    """Append-only, hash-chained record of every change to audited construction data.

    Reliability layers: (1) no ACL lets anyone write or delete, (2) write/unlink raise in Python,
    (3) a database trigger rejects UPDATE/DELETE even for the database user, (4) each entry's
    SHA-256 covers the previous entry's hash, so edits, deletions and reordering are detectable,
    (5) a stored anchor catches a truncated tail.
    """

    _name = "cm.audit.log"
    _description = "Audit Trail Entry"
    _order = "sequence desc"
    _rec_name = "sequence"

    sequence = fields.Integer(required=True, readonly=True, index=True)
    logged_at = fields.Datetime("When", required=True, readonly=True, index=True)
    user_id = fields.Many2one("res.users", "Who", required=True, readonly=True, index=True, ondelete="restrict")
    model = fields.Char(required=True, readonly=True, index=True)
    res_id = fields.Many2oneReference("Record ID", model_field="model", readonly=True, index=True)
    record_name = fields.Char("Record", readonly=True)
    operation = fields.Selection([("create", "Created"), ("write", "Changed"), ("unlink", "Deleted")],
                                 required=True, readonly=True)
    changes = fields.Text(readonly=True, help="JSON: field -> [old value, new value]")
    prev_hash = fields.Char("Previous fingerprint", readonly=True)
    hash = fields.Char("Fingerprint", readonly=True, index=True)

    _unique_sequence = models.Constraint("UNIQUE(sequence)", "Audit trail positions must be unique.")

    def init(self):
        self.env.cr.execute("""
            CREATE OR REPLACE FUNCTION cm_audit_log_append_only() RETURNS trigger AS $$
            BEGIN RAISE EXCEPTION 'cm_audit_log is append-only'; END; $$ LANGUAGE plpgsql;
            DROP TRIGGER IF EXISTS cm_audit_log_append_only ON cm_audit_log;
            CREATE TRIGGER cm_audit_log_append_only BEFORE UPDATE OR DELETE ON cm_audit_log
                FOR EACH ROW EXECUTE FUNCTION cm_audit_log_append_only();
        """)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(_("Audit trail entries are written by the system only."))
        return super().create(vals_list)

    def write(self, vals):
        raise UserError(_("The audit trail cannot be changed."))

    def unlink(self):
        raise UserError(_("The audit trail cannot be deleted."))

    @api.model
    def _cm_append(self, entries):
        """entries: dicts with model, res_id, record_name, operation, changes (dict)."""
        if not entries:
            return
        cr = self.env.cr
        # shortcut: one global lock serialises audited writes; fine for site-team volumes, shard per company if it ever queues.
        cr.execute("SELECT pg_advisory_xact_lock(%s)", [_CHAIN_LOCK])
        cr.execute("SELECT sequence, hash FROM cm_audit_log ORDER BY sequence DESC LIMIT 1")
        sequence, prev = cr.fetchone() or (0, "")
        now = fields.Datetime.now()
        stamp = fields.Datetime.to_string(now)
        uid = self.env.uid
        vals_list = []
        for entry in entries:
            sequence += 1
            changes = json.dumps(entry["changes"], sort_keys=True, default=str, ensure_ascii=False)
            digest = _digest(sequence, prev, stamp, uid, entry["model"], entry["res_id"], entry["operation"], changes)
            vals_list.append({
                "sequence": sequence, "logged_at": now, "user_id": uid, "model": entry["model"],
                "res_id": entry["res_id"], "record_name": (entry.get("record_name") or "")[:200],
                "operation": entry["operation"], "changes": changes, "prev_hash": prev, "hash": digest,
            })
            prev = digest
        self.sudo().create(vals_list)

    @api.model
    def _cm_verify_chain(self):
        """Recompute every fingerprint. Returns {"ok", "checked", "broken_at"?, "last_hash"}."""
        cr = self.env.cr
        params = self.env["ir.config_parameter"].sudo()
        # shortcut: reads the whole trail in one query; stream it with a named cursor past ~1M entries.
        cr.execute("""SELECT sequence, logged_at, user_id, model, res_id, operation, changes, prev_hash, hash
                      FROM cm_audit_log ORDER BY sequence""")
        expected, prev, checked = 1, "", 0
        seen = {}
        for seq, logged_at, user_id, model, res_id, operation, changes, prev_hash, digest in cr.fetchall():
            recomputed = _digest(seq, prev_hash, fields.Datetime.to_string(logged_at), user_id, model, res_id,
                                 operation, changes)
            if seq != expected or (prev_hash or "") != prev or digest != recomputed:
                return {"ok": False, "checked": checked, "broken_at": seq, "last_hash": prev}
            seen[seq] = digest
            prev, expected, checked = digest, seq + 1, checked + 1
        anchor = params.get_param(_ANCHOR)
        if anchor:
            anchor_seq, anchor_hash = anchor.split(":", 1)
            if seen.get(int(anchor_seq)) != anchor_hash:
                return {"ok": False, "checked": checked, "broken_at": int(anchor_seq), "last_hash": prev}
        if checked:
            params.set_param(_ANCHOR, f"{expected - 1}:{prev}")
        return {"ok": True, "checked": checked, "last_hash": prev}

    @api.model
    def _cron_verify_integrity(self):
        result = self._cm_verify_chain()
        if not result["ok"]:
            self.env["cm.audit.finding"].sudo()._cm_raise_integrity(result)
        return result

    @api.model
    def action_verify_integrity(self):
        if not self.env.su and not self.env.user.has_group("cm_audit.group_auditor"):
            raise AccessError(_("Only auditors can verify the audit trail."))
        result = self._cron_verify_integrity()
        if result["ok"]:
            message = _("Audit trail intact: %s entries verified.", result["checked"])
        else:
            message = _("Audit trail BROKEN at entry #%s. A high-risk finding was raised.", result["broken_at"])
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"title": _("Audit trail"), "message": message,
                       "type": "success" if result["ok"] else "danger", "sticky": not result["ok"]},
        }
