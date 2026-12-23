from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools import float_compare


class CmMaterialPlan(models.Model):
    """One row per material per project: required, purchased, received, issued (M04-07, M04-09).

    Daily use, lead time and stockpile date are business settings. Nothing is assumed while they are empty.
    """

    _name = "cm.material.plan"
    _description = "Material Plan"
    _order = "project_id, product_id"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    product_id = fields.Many2one("product.product", "Material", required=True, ondelete="cascade")
    uom_id = fields.Many2one(related="product_id.uom_id")
    daily_use = fields.Float("Daily use", digits="Product Unit", help="Expected use per working day. Empty: days left is not shown.")
    lead_days = fields.Integer("Delivery takes (days)")
    stockpile_by = fields.Date("Stockpile before", help="For example, before the monsoon.")
    required_qty = fields.Float("Required (BOQ)", digits="Product Unit", compute="_compute_status")
    purchased_qty = fields.Float("Ordered", digits="Product Unit", compute="_compute_status")
    received_qty = fields.Float("Received", digits="Product Unit", compute="_compute_status")
    issued_qty = fields.Float("Issued", digits="Product Unit", compute="_compute_status")
    on_hand = fields.Float("On site", digits="Product Unit", compute="_compute_status")
    days_left = fields.Float(digits=(16, 1), compute="_compute_status")
    days_known = fields.Boolean(compute="_compute_status")
    alert = fields.Char(compute="_compute_status")

    _unique_row = models.Constraint("UNIQUE(project_id, product_id)", "This material is already planned for the project.")
    _valid = models.Constraint("CHECK(daily_use >= 0 AND lead_days >= 0)", "Values cannot be negative.")

    @api.model
    def _cm_ensure(self, project, products=None):
        """Create missing rows for recipe materials and ordered materials."""
        recipes = self.env["cm.recipe.line"].sudo().search([("project_id", "=", project.id)]).product_id
        wanted = recipes | (products or self.env["product.product"])
        have = self.sudo().search([("project_id", "=", project.id)]).product_id
        # sudo: rows are derived from recipes and orders the caller already handled.
        return self.sudo().create([{"project_id": project.id, "product_id": p.id} for p in wanted - have if p.type == "consu"])

    @api.model
    def action_open(self):
        for project in self.env["cm.recipe.line"].search([]).project_id:
            self._cm_ensure(project)
        return self.env["ir.actions.act_window"]._for_xml_id("cm_procurement.cm_material_plan_action")

    def _compute_status(self):
        today = fields.Date.context_today(self)
        for project, rows in self.grouped("project_id").items():
            products = rows.product_id
            stock = self.env["cm.supply"].stock(products, project)
            orders = {p.id: (o, r) for p, o, r in self.env["purchase.order.line"].sudo()._read_group(
                [("order_id.cm_project_id", "=", project.id), ("state", "=", "purchase"), ("product_id", "in", products.ids)],
                ["product_id"], ["product_uom_qty:sum", "qty_received:sum"])}
            issued = {p.id: q for p, q in self.env["account.analytic.line"].sudo()._read_group(
                [("cm_project_id", "=", project.id), ("cm_cost_type", "in", ("material", "crusher")),
                 ("product_id", "in", products.ids)], ["product_id"], ["unit_amount:sum"])}
            recipes = self.env["cm.recipe.line"].sudo().search([("project_id", "=", project.id), ("product_id", "in", products.ids)])
            for row in rows:
                product, rounding = row.product_id, row.product_id.uom_id.rounding
                row.required_qty = sum(line.uom_id._compute_quantity(line.allowance_qty, product.uom_id)
                                       for line in recipes if line.product_id == product)
                row.purchased_qty, row.received_qty = orders.get(product.id, (0.0, 0.0))
                row.issued_qty, row.on_hand = issued.get(product.id, 0.0), stock.get(product.id, 0.0)
                row.days_known = row.daily_use > 0
                row.days_left = row.on_hand / row.daily_use if row.days_known else 0.0
                alerts = []
                if row.days_known and row.lead_days and row.days_left < row.lead_days:
                    alerts.append(_("Reorder: %(left).1f days left, delivery takes %(lead)s", left=row.days_left, lead=row.lead_days))
                if row.required_qty and float_compare(row.issued_qty, row.required_qty, precision_rounding=rounding) > 0:
                    alerts.append(_("Issued more than the BOQ allowance"))
                if row.required_qty and float_compare(row.purchased_qty, row.required_qty, precision_rounding=rounding) > 0:
                    alerts.append(_("Ordered more than the BOQ needs"))
                if row.stockpile_by and today <= row.stockpile_by <= today + timedelta(days=max(row.lead_days, 1) + 30) \
                        and float_compare(row.received_qty, row.required_qty, precision_rounding=rounding) < 0:
                    alerts.append(_("Stockpile before %s", row.stockpile_by))
                row.alert = " · ".join(alerts)
