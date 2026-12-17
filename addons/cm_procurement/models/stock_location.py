from odoo import api, fields, models


class StockLocation(models.Model):
    """Where stock lives (docs/contracts/procurement.md). cm_store (Developer A) sets these on its warehouses."""

    _inherit = "stock.location"

    cm_project_id = fields.Many2one("project.project", "Site store of", index=True, ondelete="set null")
    cm_is_crusher = fields.Boolean("Crusher yard")


class CmSupply(models.AbstractModel):
    """Stock questions procurement needs answered. Reads Odoo's own quants; cm_store may override."""

    _name = "cm.supply"
    _description = "Supply Service"

    @api.model
    def _locations(self, project=None):
        domain = [("cm_project_id", "=", project.id)] if project else [("cm_is_crusher", "=", True)]
        # sudo: requesters may not open stock records, but must see whether material is available.
        return self.env["stock.location"].sudo().search([("usage", "=", "internal"), *domain])

    @api.model
    def stock(self, products, project=None):
        """{product id: free quantity in the product's unit} in the project's store, or in crusher yards."""
        result = dict.fromkeys(products.ids, 0.0)
        locations = self._locations(project)
        if locations:
            for product, qty, reserved in self.env["stock.quant"].sudo()._read_group(
                    [("product_id", "in", products.ids), ("location_id", "child_of", locations.ids)],
                    ["product_id"], ["quantity:sum", "reserved_quantity:sum"]):
                result[product.id] = qty - reserved
        return result

    @api.model
    def create_transfer(self, requisition, lines):
        """Draft internal transfer, crusher yard to site store. Moves nothing until a storekeeper dispatches it."""
        source, dest = self._locations()[:1], self._locations(requisition.project_id)[:1]
        if not source or not dest:
            return self.env["stock.picking"]
        warehouse = source.warehouse_id or self.env["stock.warehouse"].sudo().search(
            [("company_id", "=", requisition.company_id.id)], limit=1)
        return self.env["stock.picking"].sudo().create({
            "picking_type_id": warehouse.int_type_id.id, "location_id": source.id, "location_dest_id": dest.id,
            "origin": requisition.name, "scheduled_date": requisition.needed_by,
            "move_ids": [(0, 0, {
                "product_id": line.product_id.id, "product_uom_qty": line.qty_crusher,
                "product_uom": line.product_id.uom_id.id, "location_id": source.id, "location_dest_id": dest.id,
                "cm_requisition_line_id": line.id}) for line in lines],
        })


class StockMove(models.Model):
    _inherit = "stock.move"

    cm_requisition_line_id = fields.Many2one("cm.requisition.line", "Material request line", index="btree_not_null")
