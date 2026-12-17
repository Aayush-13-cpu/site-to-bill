from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.addons.cm_base.bikram_sambat import bs_date_field


class CmCrusherDispatch(models.Model):
    """Crusher dispatch: decreases grade stock, creates a linked stock.picking to destination (M07-02)."""

    _name = "cm.crusher.dispatch"
    _description = "Crusher Dispatch"
    _order = "date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    location_id = fields.Many2one("cm.location", "Crusher", required=True, ondelete="restrict",
                                  domain="[('site_type', '=', 'crusher')]", index=True)
    date = fields.Date("Date", required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    vehicle = fields.Char("Vehicle / Truck No.", required=True)
    destination_location_id = fields.Many2one("cm.location", "Destination site", ondelete="set null")
    grade = fields.Char("Grade", required=True)
    tonnes = fields.Float("Tonnes", digits=(16, 3), required=True)
    weighbridge_slip = fields.Char("Weighbridge slip No.")
    # Attachment (challan photo) stored as ir.attachment via standard Odoo chatter
    # Internal sales: flagged so consolidated view can exclude from revenue
    is_internal = fields.Boolean("Internal transfer", default=True,
                                 help="Marks destination as an internal site. Used to exclude from consolidated revenue.")
    transfer_rate = fields.Monetary("Transfer rate (NPR/t)", currency_field="currency_id",
                                    help="Rate per tonne for internal sales. Must be configured; never invented.")
    total_value = fields.Monetary("Value (NPR)", currency_field="currency_id", compute="_compute_value", store=True)
    currency_id = fields.Many2one("res.currency", related="location_id.company_currency_id")
    state = fields.Selection([("draft", "Draft"), ("dispatched", "Dispatched"), ("cancelled", "Cancelled")],
                              default="draft", required=True, tracking=True)
    stock_picking_id = fields.Many2one("stock.picking", "Stock transfer", readonly=True, ondelete="set null")
    boq_item_id = fields.Many2one("cm.boq.item", "Destination work item", ondelete="restrict",
                                  domain="[('project_id', '=', destination_project_id)]",
                                  help="Charges the shared cost ledger at the destination project. "
                                       "Left empty, the cost is flagged for the office.")
    destination_project_id = fields.Many2one("project.project", related="destination_location_id.project_id")
    cm_cost_missing = fields.Boolean(
        "No work item", help="No destination work item, so this did not reach the project cost ledger.")

    @api.depends("transfer_rate", "tonnes")
    def _compute_value(self):
        for rec in self:
            rec.total_value = (rec.transfer_rate or 0) * rec.tonnes

    def action_dispatch(self):
        """Confirm dispatch: decrease grade stock and create linked stock.picking."""
        for d in self.filtered(lambda x: x.state == "draft"):
            stock = self.env["cm.crusher.grade.stock"].search(
                [("location_id", "=", d.location_id.id), ("grade", "=", d.grade)], limit=1
            )
            if not stock or stock.qty_on_hand < d.tonnes:
                raise UserError(
                    f"Insufficient {d.grade} stock at {d.location_id.name}. "
                    f"Available: {stock.qty_on_hand if stock else 0:.3f} t, requested: {d.tonnes:.3f} t."
                )
            stock.qty_on_hand -= d.tonnes
            picking = d._create_stock_picking()
            d.write({"state": "dispatched", "stock_picking_id": picking.id})
            d._cm_post_cost()

    def _cm_event(self):
        self.ensure_one()
        return f"crusher_dispatch:{self.id}"

    def _cm_post_cost(self):
        """Internal sale at transfer rate becomes the destination project's cost (M07-04)."""
        self.ensure_one()
        if not (self.is_internal and self.transfer_rate and self.total_value):
            return
        has_code = self.boq_item_id and self.boq_item_id.cost_code_id
        self.cm_cost_missing = not has_code
        if has_code:
            self.env["cm.cost.ledger"].post({
                "event_id": self._cm_event(), "project_id": self.destination_project_id.id,
                "boq_item_id": self.boq_item_id.id, "date": self.date,
                "cost_type": "crusher", "amount": self.total_value,
                "name": f"Crusher supply: {self.grade} ({self.name})", "quantity": self.tonnes,
                "source_model": self._name, "source_id": self.id,
            })

    def _create_stock_picking(self):
        """Create a stock.picking from crusher to destination for the dispatched grade."""
        self.ensure_one()
        # Find or create a product for this grade
        product = self._get_or_create_grade_product(self.grade)
        # Crusher's internal warehouse location
        crusher_loc = self.env["stock.location"].search(
            [("name", "=", "Stock"), ("location_id.name", "ilike", self.location_id.name)], limit=1
        )
        if not crusher_loc:
            crusher_loc = self.env.ref("stock.stock_location_stock")
        dest_loc = self.destination_location_id and self.env["stock.location"].search(
            [("name", "=", "Stock"), ("location_id.name", "ilike", self.destination_location_id.name)], limit=1
        )
        if not dest_loc:
            dest_loc = self.env.ref("stock.stock_location_customers")

        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "outgoing"), ("warehouse_id.lot_stock_id", "=", crusher_loc.id)], limit=1
        ) or self.env.ref("stock.picking_type_out")

        uom_tonne = self.env.ref("uom.product_uom_ton", raise_if_not_found=False) or product.uom_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": crusher_loc.id,
            "location_dest_id": dest_loc.id,
            "scheduled_date": self.date,
            "origin": self.name,
            "note": f"Crusher dispatch {self.name} — {self.grade} {self.tonnes} t to {self.destination_location_id.name if self.destination_location_id else 'external'}",
            "move_ids": [(0, 0, {
                "product_id": product.id,
                "product_uom_qty": self.tonnes,
                "product_uom": uom_tonne.id,
                "location_id": crusher_loc.id,
                "location_dest_id": dest_loc.id,
            })],
        })
        picking.action_confirm()
        picking.move_ids.write({"quantity": self.tonnes, "picked": True})
        picking.move_ids._action_done()
        return picking

    def _get_or_create_grade_product(self, grade):
        """Return (or create) a storable product for this crusher grade."""
        product = self.env["product.product"].search([("name", "ilike", grade), ("is_storable", "=", True)], limit=1)
        if not product:
            uom_tonne = self.env.ref("uom.product_uom_ton", raise_if_not_found=False)
            product = self.env["product.product"].create({
                "name": f"Aggregate — {grade}",
                "type": "consu",
                "is_storable": True,
                "uom_id": uom_tonne.id if uom_tonne else self.env.ref("uom.product_uom_unit").id,
            })
        return product

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.crusher.dispatch") or "/"
        return super().create(vals_list)

    _positive = models.Constraint("CHECK(tonnes > 0)", "Dispatch tonnes must be positive.")
