from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.cm_base.bikram_sambat import bs_date_field


class CmContract(models.Model):
    """Contract register with deadlines, variations, extensions and claims (M02-03, M02-05)."""

    _name = "cm.contract"
    _description = "Contract"
    _inherit = ["mail.thread", "mail.activity.mixin", "cm.audit.mixin"]
    _order = "completion, id"

    name = fields.Char("Contract number", required=True, tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict")
    partner_id = fields.Many2one("res.partner", "Client", required=True)
    tender_id = fields.Many2one("cm.tender", readonly=True)
    amount = fields.Monetary("Contract amount", tracking=True)
    signed_on = fields.Date()
    start = fields.Date()
    completion = fields.Date("Completion date", tracking=True)
    revised_completion = fields.Date(compute="_compute_revised", store=True)
    revised_completion_bs = bs_date_field("revised_completion", "revised_completion_bs", "Revised completion (BS)")
    varied_amount = fields.Monetary("Approved variations", compute="_compute_revised", store=True)
    revised_amount = fields.Monetary(compute="_compute_revised", store=True)
    guarantee_ids = fields.One2many("cm.guarantee", "contract_id", "Guarantees and insurance")
    variation_ids = fields.One2many("cm.variation", "contract_id", "Variations")
    claim_ids = fields.One2many("cm.claim", "contract_id", "Extensions and claims")

    @api.depends("amount", "completion", "variation_ids.state", "variation_ids.amount", "claim_ids.state", "claim_ids.days_granted")
    def _compute_revised(self):
        for rec in self:
            granted = sum(rec.claim_ids.filtered(lambda c: c.state == "approved").mapped("days_granted"))
            rec.varied_amount = sum(rec.variation_ids.filtered(lambda v: v.state == "approved").mapped("amount"))
            rec.revised_amount = rec.amount + rec.varied_amount
            rec.revised_completion = rec.completion and rec.completion + timedelta(days=granted)


class CmContractChange(models.AbstractModel):
    """Shared by variations and claims: sent to the client, then approved or rejected by the client, recorded by the manager."""

    _name = "cm.contract.change"
    _description = "Contract Change"

    contract_id = fields.Many2one("cm.contract", required=True, index=True, ondelete="restrict")
    project_id = fields.Many2one(related="contract_id.project_id", store=True, index=True)
    currency_id = fields.Many2one(related="contract_id.currency_id")
    instruction_ref = fields.Char("Instruction or letter number")
    date = fields.Date(required=True, default=fields.Date.context_today)
    state = fields.Selection([("draft", "Draft"), ("submitted", "Sent to client"), ("approved", "Approved"), ("rejected", "Rejected")], default="draft", readonly=True, copy=False, tracking=True)
    decision_ref = fields.Char("Client's decision letter")

    def write(self, vals):
        if not self.env.su and ("state" in vals or (any(not k.startswith("message_") for k in vals) and set(self.mapped("state")) & {"approved", "rejected"})):
            raise UserError(_("A decided record is locked."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(rec.state != "draft" for rec in self):
            raise UserError(_("Only a draft can be deleted."))

    def action_submit(self):
        for rec in self:
            if rec.state != "draft" or not (rec.instruction_ref or "").strip():
                raise UserError(_("Record the instruction or letter that this is based on first."))
        self.sudo().write({"state": "submitted"})

    def _cm_decide(self, state):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager records the client's decision."))
        for rec in self:
            if rec.state != "submitted" or not (rec.decision_ref or "").strip():
                raise UserError(_("Record the client's decision letter first."))
        self.sudo().write({"state": state})

    def action_reject(self):
        self._cm_decide("rejected")


class CmVariation(models.Model):
    _name = "cm.variation"
    _description = "Variation Order"
    _inherit = ["cm.contract.change", "cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "id desc"

    name = fields.Char("What changed", required=True)
    boq_item_id = fields.Many2one("cm.boq.item", "Existing work item", domain="[('project_id', '=', project_id)]", help="Empty for new work: an extra BOQ item is created on approval.")
    code = fields.Char("New Item No.")
    unit = fields.Char()
    quantity = fields.Float("Change in quantity", digits="Product Unit", required=True)
    rate = fields.Monetary(compute="_compute_rate", store=True, readonly=False)
    amount = fields.Monetary(compute="_compute_amount", store=True)

    @api.depends("boq_item_id")
    def _compute_rate(self):
        for rec in self:
            rec.rate = rec.boq_item_id.rate or rec.rate

    @api.depends("quantity", "rate")
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.quantity * rec.rate

    @api.constrains("boq_item_id", "contract_id", "quantity")
    def _check_item(self):
        for rec in self:
            if rec.boq_item_id and rec.boq_item_id.project_id != rec.project_id:
                raise ValidationError(_("The work item belongs to another project."))
            if not rec.quantity:
                raise ValidationError(_("Enter the change in quantity."))

    def action_approve(self):
        for rec in self:
            if not rec.boq_item_id and not (rec.code and rec.unit and rec.quantity > 0 and rec.rate > 0):
                raise UserError(_("New work needs an item number, unit, quantity and rate."))
            if rec.boq_item_id and rec.boq_item_id.quantity + rec.quantity < 0:
                raise UserError(_("The BOQ quantity cannot go below zero."))
        self._cm_decide("approved")
        for rec in self.sudo():  # the decision was checked above; the BOQ is otherwise the QS's to edit
            if rec.boq_item_id:
                rec.boq_item_id.quantity += rec.quantity
                if rec.boq_item_id.is_extra:
                    rec.boq_item_id.cm_variation_approved = True
            else:
                rec.boq_item_id = self.env["cm.boq.item"].sudo().create({"project_id": rec.project_id.id, "code": rec.code, "name": rec.name, "unit": rec.unit, "quantity": rec.quantity,
                                                                         "rate": rec.rate, "is_extra": True, "cm_variation_approved": True})
            rec.boq_item_id.message_post(body=_("Variation approved: %(name)s, %(qty)g %(unit)s. Contract %(contract)s, instruction %(ref)s.", name=rec.name, qty=rec.quantity,
                                                unit=rec.boq_item_id.unit, contract=rec.contract_id.name, ref=rec.instruction_ref))


class CmClaim(models.Model):
    """Extension of time, or a money claim. Print the EOT evidence pack from the delay register and attach it here."""

    _name = "cm.claim"
    _description = "Extension of Time or Claim"
    _inherit = ["cm.contract.change", "cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "id desc"

    name = fields.Char("Reason", required=True)
    kind = fields.Selection([("eot", "Extension of time"), ("cost", "Cost claim")], required=True, default="eot")
    days_claimed = fields.Integer()
    days_granted = fields.Integer(tracking=True)
    amount_claimed = fields.Monetary()
    amount_granted = fields.Monetary(tracking=True)

    _valid = models.Constraint("CHECK(days_claimed >= 0 AND days_granted >= 0 AND amount_claimed >= 0 AND amount_granted >= 0)", "Values cannot be negative.")

    def action_approve(self):
        for rec in self:
            if not (rec.days_granted if rec.kind == "eot" else rec.amount_granted):
                raise UserError(_("Enter what the client granted."))
        self._cm_decide("approved")
