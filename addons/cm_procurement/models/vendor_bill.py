from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare


class AccountMove(models.Model):
    """Three-way match: order, receipt and vendor bill must agree before payment is approved (M04-10, M09-02)."""

    _name = "account.move"
    _inherit = ["account.move", "cm.button.only.mixin"]
    _cm_button_only = ("cm_pay_approved_by_id", "cm_pay_approved_on")

    cm_is_construction = fields.Boolean(compute="_compute_cm_is_construction", store=True)
    cm_match_state = fields.Selection([("none", "No order"), ("matched", "Matched"), ("mismatch", "Mismatch")], "Three-way match",
                                      compute="_compute_cm_match")
    cm_match_note = fields.Text("What does not match", compute="_compute_cm_match")
    cm_pay_approved_by_id = fields.Many2one("res.users", "Payment approved by", readonly=True, copy=False, tracking=True)
    cm_pay_approved_on = fields.Datetime(readonly=True, copy=False)

    @api.depends("move_type", "invoice_line_ids.cm_project_id")
    def _compute_cm_is_construction(self):
        for move in self:
            move.cm_is_construction = move.move_type == "in_invoice" and bool(move.invoice_line_ids.cm_project_id)

    @api.depends("invoice_line_ids.quantity", "invoice_line_ids.price_subtotal", "invoice_line_ids.purchase_line_id.qty_received", "state")
    def _compute_cm_match(self):
        for move in self:
            problems = []
            ordered = move.invoice_line_ids.filtered("purchase_line_id") if move.move_type == "in_invoice" else move.invoice_line_ids[:0]
            for po_line, lines in ordered.grouped("purchase_line_id").items():
                line = po_line.sudo()
                unit, name = line.product_uom_id, line.product_id.display_name or line.name
                others = line.invoice_lines.filtered(lambda l: l.move_id != move and l.move_id.state == "posted")
                billed = sum(l.product_uom_id._compute_quantity(l.quantity, unit) * (-1 if l.move_id.move_type == "in_refund" else 1)
                             for l in (lines | others))
                if float_compare(billed, line.qty_received, precision_rounding=unit.rounding) > 0:
                    problems.append(_("%(item)s: billed %(billed)g %(unit)s, received %(received)g.", item=name, billed=billed,
                                      unit=unit.name, received=line.qty_received))
                ordered_price = line.price_subtotal / line.product_qty if line.product_qty else 0.0
                for bill_line in lines.filtered("quantity"):
                    qty = bill_line.product_uom_id._compute_quantity(bill_line.quantity, unit)
                    price = bill_line.currency_id._convert(bill_line.price_subtotal, line.currency_id, move.company_id,
                                                           move.invoice_date or fields.Date.today()) / qty
                    if line.currency_id.compare_amounts(price * qty, ordered_price * qty) != 0:
                        problems.append(_("%(item)s: billed at %(price).2f, ordered at %(ordered).2f.", item=name, price=price,
                                          ordered=ordered_price))
            move.cm_match_state = "none" if not ordered else "mismatch" if problems else "matched"
            move.cm_match_note = "\n".join(problems)

    def action_cm_approve_payment(self):
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve payments."))
        for move in self:
            if move.move_type != "in_invoice" or move.state != "posted":
                raise UserError(_("Post the vendor bill before approving its payment."))
            if move.cm_match_state == "mismatch":
                raise UserError(_("This bill cannot be approved for payment yet:\n%s", move.cm_match_note))
        self.sudo().write({"cm_pay_approved_by_id": self.env.uid, "cm_pay_approved_on": fields.Datetime.now()})

    def button_draft(self):
        self.filtered("cm_pay_approved_by_id").sudo().write({"cm_pay_approved_by_id": False, "cm_pay_approved_on": False})
        return super().button_draft()


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def reconcile(self):
        """Every way of paying a bill ends here, so this is where an unapproved payment is stopped."""
        paying = self.filtered(lambda l: l.move_id.origin_payment_id or l.statement_line_id)
        blocked = self.move_id.filtered(lambda m: m.cm_is_construction and not m.cm_pay_approved_by_id)
        if paying and blocked:
            raise UserError(_("Payment of %s is not approved yet. The project manager approves it after the order, receipt "
                              "and bill match.", ", ".join(blocked.mapped("display_name"))))
        return super().reconcile()
