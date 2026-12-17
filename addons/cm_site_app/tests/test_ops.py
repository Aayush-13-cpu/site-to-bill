import json
from pathlib import Path

from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_sync import SyncCommon

# Shared with the phone app's tests (site-app/src/outbox.test.ts): one fixture, both sides.
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "ops_push_v1.json").read_text())


@tagged("post_install", "-at_install")
class TestOps(SyncCommon):
    def ops(self, user, ops):
        return self.env["cm.sync.operation"].with_user(user)._cm_push(ops)

    def op(self, op_id="op-1", **payload):
        return {"op_id": op_id, "action": "site_log.upsert", "payload": self.payload(**payload)}

    def resolve(self, value):
        """Replace fixture placeholders (@project, @item, @loc, @today) with this test database's ids."""
        refs = {"@project": self.project.id, "@item": self.item.id, "@loc": self.loc.id, "@today": self.today}
        if isinstance(value, dict):
            return {k: self.resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve(v) for v in value]
        return refs.get(value, value) if isinstance(value, str) else value

    def test_contract_fixture_round_trip(self):
        res = self.ops(self.munshi, self.resolve(FIXTURE["request"]["ops"]))
        self.assertEqual(res["contract"], FIXTURE["response"]["contract"])
        self.assertEqual([(r["op_id"], r["status"]) for r in res["results"]],
                         [(r["op_id"], r["status"]) for r in FIXTURE["response"]["results"]])
        self.assertEqual(set(res["results"][0]["result"]), set(FIXTURE["response"]["results"][0]["result"]))
        self.assertEqual(res["results"][1]["error"]["code"], FIXTURE["response"]["results"][1]["error"]["code"])

    def test_applied_once_then_duplicate_returns_original_result(self):
        first = self.ops(self.munshi, [self.op()])["results"][0]
        self.assertEqual(first["status"], "applied")
        # Timeout after the server committed: the phone re-sends the same op, even with an edited payload.
        again = self.ops(self.munshi, [self.op(remarks="changed later")])["results"][0]
        self.assertEqual((again["status"], again["result"]), ("duplicate", first["result"]))
        log = self.env["cm.site.log"].browse(first["result"]["id"])
        self.assertEqual((len(log.work_ids), log.remarks or ""), (1, ""))
        self.assertEqual(self.env["cm.sync.operation"].search_count([("op_id", "=", "op-1")]), 1)

    def test_rejected_op_is_isolated_and_not_remembered(self):
        bad = {"op_id": "op-bad", "action": "site_log.upsert", "payload": {"uuid": "x", "project_id": "nope"}}
        res = self.ops(self.munshi, [bad, self.op("op-2")])["results"]
        self.assertEqual([r["status"] for r in res], ["rejected", "applied"])
        self.assertEqual(res[0]["error"]["code"], "validation")
        # Not stored, so a corrected payload with the same op id is validated again.
        self.assertFalse(self.env["cm.sync.operation"].search([("op_id", "=", "op-bad")]))

    def test_unknown_action_rejected(self):
        res = self.ops(self.munshi, [{"op_id": "op-3", "action": "stock.teleport", "payload": {}}])["results"][0]
        self.assertEqual((res["status"], res["error"]["code"]), ("rejected", "unknown_action"))

    def test_op_id_of_another_user_is_not_replayed(self):
        self.ops(self.munshi, [self.op()])
        res = self.ops(self.engineer, [self.op()])["results"][0]
        self.assertEqual((res["status"], res["error"]["code"]), ("rejected", "forbidden"))
        self.assertNotIn("result", res)

    def test_hidden_project_is_access_denied(self):
        op = self.op("op-4")
        op["payload"]["project_id"] = self.private.id
        op["payload"]["work"] = []
        res = self.ops(self.munshi, [op])["results"][0]
        self.assertEqual(res["status"], "rejected")
        self.assertIn(res["error"]["code"], ("access_denied", "validation"))

    def test_locked_log_is_conflict_and_can_be_resubmitted(self):
        self.ops(self.engineer, [self.op("op-5", submit=True)])
        res = self.ops(self.engineer, [self.op("op-6", work=[{"uuid": "w-new", "boq_item_id": self.item.id,
                                                             "location_id": self.loc.id, "quantity": 2}])])
        self.assertEqual((res["results"][0]["status"], res["results"][0]["error"]["code"]), ("conflict", "locked"))
        self.assertFalse(self.env["cm.sync.operation"].search([("op_id", "=", "op-6")]))

    def test_batch_shape_is_validated(self):
        with self.assertRaises(UserError):
            self.ops(self.munshi, {"op_id": "x"})
        with self.assertRaises(UserError):
            self.ops(self.munshi, [self.op(str(i)) for i in range(101)])
        res = self.ops(self.munshi, [{"op_id": "", "action": "site_log.upsert", "payload": {}}])["results"][0]
        self.assertEqual((res["status"], res["error"]["code"]), ("rejected", "validation"))

    def test_masters_announce_contract_version(self):
        m = self.env["cm.site.log"].with_user(self.munshi)._cm_sync_masters()
        self.assertEqual(m["contract"], FIXTURE["response"]["contract"])

    def test_attachment_only_for_registered_models(self):
        op = {"op_id": "op-att", "action": "attachment.add",
              "payload": {"uuid": "f-1", "res_model": "res.partner", "res_uuid": "x", "mimetype": "image/png", "data": ""}}
        res = self.ops(self.munshi, [op])["results"][0]
        self.assertEqual((res["status"], res["error"]["code"]), ("rejected", "validation"))
