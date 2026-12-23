from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field


class CmTender(models.Model):
    """Bid tracking, including public bids on e-GP (M02-02). The e-GP number is typed in: no portal is read or scraped."""

    _name = "cm.tender"
    _description = "Tender"
    _inherit = ["mail.thread", "mail.activity.mixin", "cm.audit.mixin"]
    _order = "deadline desc, id desc"

    name = fields.Char("Work", required=True, tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", "Client", required=True)
    source = fields.Selection([("egp", "e-GP portal"), ("private", "Private invitation"), ("other", "Other")], required=True, default="egp")
    reference = fields.Char("Notice or e-GP number", tracking=True)
    deadline = fields.Datetime("Submit before", required=True, tracking=True)
    opening = fields.Datetime("Bid opening")
    client_estimate = fields.Monetary("Client's estimate")
    bid_amount = fields.Monetary(tracking=True)
    state = fields.Selection([("preparing", "Preparing"), ("submitted", "Submitted"), ("won", "Won"), ("lost", "Lost"), ("dropped", "Not bidding")], default="preparing", required=True, tracking=True)
    result_note = fields.Char("Why won or lost", tracking=True)
    project_id = fields.Many2one("project.project", "Project", readonly=True, copy=False)
    estimate_ids = fields.One2many("cm.estimate", "tender_id", "Estimates")
    guarantee_ids = fields.One2many("cm.guarantee", "tender_id", "Bid security")

    def action_submitted(self):
        for rec in self:
            if rec.bid_amount <= 0:
                raise UserError(_("Enter the bid amount first."))
            rec.state = "submitted"

    def action_won(self):
        """Opens the project and its contract. The approved estimate then supplies the BOQ and budget rates."""
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("Only a submitted bid can be won."))
            # sudo: a QS records the result; creating projects is otherwise the manager's right.
            project = self.env["project.project"].sudo().create({"name": rec.name, "partner_id": rec.partner_id.id, "company_id": rec.company_id.id})
            project.message_subscribe(self.env.user.partner_id.ids)  # whoever won it may go on with it
            rec.write({"state": "won", "project_id": project.id})
            self.env["cm.contract"].create({"name": rec.reference or rec.name, "project_id": project.id, "partner_id": rec.partner_id.id, "amount": rec.bid_amount, "tender_id": rec.id})
            rec.estimate_ids.filtered(lambda e: e.state == "approved")[:1]._cm_apply(project)


class CmGuarantee(models.Model):
    """Bid, performance and advance guarantees, and insurance: amount, expiry, bank charges (M02-04)."""

    _name = "cm.guarantee"
    _description = "Guarantee or Insurance"
    _inherit = ["mail.thread", "cm.audit.mixin"]
    _order = "expiry, id"

    name = fields.Char("Number", required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    kind = fields.Selection([("bid", "Bid security"), ("performance", "Performance guarantee"), ("advance", "Advance payment guarantee"), ("retention", "Retention guarantee"), ("insurance", "Insurance policy")], required=True)
    partner_id = fields.Many2one("res.partner", "Bank or insurer", required=True)
    tender_id = fields.Many2one("cm.tender")
    contract_id = fields.Many2one("cm.contract")
    amount = fields.Monetary(required=True)
    issue_date = fields.Date(required=True, default=fields.Date.context_today)
    expiry = fields.Date(required=True, tracking=True)
    expiry_bs = bs_date_field("expiry", "expiry_bs", "Expiry (BS)")
    warn_days = fields.Integer("Warn before (days)", default=30)
    charge = fields.Monetary("Bank charge or premium")
    cost_code_id = fields.Many2one("cm.cost.code", "Cost code", help="An overhead code of the project, so the charge reaches the project's cost.")
    charge_move_id = fields.Many2one("account.move", "Charge posted in", readonly=True, copy=False)
    state = fields.Selection([("active", "Active"), ("released", "Returned")], default="active", required=True, tracking=True)

    _dates = models.Constraint("CHECK(expiry >= issue_date)", "It must expire after it is issued.")

    @api.ondelete(at_uninstall=False)
    def _unlink_only_uncharged(self):
        if self.charge_move_id:
            raise UserError(_("Its bank charge is already posted, so it cannot be deleted. Mark it as returned."))

    def action_release(self):
        self.write({"state": "released"})

    def action_post_charge(self):
        for rec in self:
            if rec.charge_move_id or rec.charge <= 0:
                raise UserError(_("There is no charge to post."))
            company = rec.company_id
            company._cm_need("cm_interest_account_id")
            bank = company._cm_bank(("bank",))
            label = _("Charge for %s", rec.name)
            move = company._cm_entry(rec.issue_date, label, [(company.cm_interest_account_id, label, rec.charge, rec.partner_id), (bank.default_account_id, label, -rec.charge, None)], bank)
            if rec.cost_code_id:
                self.env["cm.cost.ledger"].post({"event_id": f"guarantee:{rec.id}", "project_id": rec.cost_code_id.project_id.id, "cost_code_id": rec.cost_code_id.id, "date": rec.issue_date,
                                                 "cost_type": "finance", "amount": rec.charge, "name": label, "source_model": rec._name, "source_id": rec.id})
            rec.charge_move_id = move.id
