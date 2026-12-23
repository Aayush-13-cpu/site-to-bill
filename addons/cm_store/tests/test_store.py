import base64
import hashlib
import json
from pathlib import Path

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged

FIXTURES = Path(__file__).parent / "fixtures"
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


@tagged("post_install", "-at_install")
class TestStore(TransactionCase):
    """M05 stores over the sync ops API (docs/api/sync.md §4.1–4.4, §5). Contract 1.2.0."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keeper = new_test_user(cls.env, "store_a", groups="cm_base.group_storekeeper")
        cls.keeper2 = new_test_user(cls.env, "store_a2", groups="cm_base.group_storekeeper")
        cls.munshi = new_test_user(cls.env, "store_munshi", groups="cm_base.group_munshi")
        cls.manager = new_test_user(cls.env, "store_pm", groups="cm_base.group_management")
        cls.project = cls.env["project.project"].create({"name": "Road Package 2", "privacy_visibility": "employees"})
        cls.project.message_subscribe((cls.keeper | cls.keeper2 | cls.munshi).partner_id.ids)
        Loc = cls.env["cm.location"]
        cls.site = Loc.create({"name": "Site A", "project_id": cls.project.id, "user_ids": [(4, cls.keeper.id)]})
        cls.site_b = Loc.create({"name": "Site B", "project_id": cls.project.id})
        Wh = cls.env["stock.warehouse"]
        cls.store = Wh.create({"name": "Store A", "code": "STA", "cm_location_id": cls.site.id})
        cls.store_b = Wh.create({"name": "Store B", "code": "STB", "cm_location_id": cls.site_b.id})
        Product = cls.env["product.product"]
        cls.cement = Product.create({"name": "Cement OPC 53", "is_storable": True, "uom_id": cls.env.ref("cm_base.uom_bag").id})
        cls.rebar = Product.create({"name": "Rebar 16 mm", "is_storable": True, "uom_id": cls.env.ref("uom.product_uom_kgm").id})
        cls.code = cls.env["cm.cost.code"].create({"project_id": cls.project.id, "code": "BR-P2-STL", "name": "Pier P2 steel"})
        cls.item = cls.env["cm.boq.item"].create({
            "project_id": cls.project.id, "code": "B-7", "name": "Pier P2 footing", "unit": "cum",
            "quantity": 100, "rate": 1, "cost_code_id": cls.code.id,
        })
        # 50 kg per BOQ unit + 4 % wastage -> allowance 100 x 50 x 1.04 = 5200 kg (mockup p3 values, fixture only).
        cls.env["cm.recipe.line"].create({"boq_item_id": cls.item.id, "product_id": cls.rebar.id, "quantity": 50,
                                          "wastage_pct": 4})
        cls.today = str(fields.Date.today())

    # helpers -----------------------------------------------------------------------------------------------
    def push(self, user, ops):
        return self.env["cm.sync.operation"].with_user(user)._cm_push(ops)["results"]

    def op(self, action, op_id="op-1", **payload):
        return {"op_id": op_id, "action": action, "payload": payload}

    def seed(self, store, product, qty):
        self.env["stock.quant"]._update_available_quantity(product, store.lot_stock_id, qty)

    def on_hand(self, location, product):
        return sum(self.env["stock.quant"].search([("location_id", "child_of", location.id),
                                                   ("product_id", "=", product.id)]).mapped("quantity"))

    def mock_po(self):
        """What B's approved PO produces in our store (po_open_v1.json): one open incoming receipt line."""
        po = fixture("po_open_v1.json")["purchase_orders"][0]
        vendor = self.env["res.partner"].create({"name": po["vendor"]})
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.store.in_type_id.id, "partner_id": vendor.id, "origin": po["name"],
            "scheduled_date": fields.Datetime.now(),
            "location_id": self.env.ref("stock.stock_location_suppliers").id,
            "location_dest_id": self.store.lot_stock_id.id,
            "move_ids": [(0, 0, {"product_id": self.cement.id, "product_uom_qty": po["lines"][0]["product_qty"],
                                 "product_uom": self.cement.uom_id.id,
                                 "location_id": self.env.ref("stock.stock_location_suppliers").id,
                                 "location_dest_id": self.store.lot_stock_id.id})],
        })
        picking.action_confirm()
        return picking.move_ids

    def receipt(self, line, qty, op_id="op-r1", uuid="r-1", condition="good", user=None):
        return self.push(user or self.keeper, [self.op("stock.receipt", op_id, uuid=uuid, store_id=self.store.id,
                                                       receipt_line_id=line.id, quantity=qty, vehicle="Lu 3 Kha 4821",
                                                       challan="CH-77310", condition=condition)])[0]

    def issue(self, qty, product=None, op_id="op-i1", uuid="i-1", user=None, item=None):
        return self.push(user or self.keeper, [self.op(
            "stock.issue", op_id, uuid=uuid, store_id=self.store.id, product_id=(product or self.rebar).id,
            boq_item_id=(item or self.item).id, quantity=qty, recipient="Foreman, Pier P2 gang")])[0]

    def masters(self, user=None):
        return self.env["cm.site.log"].with_user(user or self.keeper)._cm_sync_masters()

    def moves(self, uuid):
        return self.env["stock.move"].search([("cm_client_uuid", "=", uuid)])

    # receipt -----------------------------------------------------------------------------------------------
    def test_receipt_is_one_move_and_partial_receipt_leaves_po_balance(self):
        line = self.mock_po()
        self.assertEqual(self.on_hand(self.store.view_location_id, self.cement), 0, "an open PO is not stock")
        res = self.receipt(line, 200)
        self.assertEqual(res["status"], "applied", res)
        move = self.moves("r-1")
        self.assertEqual((len(move), move.state, move.quantity), (1, "done", 200))
        self.assertEqual((move.cm_vehicle, move.cm_challan, move.cm_condition), ("Lu 3 Kha 4821", "CH-77310", "good"))
        self.assertEqual(self.on_hand(self.store.view_location_id, self.cement), 200)
        self.assertEqual({k: res["result"][k] for k in ("ordered", "received", "remaining", "needs_attention")},
                         {"ordered": 400, "received": 200, "remaining": 200, "needs_attention": False})
        open_lines = [r for r in self.masters()["open_receipts"] if r["reference"] == "PO-0142"]
        self.assertEqual([(r["ordered"], r["received"], r["remaining"]) for r in open_lines], [(400, 200, 200)])
        # the balance is receivable again, against the backorder line
        res2 = self.receipt(self.env["stock.move"].browse(open_lines[0]["id"]), 200, "op-r2", "r-2")
        self.assertEqual((res2["result"]["remaining"], res2["result"]["received"]), (0, 400))
        self.assertFalse([r for r in self.masters()["open_receipts"] if r["reference"] == "PO-0142"])

    def test_resend_after_timeout_is_duplicate_and_posts_once(self):
        line = self.mock_po()
        first = self.receipt(line, 200)
        again = self.receipt(line, 200)
        self.assertEqual((again["status"], again["result"]), ("duplicate", first["result"]))
        # Same record uuid under a new op id (phone lost its outbox entry): same record, no second move.
        other = self.receipt(line, 200, op_id="op-r9")
        self.assertEqual((other["status"], other["result"]["id"]), ("applied", first["result"]["id"]))
        self.assertEqual(len(self.moves("r-1")), 1)
        self.assertEqual(self.on_hand(self.store.view_location_id, self.cement), 200)

    def test_damaged_short_and_over_receipt_need_attention(self):
        line = self.mock_po()
        res = self.receipt(line, 100, condition="damaged")
        self.assertTrue(res["result"]["needs_attention"])
        rest = self.env["stock.move"].browse(next(r["id"] for r in self.masters()["open_receipts"]))
        over = self.receipt(rest, 320, "op-r2", "r-2")  # 100 + 320 > 400 ordered: challan vs PO mismatch
        self.assertTrue(over["result"]["needs_attention"])
        kinds = {(a["kind"], a["product_id"]) for a in self.masters()["store_attention"]}
        self.assertIn(("check", self.cement.id), kinds)
        self.assertTrue(self.moves("r-1").cm_needs_attention and self.moves("r-2").cm_needs_attention)

    def test_receipt_rejects_bad_condition_and_zero_quantity(self):
        line = self.mock_po()
        self.assertEqual(self.receipt(line, 0)["status"], "rejected")
        self.assertEqual(self.receipt(line, 10, condition="excellent")["status"], "rejected")
        self.assertFalse(self.moves("r-1"))

    # issue -------------------------------------------------------------------------------------------------
    def test_issue_posts_one_move_with_cost_code_and_plan(self):
        self.seed(self.store, self.rebar, 6340)
        self.assertEqual(self.issue(3100)["result"]["plan"]["status"], "within")
        res = self.issue(600, op_id="op-i2", uuid="i-2")["result"]
        self.assertEqual(res["plan"], {"status": "within", "allowance": 5200, "issued_before": 3100, "issued_after": 3700})
        self.assertEqual((res["stock_left"], res["cost_code_id"]), (2640, self.code.id))
        move = self.moves("i-2")
        self.assertEqual((len(move), move.state, move.cm_cost_code_id, move.cm_boq_item_id), (1, "done", self.code, self.item))
        self.assertEqual(move.cm_recipient, "Foreman, Pier P2 gang")
        self.assertEqual(self.issue(1600, op_id="op-i3", uuid="i-3")["result"]["plan"]["status"], "exceeded")
        plans = {(p["boq_item_id"], p["product_id"]): p for p in self.masters()["plans"]}
        self.assertEqual(plans[(self.item.id, self.rebar.id)]["issued"], 5300)

    def test_issue_without_recipe_is_no_plan(self):
        self.seed(self.store, self.cement, 50)
        res = self.issue(5, product=self.cement)["result"]
        self.assertEqual(res["plan"], {"status": "no_plan"})

    def test_two_devices_cannot_drive_server_stock_negative(self):
        self.seed(self.store, self.rebar, 1000)
        a = self.issue(700, uuid="dev-a", op_id="op-a")
        b = self.issue(700, uuid="dev-b", op_id="op-b", user=self.keeper2)
        self.assertEqual((a["status"], b["status"], b["error"]["code"]), ("applied", "rejected", "validation"))
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 300)
        self.assertFalse(self.env["stock.quant"].search([("product_id", "=", self.rebar.id), ("quantity", "<", 0)]))

    def test_locked_rows_return_retry_not_an_error(self):
        """Another device holding the same stock rows (SELECT FOR UPDATE NOWAIT) surfaces as status "retry",
        is never remembered in the ledger, and so can be replayed with the same op_id once the lock clears."""
        from unittest.mock import patch
        from odoo.exceptions import LockError
        self.seed(self.store, self.rebar, 1000)
        with patch("odoo.addons.stock.models.stock_quant.StockQuant.lock_for_update", side_effect=LockError("busy")):
            res = self.issue(100, op_id="op-busy")
        self.assertEqual(res["status"], "retry")
        self.assertFalse(self.env["cm.sync.operation"].search([("op_id", "=", "op-busy")]),
                          "a retried op must not be remembered, so the client's replay can still apply it")
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 1000, "nothing moved on retry")
        # replay with the same op_id, lock now free: applies exactly once
        replay = self.issue(100, op_id="op-busy")
        self.assertEqual(replay["status"], "applied")
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 900)

    def test_full_batch_of_max_ops_applies_in_order(self):
        """A push at the contract's batch ceiling (100 ops) applies every op, each exactly once (SYNC-04/-09)."""
        from odoo.addons.cm_site_app.models.cm_sync_operation import MAX_OPS
        self.seed(self.store, self.rebar, MAX_OPS)
        ops = [self.op("stock.issue", f"op-stress-{i}", uuid=f"stress-{i}", store_id=self.store.id,
                       product_id=self.rebar.id, boq_item_id=self.item.id, quantity=1,
                       recipient="Foreman, Pier P2 gang") for i in range(MAX_OPS)]
        results = self.push(self.keeper, ops)
        self.assertEqual(len(results), MAX_OPS)
        self.assertTrue(all(r["status"] == "applied" for r in results), results)
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 0)
        self.assertEqual(self.env["cm.sync.operation"].search_count([("op_id", "like", "op-stress-%")]), MAX_OPS)

    def test_duplicate_retry_storm_applies_once(self):
        """A flaky network retrying the same op many times in a row still moves stock exactly once (SYNC-09)."""
        self.seed(self.store, self.rebar, 1000)
        results = [self.issue(50, op_id="op-storm") for _ in range(20)]
        self.assertEqual(results[0]["status"], "applied")
        self.assertTrue(all(r["status"] == "duplicate" for r in results[1:]), results)
        self.assertTrue(all(r["result"] == results[0]["result"] for r in results[1:]))
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 950)
        self.assertEqual(self.env["stock.move"].search_count([("cm_client_uuid", "=", "i-1")]), 1)

    def test_issue_needs_store_role_and_same_project_work_item(self):
        self.seed(self.store, self.rebar, 100)
        self.assertEqual(self.issue(1, user=self.munshi)["error"]["code"], "access_denied")
        other = self.env["project.project"].create({"name": "Other"})
        item = self.env["cm.boq.item"].create({"project_id": other.id, "code": "X", "name": "X", "unit": "cum",
                                               "quantity": 1, "rate": 1})
        self.assertEqual(self.issue(1, item=item)["status"], "rejected")
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 100)

    # transfer ----------------------------------------------------------------------------------------------
    def transfer(self, step, op_id, **payload):
        return self.push(self.keeper, [self.op("stock.transfer", op_id, step=step, **payload)])[0]

    def test_transfer_is_never_double_counted(self):
        self.seed(self.store, self.rebar, 500)
        transit = self.env.company.internal_transit_location_id
        total = lambda: sum(self.on_hand(loc, self.rebar) for loc in
                            (self.store.view_location_id, self.store_b.view_location_id, transit))
        d = self.transfer("dispatch", "op-t1", uuid="t-1", store_id=self.store.id, to_store_id=self.store_b.id,
                          product_id=self.rebar.id, quantity=200)
        self.assertEqual((d["status"], d["result"]["state"]), ("applied", "in_transit"))
        self.assertEqual((self.on_hand(self.store.view_location_id, self.rebar),
                          self.on_hand(self.store_b.view_location_id, self.rebar), total()), (300, 0, 500))
        self.assertEqual([(t["uuid"], t["to_store_id"], t["quantity"]) for t in self.masters()["in_transit"]],
                         [("t-1", self.store_b.id, 200)])
        r = self.transfer("receive", "op-t2", uuid="t-1r", dispatch_uuid="t-1", quantity=190)
        self.assertEqual(r["status"], "applied", r)
        self.assertTrue(r["result"]["needs_attention"], "received differs from dispatched (Q3)")
        self.assertEqual((self.on_hand(self.store_b.view_location_id, self.rebar), total()), (190, 500))
        again = self.transfer("receive", "op-t3", uuid="t-1r2", dispatch_uuid="t-1", quantity=200)
        self.assertEqual(again["status"], "rejected")
        self.assertEqual((self.on_hand(self.store_b.view_location_id, self.rebar), total()), (190, 500))
        self.assertFalse(self.masters()["in_transit"])

    def test_dispatch_cannot_exceed_stock(self):
        self.seed(self.store, self.rebar, 10)
        res = self.transfer("dispatch", "op-t1", uuid="t-1", store_id=self.store.id, to_store_id=self.store_b.id,
                            product_id=self.rebar.id, quantity=11)
        self.assertEqual(res["status"], "rejected")

    # count -------------------------------------------------------------------------------------------------
    def test_count_variance_is_traceable_and_applied_by_office(self):
        self.seed(self.store, self.rebar, 100)
        res = self.push(self.keeper, [self.op("stock.count", "op-c1", uuid="c-1", store_id=self.store.id,
                                              lines=[{"product_id": self.rebar.id, "counted": 96}])])[0]
        self.assertEqual(res["result"], {"state": "submitted", "lines": [
            {"product_id": self.rebar.id, "theoretical": 100, "counted": 96, "variance": -4}]})
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 100, "submitted, not applied")
        quant = self.env["stock.quant"].search([("location_id", "=", self.store.lot_stock_id.id),
                                                ("product_id", "=", self.rebar.id)])
        self.assertEqual((quant.inventory_quantity, quant.inventory_diff_quantity, quant.user_id),
                         (96, -4, self.keeper))
        quant.with_user(self.manager).action_apply_inventory()
        self.assertEqual(self.on_hand(self.store.view_location_id, self.rebar), 96)
        adj = self.env["stock.move"].search([("product_id", "=", self.rebar.id), ("is_inventory", "=", True)])
        self.assertEqual((len(adj), adj.quantity, adj.location_dest_id.usage), (1, 4, "inventory"))

    # attachments -------------------------------------------------------------------------------------------
    def test_challan_photo_attaches_to_receipt_by_uuid_and_hash(self):
        self.receipt(self.mock_po(), 10)
        sha = hashlib.sha256(base64.b64decode(PNG)).hexdigest()
        add = lambda op_id, uuid, digest: self.push(self.keeper, [self.op(
            "attachment.add", op_id, uuid=uuid, res_model="stock.move", res_uuid="r-1", name="challan.png",
            mimetype="image/png", sha256=digest, data=PNG)])[0]
        self.assertEqual(add("op-a0", "a-0", "0" * 64)["status"], "rejected", "hash mismatch = partial upload")
        res = add("op-a1", "a-1", sha)
        self.assertEqual(res["status"], "applied", res)
        att = self.env["ir.attachment"].browse(res["result"]["id"])
        self.assertEqual((att.res_model, att.res_id), ("stock.move", self.moves("r-1").id))
        self.assertEqual(add("op-a2", "a-1", sha)["result"]["id"], att.id, "same file uuid = same attachment")

    # store home / masters ----------------------------------------------------------------------------------
    def test_store_masters_home_data(self):
        self.mock_po()
        self.seed(self.store, self.rebar, 1000)
        self.issue(10)
        m = self.masters()
        self.assertTrue(m["user"]["can_store"])
        self.assertEqual(m["stores"], [{"id": self.store.id, "project_id": self.project.id, "location_id": self.site.id,
                                        "name": "Store A"}, {"id": self.store_b.id, "project_id": self.project.id,
                                                             "location_id": self.site_b.id, "name": "Store B"}])
        stock = {(s["store_id"], s["product_id"]): s["quantity"] for s in m["stock"]}
        self.assertEqual(stock[(self.store.id, self.rebar.id)], 990)
        self.assertEqual(m["store_today"], [{"store_id": self.store.id, "received": 0, "issued": 1}])
        kinds = [a["kind"] for a in m["store_attention"]]
        self.assertEqual(kinds, ["due"], "no low-stock alert without a configured minimum (Q9)")
        self.env["stock.warehouse.orderpoint"].create({"warehouse_id": self.store.id, "location_id": self.store.lot_stock_id.id,
                                                       "product_id": self.rebar.id, "product_min_qty": 1000,
                                                       "product_max_qty": 2000})
        low = [a for a in self.masters()["store_attention"] if a["kind"] == "low"]
        self.assertEqual([(a["product_id"], a["quantity"], a["minimum"]) for a in low], [(self.rebar.id, 990, 1000)])
        self.assertNotIn("days_left", low[0], "days left needs a configured daily use (Q9)")
        # A user without the store role gets no stock data (and no error).
        plain = self.masters(self.munshi)
        self.assertEqual((plain["user"]["can_store"], plain["stock"], plain["open_receipts"]), (False, [], []))

    def test_masters_keys_match_contract_fixture(self):
        expected = json.loads((Path(__file__).parents[2] / "cm_site_app/tests/fixtures/masters_v1.json").read_text())
        self.assertLessEqual(set(expected["response"]), set(self.masters()))  # other add-ons may add keys
        po = fixture("po_open_v1.json")["open_receipts"][0]
        self.mock_po()
        self.assertEqual(set(self.masters()["open_receipts"][0]), set(po))

    # shared fixtures (phone + server) ----------------------------------------------------------------------
    def resolve(self, value, refs):
        if isinstance(value, dict):
            return {k: self.resolve(v, refs) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve(v, refs) for v in value]
        return refs.get(value, value) if isinstance(value, str) else value

    def test_contract_fixtures_round_trip(self):
        self.seed(self.store, self.rebar, 6340)
        line = self.mock_po()
        refs = {"@store": self.store.id, "@store_b": self.store_b.id, "@rebar": self.rebar.id, "@cement": self.cement.id,
                "@item": self.item.id, "@receipt_line": line.id, "@png": PNG,
                "@receipt_uuid": fixture("ops_stock_receipt_v1.json")["request"]["ops"][0]["payload"]["uuid"],
                "@sha256": hashlib.sha256(base64.b64decode(PNG)).hexdigest()}
        self.issue(3100, uuid="before")
        for name in ("ops_stock_receipt_v1.json", "ops_stock_issue_v1.json", "ops_stock_transfer_v1.json",
                     "ops_attachment_add_v1.json", "ops_stock_count_v1.json"):
            fx = fixture(name)
            res = self.env["cm.sync.operation"].with_user(self.keeper)._cm_push(self.resolve(fx["request"]["ops"], refs))
            self.assertEqual(res["contract"], fx["response"]["contract"], name)
            for got, want in zip(res["results"], fx["response"]["results"]):
                self.assertEqual((got["op_id"], got["status"]), (want["op_id"], want["status"]), (name, got))
                self.assertEqual(set(got["result"]), set(want["result"]), name)
        issue = fixture("ops_stock_issue_v1.json")["response"]["results"][0]["result"]
        got = self.moves(fixture("ops_stock_issue_v1.json")["request"]["ops"][0]["payload"]["uuid"])
        self.assertEqual(got.cm_cost_code_id, self.code)
        self.assertEqual(issue["plan"]["allowance"], 5200)
