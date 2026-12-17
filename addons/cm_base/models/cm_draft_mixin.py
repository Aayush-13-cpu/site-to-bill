from odoo import _, api, models
from odoo.exceptions import UserError


class CmButtonOnlyMixin(models.AbstractModel):
    """Approval marks that only a button may set, never a direct write or a context default."""

    _name = "cm.button.only.mixin"
    _description = "Approval Marks"
    _cm_button_only = ()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.su and any(r[f] for r in records for f in self._cm_button_only):
            raise UserError(_("Use the buttons to approve."))
        return records

    def write(self, vals):
        if not self.env.su and set(vals) & set(self._cm_button_only):
            raise UserError(_("Use the buttons to approve."))
        return super().write(vals)


class CmDraftMixin(models.AbstractModel):
    """Approval records start as drafts. Checked after create, so a context default cannot skip the approval either."""

    _name = "cm.draft.mixin"
    _description = "Starts as a Draft"

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        workflow = [f for f in ("approved_by_id", "certified_by_id", "bill_id", "move_id", "payment_move_id", "move_line_id") if f in self._fields]
        if not self.env.su and any(r.state != "draft" or any(r[f] for f in workflow) for r in records):
            raise UserError(_("A new record always starts as a draft. Use the buttons to change its status."))
        return records


class CmLineLockMixin(models.AbstractModel):
    """Lines follow their parent: once it is sent or approved, nobody adds, changes, moves or removes one.

    Not a constraint, because Odoo runs those as superuser and they cannot tell who is asking.
    """

    _name = "cm.line.lock.mixin"
    _description = "Locked with its Parent"

    def _cm_lock_reason(self):
        """Message when any of these lines is locked, else False."""
        return False

    def _cm_check_open(self):
        if not self.env.su and (reason := self._cm_lock_reason()):
            raise UserError(reason)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._cm_check_open()
        return lines

    def write(self, vals):
        self._cm_check_open()
        result = super().write(vals)
        self._cm_check_open()  # it may have moved to a locked parent
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_open(self):
        self._cm_check_open()
