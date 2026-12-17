from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CmBoqItem(models.Model):
    _name = "cm.boq.item"
    _inherit = ["cm.boq.item", "cm.button.only.mixin"]
    _cm_button_only = ("cm_variation_approved",)

    cm_variation_approved = fields.Boolean("Variation approved", readonly=True, copy=False, tracking=True,
                                           help="Set by an approved variation. Extra items cannot be billed before that.")


class ProjectProject(models.Model):
    _inherit = "project.project"

    # Contract billing terms. Copied onto each bill when it is created, so later changes never alter old bills.
    # No defaults: rates are approved business policy per contract (PRD v2 M10), never invented in code.
    cm_billing_terms_confirmed = fields.Boolean(
        "Billing terms confirmed", tracking=True,
        help="Tick after checking retention, advance, TDS, VAT and payment days against the contract and current law. "
             "Bills cannot be submitted before this.")
    cm_retention_pct = fields.Float("Retention %")
    cm_advance_amount = fields.Monetary("Mobilisation advance received", currency_field="currency_id")
    cm_advance_recovery_pct = fields.Float("Advance recovery % per bill")
    cm_tds_pct = fields.Float("TDS %", help="Per the current Income Tax Act / Finance Act for this contract.")
    cm_vat_pct = fields.Float("VAT %", help="Per the current VAT Act for this contract.")
    cm_payment_days = fields.Integer(
        "Client pays within (days)",
        help="Days from bill submission to payment, per the contract's payment clause (standard bidding documents "
             "commonly allow 14 days to certify plus 28 days to pay). Each bill's due date is fixed when submitted.")

    @api.constrains("cm_retention_pct", "cm_advance_recovery_pct", "cm_tds_pct", "cm_vat_pct", "cm_advance_amount",
                    "cm_payment_days")
    def _check_billing_terms(self):
        for p in self:
            pcts = (p.cm_retention_pct, p.cm_advance_recovery_pct, p.cm_tds_pct, p.cm_vat_pct)
            if any(not 0 <= v <= 100 for v in pcts) or p.cm_advance_amount < 0 or p.cm_payment_days < 0:
                raise ValidationError(_("Billing percentages must be between 0 and 100, and the advance and payment "
                                        "days cannot be negative."))

    def action_cm_generate_measurements(self):
        self.ensure_one()
        made = self.env["cm.measurement"].cm_generate_from_site_work(self.id)
        return {
            "type": "ir.actions.act_window", "name": _("New Measurement Book entries"), "res_model": "cm.measurement",
            "view_mode": "list,form", "domain": [("id", "in", made.ids)] if made else
            [("project_id", "=", self.id), ("state", "=", "draft")],
        }
