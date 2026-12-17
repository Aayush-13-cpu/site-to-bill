from odoo import _, api, fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    def _cm_mark_locations(self):
        """A store's site decides whether procurement sees its stock as a site store or as a crusher yard."""
        for wh in self:
            crusher = wh.cm_location_id.site_type == "crusher"
            wh.lot_stock_id.write({"cm_is_crusher": crusher, "cm_project_id": False if crusher else wh.cm_location_id.project_id.id})

    @api.model_create_multi
    def create(self, vals_list):
        warehouses = super().create(vals_list)
        warehouses.filtered("cm_location_id")._cm_mark_locations()
        return warehouses

    def write(self, vals):
        result = super().write(vals)
        if "cm_location_id" in vals:
            self._cm_mark_locations()
        return result


class StockMove(models.Model):
    _inherit = "stock.move"

    cm_cost_missing = fields.Boolean("No cost known", copy=False, index=True,
                                     help="Issued before the material had a cost. Set its cost, then post it from the attention list.")

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves.filtered(lambda m: m.cm_boq_item_id and m.location_dest_id.usage == "production")._cm_post_issue_cost()
        moves.filtered("cm_dest_warehouse_id")._cm_settle_planned_transfers()
        return moves

    def _cm_planned(self, domain):
        """Crusher transfers that approved requests still wait for, earliest need first."""
        return self.sudo().search([("cm_requisition_line_id", "!=", False), ("picking_id.state", "not in", ("done", "cancel")), ("state", "not in", ("done", "cancel")), *domain]).sorted(
            lambda m: (m.cm_requisition_line_id.requisition_id.needed_by, m.id))

    def _cm_settle_planned_transfers(self):
        """What a truck carried no longer needs the transfer that was planned when the request was approved."""
        for truck in self.sudo():
            left = truck.product_qty
            for planned in self._cm_planned([("product_id", "=", truck.product_id.id), ("cm_requisition_line_id.project_id", "=", truck.cm_dest_warehouse_id.cm_project_id.id)]):
                taken = min(left, planned.product_qty)
                left -= taken
                if planned.product_id.uom_id.compare(taken, planned.product_qty) >= 0:
                    planned._action_cancel()
                else:
                    planned.product_uom_qty -= planned.product_id.uom_id._compute_quantity(taken, planned.product_uom)
                if planned.product_id.uom_id.is_zero(left):
                    break

    def _cm_post_issue_cost(self):
        """Issued material becomes project cost, at Odoo's own product cost (the category's costing method decides it).

        No price is invented: without a cost the issue still stands, and is marked for the office.
        """
        for move in self.sudo():  # a storekeeper issues; the ledger is not theirs to write
            cost = move.product_id.with_company(move.company_id).standard_price
            if not cost or not move.cm_cost_code_id:
                move.cm_cost_missing = True
                continue
            self.env["cm.cost.ledger"].post({
                "event_id": f"issue:{move.cm_client_uuid or move.id}", "project_id": move.cm_boq_item_id.project_id.id,
                "boq_item_id": move.cm_boq_item_id.id, "cost_code_id": move.cm_cost_code_id.id, "date": fields.Date.context_today(move),
                "cost_type": "material", "amount": move.product_qty * cost, "name": _("Issued: %s", move.product_id.display_name),
                "product_id": move.product_id.id, "quantity": move.product_qty, "uom_id": move.product_id.uom_id.id,
                "source_model": "stock.move", "source_id": move.id})
            move.cm_cost_missing = False

    @api.model
    def _cm_store_ready_requests(self, stores):
        """Approved requests this store can act on: issue from its own stock, or expect from the crusher (mockup M1)."""
        rows = super()._cm_store_ready_requests(stores)
        Line = self.env["cm.requisition.line"].sudo()
        for store in stores:
            crusher = store.cm_location_id.site_type == "crusher"  # dispatches to every project; a site store acts for its own
            domain = [("qty_crusher", ">", 0)] if crusher else [
                ("project_id", "=", store.cm_project_id.id), "|", ("qty_store", ">", 0), ("qty_crusher", ">", 0)]
            for line in Line.search([("requisition_id.state", "=", "approved"), *domain]):
                waiting = sum(self._cm_planned([("cm_requisition_line_id", "=", line.id)]).mapped("product_qty")) if line.picking_id else line.qty_crusher
                for qty, source in (() if crusher else ((line.qty_store, "store"),)) + ((waiting, "crusher"),):
                    if qty > 0:
                        rows.append({"kind": "ready", "store_id": store.id, "product_id": line.product_id.id, "quantity": qty,
                                     "reference": line.requisition_id.name, "source": source})
        return rows
