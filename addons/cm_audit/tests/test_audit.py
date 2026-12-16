import json
from datetime import date, datetime, timedelta

import psycopg2

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

THU, FRI, SAT, SUN = date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 7), date(2026, 11, 8)


class AuditCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.munshi = new_test_user(cls.env, "aud_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(cls.env, "aud_engineer", groups="cm_base.group_site_engineer")
        cls.pm = new_test_user(cls.env, "aud_pm", groups="cm_base.group_pm")
        cls.auditor = new_test_user(cls.env, "aud_auditor", groups="cm_base.group_munshi,cm_audit.group_auditor")
        cls.project = cls.env["project.project"].create({"name": "Audit Site", "privacy_visibility": "employees"})
        cls.loc = cls.env["cm.location"].create({"name": "Block A", "project_id": cls.project.id})
        cls.item = cls.env["cm.boq.item"].create({"project_id": cls.project.id, "code": "2.1", "name": "M20 concrete",
                                                  "unit": "cum", "quantity": 20, "rate": 15000})
        cls.pump = cls.env["maintenance.equipment"].create({"name": "Pump", "cm_max_fuel_per_hour": 5})
        cls.Trail = cls.env["cm.audit.log"]

    def _log(self, day, qty=5, **vals):
        return self.env["cm.site.log"].create({
            "project_id": self.project.id, "date": day,
            "work_ids": [(0, 0, {"boq_item_id": self.item.id, "location_id": self.loc.id, "quantity": qty})],
            **vals,
        })

    def _approve(self, log, submitted_on=None):
        log.action_submit()
        log.write({"submitted_on": submitted_on or datetime.combine(log.date, datetime.min.time())})  # su: test clock
        log.action_approve()
        return log

    def _run(self, date_from=THU, date_to=SUN):
        run = self.env["cm.audit.run"].with_user(self.auditor).create(
            {"date_from": date_from, "date_to": date_to, "project_ids": [(6, 0, self.project.ids)]})
        run.action_run()
        return run

    def _found(self, run, code):
        return run.finding_ids.filtered(lambda f: f.check_code == code)


@tagged("post_install", "-at_install")
class TestAuditTrail(AuditCommon):
    def test_records_create_write_unlink_with_old_and_new_values(self):
        item = self.env["cm.boq.item"].create({"project_id": self.project.id, "code": "9.1", "name": "Plaster",
                                               "unit": "sqm", "quantity": 10, "rate": 100})
        item.quantity = 12
        item_id = item.id
        item.unlink()
        entries = self.Trail.search([("model", "=", "cm.boq.item"), ("res_id", "=", item_id)], order="sequence")
        self.assertEqual(entries.mapped("operation"), ["create", "write", "unlink"])
        self.assertEqual(json.loads(entries[1].changes)["quantity"], [10.0, 12.0])
        self.assertEqual(json.loads(entries[2].changes)["code"], ["9.1", None])

    def test_records_the_real_user_even_through_workflow_buttons(self):
        log = self._log(THU)
        log.with_user(self.engineer).action_submit()
        entry = self.Trail.search([("model", "=", "cm.site.log"), ("res_id", "=", log.id),
                                   ("operation", "=", "write")], order="sequence desc", limit=1)
        self.assertEqual(entry.user_id, self.engineer)
        self.assertEqual(json.loads(entry.changes)["state"], ["draft", "submitted"])

    def test_chain_verifies_and_detects_edited_or_deleted_entries(self):
        self._log(THU).action_submit()
        self.assertTrue(self.Trail._cm_verify_chain()["ok"])
        last, middle = self.Trail.search([], order="sequence desc", limit=2)
        cr = self.env.cr
        cr.execute("ALTER TABLE cm_audit_log DISABLE TRIGGER cm_audit_log_append_only")  # what a DB admin could do
        cr.execute("UPDATE cm_audit_log SET changes = %s WHERE id = %s", ['{"state": ["draft", "approved"]}', last.id])
        self.assertEqual(self.Trail._cm_verify_chain()["broken_at"], last.sequence)
        cr.execute("DELETE FROM cm_audit_log WHERE id = %s", [middle.id])
        cr.execute("ALTER TABLE cm_audit_log ENABLE TRIGGER cm_audit_log_append_only")
        self.assertEqual(self.Trail._cm_verify_chain()["broken_at"], last.sequence)  # gap is reported

    def test_truncated_tail_is_detected_by_the_anchor(self):
        self._log(THU)
        self.assertTrue(self.Trail._cm_verify_chain()["ok"])  # stores the anchor
        last = self.Trail.search([], order="sequence desc", limit=1)
        self.env.cr.execute("ALTER TABLE cm_audit_log DISABLE TRIGGER cm_audit_log_append_only")
        self.env.cr.execute("DELETE FROM cm_audit_log WHERE id = %s", [last.id])
        self.env.cr.execute("ALTER TABLE cm_audit_log ENABLE TRIGGER cm_audit_log_append_only")
        self.assertFalse(self.Trail._cm_verify_chain()["ok"])

    @mute_logger("odoo.sql_db")
    def test_trail_cannot_be_changed(self):
        self._log(THU)
        entry = self.Trail.search([], limit=1)
        with self.assertRaises(psycopg2.Error), self.env.cr.savepoint():
            self.env.cr.execute("UPDATE cm_audit_log SET changes = '{}' WHERE id = %s", [entry.id])
        with self.assertRaises(psycopg2.Error), self.env.cr.savepoint():
            self.env.cr.execute("DELETE FROM cm_audit_log WHERE id = %s", [entry.id])
        with self.assertRaises(UserError):
            entry.write({"changes": "{}"})
        with self.assertRaises(UserError):
            entry.unlink()
        with self.assertRaises(AccessError):
            self.Trail.with_user(self.auditor).create({"model": "x", "res_id": 1, "operation": "create"})

    def test_integrity_cron_raises_a_high_finding(self):
        self._log(THU)
        last = self.Trail.search([], order="sequence desc", limit=1)
        self.env.cr.execute("ALTER TABLE cm_audit_log DISABLE TRIGGER cm_audit_log_append_only")
        self.env.cr.execute("UPDATE cm_audit_log SET user_id = %s WHERE id = %s", [self.munshi.id, last.id])
        self.env.cr.execute("ALTER TABLE cm_audit_log ENABLE TRIGGER cm_audit_log_append_only")
        self.Trail._cron_verify_integrity()
        finding = self.env["cm.audit.finding"].search([("check_code", "=", "trail_integrity")])
        self.assertEqual((len(finding), finding.risk), (1, "high"))


@tagged("post_install", "-at_install")
class TestAuditChecks(AuditCommon):
    def test_boq_overrun_with_quantity_and_amount(self):
        self._approve(self._log(THU, qty=25))
        f = self._found(self._run(), "boq_overrun")
        self.assertEqual((len(f), f.risk, f.quantity, f.amount), (1, "high", 5.0, 75000.0))
        self.assertEqual((f.res_model, f.res_id), ("cm.boq.item", self.item.id))

    def test_no_overrun_within_boq(self):
        self._approve(self._log(THU, qty=20))
        self.assertFalse(self._found(self._run(), "boq_overrun"))

    def test_missing_days_skip_saturday(self):
        self._approve(self._log(THU))
        self._approve(self._log(SUN))
        missing = self._found(self._run(), "missing_log")
        self.assertEqual(missing.mapped("detail_date"), [FRI])

    def test_late_logs(self):
        self._approve(self._log(THU), submitted_on=datetime(2026, 11, 8, 9, 0))  # 3 days after
        self._approve(self._log(SUN), submitted_on=datetime(2026, 11, 9, 9, 0))  # next day: on time
        late = self._found(self._run(), "late_log")
        self.assertEqual((len(late), late.quantity, late.res_id), (1, 3.0, self.env["cm.site.log"].search(
            [("date", "=", THU)]).id))

    def test_reopened_approved_log(self):
        log = self._approve(self._log(THU))
        log.with_user(self.pm).action_reset_draft()
        today = date.today()
        f = self._found(self._run(date_from=today - timedelta(days=1), date_to=today), "reopened_log")
        self.assertEqual((len(f), f.res_id), (1, log.id))

    def test_fuel_and_idle_checks(self):
        self._approve(self._log(THU, equipment_ids=[
            (0, 0, {"equipment_id": self.pump.id, "hours_worked": 0, "fuel_litres": 10}),          # fuel, no hours
            (0, 0, {"equipment_id": self.pump.id, "hours_worked": 4, "fuel_litres": 40}),          # 10 L/h > 5
            (0, 0, {"equipment_id": self.pump.id, "hours_worked": 1, "idle_hours": 3}),            # 75% idle
            (0, 0, {"equipment_id": self.pump.id, "hours_worked": 8, "idle_hours": 1, "fuel_litres": 30}),  # fine
        ]))
        run = self._run()
        self.assertEqual(self._found(run, "fuel_no_hours").quantity, 10.0)
        self.assertEqual(self._found(run, "fuel_rate").quantity, 20.0)  # litres above the limit
        self.assertEqual(len(self._found(run, "idle_high")), 1)

    def test_approved_without_required_photo(self):
        log = self._approve(self._log(THU))
        self.item.photo_required = True  # rule tightened after approval
        self.assertEqual(self._found(self._run(), "missing_photo").res_id, log.id)

    def test_rerun_never_duplicates_and_updates_numbers(self):
        log = self._approve(self._log(THU, qty=25))
        first = self._found(self._run(), "boq_overrun")
        log.with_user(self.pm).action_reset_draft()
        log.work_ids.quantity = 30
        self._approve(log)
        second_run = self._run()
        again = self._found(second_run, "boq_overrun")
        self.assertEqual(again, first)
        self.assertEqual((again.quantity, len(again.run_ids)), (10.0, 2))

    def test_closed_finding_that_recurs_is_raised_again(self):
        self._approve(self._log(THU, qty=25))
        f = self._found(self._run(), "boq_overrun")
        f.with_user(self.auditor).write({"responsible_id": self.engineer.id, "corrective_action": "Variation raised"})
        f.with_user(self.engineer).action_resolve()
        f.with_user(self.auditor).action_close()
        recurred = self._found(self._run(), "boq_overrun")
        self.assertTrue(recurred and recurred != f)


@tagged("post_install", "-at_install")
class TestFindingWorkflow(AuditCommon):
    def _finding(self):
        self._approve(self._log(THU, qty=25))
        return self._found(self._run(), "boq_overrun")

    def test_resolve_then_close_with_roles(self):
        f = self._finding()
        f.with_user(self.auditor).write({"responsible_id": self.engineer.id, "due_date": date(2026, 11, 1)})
        self.assertTrue(f.is_overdue)
        self.assertIn(f, self.env["cm.audit.finding"].search([("is_overdue", "=", True)]))
        with self.assertRaises(UserError):  # needs a corrective action first
            f.with_user(self.engineer).action_resolve()
        with self.assertRaises(UserError):  # the responsible person may only describe the correction
            f.with_user(self.engineer).write({"risk": "low"})
        f.with_user(self.engineer).write({"corrective_action": "Variation order VO-3 submitted"})
        f.with_user(self.engineer).action_resolve()
        with self.assertRaises(AccessError):
            f.with_user(self.engineer).action_close()
        f.with_user(self.auditor).action_close()
        self.assertEqual((f.state, f.closed_by_id), ("closed", self.auditor))
        self.assertFalse(f.is_overdue)
        with self.assertRaises(UserError):
            f.with_user(self.auditor).write({"corrective_action": "changed after sign-off"})

    def test_visibility(self):
        f = self._finding()
        self.assertFalse(self.env["cm.audit.finding"].with_user(self.munshi).search([]))
        f.with_user(self.auditor).write({"responsible_id": self.munshi.id})
        self.assertEqual(self.env["cm.audit.finding"].with_user(self.munshi).search([]), f)
        with self.assertRaises(AccessError):
            self.Trail.with_user(self.munshi).search([])

    def test_done_run_is_frozen_and_reported(self):
        self._approve(self._log(THU, qty=25))
        run = self._run()
        with self.assertRaises(UserError):
            run.with_user(self.auditor).write({"date_to": SAT})
        html = self.env["ir.actions.report"]._render_qweb_html("cm_audit.action_report_audit_run", run.ids)[0].decode()
        for text in ("Audit Report", "Work beyond BOQ quantity", "75,000.00", run.trail_last_hash[:12]):
            self.assertIn(text, html)
