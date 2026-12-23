import base64

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


class SyncCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.munshi = new_test_user(cls.env, "sync_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(cls.env, "sync_engineer", groups="cm_base.group_site_engineer")
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "Hospital", "privacy_visibility": "employees"})
        cls.private = Project.create({"name": "Private Dam", "privacy_visibility": "followers"})
        cls.project.message_subscribe((cls.munshi | cls.engineer).partner_id.ids)
        cls.loc = cls.env["cm.location"].create({"name": "Block B", "project_id": cls.project.id})
        cls.item = cls.env["cm.boq.item"].create({"project_id": cls.project.id, "code": "2.1",
                                                  "name": "M20 concrete", "unit": "cum", "quantity": 120, "rate": 1})
        cls.env["cm.boq.item"].create({"project_id": cls.private.id, "code": "9", "name": "Secret weir",
                                       "unit": "cum", "quantity": 1, "rate": 1})
        cls.cement = cls.env["product.product"].create({"name": "OPC Cement", "uom_id": cls.env.ref("cm_base.uom_bag").id})
        cls.today = str(fields.Date.today())

    def payload(self, **extra):
        return {
            "uuid": "log-1", "project_id": self.project.id, "date": self.today,
            "work": [{"uuid": "w-1", "boq_item_id": self.item.id, "location_id": self.loc.id, "quantity": 18}],
            "labour": [{"uuid": "l-1", "trade": "helper", "headcount": 22}],
            "material": [{"uuid": "m-1", "product_id": self.cement.id, "quantity": 130}],
            "delay": [{"uuid": "d-1", "cause": "equipment", "hours": 2, "note": "Pump stopped"}],
            **extra,
        }

    def push(self, user, payload):
        return self.env["cm.site.log"].with_user(user)._cm_sync_push(payload)


@tagged("post_install", "-at_install")
class TestSync(SyncCommon):
    def test_masters_respect_visibility_and_roles(self):
        m = self.env["cm.site.log"].with_user(self.munshi)._cm_sync_masters()
        self.assertIn(self.project.id, [p["id"] for p in m["projects"]])
        self.assertNotIn(self.private.id, [p["id"] for p in m["projects"]])
        self.assertEqual([b["code"] for b in m["boq_items"]], ["2.1"])
        self.assertEqual(m["locations"][0]["name"], "Block B")
        self.assertIn(["mason", "Mason (Dakarmi)"], m["trades"])
        self.assertFalse(m["user"]["can_submit"])
        self.assertTrue(self.env["cm.site.log"].with_user(self.engineer)._cm_sync_masters()["user"]["can_submit"])

    def test_push_is_idempotent_and_updates_by_uuid(self):
        first = self.push(self.munshi, self.payload())
        again = self.push(self.munshi, self.payload())
        self.assertEqual(first["id"], again["id"])
        log = self.env["cm.site.log"].browse(first["id"])
        self.assertEqual((len(log.work_ids), log.labour_total, log.delay_hours), (1, 22, 2))
        self.assertEqual(log.material_ids.uom_id, self.env.ref("cm_base.uom_bag"))
        changed = self.payload()
        changed["work"][0]["quantity"] = 20
        self.push(self.munshi, changed)
        self.assertEqual(log.work_ids.quantity, 20)

    def test_push_appends_to_existing_day_log(self):
        office = self.env["cm.site.log"].create({"project_id": self.project.id, "date": self.today,
                                                 "labour_ids": [(0, 0, {"trade": "mason", "headcount": 3})]})
        result = self.push(self.munshi, self.payload())
        self.assertEqual(result["id"], office.id)
        self.assertEqual(office.labour_total, 25)

    def test_deleted_lines_removed_by_uuid_only(self):
        result = self.push(self.munshi, self.payload())
        log = self.env["cm.site.log"].browse(result["id"])
        self.push(self.munshi, self.payload(delay=[], deleted=["d-1", "not-a-real-uuid"]))
        self.assertFalse(log.delay_ids)
        self.assertEqual(len(log.work_ids), 1)

    def test_submit_flag(self):
        result = self.push(self.munshi, self.payload(submit=True))
        self.assertEqual(result["state"], "draft")
        self.assertTrue(result.get("warning"))
        result = self.push(self.engineer, self.payload(submit=True))
        self.assertEqual(result["state"], "submitted")

    def test_submitted_log_rejects_new_lines_but_accepts_resend(self):
        self.push(self.engineer, self.payload(submit=True))
        resend = self.push(self.engineer, self.payload(submit=True))
        self.assertEqual((resend["state"], resend.get("error")), ("submitted", None))
        late = self.payload(labour=[{"uuid": "l-1", "trade": "helper", "headcount": 22},
                                    {"uuid": "l-2", "trade": "mason", "headcount": 2}])
        result = self.push(self.munshi, late)
        self.assertTrue(result.get("error"))
        self.assertEqual(self.env["cm.site.log"].browse(result["id"]).labour_total, 22)
        # An edited value (not just a new line) must also be reported, never silently dropped.
        edited = self.payload()
        edited["work"][0]["quantity"] = 25
        self.assertTrue(self.push(self.munshi, edited).get("error"))
        self.assertTrue(self.push(self.munshi, self.payload(deleted=["d-1"])).get("error"))

    def test_new_log_rules(self):
        with self.assertRaises(UserError):
            self.push(self.munshi, self.payload(uuid="log-future", date="2099-01-01"))

    def test_hidden_project_rejected(self):
        with self.assertRaises(AccessError):
            self.push(self.munshi, self.payload(project_id=self.private.id, work=[]))

    def test_bad_payload_rejected(self):
        with self.assertRaises(UserError):
            self.push(self.munshi, self.payload(work=[{"uuid": "w-9", "boq_item_id": self.item.id,
                                                       "location_id": self.loc.id, "quantity": "lots"}]))
        with self.assertRaises(UserError):
            self.push(self.munshi, self.payload(uuid=None))

    def test_photo_push(self):
        log_id = self.push(self.munshi, self.payload())["id"]
        Log = self.env["cm.site.log"].with_user(self.munshi)
        args = {"log_id": log_id, "uuid": "p-1", "name": "pour.png", "mimetype": "image/png", "data": PNG}
        first = Log._cm_sync_photo(**args)
        again = Log._cm_sync_photo(**args)
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(self.env["cm.site.log"].browse(log_id).photo_ids.ids, [first["id"]])
        with self.assertRaises(UserError):
            Log._cm_sync_photo(**{**args, "uuid": "p-2", "mimetype": "application/pdf"})
        with self.assertRaises(UserError):
            Log._cm_sync_photo(**{**args, "uuid": "p-3", "data": base64.b64encode(b"x" * 7_000_000).decode()})
        with self.assertRaises(UserError):  # declared PNG, but the bytes are not an image
            Log._cm_sync_photo(**{**args, "uuid": "p-4", "data": base64.b64encode(b"<svg onload=alert(1)>").decode()})
        self.env["cm.site.log"].browse(log_id).action_submit()
        with self.assertRaises(UserError):  # evidence is frozen once submitted
            Log._cm_sync_photo(**{**args, "uuid": "p-5"})
        self.assertEqual(Log._cm_sync_photo(**args)["id"], first["id"])  # re-send is still idempotent


@tagged("post_install", "-at_install")
class TestSyncRoutes(HttpCase):
    def test_routes_need_login_and_work_when_logged_in(self):
        with self.assertRaises(JsonRpcException):
            self.make_jsonrpc_request("/cm/api/v1/masters")
        new_test_user(self.env, "route_munshi", password="route_munshi_pw", groups="cm_base.group_munshi")
        self.authenticate("route_munshi", "route_munshi_pw")
        result = self.make_jsonrpc_request("/cm/api/v1/masters")
        self.assertIn("projects", result)
        self.assertEqual(self.url_open("/site", allow_redirects=False).status_code, 303)
        self.assertIsInstance(self.make_jsonrpc_request("/cm/api/v1/desk/menu"), list)
        for call in ("_open", "search", "unlink"):
            with self.assertRaises(JsonRpcException):
                self.make_jsonrpc_request(f"/cm/api/v1/desk/{call}", {"ref": {"model": "res.users"}})
