from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

CATEGORIES = [
    ("drawing", "Drawing"),
    ("contract", "Contract"),
    ("approval", "Approval"),
    ("correspondence", "Correspondence"),
]


class CmDocument(models.Model):
    """Versioned drawing, contract, approval or correspondence (M12-01). A new version supersedes the
    previous one; neither the file nor any field of a version is ever changed afterwards — the full history
    stays, each version pointing to the one it replaced."""

    _name = "cm.document"
    _description = "Versioned Document"
    _order = "project_id, category, name, version desc"
    _inherit = ["mail.thread"]

    name = fields.Char(required=True, tracking=True)
    category = fields.Selection(CATEGORIES, required=True, index=True)
    project_id = fields.Many2one("project.project", required=True, ondelete="restrict", index=True)
    res_model = fields.Char("Related to (model)",
                            help="Optional: the record this document is about, e.g. cm.equipment.rental.")
    res_id = fields.Many2oneReference("Related to (record)", model_field="res_model")
    version = fields.Integer(required=True, default=1, readonly=True)
    previous_version_id = fields.Many2one("cm.document", readonly=True, ondelete="restrict")
    is_latest = fields.Boolean("Latest version", default=True, readonly=True, tracking=True)
    file_data = fields.Binary("File", required=True, attachment=True)
    file_name = fields.Char("Filename")
    uploaded_by_id = fields.Many2one("res.users", default=lambda self: self.env.user, readonly=True)
    date = fields.Date(default=fields.Date.today, required=True, readonly=True)
    date_bs = bs_date_field("date", "date_bs")
    note = fields.Char()

    _positive_version = models.Constraint("CHECK(version > 0)", "Version must be positive.")

    def action_new_version_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "res_model": "cm.document.new.version.wizard", "view_mode": "form",
            "target": "new", "context": {"default_document_id": self.id},
        }

    def action_new_version(self, file_data, file_name, note=None):
        """Supersede this version with a new one. The old version and its file are never touched."""
        self.ensure_one()
        self.lock_for_update()  # two uploads racing to supersede the same version: one waits, then sees it taken
        if not self.is_latest:
            raise UserError(_("%s already has a newer version.", self.display_name))
        new = self.create({
            "name": self.name, "category": self.category, "project_id": self.project_id.id,
            "res_model": self.res_model, "res_id": self.res_id, "version": self.version + 1,
            "previous_version_id": self.id, "file_data": file_data, "file_name": file_name, "note": note,
        })
        self.sudo().write({"is_latest": False})
        return new

    def write(self, vals):
        if not self.env.su and any(k not in ("note",) and not k.startswith("message_") for k in vals):
            raise UserError(_("A document version cannot be edited. Upload a new version instead."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _cm_no_delete(self):
        raise UserError(_("A document version cannot be deleted."))
