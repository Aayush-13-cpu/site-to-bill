from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    cm_price_jump_pct = fields.Float("Price jump alert %", digits=(5, 2),
                                     help="Warn when a price is this much above the last one paid. Empty: no warning.")


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _cm_price_stats(self, before=None, exclude=None):
        """Latest, lowest and average price paid per stock unit, in company currency, from approved orders (M04-08).

        Net of line discounts, without tax. The average is weighted by quantity.
        """
        self.ensure_one()
        domain = [("product_id", "=", self.id), ("state", "=", "purchase"), ("price_subtotal", ">", 0),
                  ("product_uom_qty", ">", 0), ("company_id", "=", self.env.company.id)]
        if before:
            domain.append(("order_id.date_approve", "<", before))
        if exclude:
            domain.append(("order_id", "not in", exclude.ids))
        # sudo: requesters see price history only as an estimate, never the orders themselves.
        lines = self.env["purchase.order.line"].sudo().search(domain).sorted(
            lambda l: (l.order_id.date_approve or l.create_date, l.id))
        prices = [(line._cm_net_price(), line.product_uom_qty) for line in lines]
        if not prices:
            return {"latest": None, "lowest": None, "average": None, "count": 0}
        return {"latest": prices[-1][0], "lowest": min(p for p, _q in prices), "count": len(prices),
                "average": sum(p * q for p, q in prices) / sum(q for _p, q in prices)}


class CmBoqItem(models.Model):
    _inherit = "cm.boq.item"

    def _cm_budget_left(self):
        """Budget minus costs posted minus open commitments. None when no budget rate is set.

        Stock bought but not yet issued counts as committed, so it is never counted twice with its issue cost.
        """
        self.ensure_one()
        item = self.sudo()
        if not item.budget_rate:
            return None
        costs = self.env["cm.cost.ledger"].costs([("cm_boq_item_id", "=", item.id)])
        lines = self.env["purchase.order.line"].sudo().search([("cm_boq_item_id", "=", item.id), ("state", "=", "purchase")])
        stock = lines.filtered(lambda l: not l.cm_cost_type)
        open_stock = max(sum(l._cm_subtotal() for l in stock) - costs.get("material", 0.0), 0.0)
        open_service = sum(l._cm_subtotal() * max(1 - (l.qty_invoiced / l.product_qty if l.product_qty else 1), 0)
                           for l in lines - stock)
        return item.budget_amount - sum(costs.values()) - open_stock - open_service
