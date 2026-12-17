from odoo import api, models

STORE_KEYS = ("stock", "open_receipts", "in_transit", "plans", "store_attention", "store_today")


class CmSyncOperation(models.Model):
    _inherit = "cm.sync.operation"

    @api.model
    def _cm_actions(self):
        return super()._cm_actions() | {
            "stock.receipt": lambda env, p: env["stock.move"]._cm_sync_receipt(p),
            "stock.issue": lambda env, p: env["stock.move"]._cm_sync_issue(p),
            "stock.transfer": lambda env, p: env["stock.move"]._cm_sync_transfer(p),
            "stock.count": lambda env, p: env["stock.move"]._cm_sync_count(p),
        }

    @api.model
    def _cm_attachable(self):
        return super()._cm_attachable() | {"stock.move": "cm_client_uuid"}  # challan photo on a receipt


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    @api.model
    def _cm_sync_stores(self, project_ids):
        # Names only, for projects the user already sees; stock figures below need the store role.
        stores = self.env["stock.warehouse"].sudo().search([("cm_project_id", "in", project_ids)], order="id")
        return [{"id": wh.id, "project_id": wh.cm_project_id.id, "location_id": wh.cm_location_id.id, "name": wh.name}
                for wh in stores]

    @api.model
    def _cm_sync_masters(self):
        res = super()._cm_sync_masters()
        if not res["user"]["can_store"]:
            return res | dict.fromkeys(STORE_KEYS, [])
        stores = self.env["stock.warehouse"].browse([s["id"] for s in res["stores"]])
        items = self.env["cm.boq.item"].browse([b["id"] for b in res["boq_items"]])
        return res | self.env["stock.move"]._cm_store_data(stores, items)
