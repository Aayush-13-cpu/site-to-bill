from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.cm_base.bikram_sambat import bs_date_field
from odoo.addons.cm_site_app.models.cm_sync_operation import ACTIONS

ACTIONS["expense.upsert"] = lambda env, payload: env["cm.site.expense"]._cm_sync_push(payload)
KINDS = [("cash", "Cash paid"), ("bill", "Vendor bill received"), ("advance", "Advance given")]


class CmSiteExpense(models.Model):
    """Daily expense and payable note from site (M10-05): cash paid, bills received, advances."""

    _name = "cm.site.expense"
    _description = "Site Expense"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "date desc, id desc"

    client_uuid = fields.Char(copy=False, index=True)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today)
    date_bs = bs_date_field("date", "date_bs")
    kind = fields.Selection(KINDS, required=True, default="cash")
    name = fields.Char("What for", required=True)
    amount = fields.Monetary(required=True, tracking=True)
    partner_id = fields.Many2one("res.partner", "Paid to")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', project_id)]")
    cost_code_id = fields.Many2one("cm.cost.code", "Cost code", domain="[('project_id', '=', project_id)]", compute="_compute_cost_code", store=True, readonly=False)
    state = fields.Selection([("draft", "Draft"), ("submitted", "Sent to finance"), ("approved", "Posted"), ("rejected", "Rejected")], default="draft", readonly=True, copy=False, tracking=True)
    reject_reason = fields.Char(readonly=True, copy=False)
    move_id = fields.Many2one("account.move", "Accounting entry", readonly=True, copy=False)

    _unique_uuid = models.Constraint("UNIQUE(client_uuid)", "This expense was already synced.")
    _amount_positive = models.Constraint("CHECK(amount > 0)", "The amount must be more than zero.")

    @api.depends("boq_item_id")
    def _compute_cost_code(self):
        for rec in self:
            rec.cost_code_id = rec.boq_item_id.cost_code_id or rec.cost_code_id

    @api.constrains("project_id", "boq_item_id", "cost_code_id")
    def _check_project(self):
        if any((r.boq_item_id and r.boq_item_id.project_id != r.project_id) or (r.cost_code_id and r.cost_code_id.project_id != r.project_id) for r in self):
            raise ValidationError(_("Work item and cost code must belong to the same project."))

    def write(self, vals):
        if not self.env.su and ({"state", "move_id", "reject_reason"} & set(vals) or (any(not k.startswith("message_") for k in vals) and any(r.state not in ("draft", "rejected") for r in self))):
            raise UserError(_("This expense was already sent and can no longer be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(r.state != "draft" for r in self):
            raise UserError(_("Only a draft can be deleted."))

    def action_submit(self):
        for rec in self:
            if rec.state not in ("draft", "rejected"):
                raise UserError(_("Only a draft can be sent."))
            if rec.kind != "advance" and not rec.cost_code_id:
                raise UserError(_("Choose the work item or cost code."))
            if rec.kind != "advance" and not rec.boq_item_id and not rec.cost_code_id.is_overhead:
                raise UserError(_("%s is not an overhead code, so choose a work item.", rec.cost_code_id.code))
            rec.company_id._cm_check_open(rec.date)
        self.sudo().write({"state": "submitted", "reject_reason": False})

    def _require_finance(self):
        if not self.env.su and not self.env.user.has_group("cm_ledger.group_accountant"):
            raise AccessError(_("Only finance can do this."))

    def cm_reject(self, reason):
        self._require_finance()
        if not (reason or "").strip() or any(r.state != "submitted" for r in self):
            raise UserError(_("Give a reason for a submitted expense."))
        self.sudo().write({"state": "rejected", "reject_reason": reason.strip()})

    def action_reject(self):
        return self.env["cm.reason.wizard"]._cm_open(self, "cm_reject", _("Reject expense"))

    def action_post(self):
        self._require_finance()
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("Only a submitted expense can be posted."))
            company, label = rec.company_id, f"{rec.project_id.name} · {rec.name}"
            if rec.kind == "bill":
                if not rec.partner_id:
                    raise UserError(_("Choose the vendor of this bill."))
                company._cm_need("cm_site_expense_account_id")
                # Draft: finance checks it, and payment needs the manager. The bill line carries the project cost.
                move = self.env["account.move"].create({
                    "move_type": "in_invoice", "partner_id": rec.partner_id.id, "invoice_date": rec.date, "ref": label,
                    "invoice_line_ids": [(0, 0, {"name": rec.name, "quantity": 1, "price_unit": rec.amount, "account_id": company.cm_site_expense_account_id.id, "tax_ids": [(5,)],
                                                 "cm_project_id": rec.project_id.id, "cm_boq_item_id": rec.boq_item_id.id, "cm_cost_code_id": rec.cost_code_id.id, "cm_cost_type": "expense"})]})
            else:
                name = "cm_worker_advance_account_id" if rec.kind == "advance" else "cm_site_expense_account_id"
                company._cm_need(name)
                journal = company._cm_bank(("cash",)) if self.env["account.journal"].search_count([("type", "=", "cash"), ("company_id", "=", company.id)]) else company._cm_bank()
                move = company._cm_entry(rec.date, label, [(company[name], rec.name, rec.amount, rec.partner_id), (journal.default_account_id, rec.name, -rec.amount, None)], journal)
                if rec.kind == "cash":
                    self.env["cm.cost.ledger"].post({
                        "event_id": f"expense:{rec.id}", "project_id": rec.project_id.id, "boq_item_id": rec.boq_item_id.id, "cost_code_id": rec.cost_code_id.id, "date": rec.date,
                        "cost_type": "expense" if rec.boq_item_id else "overhead", "amount": rec.amount, "name": rec.name, "partner_id": rec.partner_id.id,
                        "source_model": rec._name, "source_id": rec.id})
            rec.sudo().write({"state": "approved", "move_id": move.id})

    @api.model
    def _cm_sync_push(self, data):
        """Sync action `expense.upsert`."""
        uuid = data.get("uuid") if isinstance(data, dict) else None
        if not isinstance(uuid, str) or not 0 < len(uuid) <= 64:
            raise UserError(_("Invalid expense."))
        try:
            vals = {"project_id": int(data["project_id"]), "date": fields.Date.to_date(data["date"]), "kind": data["kind"], "amount": float(data["amount"]),
                    "name": str(data.get("description") or "")[:200], "boq_item_id": int(data.get("boq_item_id") or 0) or False}
            if data.get("cost_code_id"):  # left out, it follows the work item
                vals["cost_code_id"] = int(data["cost_code_id"])
        except (KeyError, TypeError, ValueError) as error:
            raise UserError(_("Invalid expense: %s.", error)) from None
        rec = self.search([("client_uuid", "=", uuid)], limit=1)
        if rec and rec.state not in ("draft", "rejected"):
            return {"id": rec.id, "state": rec.state, "error": _("This expense was already sent and can no longer be changed.")}
        if rec:
            rec.write(vals)
        else:
            rec = self.create({**vals, "client_uuid": uuid})
        if data.get("submit"):
            rec.action_submit()
        return {"id": rec.id, "state": rec.state}


class CmSyncOperation(models.Model):
    _inherit = "cm.sync.operation"

    @api.model
    def _cm_attachable(self):
        return {**super()._cm_attachable(), "cm.site.expense": "client_uuid"}
