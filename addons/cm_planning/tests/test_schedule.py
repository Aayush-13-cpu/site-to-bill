from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

SUN = date(2026, 12, 6)  # a Sunday; Saturday 12 Dec is the weekly holiday


@tagged("post_install", "-at_install")
class TestSchedule(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Bridge", "date_start": SUN, "date": date(2027, 6, 1)})
        Boq = cls.env["cm.boq.item"]
        cls.dig, cls.steel, cls.pour = (Boq.create({"project_id": cls.project.id, "code": c, "name": n, "unit": "cum", "quantity": q, "rate": 1})
                                        for c, n, q in (("1", "Excavation", 120), ("2", "Rebar", 10), ("3", "Concrete", 48)))

    def _act(self, item, duration, after=(), **vals):
        return self.env["cm.activity"].create({"project_id": self.project.id, "boq_item_id": item.id, "duration": duration,
                                               "predecessor_ids": [(6, 0, [a.id for a in after])], **vals})

    def test_critical_path_skips_saturday(self):
        dig = self._act(self.dig, 6)            # Sun 6 to Fri 11
        steel = self._act(self.steel, 2)        # runs beside the digging
        pour = self._act(self.pour, 2, [dig, steel])  # Sat 12 is a holiday, so Sun 13 to Mon 14
        self.assertEqual((dig.date_start, dig.date_end), (SUN, date(2026, 12, 11)))
        self.assertEqual((pour.date_start, pour.date_end), (date(2026, 12, 13), date(2026, 12, 14)))
        self.assertEqual([a.is_critical for a in (dig, steel, pour)], [True, False, True])
        self.assertEqual(steel.slack, 4)

    def test_a_delay_moves_what_follows(self):
        dig, = [self._act(self.dig, 2)]
        pour = self._act(self.pour, 1, [dig])
        dig.duration = 3
        self.assertEqual(pour.date_start, date(2026, 12, 9))
        self.project.date_start = date(2026, 12, 7)
        self.assertEqual(pour.date_start, date(2026, 12, 10))

    def test_circles_and_missing_start_dates(self):
        a = self._act(self.dig, 1)
        b = self._act(self.pour, 1, [a])
        with self.assertRaises(ValidationError):
            a.predecessor_ids = b
        self.project.write({"date_start": False, "date": False})
        self.assertFalse(a.date_start)  # no date is guessed

    def test_daily_plan_and_planned_vs_actual(self):
        self._act(self.pour, 2)
        plan = self.env["cm.activity"]._cm_planned(self.project, SUN, SUN)
        self.assertEqual([(item, qty) for item, _day, qty in plan], [(self.pour, 24)])  # 48 m³ over 2 days (mockup M4)
        loc = self.env["cm.location"].create({"name": "P2", "project_id": self.project.id})
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": SUN, "weather": "clear",
                                              "work_ids": [(0, 0, {"boq_item_id": self.pour.id, "location_id": loc.id, "quantity": 18})]})
        self.assertEqual(log.work_ids.planned_qty, 24)
        log.action_submit()
        log.action_approve()
        row = self.env["cm.activity"].cm_gantt(self.project.id)["rows"][0]
        self.assertEqual(row["actual"], 38)  # 18 of 48
