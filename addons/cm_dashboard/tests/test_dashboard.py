from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestOverview(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.munshi = new_test_user(cls.env, "dash_munshi", groups="cm_base.group_munshi")
        cls.auditor = new_test_user(cls.env, "dash_auditor", groups="cm_base.group_munshi,cm_audit.group_auditor")
        Project = cls.env["project.project"]
        cls.site = Project.create({"name": "AAA Dashboard Site", "privacy_visibility": "employees"})
        cls.idle_site = Project.create({"name": "AAB Quiet Site", "privacy_visibility": "employees"})
        loc = cls.env["cm.location"].create({"name": "Block A", "project_id": cls.site.id})
        Boq = cls.env["cm.boq.item"]
        cls.slab = Boq.create({"project_id": cls.site.id, "code": "1", "name": "Slab", "unit": "cum", "quantity": 10, "rate": 100})
        Boq.create({"project_id": cls.site.id, "code": "2", "name": "Wall", "unit": "sqm", "quantity": 10, "rate": 50})
        Boq.create({"project_id": cls.idle_site.id, "code": "1", "name": "Road", "unit": "m", "quantity": 1, "rate": 1})
        Log = cls.env["cm.site.log"]
        work = [(0, 0, {"boq_item_id": cls.slab.id, "location_id": loc.id, "quantity": 5})]
        approved = Log.create({"project_id": cls.site.id, "date": cls.today - timedelta(days=2), "work_ids": work})
        approved.action_submit()
        approved.action_approve()
        cls.waiting = Log.create({"project_id": cls.site.id, "date": cls.today - timedelta(days=1),
                                  "labour_ids": [(0, 0, {"trade": "helper", "headcount": 3})]})
        cls.waiting.action_submit()
        Log.create({"project_id": cls.site.id, "date": cls.today,
                    "labour_ids": [(0, 0, {"trade": "mason", "headcount": 7})],
                    "delay_ids": [(0, 0, {"cause": "rain", "hours": 2})]})
        cls.finding = cls.env["cm.audit.finding"].create(
            {"name": "Test high finding", "risk": "high", "project_id": cls.site.id})

    def _card(self, data, project):
        return next(c for c in data["projects"] if c["id"] == project.id)

    def test_kpis(self):
        data = self.env["cm.dashboard"].with_user(self.auditor).get_overview()
        k = data["kpis"]
        self.assertGreaterEqual(k["logs_today"], 1)
        self.assertGreaterEqual(k["workers_today"], 7)
        self.assertGreaterEqual(k["to_approve"], 1)
        self.assertGreaterEqual(k["delay_week"], 2)
        self.assertGreaterEqual(k["findings"]["high"], 1)
        self.assertTrue(data["user"]["is_auditor"])

    def test_project_card_progress_is_value_weighted_and_week_strip(self):
        card = self._card(self.env["cm.dashboard"].get_overview(), self.site)
        self.assertEqual((card["boq_value"], card["done_value"]), (1500.0, 500.0))
        self.assertAlmostEqual(card["progress"], 33.3)
        self.assertEqual(card["today_state"], "draft")
        states = {d["date"]: d["state"] for d in card["days"]}
        self.assertEqual(states[str(self.today - timedelta(days=2))], "approved")
        self.assertEqual(states[str(self.today - timedelta(days=1))], "submitted")
        self.assertEqual(len(card["days"]), 7)
        # Before the site's first log nothing is "missing".
        before = self.today - timedelta(days=3)
        self.assertIn(states[str(before)], ("none", "holiday"))

    def test_attention_list(self):
        data = self.env["cm.dashboard"].with_user(self.auditor).get_overview()
        kinds = {(a["kind"], a["res_model"], a["res_id"]) for a in data["attention"]}
        self.assertIn(("finding", "cm.audit.finding", self.finding.id), kinds)
        self.assertIn(("approval", "cm.site.log", self.waiting.id), kinds)
        if self.today.weekday() != 5:  # Saturday: no log expected
            self.assertIn(("missing", "project.project", self.idle_site.id), kinds)

    def test_receivables_and_overdue_bills(self):
        client = self.env["res.partner"].create({"name": "Dashboard Client"})
        project = self.env["project.project"].create({
            "name": "AAC Billed Site", "privacy_visibility": "employees", "partner_id": client.id,
            "cm_retention_pct": 0, "cm_tds_pct": 0, "cm_vat_pct": 0, "cm_payment_days": 42,
            "cm_billing_terms_confirmed": True})
        loc = self.env["cm.location"].create({"name": "Block A", "project_id": project.id})
        item = self.env["cm.boq.item"].create({"project_id": project.id, "code": "1", "name": "Slab", "unit": "cum",
                                               "quantity": 10, "rate": 1000})
        self.env["cm.measurement"].create({"project_id": project.id, "boq_item_id": item.id, "location_id": loc.id,
                                           "date": self.today, "manual_qty": 4}).action_approve()
        bill = self.env["cm.bill"].create({"project_id": project.id, "period_to": self.today})
        bill.action_submit()
        bill.sudo().write({"due_date": self.today - timedelta(days=5)})

        data = self.env["cm.dashboard"].get_overview()
        self.assertTrue(data["kpis"]["show_billing"])
        self.assertGreaterEqual(data["kpis"]["overdue_bills"], 1)
        row = next(r for r in data["receivables"] if r["partner_id"] == client.id)
        self.assertEqual((row["total"], row["overdue"]), (4000.0, 4000.0))
        alert = next(a for a in data["attention"] if a["res_model"] == "cm.bill" and a["res_id"] == bill.id)
        self.assertEqual((alert["kind"], alert["risk"]), ("bill", "high"))
        self.assertIn("5 days late", alert["meta"])

        site_view = self.env["cm.dashboard"].with_user(self.munshi).get_overview()  # bills are office-only
        self.assertEqual((site_view["kpis"]["show_billing"], site_view["receivables"]), (False, []))

    def test_findings_follow_access_rights(self):
        data = self.env["cm.dashboard"].with_user(self.munshi).get_overview()
        self.assertEqual(data["kpis"]["findings"]["high"], 0)  # not assigned to the munshi
        self.assertFalse(data["user"]["is_auditor"])

    def test_login_opens_the_construction_overview(self):
        """X-11: Odoo opens the first app, so ours must come before its chat."""
        Menu = self.env["ir.ui.menu"].with_user(self.munshi)
        visible = Menu.browse(Menu._visible_menu_ids()).sorted(lambda m: (m.sequence, m.id))
        first = visible.filtered(lambda m: not m.parent_id)[:1]
        self.assertEqual(first, self.env.ref("cm_base.menu_cm_root"))
        self.assertEqual(visible.filtered(lambda m: m.parent_id == first)[:1], self.env.ref("cm_dashboard.menu_cm_overview"))
