from odoo import fields, models


class CmDocumentNewVersionWizard(models.TransientModel):
    """Collects the replacement file for action_new_version (M12-01)."""

    _name = "cm.document.new.version.wizard"
    _description = "Upload New Document Version"

    document_id = fields.Many2one("cm.document", required=True, ondelete="cascade")
    file_data = fields.Binary("File", required=True)
    file_name = fields.Char("Filename")
    note = fields.Char()

    def action_confirm(self):
        self.ensure_one()
        new = self.document_id.action_new_version(self.file_data, self.file_name, self.note)
        return {
            "type": "ir.actions.act_window", "res_model": "cm.document", "res_id": new.id,
            "view_mode": "form", "target": "current",
        }
