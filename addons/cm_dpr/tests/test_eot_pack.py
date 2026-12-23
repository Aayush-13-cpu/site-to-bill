from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.cm_base.bikram_sambat import format_bs

from .test_site_log import PNG

D1, D2, D3, D4 = date(2026, 7, 6), date(2026, 7, 7), date(2026, 7, 9), date(2026, 8, 3)


@tagged("post_install", "-at_install")
class TestEotPack(TransactionCase):
    """A5: delay register and extension-of-time evidence pack, built only from approved daily logs."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.engineer = new_test_user(cls.env, "eot_engineer", groups="cm_base.group_site_engineer")
        Project = cls.env["project.project"]
        cls.project = Project.create({"name": "EOT Site", "privacy_visibility": "employees"})
        cls.other = Project.create({"name": "Other Site", "privacy_visibility": "employees"})
        cls.project.message_subscribe(cls.engineer.partner_id.ids)
        cls.other.message_subscribe(cls.engineer.partner_id.ids)
        cls.loc = cls.env["cm.location"].create({"name": "Block A", "project_id": cls.project.id})
        cls.photo = cls.env["ir.attachment"].create({"name": "flooded.png", "datas": PNG, "mimetype": "image/png"})

    def _log(self, day, delays, project=None, approve=True, photos=()):
        project = project or self.project
        log = self.env["cm.site.log"].create({
            "project_id": project.id, "date": day, "photo_ids": [(6, 0, [p.id for p in photos])],
            "delay_ids": [(0, 0, {"cause": cause, "hours": hours, "note": note,
                                  "location_id": self.loc.id if project == self.project else False})
                          for cause, hours, note in delays],
        })
        log.action_submit()
        if approve:
            log.action_approve()
        return log

    def _pack(self, **vals):
        return self.env["cm.eot.pack.wizard"].with_user(self.engineer).create({
            "project_id": self.project.id, "date_from": date(2026, 7, 1), "date_to": date(2026, 7, 31), **vals})

    def test_delay_register_is_searchable_by_project_and_date(self):
        log = self._log(D1, [("rain", 3, "")])
        found = self.env["cm.site.log.delay"].search([("project_id", "=", self.project.id), ("date", "=", D1)])
        self.assertEqual(found, log.delay_ids)
        self.assertEqual(found.date_bs, format_bs(D1))

    def test_pack_groups_claimable_delays_from_approved_logs_only(self):
        self._log(D1, [("rain", 3, "Storm"), ("labour", 2, "Gang absent")], photos=[self.photo])
        self._log(D2, [("rain", 5, ""), ("instruction", 4, "Slab pour on hold: consultant letter 12")])
        self._log(D3, [("drawing", 8, "Revised beam drawing awaited")], approve=False)  # not approved: no evidence
        self._log(D4, [("rain", 6, "")])  # outside the period
        self._log(D1, [("rain", 7, "")], project=self.other)  # another project
        data = self._pack()._cm_eot_data()
        by_cause = {c["code"]: c for c in data["causes"]}
        self.assertEqual(set(by_cause), {"rain", "instruction"})  # labour shortage is the contractor's own risk
        rain = by_cause["rain"]
        self.assertEqual((rain["hours"], rain["days"], len(rain["events"])), (8.0, 2, 2))
        self.assertEqual(by_cause["instruction"]["equivalent_days"], 0.5)  # 4 h of an 8 h working day
        self.assertEqual((data["total_hours"], data["total_days"], data["total_equivalent_days"]), (12.0, 2, 1.5))
        self.assertEqual(data["causes"][0]["code"], "rain")  # most hours first
        self.assertEqual([(p["date"], p["attachments"]) for p in data["photos"]], [(D1, self.photo)])

    def test_contractor_side_causes_on_request(self):
        self._log(D1, [("rain", 3, ""), ("labour", 2, "")])
        data = self._pack(include_contractor=True)._cm_eot_data()
        self.assertEqual({c["code"] for c in data["causes"]}, {"rain", "labour"})

    def test_period_and_working_day_must_make_sense(self):
        with self.assertRaises(ValidationError):
            self._pack(date_from=date(2026, 8, 1), date_to=date(2026, 7, 1))
        with self.assertRaises(ValidationError):
            self._pack(hours_per_day=0)

    def test_site_clerk_cannot_prepare_claims(self):
        munshi = new_test_user(self.env, "eot_munshi", groups="cm_base.group_munshi")
        with self.assertRaises(AccessError):
            self.env["cm.eot.pack.wizard"].with_user(munshi).create({
                "project_id": self.project.id, "date_from": date(2026, 7, 1), "date_to": date(2026, 7, 31)})

    def test_pdf_has_bs_and_ad_dates_details_and_photos(self):
        self._log(D1, [("rain", 3, "Storm flooded the footing")], photos=[self.photo])
        wizard = self._pack()
        html = self.env["ir.actions.report"]._render_qweb_html("cm_dpr.action_report_eot_pack", wizard.ids)[0].decode()
        for expected in ("Storm flooded the footing", format_bs(D1), "Rain / Weather", "data:image/png;base64",
                         "Extension of Time"):
            self.assertIn(expected, html)
