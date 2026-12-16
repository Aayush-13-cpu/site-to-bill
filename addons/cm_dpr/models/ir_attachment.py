from odoo import _, models
from odoo.exceptions import UserError

from .cm_site_log import LOCKED_MSG


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _cm_check_photo_editable(self):
        # Photos are evidence: once their site log leaves draft they must not change behind the workflow.
        if self and not self.env.su and self.env["cm.site.log"].sudo().search_count(
            [("state", "!=", "draft"), ("photo_ids", "in", self.ids)], limit=1
        ):
            raise UserError(_(LOCKED_MSG))

    def write(self, vals):
        self._cm_check_photo_editable()
        return super().write(vals)

    def unlink(self):
        self._cm_check_photo_editable()
        return super().unlink()
