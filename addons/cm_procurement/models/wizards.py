from odoo import fields, models


class CmRfqWizard(models.TransientModel):
    _name = "cm.rfq.wizard"
    _description = "Ask for Quotes"

    requisition_id = fields.Many2one("cm.requisition", required=True)
    vendor_ids = fields.Many2many("res.partner", string="Vendors", required=True,
                                  help="Ask three vendors where possible, so prices can be compared.")

    def action_create(self):
        for vendor in self.vendor_ids:
            self.requisition_id.cm_create_quote(vendor)
        return self.requisition_id.action_open_orders()


class CmReasonWizard(models.TransientModel):
    """Asks for a reason, then calls one method of the record with it. The method does its own role checks."""

    _name = "cm.reason.wizard"
    _description = "Reason"

    _ALLOWED = {"cm_reject", "cm_choose"}

    res_model = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    method = fields.Char(required=True)
    reason = fields.Char(required=True)

    def _cm_open(self, record, method, title):
        record.ensure_one()
        return {"type": "ir.actions.act_window", "name": title, "res_model": self._name, "view_mode": "form", "target": "new",
                "context": {"default_res_model": record._name, "default_res_id": record.id, "default_method": method}}

    def action_confirm(self):
        self.ensure_one()
        if self.method in self._ALLOWED:
            getattr(self.env[self.res_model].browse(self.res_id), self.method)(self.reason)
        return {"type": "ir.actions.act_window_close"}
