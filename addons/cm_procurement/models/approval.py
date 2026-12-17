from odoo import _, api, models
from odoo.exceptions import UserError


class CmApproval(models.AbstractModel):
    """What waits for a manager, and the decision, for the office and the phone (X-10).

    A decision queued offline is only an intent: the same checks run again here when it arrives.
    """

    _name = "cm.approval"
    _description = "Manager Approvals"

    @api.model
    def _kinds(self):
        """kind -> (model, domain, approve method, reject method). Other modules extend this."""
        return {
            "requisition": ("cm.requisition", [("state", "=", "submitted")], "action_approve", "cm_reject"),
            "purchase_order": ("purchase.order", [("state", "=", "to approve"), ("cm_project_id", "!=", False)],
                               "button_approve", "cm_reject"),
            "bill": ("account.move", [("cm_is_construction", "=", True), ("state", "=", "posted"), ("cm_pay_approved_by_id", "=", False),
                                      ("payment_state", "in", ("not_paid", "partial"))], "action_cm_approve_payment", None),
        }

    @api.model
    def _summary(self, kind, record):
        """Item, quantity, price and budget left: what the manager needs to decide (PRD M04)."""
        money = record.company_id.currency_id
        if kind == "requisition":
            return {"title": f"{record.name} · {record.boq_item_id.display_name}", "project": record.project_id.name,
                    "urgent": record.priority == "urgent", "needed_by": str(record.needed_by), "note": record.note or "",
                    "lines": [{"name": l.product_id.display_name, "qty": l.quantity, "unit": l.uom_id.name, "route": l.route}
                              for l in record.line_ids],
                    "amount": record.estimated_cost or None, "budget_left": record.budget_left if record.budget_known else None}
        if kind == "purchase_order":
            items = record.order_line.cm_boq_item_id
            left = [item._cm_budget_left() for item in items]
            return {"title": f"{record.name} · {record.partner_id.display_name}", "project": record.cm_project_id.name,
                    "lines": [{"name": l.product_id.display_name or l.name, "qty": l.product_qty, "unit": l.product_uom_id.name,
                               "price": l.price_unit, "last_price": l.cm_last_price or None, "price_jump": l.cm_price_jump}
                              for l in record.order_line],
                    "note": record.cm_choice_reason or "", "quotes": record.cm_quote_count, "amount": record.amount_total,
                    "budget_left": money.round(sum(left)) if left and None not in left else None}
        return {"title": f"{record.ref or record.name} · {record.partner_id.display_name}",
                "project": ", ".join(record.invoice_line_ids.cm_project_id.mapped("name")), "amount": record.amount_residual,
                "lines": [{"name": l.name, "qty": l.quantity, "unit": l.product_uom_id.name or "", "price": l.price_unit}
                          for l in record.invoice_line_ids if l.display_type == "product"],
                "note": record.cm_match_note or "", "blocked": record.cm_match_state == "mismatch", "budget_left": None}

    @api.model
    def waiting(self, limit=50):
        if not self.env.user.has_group("cm_base.group_pm"):
            return []
        return [{"kind": kind, "id": record.id, **self._summary(kind, record)}
                for kind, (model, domain, _ok, _no) in self._kinds().items()
                for record in self.env[model].search(domain, limit=limit, order="priority desc, needed_by, id" if kind == "requisition" else None)]

    @api.model
    def decide(self, data):
        """Sync action `approval.decide`: {"kind", "id", "approve", "reason"?}."""
        if not isinstance(data, dict) or data.get("kind") not in self._kinds() or not isinstance(data.get("approve"), bool):
            raise UserError(_("Invalid decision."))
        model, domain, approve, reject = self._kinds()[data["kind"]]
        try:
            record = self.env[model].browse(int(data["id"])).exists()
        except (KeyError, TypeError, ValueError):
            raise UserError(_("Invalid decision.")) from None
        if not record or not record.filtered_domain(domain):
            return {"error": _("This was already decided or changed in the office. Refresh the list.")}
        if data["approve"]:
            getattr(record, approve)()
        elif reject:
            getattr(record, reject)(data.get("reason"))
        else:
            raise UserError(_("Ask the office to correct the bill instead."))
        return {"id": record.id, "state": record.state}
