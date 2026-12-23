import hashlib

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, LockError, UserError, ValidationError

# Contract: docs/api/sync.md §4. Bump with every contract change (semver; minor = backward compatible).
CONTRACT_VERSION = "1.5.0"
MAX_OPS = 100

# action -> handler(env, payload) -> JSON result. Handlers run as the logged-in user; a result with
# "error" means the server kept its state (e.g. record locked in the office) and the phone must keep the op.
ACTIONS = {
    "site_log.upsert": lambda env, payload: env["cm.site.log"]._cm_sync_push(payload),
    "attachment.add": lambda env, payload: env["cm.sync.operation"]._cm_attach(payload),
}


class CmSyncOperation(models.Model):
    _name = "cm.sync.operation"
    _description = "Applied phone operation (sync idempotency ledger)"
    _order = "id desc"

    op_id = fields.Char("Operation ID", required=True, readonly=True)
    user_id = fields.Many2one("res.users", required=True, readonly=True, index=True, ondelete="cascade")
    action = fields.Char(required=True, readonly=True)
    result = fields.Json(readonly=True)

    _unique_op = models.Constraint("UNIQUE(op_id)", "This operation was already applied.")

    @api.model
    def _cm_actions(self):
        """action -> handler. Addons add their own (cm_store: stock.*); only installed addons answer."""
        return dict(ACTIONS)

    @api.model
    def _cm_attachable(self):
        """res_model -> field holding the phone's record uuid, for attachment.add (sync.md §5). Extended by addons."""
        return {}

    @api.model
    def _cm_attach(self, payload):
        """Attach one file to a record created by an earlier op. Idempotent by file uuid; content hash checked."""
        from .cm_site_log import _check_image, _uuid
        if not isinstance(payload, dict):
            raise UserError(_("Invalid attachment."))
        uuid = _uuid(self.env, payload.get("uuid"))
        uuid_field = self._cm_attachable().get(payload.get("res_model"))
        if not uuid_field:
            raise UserError(_("Files cannot be attached to this record."))
        record = self.env[payload["res_model"]].search([(uuid_field, "=", _uuid(self.env, payload.get("res_uuid")))], limit=1)
        if not record:
            raise UserError(_("The record for this file has not reached the server yet."))
        record.check_access("write")
        marker = f"cm-sync:{uuid}"
        Attachment = self.env["ir.attachment"]
        existing = Attachment.search([("res_model", "=", record._name), ("res_id", "=", record.id),
                                      ("description", "=", marker)], limit=1)
        if existing:
            return {"id": existing.id}
        raw = _check_image(self.env, payload.get("mimetype"), payload.get("data"))
        digest = payload.get("sha256")
        if digest and hashlib.sha256(raw).hexdigest() != digest:
            raise UserError(_("The file arrived incomplete; the phone will send it again."))
        attachment = Attachment.create({
            "name": str(payload.get("name") or "file")[:200], "datas": payload["data"],
            "mimetype": payload["mimetype"], "res_model": record._name, "res_id": record.id, "description": marker,
        })
        return {"id": attachment.id}

    @api.model
    def _cm_push(self, ops):
        """Apply phone operations in order, each in its own savepoint. Never raises for one bad op."""
        if not isinstance(ops, list) or len(ops) > MAX_OPS:
            raise UserError(_("Send a list of at most %s operations.", MAX_OPS))
        # The ledger is bookkeeping only; the business write itself runs as the user (handler below).
        ledger = self.sudo()
        results = []
        for op in ops:
            op = op if isinstance(op, dict) else {}
            op_id, action = op.get("op_id"), op.get("action")
            out = {"op_id": op_id}
            results.append(out)
            if not isinstance(op_id, str) or not 0 < len(op_id) <= 64:
                out.update(status="rejected", error={"code": "validation", "message": _("Invalid operation id.")})
                continue
            done = ledger.search([("op_id", "=", op_id)], limit=1)
            if done:
                if done.user_id == self.env.user:
                    out.update(status="duplicate", result=done.result)
                else:  # never replay another account's result
                    out.update(status="rejected", error={"code": "forbidden", "message": _("Operation id in use.")})
                continue
            handler = self._cm_actions().get(action)
            if not handler:
                out.update(status="rejected",
                           error={"code": "unknown_action", "message": _("Unknown action: %s", action)})
                continue
            try:
                with self.env.cr.savepoint():
                    result = handler(self.env, op.get("payload"))
                    if isinstance(result, dict) and result.get("error"):
                        # Server state wins; not remembered, so the same op can succeed after the office reopens it.
                        out.update(status="conflict", result=result,
                                   error={"code": "locked", "message": result["error"]})
                        continue
                    ledger.create({"op_id": op_id, "user_id": self.env.uid, "action": action, "result": result})
                out.update(status="applied", result=result)
            except LockError:  # another device holds the same stock rows: try again shortly
                out.update(status="retry", error={"code": "retry", "message": _("Busy, will retry.")})
            except AccessError as error:
                out.update(status="rejected", error={"code": "access_denied", "message": error.args[0]})
            except (UserError, ValidationError) as error:  # cm_code: e.g. "closed_period" from cm_ledger
                out.update(status="rejected", error={"code": getattr(error, "cm_code", "validation"),
                                                     "message": error.args[0]})
            except psycopg2.IntegrityError:  # same op sent concurrently from two tabs: retry gets "duplicate"
                out.update(status="retry", error={"code": "retry", "message": _("Busy, will retry.")})
        return {"contract": CONTRACT_VERSION, "results": results}
