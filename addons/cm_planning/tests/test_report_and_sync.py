import json
from datetime import timedelta
from pathlib import Path

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.cm_procurement.tests.common import ProcurementCase

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "masters_b_v1.json").read_text(encoding="utf-8"))


@tagged("post_install", "-at_install")
class TestReportAndSync(ProcurementCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.loc = cls.env["cm.location"].create({"name": "Pier P2", "project_id": cls.project.id})
        cls.hari = cls.env["hr.employee"].create({"name": "Hari"})

    def _push(self, *ops, user=None):
        return self.env["cm.sync.operation"].with_user(user or self.engineer)._cm_push(
            [{"op_id": i, "action": a, "payload": p} for i, a, p in ops])["results"]

    def _log(self, **vals):
        return {"uuid": "log-b-1", "project_id": self.project.id, "date": str(self.today), "weather": "rain",
                "work": [{"uuid": "wb1", "boq_item_id": self.item.id, "location_id": self.loc.id, "quantity": 18}],
                "labour": [{"uuid": "lb1", "trade": "mason", "headcount": 1, "employee_id": self.hari.id, "boq_item_id": self.item.id,
                            "hours": 8, "ot_hours": 2}], **vals}

    def test_attendance_and_weather_arrive_once(self):
        first, = self._push(("o1", "site_log.upsert", self._log()))
        again, = self._push(("o1", "site_log.upsert", self._log()))
        other, = self._push(("o2", "site_log.upsert", self._log()))
        self.assertEqual([r["status"] for r in (first, again, other)], ["applied", "duplicate", "applied"])
        log = self.env["cm.site.log"].browse(first["result"]["id"])
        self.assertEqual((log.weather, len(log.labour_ids), log.labour_ids.employee_id, log.labour_ids.hours), ("rain", 1, self.hari, 8))
        self.env["cm.wage.rate"].create({"trade": "mason", "daily_rate": 1000, "ot_rate": 200, "date_from": self.today}).action_approve()
        log.action_submit()
        log.action_approve()
        self.assertEqual(self.env["cm.cost.ledger"].costs([("cm_project_id", "=", self.project.id)]), {"labour": 1400})

    def test_weather_is_kept_when_the_log_is_submitted_at_once(self):
        result, = self._push(("o3", "site_log.upsert", self._log(submit=True)))
        log = self.env["cm.site.log"].browse(result["result"]["id"])
        self.assertEqual((log.state, log.weather), ("submitted", "rain"))

    def test_mixed_request_through_the_outbox(self):
        payload = {"uuid": "rq1", "project_id": self.project.id, "boq_item_id": self.item.id, "needed_by": str(self.today + timedelta(days=2)),
                   "submit": True, "lines": [{"uuid": "x", "product_id": self.cement.id, "quantity": 300},
                                             {"uuid": "y", "product_id": self.aggregate.id, "quantity": 12}]}
        sent, = self._push(("r1", "requisition.upsert", payload))
        self.assertEqual(sent["result"]["state"], "submitted")
        req = self.env["cm.requisition"].browse(sent["result"]["id"])
        self.assertEqual(req.line_ids.mapped("route"), ["purchase", "crusher"])
        denied, = self._push(("a1", "approval.decide", {"kind": "requisition", "id": req.id, "approve": True}))
        self.assertEqual((denied["status"], denied["error"]["code"]), ("rejected", "access_denied"))
        ok, = self._push(("a2", "approval.decide", {"kind": "requisition", "id": req.id, "approve": True}), user=self.pm)
        self.assertEqual(ok["status"], "applied")
        late, = self._push(("a3", "approval.decide", {"kind": "requisition", "id": req.id, "approve": False, "reason": "no"}), user=self.pm)
        self.assertEqual(late["status"], "conflict")  # decided already

    def test_closed_period_reaches_the_phone_with_its_code(self):
        self.env.company.sudo().fiscalyear_lock_date = self.today
        result, = self._push(("c1", "site_log.upsert", self._log()))
        self.assertEqual((result["status"], result["error"]["code"]), ("rejected", "closed_period"))

    def test_masters_carry_the_engineer_and_manager_screens(self):
        self.project.write({"cm_report_due": 18.0, "date_start": self.today, "date": self.today + timedelta(days=60)})
        self.env["cm.activity"].create({"project_id": self.project.id, "boq_item_id": self.item.id, "duration": 5})
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 7.5})
        self.env["cm.material.plan"]._cm_ensure(self.project)
        self.env["cm.material.plan"].search([("project_id", "=", self.project.id)]).daily_use = 80
        self._request().action_submit()
        m = self.env["cm.site.log"].with_user(self.engineer)._cm_sync_masters()
        mine = lambda key: [r for r in m[key] if r.get("project_id") == self.project.id]
        self.assertEqual(next(p["report_due"] for p in m["projects"] if p["id"] == self.project.id), "18:00")
        self.assertEqual(m["user"]["roles"], ["engineer"])
        self.assertEqual({r["quantity"] for r in mine("plan")}, {20})
        self.assertEqual([(r["on_hand"], r["days_left"]) for r in mine("materials")], [(120, 1.5)])  # mockup M4: cement 1.5 days
        self.assertIn({"product_id": self.aggregate.id, "quantity": 40}, m["crusher"])
        self.assertEqual((len(mine("requisitions")), m["approvals"]), (1, []))
        for key in ("plan", "materials", "crusher", "workers", "requisitions"):  # same shape as the phone's fixture
            self.assertEqual(set(m[key][0]), set(FIXTURE[key][0]), key)
        self.assertLessEqual(set(FIXTURE) - {"_doc"}, set(m))
        self.assertEqual(len(self.env["cm.site.log"].with_user(self.pm)._cm_sync_masters()["approvals"]), 1)

    def test_issue_request_comes_from_recipes_only(self):
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": self.today, "work_ids": [
            (0, 0, {"boq_item_id": self.item.id, "location_id": self.loc.id, "quantity": 18})]})
        with self.assertRaises(UserError):
            log.action_create_issue_request()  # no recipe, no suggestion
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 7.5})
        req = self.env["cm.requisition"].search(log.action_create_issue_request()["domain"])
        self.assertEqual((req.kind, req.state, req.line_ids.quantity), ("issue", "draft", 135))  # mockup M5: 135 bags
        self.assertEqual(self.env["cm.supply"].stock(self.cement, self.project)[self.cement.id], 120)  # nothing was issued

    def test_late_report(self):
        self.project.cm_report_due = 18.0
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": self.today - timedelta(days=1),
                                              "delay_ids": [(0, 0, {"cause": "rain", "hours": 1})]})
        self.assertFalse(log.report_late)
        log.action_submit()
        self.assertTrue(log.report_late)
