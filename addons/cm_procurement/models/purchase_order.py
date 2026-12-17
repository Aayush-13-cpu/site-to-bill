from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.cm_ledger.models.cost_line import COST_TYPES


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "cm.button.only.mixin"]
    _cm_button_only = ("cm_chosen", "cm_choice_reason")

    cm_project_id = fields.Many2one("project.project", "Construction project", index=True, tracking=True)
    cm_requisition_id = fields.Many2one("cm.requisition", "Material request", index=True, readonly=True, copy=False)
    cm_chosen = fields.Boolean("Chosen quote", readonly=True, copy=False, tracking=True)
    cm_choice_reason = fields.Char("Why this vendor", readonly=True, copy=False, tracking=True)
    cm_quote_count = fields.Integer("Quotes compared", compute="_compute_cm_quote_count")
    cm_price_warning = fields.Boolean("Price jump", compute="_compute_cm_price_warning")

    @api.depends("cm_requisition_id.order_ids.state", "cm_requisition_id.order_ids.amount_untaxed")
    def _compute_cm_quote_count(self):
        for order in self:
            quotes = order.cm_requisition_id.order_ids.filtered(lambda o: o.amount_untaxed > 0)
            order.cm_quote_count = len(quotes)

    @api.depends("order_line.price_unit")
    def _compute_cm_price_warning(self):
        for order in self:
            order.cm_price_warning = any(line.cm_price_jump for line in order.order_line)

    def cm_choose(self, reason):
        """Record the chosen vendor and why (M04-05)."""
        self.ensure_one()
        self.check_access("write")
        if not self.cm_requisition_id:
            raise UserError(_("This order has no material request to compare quotes for."))
        if not (reason or "").strip():
            raise UserError(_("Say why this vendor was chosen."))
        if self.state not in ("draft", "sent") or self.amount_untaxed <= 0:
            raise UserError(_("Enter this vendor's prices first."))
        self.cm_requisition_id.order_ids.filtered("cm_chosen").sudo().write({"cm_chosen": False, "cm_choice_reason": False})
        self.sudo().write({"cm_chosen": True, "cm_choice_reason": reason.strip()})
        if self.cm_quote_count < 3:
            self.message_post(body=_("Only %s quote(s) were compared.", self.cm_quote_count))

    def action_choose(self):
        return self.env["cm.reason.wizard"]._cm_open(self, "cm_choose", _("Choose this quote"))

    def _cm_needs_manager(self):
        return self.filtered(lambda o: o.cm_project_id or o.cm_requisition_id)

    def _cm_check_terms(self):
        """From the moment an order waits for approval, only the manager changes what is being approved."""
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm") and self._cm_needs_manager().filtered(lambda o: o.state in ("to approve", "purchase")):
            raise AccessError(_("This order is waiting for approval or approved. Only the project manager can change it."))

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._cm_check_terms()
        orders.partner_id.filtered(lambda v: not v.supplier_rank).sudo().supplier_rank = 1  # Odoo lists a vendor only from here on
        return orders

    def write(self, vals):
        if vals.get("state") in ("to approve", "purchase"):
            if any(o.cm_requisition_id and not o.cm_chosen for o in self):
                raise UserError(_("Choose a quote and record the reason before ordering."))
            if vals["state"] == "purchase" and not self.env.su and any(not o._approval_allowed() for o in self._cm_needs_manager()):
                raise AccessError(_("Only the project manager can approve this order."))
        if {"partner_id", "currency_id", "company_id", "cm_project_id", "cm_requisition_id"} & set(vals):
            self._cm_check_terms()
        return super().write(vals)

    def _approval_allowed(self):
        # No amount limit is configured (PROGRESS.md Q1), so every construction order needs a manager.
        if self._cm_needs_manager():
            return self.env.user.has_group("cm_base.group_pm")
        return super()._approval_allowed()

    def button_approve(self, force=False):
        if not self.env.su and any(not o._approval_allowed() for o in self._cm_needs_manager()):
            raise AccessError(_("Only the project manager can approve this order."))  # core would silently do nothing
        result = super().button_approve(force=force)
        for order in self.filtered(lambda o: o.state == "purchase" and o.cm_requisition_id):
            (order.cm_requisition_id.order_ids - order).filtered(lambda o: o.state in ("draft", "sent")).button_cancel()
        for order in self.filtered("cm_project_id"):
            self.env["cm.material.plan"]._cm_ensure(order.cm_project_id, order.order_line.product_id)
        return result

    def cm_reject(self, reason):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can reject this order."))
        if not (reason or "").strip():
            raise UserError(_("Give a reason."))
        if self.state != "to approve":
            raise UserError(_("This order is not waiting for approval."))
        self.sudo().write({"state": "draft", "cm_chosen": False})
        self.message_post(body=_("Order rejected: %s", reason.strip()))

    def action_reject(self):
        return self.env["cm.reason.wizard"]._cm_open(self, "cm_reject", _("Reject order"))


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    cm_requisition_line_id = fields.Many2one("cm.requisition.line", "Request line", index=True, readonly=True, copy=False)
    cm_boq_item_id = fields.Many2one("cm.boq.item", "Work item", index=True)
    cm_cost_type = fields.Selection(COST_TYPES, "Cost type", help="Only for services charged directly to the work item. "
                                    "Stock items stay empty: their cost is posted when issued.")
    cm_last_price = fields.Float("Last price", compute="_compute_cm_price_history", digits="Product Price")
    cm_low_price = fields.Float("Lowest", compute="_compute_cm_price_history", digits="Product Price")
    cm_avg_price = fields.Float("Average", compute="_compute_cm_price_history", digits="Product Price")
    cm_price_jump = fields.Boolean("Price jump", compute="_compute_cm_price_history")

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.order_id._cm_check_terms()
        return lines

    def write(self, vals):
        terms = {"order_id", "product_id", "product_qty", "product_uom_id", "price_unit", "discount", "tax_ids", "cm_boq_item_id", "cm_cost_type", "cm_requisition_line_id"} & set(vals)
        if terms:
            self.order_id._cm_check_terms()
        result = super().write(vals)
        if terms:
            self.order_id._cm_check_terms()  # it may have moved to an approved order
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_open_terms(self):
        self.order_id._cm_check_terms()

    def _cm_to_company(self, amount):
        self.ensure_one()
        order = self.order_id
        return order.currency_id._convert(amount, order.company_id.currency_id, order.company_id,
                                          order.date_approve or order.date_order or fields.Date.today())

    def _cm_subtotal(self):
        return self._cm_to_company(self.price_subtotal)

    def _cm_net_price(self):
        """Price per stock unit after discount, without tax, in company currency."""
        return self._cm_subtotal() / self.product_uom_qty if self.product_uom_qty else 0.0

    @api.depends("product_id", "price_unit", "product_qty", "discount")
    def _compute_cm_price_history(self):
        for line in self:
            stats = line.product_id._cm_price_stats(exclude=line.order_id._origin) if line.product_id else {}
            line.cm_last_price = stats.get("latest") or 0.0
            line.cm_low_price = stats.get("lowest") or 0.0
            line.cm_avg_price = stats.get("average") or 0.0
            limit = line.company_id.cm_price_jump_pct
            line.cm_price_jump = bool(limit and line.cm_last_price
                                      and line._cm_net_price() > line.cm_last_price * (1 + limit / 100))

    def _prepare_account_move_line(self, move=False):
        vals = super()._prepare_account_move_line(move=move)
        if self.order_id.cm_project_id:
            vals.update(cm_project_id=self.order_id.cm_project_id.id, cm_boq_item_id=self.cm_boq_item_id.id,
                        cm_cost_type=self.cm_cost_type)
        return vals
