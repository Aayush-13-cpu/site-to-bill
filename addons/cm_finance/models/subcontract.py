from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare


class CmSubcontract(models.Model):
    """Work order with a subcontractor: measured work, bills, retention, payments (M09-01)."""

    _name = "cm.subcontract"
    _description = "Subcontract Work Order"
    _inherit = ["cm.draft.mixin", "mail.thread", "cm.audit.mixin"]
    _order = "id desc"

    name = fields.Char("Work order", required=True, copy=False)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", "Subcontractor", required=True, tracking=True)
    work_type = fields.Selection([("piling", "Piling"), ("earthwork", "Earthwork"), ("masonry", "Masonry"), ("electrical", "Electrical"), ("other", "Other")], required=True)
    retention_pct = fields.Float("Retention %", digits=(5, 2), help="As agreed in this work order.", tracking=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved"), ("closed", "Closed")], default="draft", readonly=True, copy=False, tracking=True)
    line_ids = fields.One2many("cm.subcontract.line", "subcontract_id", "Work")
    measure_ids = fields.One2many("cm.subcontract.measure", "subcontract_id", "Measurements")
    move_ids = fields.One2many("account.move", "cm_subcontract_id", "Bills")
    amount = fields.Monetary(compute="_compute_amounts")
    billed = fields.Monetary(compute="_compute_amounts", help="Value of work billed, before retention.")
    paid = fields.Monetary(compute="_compute_amounts")
    to_pay = fields.Monetary("Outstanding", compute="_compute_amounts")
    retention_held = fields.Monetary(compute="_compute_amounts")

    _unique_name = models.Constraint("UNIQUE(company_id, name)", "This work order number already exists.")
    _retention_valid = models.Constraint("CHECK(retention_pct >= 0 AND retention_pct <= 100)", "Retention must be 0 to 100%.")

    @api.depends("line_ids.amount", "move_ids.state", "move_ids.amount_residual", "move_ids.amount_total")
    def _compute_amounts(self):
        for rec in self:
            posted = rec.move_ids.sudo().filtered(lambda m: m.state == "posted")
            work = posted.invoice_line_ids.filtered("cm_subcontract_measure_ids")
            held = posted.invoice_line_ids.filtered(lambda l: l.account_id == rec.company_id.cm_sub_retention_account_id)
            rec.amount = sum(rec.line_ids.mapped("amount"))
            rec.billed = sum(work.mapped("price_subtotal"))
            rec.retention_held = -sum(held.mapped("price_subtotal"))
            rec.to_pay = sum(posted.mapped("amount_residual"))
            rec.paid = sum(posted.mapped("amount_total")) - rec.to_pay

    def write(self, vals):
        if not self.env.su and ("state" in vals or (set(vals) & {"partner_id", "project_id", "retention_pct"} and any(r.state != "draft" for r in self))):
            raise UserError(_("An approved work order is locked."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(r.state != "draft" for r in self):
            raise UserError(_("Only a draft work order can be deleted."))

    def action_approve(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve a work order."))
        if any(r.state != "draft" or not r.line_ids for r in self):
            raise UserError(_("Add the agreed work and rates first."))
        self.sudo().write({"state": "approved"})

    def action_create_bill(self):
        """Vendor bill for approved, unbilled measurements, with retention held back. Payment still needs approval."""
        self.ensure_one()
        measures = self.measure_ids.filtered(lambda m: m.state == "approved" and not m.move_line_id)
        if self.state != "approved" or not measures:
            raise UserError(_("There is no approved, unbilled measurement."))
        company = self.company_id
        company._cm_need("cm_sub_expense_account_id", *(["cm_sub_retention_account_id"] if self.retention_pct else []))
        lines, work = [], 0.0
        for line, mine in measures.grouped("line_id").items():
            qty = sum(mine.mapped("quantity"))
            work += self.currency_id.round(qty * line.rate)
            lines.append((0, 0, {"name": line.boq_item_id.display_name, "quantity": qty, "price_unit": line.rate, "tax_ids": [(5,)],
                                 "account_id": company.cm_sub_expense_account_id.id, "cm_project_id": self.project_id.id, "cm_boq_item_id": line.boq_item_id.id,
                                 "cm_cost_type": "subcontract", "cm_subcontract_measure_ids": [(6, 0, mine.ids)]}))
        retention = self.currency_id.round(work * self.retention_pct / 100)
        if retention:
            lines.append((0, 0, {"name": _("Retention %s%%", f"{self.retention_pct:g}"), "quantity": 1, "price_unit": -retention, "tax_ids": [(5,)], "cm_project_id": self.project_id.id,
                                 "account_id": company.cm_sub_retention_account_id.id}))
        # sudo: a QS prepares the bill from measurements but has no general access to accounting.
        move = self.env["account.move"].sudo().create({"move_type": "in_invoice", "partner_id": self.partner_id.id, "company_id": company.id,
                                                       "cm_subcontract_id": self.id, "invoice_date": fields.Date.context_today(self), "invoice_line_ids": lines})
        return move

    def action_release_retention(self):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can release retention."))
        if self.retention_held <= 0:
            raise UserError(_("No retention is held."))
        return self.env["account.move"].sudo().create({
            "move_type": "in_invoice", "partner_id": self.partner_id.id, "cm_subcontract_id": self.id, "invoice_date": fields.Date.context_today(self),
            "invoice_line_ids": [(0, 0, {"name": _("Retention released"), "quantity": 1, "price_unit": self.retention_held, "tax_ids": [(5,)], "cm_project_id": self.project_id.id,
                                         "account_id": self.company_id.cm_sub_retention_account_id.id})]})


class CmSubcontractLine(models.Model):
    _name = "cm.subcontract.line"
    _description = "Subcontract Work"
    _inherit = ["cm.line.lock.mixin", "cm.audit.mixin"]

    subcontract_id = fields.Many2one("cm.subcontract", required=True, index=True, ondelete="cascade")
    project_id = fields.Many2one(related="subcontract_id.project_id")
    currency_id = fields.Many2one(related="subcontract_id.currency_id")
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", required=True, ondelete="restrict", domain="[('project_id', '=', project_id)]")
    unit = fields.Char(related="boq_item_id.unit")
    quantity = fields.Float(digits="Product Unit", required=True)
    rate = fields.Monetary(required=True)
    amount = fields.Monetary(compute="_compute_amount", store=True)
    measured = fields.Float(digits="Product Unit", compute="_compute_measured")
    measure_ids = fields.One2many("cm.subcontract.measure", "line_id")

    _valid = models.Constraint("CHECK(quantity > 0 AND rate > 0)", "Quantity and rate must be more than zero.")

    @api.depends("quantity", "rate")
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.rate

    @api.depends("measure_ids.quantity", "measure_ids.state")
    def _compute_measured(self):
        for line in self:
            line.measured = sum(line.measure_ids.filtered(lambda m: m.state == "approved").mapped("quantity"))

    @api.depends("boq_item_id")
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.boq_item_id.display_name

    def _cm_lock_reason(self):
        return any(l.subcontract_id.state != "draft" for l in self) and _("An approved work order is locked.")


class CmSubcontractMeasure(models.Model):
    _name = "cm.subcontract.measure"
    _description = "Subcontract Measurement"
    _inherit = ["cm.draft.mixin", "cm.audit.mixin"]
    _order = "date, id"

    subcontract_id = fields.Many2one("cm.subcontract", required=True, index=True, ondelete="restrict")
    line_id = fields.Many2one("cm.subcontract.line", "Work", required=True, ondelete="restrict", domain="[('subcontract_id', '=', subcontract_id)]")
    date = fields.Date(required=True, default=fields.Date.context_today)
    quantity = fields.Float(digits="Product Unit", required=True)
    state = fields.Selection([("draft", "Draft"), ("approved", "Approved")], default="draft", readonly=True, copy=False)
    move_line_id = fields.Many2one("account.move.line", "Billed in", readonly=True, copy=False, ondelete="set null")

    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Measured quantity must be more than zero.")

    @api.constrains("line_id", "subcontract_id")
    def _check_line(self):
        if any(m.line_id.subcontract_id != m.subcontract_id for m in self):
            raise ValidationError(_("The work belongs to another work order."))

    def action_approve(self):
        for m in self:
            if m.subcontract_id.state != "approved":
                raise UserError(_("Approve the work order first."))
            m.subcontract_id.company_id._cm_check_open(m.date)
            if float_compare(m.line_id.measured + m.quantity, m.line_id.quantity, precision_digits=3) > 0:
                raise UserError(_("%(work)s: %(total)g measured, only %(agreed)g agreed. Change the work order first.", work=m.line_id.display_name,
                                  total=m.line_id.measured + m.quantity, agreed=m.line_id.quantity))
            m.sudo().write({"state": "approved"})

    def write(self, vals):
        if not self.env.su and ({"state", "move_line_id"} & set(vals) or any(m.state != "draft" for m in self)):
            raise UserError(_("An approved measurement is locked."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(m.state != "draft" for m in self):
            raise UserError(_("An approved measurement is locked."))


class AccountMove(models.Model):
    _inherit = "account.move"

    cm_subcontract_id = fields.Many2one("cm.subcontract", "Work order", index=True, readonly=True, copy=False)

    @api.depends("cm_subcontract_id")
    def _compute_cm_is_construction(self):
        super()._compute_cm_is_construction()
        for move in self.filtered("cm_subcontract_id"):
            move.cm_is_construction = True

    @api.depends("cm_subcontract_id", "invoice_line_ids.cm_subcontract_measure_ids")
    def _compute_cm_match(self):
        """Subcontract bills are matched against approved measurements, as goods are against receipts."""
        super()._compute_cm_match()
        for move in self.filtered("cm_subcontract_id"):
            problems = []
            for line in move.invoice_line_ids.filtered("cm_subcontract_measure_ids"):
                measured, rate = sum(line.cm_subcontract_measure_ids.mapped("quantity")), line.cm_subcontract_measure_ids.line_id[:1].rate
                if float_compare(line.quantity, measured, precision_digits=3) or move.currency_id.compare_amounts(line.price_unit, rate):
                    problems.append(_("%(work)s: billed %(billed)g at %(price)s, measured %(measured)g at %(rate)s.", work=line.name, billed=line.quantity,
                                      price=line.price_unit, measured=measured, rate=rate))
            move.cm_match_state = "mismatch" if problems else "matched"
            move.cm_match_note = "\n".join(problems)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    cm_subcontract_measure_ids = fields.One2many("cm.subcontract.measure", "move_line_id", "Measurements")
