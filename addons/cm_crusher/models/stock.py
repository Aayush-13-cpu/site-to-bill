from odoo import models

from odoo.addons.cm_site_app.models.cm_site_log import _uuid


class StockMove(models.Model):
    """The generic phone transfer (`cm_store._cm_sync_transfer`) moves real stock but knows nothing about
    `cm.crusher.grade.stock` — the crusher's own by-grade tally. Keep it in sync when the source is a crusher."""

    _inherit = "stock.move"

    def _cm_sync_transfer(self, payload):
        payload = payload if isinstance(payload, dict) else {}
        is_replay = bool(self._cm_existing(_uuid(self.env, payload.get("uuid"))))
        result = super()._cm_sync_transfer(payload)
        if not is_replay and payload.get("step") == "dispatch":
            self.browse(result["id"])._cm_crusher_adjust_grade_stock()
        return result

    def _cm_crusher_adjust_grade_stock(self):
        self.ensure_one()
        location = self.warehouse_id.cm_location_id
        if location.site_type != "crusher":
            return
        stock = self.env["cm.crusher.grade.stock"].sudo().search(
            [("location_id", "=", location.id), ("product_id", "=", self.product_id.id)], limit=1)
        if stock:
            stock.qty_on_hand -= self.product_uom_qty
