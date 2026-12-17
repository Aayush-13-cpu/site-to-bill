import math
from datetime import datetime, time

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.cm_site_app.models.cm_site_log import _uuid

# Contract: docs/api/sync.md §4.1–4.4 (actions stock.receipt / stock.issue / stock.transfer / stock.count).
CONDITIONS = [("good", "Good"), ("damaged", "Damaged"), ("short", "Short")]
OPEN = ("waiting", "confirmed", "partially_available", "assigned")


def _int(env, value, what):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise UserError(env._("Invalid %s.", what)) from None


def _qty(env, value, allow_zero=False):
    try:
        qty = float(value)
    except (TypeError, ValueError):
        qty = math.nan
    if not math.isfinite(qty) or qty < 0 or (qty == 0 and not allow_zero):
        raise UserError(env._("Enter a quantity greater than zero."))
    return qty


def _text(payload, key):
    return str(payload.get(key) or "")[:200]


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    # A store belongs to one site or crusher (M01, M05); the site's assigned users work in it.
    cm_location_id = fields.Many2one("cm.location", "Site", index=True, ondelete="restrict",
                                     domain=[("parent_id", "=", False)])
    cm_project_id = fields.Many2one(related="cm_location_id.project_id", store=True, index=True)

    @api.constrains("cm_location_id")
    def _check_cm_location(self):
        if any(wh.cm_location_id.parent_id for wh in self):
            raise ValidationError(_("A store belongs to a top-level site or crusher, not a sub-location."))


class StockMove(models.Model):
    _inherit = "stock.move"

    cm_client_uuid = fields.Char("Phone record id", copy=False, readonly=True)
    cm_vehicle = fields.Char("Vehicle no.", copy=False)
    cm_challan = fields.Char("Challan no.", copy=False)
    cm_condition = fields.Selection(CONDITIONS, "Condition", copy=False)
    cm_note = fields.Char("Site note", copy=False)
    # Damaged / short / over-receipt and transfer variances wait for an approved policy (PROGRESS.md Q2, Q3).
    cm_needs_attention = fields.Boolean("Needs attention", copy=False, index=True)
    cm_boq_item_id = fields.Many2one("cm.boq.item", "Work item", index=True, ondelete="restrict", copy=False)
    cm_cost_code_id = fields.Many2one("cm.cost.code", "Cost code", index=True, ondelete="restrict", copy=False)
    cm_recipient = fields.Char("Received by", copy=False)
    cm_dest_warehouse_id = fields.Many2one("stock.warehouse", "Transfer to", index=True, copy=False)
    cm_dispatch_move_id = fields.Many2one("stock.move", "Dispatch", index=True, ondelete="restrict", copy=False)

    _cm_uuid_unique = models.Constraint("UNIQUE(cm_client_uuid)", "This phone entry was already recorded.")
    # Database guarantee that a dispatched transfer is received (counted at the destination) once.
    _cm_dispatch_unique = models.Constraint("UNIQUE(cm_dispatch_move_id)", "This transfer was already received.")

    # ---- shared helpers ------------------------------------------------------------------------------------
    @api.model
    def _cm_store(self, store_id):
        if not self.env.user.has_group("cm_base.group_storekeeper"):
            raise AccessError(_("Only storekeepers can record store entries."))
        store = self.env["stock.warehouse"].browse(_int(self.env, store_id, "store")).exists()
        if not store.cm_location_id:
            raise UserError(_("Unknown store."))
        store.cm_location_id.check_access("read")  # project visibility, as for every other site record
        return store

    @api.model
    def _cm_product(self, product_id):
        product = self.env["product.product"].browse(_int(self.env, product_id, "material")).exists()
        if not product.is_storable:
            raise UserError(_("%s is not tracked in stock.", product.display_name or _("This material")))
        return product

    @api.model
    def _cm_take(self, location, product, qty):
        """No negative server stock (CONTRACT.md 4, SYNC-11). Lock the product's quants in this store first: a
        second device issuing the same stock waits/retries and then sees the reduced balance."""
        quants = self.env["stock.quant"].sudo().search([("location_id", "child_of", location.id),
                                                        ("product_id", "=", product.id)])
        quants.lock_for_update()  # LockError -> op status "retry"
        available = sum(quants.mapped("quantity"))
        if product.uom_id.compare(qty, available) > 0:
            raise UserError(_("Only %(qty)s %(unit)s of %(product)s in %(store)s.", qty=product.uom_id.round(available),
                              unit=product.uom_id.name, product=product.display_name, store=location.display_name))
        return available

    @api.model
    def _cm_post(self, vals, qty):
        """Create and post exactly one done move."""
        move = self.create(vals)
        move._action_confirm()
        move.write({"quantity": qty, "picked": True})
        move._action_done()
        return move

    def _cm_existing(self, uuid):
        return self.search([("cm_client_uuid", "=", uuid)], limit=1)

    # ---- receipt against PO (M05-01, M05-10, M05-11) -------------------------------------------------------
    def _cm_po_balance(self):
        """Ordered / received / remaining for this move's PO line (same source document and material)."""
        domain = [("product_id", "=", self.product_id.id), ("state", "!=", "cancel"),
                  ("picking_code", "=", "incoming"), ("location_dest_id", "=", self.location_dest_id.id)]
        origin = self.picking_id.origin or self.origin  # PO number (purchase_stock sets it on the receipt)
        moves = self.search(domain + ["|", ("picking_id.origin", "=", origin), ("origin", "=", origin)]) if origin else self
        done = moves.filtered(lambda m: m.state == "done")
        remaining = sum(moves.filtered(lambda m: m.state in OPEN).mapped("product_uom_qty"))
        received = sum(done.mapped("quantity"))
        # Over-receipt: a done move's demand stays what was ordered, so ordered = demand, never what arrived.
        ordered = remaining + sum(min(m.quantity, m.product_uom_qty) for m in done)
        rnd = self.product_uom.round
        return {"ordered": rnd(ordered), "received": rnd(received), "remaining": rnd(remaining)}

    @api.model
    def _cm_sync_receipt(self, payload):
        payload = payload if isinstance(payload, dict) else {}
        uuid = _uuid(self.env, payload.get("uuid"))
        store = self._cm_store(payload.get("store_id"))
        if existing := self._cm_existing(uuid):
            return existing._cm_receipt_result()
        line = self.browse(_int(self.env, payload.get("receipt_line_id"), "PO line")).exists()
        if not line or line.state not in OPEN or line.picking_code != "incoming" or \
                not line.location_dest_id.parent_path.startswith(store.view_location_id.parent_path):
            raise UserError(_("This PO line is not open for receipt in %s.", store.name))
        condition = payload.get("condition") or "good"
        if condition not in dict(CONDITIONS):
            raise UserError(_("Invalid condition."))
        qty = _qty(self.env, payload.get("quantity"))
        over = line.product_uom.compare(qty, line.product_uom_qty) > 0
        line.write({
            "cm_client_uuid": uuid, "cm_vehicle": _text(payload, "vehicle"), "cm_challan": _text(payload, "challan"),
            "cm_condition": condition, "cm_note": _text(payload, "note"),
            "cm_needs_attention": condition != "good" or over,
            "quantity": qty, "picked": True,
        })
        line._action_done()  # remaining quantity stays open on a backorder: the PO balance
        return line._cm_receipt_result()

    def _cm_receipt_result(self):
        return {"id": self.id, "state": self.state, "needs_attention": self.cm_needs_attention, **self._cm_po_balance()}

    # ---- issue to work item (M05-02, M05-03) ---------------------------------------------------------------
    @api.model
    def _cm_issued(self, item, product):
        return sum(self.search([("cm_boq_item_id", "=", item.id), ("product_id", "=", product.id),
                                ("state", "=", "done"), ("location_dest_id.usage", "=", "production")]).mapped("product_qty"))

    @api.model
    def _cm_plan(self, item, product, qty=0.0):
        """Within plan / exceeded against recipe x BOQ qty x (1 + wastage). No recipe -> no plan (Q4), never a default."""
        recipes = item.recipe_line_ids.filtered(lambda r: r.product_id == product)
        if not recipes:
            return {"status": "no_plan"}
        uom = product.uom_id
        allowance = sum(r.uom_id._compute_quantity(r.quantity, uom) * item.quantity * (1 + r.wastage_pct / 100)
                        for r in recipes)
        issued = self._cm_issued(item, product)
        after = issued + qty
        return {"status": "exceeded" if uom.compare(after, allowance) > 0 else "within",
                "allowance": uom.round(allowance), "issued_before": uom.round(issued), "issued_after": uom.round(after)}

    @api.model
    def _cm_sync_issue(self, payload):
        payload = payload if isinstance(payload, dict) else {}
        uuid = _uuid(self.env, payload.get("uuid"))
        store = self._cm_store(payload.get("store_id"))
        if existing := self._cm_existing(uuid):
            return existing._cm_issue_result(existing.product_qty)
        product = self._cm_product(payload.get("product_id"))
        item = self.env["cm.boq.item"].browse(_int(self.env, payload.get("boq_item_id"), "work item")).exists()
        if not item or item.project_id != store.cm_project_id:
            raise UserError(_("Choose a work item of this store's project."))
        item.check_access("read")
        qty = _qty(self.env, payload.get("quantity"))
        self._cm_take(store.lot_stock_id, product, qty)
        plan = self._cm_plan(item, product, qty)
        move = self._cm_post({
            "product_id": product.id, "product_uom_qty": qty, "product_uom": product.uom_id.id,
            "location_id": store.lot_stock_id.id,
            "location_dest_id": product.with_company(store.company_id).property_stock_production.id,
            "warehouse_id": store.id, "origin": item.code, "cm_client_uuid": uuid,
            "cm_boq_item_id": item.id, "cm_cost_code_id": item.cost_code_id.id,
            "cm_recipient": _text(payload, "recipient"), "cm_note": _text(payload, "note"),
        }, qty)
        return move._cm_issue_result(qty, plan)

    def _cm_issue_result(self, qty, plan=None):
        if plan is None:  # duplicate by record uuid: the plan as it was before this issue
            plan = self._cm_plan(self.cm_boq_item_id, self.product_id, 0.0)
            if plan["status"] != "no_plan":
                plan = self._cm_plan(self.cm_boq_item_id, self.product_id, qty) | {
                    "issued_before": plan["issued_before"] - qty, "issued_after": plan["issued_before"]}
        left = sum(self.env["stock.quant"].sudo().search([("location_id", "child_of", self.location_id.id),
                                                          ("product_id", "=", self.product_id.id)]).mapped("quantity"))
        return {"id": self.id, "state": self.state, "cost_code_id": self.cm_cost_code_id.id or False,
                "plan": plan, "stock_left": self.product_id.uom_id.round(left)}

    # ---- transfer between stores via transit (M05-04) ------------------------------------------------------
    @api.model
    def _cm_transit(self):
        transit = self.env.company.internal_transit_location_id
        if not transit.active:  # Odoo ships it archived until multi-warehouse is used
            transit.sudo().active = True
        return transit

    @api.model
    def _cm_sync_transfer(self, payload):
        payload = payload if isinstance(payload, dict) else {}
        uuid = _uuid(self.env, payload.get("uuid"))
        step = payload.get("step")
        if step not in ("dispatch", "receive"):
            raise UserError(_("Invalid transfer step."))
        if existing := self._cm_existing(uuid):
            return existing._cm_transfer_result()
        qty = _qty(self.env, payload.get("quantity"))
        if step == "dispatch":
            store = self._cm_store(payload.get("store_id"))
            dest = self._cm_store(payload.get("to_store_id"))
            if dest == store:
                raise UserError(_("Choose another store to send to."))
            product = self._cm_product(payload.get("product_id"))
            self._cm_take(store.lot_stock_id, product, qty)
            move = self._cm_post({
                "product_id": product.id, "product_uom_qty": qty, "product_uom": product.uom_id.id,
                "location_id": store.lot_stock_id.id, "location_dest_id": self._cm_transit().id,
                "warehouse_id": store.id, "origin": _("Transfer to %s", dest.name), "cm_client_uuid": uuid,
                "cm_dest_warehouse_id": dest.id, "cm_note": _text(payload, "note"),
            }, qty)
            return move._cm_transfer_result()
        dispatch = self.search([("cm_client_uuid", "=", _uuid(self.env, payload.get("dispatch_uuid"))),
                                ("cm_dest_warehouse_id", "!=", False), ("state", "=", "done")], limit=1)
        if not dispatch:
            raise UserError(_("This transfer has not been dispatched yet."))
        dest = self._cm_store(dispatch.cm_dest_warehouse_id.id)
        dispatch.lock_for_update()  # two phones receiving the same truck: one waits, then sees it received
        if self.search_count([("cm_dispatch_move_id", "=", dispatch.id)]):
            raise UserError(_("This transfer was already received."))
        uom = dispatch.product_uom
        if uom.compare(qty, dispatch.quantity) > 0:
            raise UserError(_("More than was dispatched (%(qty)s %(unit)s).", qty=dispatch.quantity, unit=uom.name))
        move = self._cm_post({
            "product_id": dispatch.product_id.id, "product_uom_qty": qty, "product_uom": uom.id,
            "location_id": dispatch.location_dest_id.id, "location_dest_id": dest.lot_stock_id.id,
            "warehouse_id": dest.id, "origin": dispatch.origin, "cm_client_uuid": uuid,
            "cm_dispatch_move_id": dispatch.id, "cm_note": _text(payload, "note"),
            # Received differs from dispatched: the difference stays in transit until a policy decides (Q3).
            "cm_needs_attention": uom.compare(qty, dispatch.quantity) != 0,
        }, qty)
        return move._cm_transfer_result()

    def _cm_transfer_result(self):
        if self.cm_dest_warehouse_id:
            received = self.search_count([("cm_dispatch_move_id", "=", self.id)])
            return {"id": self.id, "state": "received" if received else "in_transit"}
        return {"id": self.id, "state": self.state, "needs_attention": self.cm_needs_attention}

    # ---- stock count (M05-05) ------------------------------------------------------------------------------
    @api.model
    def _cm_sync_count(self, payload):
        """Record counted quantities on the store's quants (Odoo physical inventory). Stock changes only when the
        office applies the count (stock manager), which posts one adjustment move per variance."""
        payload = payload if isinstance(payload, dict) else {}
        _uuid(self.env, payload.get("uuid"))
        store = self._cm_store(payload.get("store_id"))
        lines = payload.get("lines")
        if not isinstance(lines, list) or not lines or not all(isinstance(line, dict) for line in lines):
            raise UserError(_("Count at least one material."))
        Quant = self.env["stock.quant"].with_context(inventory_mode=True)
        out = []
        for line in lines:
            product = self._cm_product(line.get("product_id"))
            counted = _qty(self.env, line.get("counted"), allow_zero=True)
            quant = Quant.search([("location_id", "=", store.lot_stock_id.id), ("product_id", "=", product.id),
                                  ("lot_id", "=", False), ("package_id", "=", False)], limit=1)
            vals = {"inventory_quantity": counted, "inventory_quantity_set": True, "user_id": self.env.uid}
            if quant:
                quant.write(vals)
            else:
                quant = Quant.create({"product_id": product.id, "location_id": store.lot_stock_id.id, **vals})
            rnd = product.uom_id.round
            out.append({"product_id": product.id, "theoretical": rnd(quant.quantity), "counted": rnd(counted),
                        "variance": rnd(counted - quant.quantity)})
        return {"state": "submitted", "lines": out}

    # ---- store home data for masters (M05-06/07/08, contract 1.2.0) ---------------------------------------
    @api.model
    def _cm_store_ready_requests(self, stores):
        """Approved material requests ready to issue. Developer B's requisition interface (M04) fills this."""
        return []

    @api.model
    def _cm_store_data(self, stores, items):
        Quant = self.env["stock.quant"]
        wh_of = {wh.lot_stock_id.id: wh for wh in stores}
        store_of = lambda loc: next((wh for wh in stores if loc.parent_path.startswith(wh.view_location_id.parent_path)),
                                    self.env["stock.warehouse"])
        stock = []
        for wh in stores:
            for product, qty in Quant._read_group([("location_id", "child_of", wh.lot_stock_id.id)],
                                                  ["product_id"], ["quantity:sum"]):
                if not product.uom_id.is_zero(qty):
                    stock.append({"store_id": wh.id, "product_id": product.id, "quantity": product.uom_id.round(qty)})

        lots = list(wh_of)
        open_moves = self.search([("picking_code", "=", "incoming"), ("state", "in", OPEN),
                                  ("location_dest_id", "child_of", lots)], order="date, id") if lots else self
        receipts = []
        for m in open_moves:
            receipts.append({"id": m.id, "store_id": store_of(m.location_dest_id).id,
                             "reference": m.picking_id.origin or m.origin or m.picking_id.name or "", "vendor": m.picking_id.partner_id.name or "",
                             "product_id": m.product_id.id, "uom_id": m.product_uom.id, **m._cm_po_balance(),
                             "due_date": str(fields.Date.context_today(self, m.date))})

        dispatches = self.search([("cm_dest_warehouse_id", "!=", False), ("state", "=", "done")])
        received = set(self.search([("cm_dispatch_move_id", "in", dispatches.ids)]).cm_dispatch_move_id.ids)
        in_transit = [{"id": d.id, "uuid": d.cm_client_uuid, "from_store_id": store_of(d.location_id).id,
                       "to_store_id": d.cm_dest_warehouse_id.id, "product_id": d.product_id.id,
                       "quantity": d.quantity, "date": str(fields.Date.context_today(self, d.date))}
                      for d in dispatches if d.id not in received and
                      (d.cm_dest_warehouse_id in stores or store_of(d.location_id))]

        plans = []
        for item in items:
            for product in item.recipe_line_ids.product_id:
                plan = self._cm_plan(item, product)
                plans.append({"boq_item_id": item.id, "product_id": product.id, "allowance": plan["allowance"],
                              "issued": plan["issued_before"]})

        today = fields.Date.context_today(self)
        attention = []
        # Low stock only where a minimum is configured (Odoo reordering rule). Days left needs a configured daily
        # use, which does not exist yet (PROGRESS.md Q9): never shown, never defaulted.
        on_hand = {(s["store_id"], s["product_id"]): s["quantity"] for s in stock}
        for op in self.env["stock.warehouse.orderpoint"].search([("warehouse_id", "in", stores.ids)]):
            qty = on_hand.get((op.warehouse_id.id, op.product_id.id), 0.0)
            if op.product_uom.compare(qty, op.product_min_qty) < 0:
                attention.append({"kind": "low", "store_id": op.warehouse_id.id, "product_id": op.product_id.id,
                                  "quantity": qty, "minimum": op.product_min_qty})
        for r, m in zip(receipts, open_moves):
            if fields.Date.from_string(r["due_date"]) <= today:
                attention.append({"kind": "due", "store_id": r["store_id"], "product_id": r["product_id"],
                                  "reference": r["reference"], "quantity": r["remaining"], "date": r["due_date"]})
        flagged = self.search([("cm_needs_attention", "=", True), ("state", "=", "done"),
                               ("location_dest_id", "child_of", lots)], order="date desc, id desc") if lots else self
        for m in flagged:
            attention.append({"kind": "check", "store_id": store_of(m.location_dest_id).id, "product_id": m.product_id.id,
                              "reference": m.picking_id.origin or m.origin or "", "quantity": m.quantity,
                              "ordered": m.cm_dispatch_move_id.quantity or m.product_uom_qty,
                              "condition": m.cm_condition or "good", "move_id": m.id})
        attention += self._cm_store_ready_requests(stores)

        tz = pytz.timezone(self.env.user.tz or "UTC")
        start = tz.localize(datetime.combine(today, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        todays = self.search([("state", "=", "done"), ("date", ">=", start), ("cm_client_uuid", "!=", False)])
        store_today = []
        for wh in stores:
            inside = lambda loc: loc.parent_path.startswith(wh.view_location_id.parent_path)
            got = len(todays.filtered(lambda m: inside(m.location_dest_id) and not inside(m.location_id)))
            out = len(todays.filtered(lambda m: m.cm_boq_item_id and inside(m.location_id)))
            if got or out:
                store_today.append({"store_id": wh.id, "received": got, "issued": out})
        return {"stock": stock, "open_receipts": receipts, "in_transit": in_transit, "plans": plans,
                "store_attention": attention, "store_today": store_today}
