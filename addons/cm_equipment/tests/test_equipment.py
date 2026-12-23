from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


class TestEquipmentCost(TransactionCase):
    """M06: equipment cost posting, minimum billing, wet/dry hire, idle alert, rent-vs-buy."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Test Project EQ"})
        cls.equip_owned = cls.env["maintenance.equipment"].create({
            "name": "Excavator-01",
            "ownership_type": "owned",
            "hourly_cost": 5000,
            "idle_alert_pct": 30,
        })
        cls.equip_hired = cls.env["maintenance.equipment"].create({
            "name": "Tipper-01",
            "ownership_type": "hired",
            "hourly_cost": 3000,
        })
        cls.rental = cls.env["cm.equipment.rental"].create({
            "equipment_id": cls.equip_hired.id,
            "vendor_id": cls.env["res.partner"].create({"name": "RentCo"}).id,
            "basis": "hour",
            "rate": 3000,
            "wet_hire": False,
            "start_date": "2082-04-01",
            "end_date": "2082-10-01",
            "min_guaranteed_hours": 8,
        })
        # minimal site log for testing
        cls.site_log = cls.env["cm.site.log"].create({
            "project_id": cls.project.id,
            "date": "2082-04-15",
        })

    def _make_eq_line(self, equipment, hours_worked, idle_hours=0, fuel=0):
        return self.env["cm.site.log.equipment"].create({
            "log_id": self.site_log.id,
            "equipment_id": equipment.id,
            "hours_worked": hours_worked,
            "idle_hours": idle_hours,
            "fuel_litres": fuel,
        })

    def test_owned_cost_posted_on_approve(self):
        """Approving a log with owned equipment creates a cost entry for worked × hourly_cost."""
        line = self._make_eq_line(self.equip_owned, 6)
        self.site_log._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line.id)])
        self.assertEqual(len(entry), 1)
        self.assertAlmostEqual(entry.billed_hours, 6)
        self.assertAlmostEqual(entry.amount, 6 * 5000)
        self.assertEqual(entry.state, "posted")

    def test_hired_minimum_billing_respected(self):
        """Hired equipment uses max(worked, min_guaranteed) for billing (min = 8 h, worked = 4 h → billed 8 h)."""
        line = self._make_eq_line(self.equip_hired, 4)
        self.site_log._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line.id)])
        self.assertEqual(len(entry), 1)
        self.assertAlmostEqual(entry.billed_hours, 8)  # min guarantee
        self.assertAlmostEqual(entry.amount, 8 * 3000)

    def test_owned_works_above_minimum(self):
        """When worked > min_guaranteed, billed = worked."""
        self._make_eq_line(self.equip_hired, 10)
        # reset state between tests (use a fresh log)
        log2 = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-16"})
        line2 = self.env["cm.site.log.equipment"].create({
            "log_id": log2.id,
            "equipment_id": self.equip_hired.id,
            "hours_worked": 10,
        })
        log2._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line2.id)])
        self.assertAlmostEqual(entry.billed_hours, 10)

    def test_wet_hire_zero_fuel_cost(self):
        """Wet hire: fuel_cost on the entry is 0 (fuel included in hire rate, not double-counted)."""
        self.env["cm.equipment.rental"].create({
            "equipment_id": self.equip_hired.id,
            "vendor_id": self.rental.vendor_id.id,
            "basis": "hour",
            "rate": 4500,
            "wet_hire": True,
            "start_date": "2082-04-01",
            "min_guaranteed_hours": 0,
        })
        log3 = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-17"})
        line3 = self.env["cm.site.log.equipment"].create({
            "log_id": log3.id,
            "equipment_id": self.equip_hired.id,
            "hours_worked": 7,
            "fuel_litres": 50,
        })
        log3._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line3.id)])
        self.assertAlmostEqual(entry.fuel_cost, 0, msg="Wet hire must not double-count fuel")

    def test_cost_reversed_on_reopen(self):
        """Reopening an approved log reverses posted equipment cost entries."""
        log4 = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-18"})
        line4 = self.env["cm.site.log.equipment"].create({
            "log_id": log4.id,
            "equipment_id": self.equip_owned.id,
            "hours_worked": 5,
        })
        log4._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line4.id)])
        self.assertEqual(entry.state, "posted")
        log4._set_state({"state": "draft"})
        entry.invalidate_recordset()
        self.assertEqual(entry.state, "reversed")

    def test_idle_alert(self):
        """Equipment line with idle > alert threshold triggers idle_alert = True."""
        line = self._make_eq_line(self.equip_owned, 2, idle_hours=5)  # 5/(2+5) = 71% > 30%
        self.assertTrue(line.idle_alert)
        line2 = self._make_eq_line(self.equip_owned, 8, idle_hours=1)  # 1/9 = 11% < 30%
        self.assertFalse(line2.idle_alert)

    def test_expiry_alert(self):
        """Rental expiry alert fires when end_date ≤ 30 days away."""
        from datetime import date, timedelta
        near_expiry = self.env["cm.equipment.rental"].create({
            "equipment_id": self.equip_hired.id,
            "vendor_id": self.rental.vendor_id.id,
            "basis": "day",
            "rate": 20000,
            "wet_hire": False,
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=10)).isoformat(),
            "min_guaranteed_hours": 0,
        })
        self.assertTrue(near_expiry.expiry_alert)

    def test_equipment_needed(self):
        """equipment_needed(900, 150, 0.8) = ceil(7.5) = 8."""
        from odoo.addons.cm_equipment.models.equipment import MaintenanceEquipment
        self.assertEqual(MaintenanceEquipment.equipment_needed(900, 150, 0.8), 8)
        with self.assertRaises(ValueError):
            MaintenanceEquipment.equipment_needed(0, 150, 0.8)

    def test_rent_buy_break_even(self):
        """Rent-vs-buy wizard calculates break-even from entered costs."""
        wiz = self.env["cm.rent.buy.wizard"].create({
            "expected_hours": 2000,
            "rental_rate": 2000,         # NPR/h
            "purchase_price": 8000000,   # 80L NPR
            "interest_rate_pct": 10,
            "annual_maintenance": 300000,
            "operator_annual": 600000,
            "resale_value": 2000000,
            "useful_life_years": 5,
            "annual_hours": 1500,
        })
        # break-even = (purchase - resale) / (rental_rate - hourly_own_cost)
        # hourly_own = ((80L-20L)/5 + 10%*80L + 3L + 6L) / 1500 = (12L + 8L + 3L + 6L) / 1500 = 29L/1500 ≈ 1933
        # diff ≈ 2000 - 1933 = 67, break_even ≈ 60L/67 ≈ 897 h (not testing exact value, just > 0)
        self.assertGreater(wiz.break_even_hours, 0)
        self.assertIn("h", wiz.recommendation)

    def test_preventive_maintenance_triggers_once(self):
        """Running hours past maintenance_due_hours creates exactly one open preventive request, never duplicated."""
        eq = self.env["maintenance.equipment"].create({
            "name": "Roller-01", "ownership_type": "owned", "maintenance_due_hours": 10, "maintenance_last_hours": 0,
        })
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-21"})
        self.env["cm.site.log.equipment"].create({"log_id": log.id, "equipment_id": eq.id, "hours_worked": 12})
        log._set_state({"state": "approved"})
        self.assertLessEqual(eq.maintenance_hours_remaining, 0)
        Equipment = self.env["maintenance.equipment"]
        Equipment._cm_check_maintenance_due()
        requests = self.env["maintenance.request"].search([("equipment_id", "=", eq.id), ("maintenance_type", "=", "preventive")])
        self.assertEqual(len(requests), 1)
        Equipment._cm_check_maintenance_due()  # running again must not duplicate the still-open request
        self.assertEqual(self.env["maintenance.request"].search_count(
            [("equipment_id", "=", eq.id), ("maintenance_type", "=", "preventive")]), 1)

    def test_preventive_maintenance_not_due_yet(self):
        """Below the running-hour threshold, no maintenance request is created."""
        eq = self.env["maintenance.equipment"].create({
            "name": "Roller-02", "ownership_type": "owned", "maintenance_due_hours": 100, "maintenance_last_hours": 0,
        })
        log = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-22"})
        self.env["cm.site.log.equipment"].create({"log_id": log.id, "equipment_id": eq.id, "hours_worked": 5})
        log._set_state({"state": "approved"})
        self.env["maintenance.equipment"]._cm_check_maintenance_due()
        self.assertFalse(self.env["maintenance.request"].search([("equipment_id", "=", eq.id)]))

    def test_transport_trip(self):
        """Transport trip: total_cost = cost_per_trip × trip_count, never × tonnes (unit mismatch: flat
        per-trip rate is not a per-tonne rate; tonnes hauled is informational only)."""
        trip = self.env["cm.transport.trip"].create({
            "project_id": self.project.id,
            "equipment_id": self.equip_owned.id,
            "route": "Quarry → Site A",
            "haul_distance_km": 12.5,
            "tonnes": 10,
            "trip_count": 3,
            "cost_per_trip": 500,
        })
        self.assertAlmostEqual(trip.total_cost, 1500)  # 500 × 3 trips, not × 10 tonnes

    def test_transport_trip_defaults_to_a_single_trip(self):
        trip = self.env["cm.transport.trip"].create({
            "project_id": self.project.id,
            "equipment_id": self.equip_owned.id,
            "route": "Quarry → Site A",
            "tonnes": 10,
            "cost_per_trip": 500,
        })
        self.assertEqual(trip.trip_count, 1)
        self.assertAlmostEqual(trip.total_cost, 500)

    def test_equipment_cost_reaches_shared_ledger(self):
        """With a work item + cost code, equipment cost posts to the shared cost ledger (reconciliation)."""
        boq_item = self.env["cm.boq.item"].search([("project_id", "=", self.project.id)], limit=1)
        if not boq_item:
            boq_item = self.env["cm.boq.item"].create({
                "project_id": self.project.id, "code": "WI-01", "name": "Test work item", "unit": "m3", "quantity": 100,
            })
        cost_code = self.env["cm.cost.code"].create({"project_id": self.project.id, "code": "EQ-01", "name": "Equipment test"})
        boq_item.cost_code_id = cost_code.id
        log5 = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-19"})
        line5 = self.env["cm.site.log.equipment"].create({
            "log_id": log5.id, "equipment_id": self.equip_owned.id, "hours_worked": 4, "boq_item_id": boq_item.id,
        })
        log5._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line5.id)])
        self.assertFalse(entry.cm_cost_missing)
        ledger_line = self.env["account.analytic.line"].search([("cm_event_id", "=", entry._cm_event())])
        self.assertEqual(len(ledger_line), 1)
        self.assertAlmostEqual(-ledger_line.amount, entry.amount)
        self.assertEqual(ledger_line.cm_cost_type, "equipment")
        # reopening reverses the ledger line too
        log5._set_state({"state": "draft"})
        reversal = self.env["account.analytic.line"].search([("cm_event_id", "=", f"{entry._cm_event()}:rev")])
        self.assertEqual(len(reversal), 1)

    def test_equipment_cost_missing_without_work_item(self):
        """Without a work item, the cost entry is flagged and never reaches the ledger."""
        log6 = self.env["cm.site.log"].create({"project_id": self.project.id, "date": "2082-04-20"})
        line6 = self.env["cm.site.log.equipment"].create({
            "log_id": log6.id, "equipment_id": self.equip_owned.id, "hours_worked": 3,
        })
        log6._set_state({"state": "approved"})
        entry = self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line6.id)])
        self.assertTrue(entry.cm_cost_missing)
        self.assertFalse(self.env["account.analytic.line"].search([("cm_event_id", "=", entry._cm_event())]))

    def test_management_adds_personal_machine_with_owner(self):
        pm = new_test_user(self.env, "fleet_boss", groups="cm_base.group_management")
        env = self.env(user=pm)
        owner = env["res.partner"].create({"name": "Owner Person"})
        machine = env["maintenance.equipment"].create({"name": "JCB", "ownership_type": "personal", "owner_id": owner.id})
        self.assertEqual(machine.owner_id, owner)
        self.assertTrue(env.ref("cm_equipment.menu_cm_machines").id in env["ir.ui.menu"]._visible_menu_ids())
        with self.assertRaises(ValidationError):
            env["maintenance.equipment"].create({"name": "No owner", "ownership_type": "personal"})

    def test_hourly_rental_rate_charged_without_hourly_cost(self):
        self.equip_hired.hourly_cost = 0
        self.assertEqual((self.equip_hired.rental_rate, self.equip_hired.rental_basis), (3000, "hour"))
        line = self._make_eq_line(self.equip_hired, 10)
        self.site_log._set_state({"state": "approved"})
        self.assertAlmostEqual(self.env["cm.equipment.cost.entry"].search([("log_line_id", "=", line.id)]).amount, 30000)


class TestRentalIsTheManagers(TransactionCase):

    def test_only_management_writes_rentals(self):
        operator = new_test_user(self.env, "op_no_rental", groups="cm_base.group_operator")
        manager = new_test_user(self.env, "boss_rental", groups="cm_base.group_management")
        Rental = self.env["cm.equipment.rental"]
        self.assertFalse(Rental.with_user(operator).has_access("create"))
        self.assertTrue(Rental.with_user(operator).has_access("read"))
        self.assertTrue(Rental.with_user(manager).has_access("create"))


class TestManagerFleet(TransactionCase):
    def test_pm_keeps_machines_and_rentals_of_own_projects(self):
        pm = new_test_user(self.env, "eq_pm", groups="cm_base.group_pm")
        engineer = new_test_user(self.env, "eq_eng", groups="cm_base.group_site_engineer")
        mine, other = self.env["project.project"].create([{"name": "Mine", "user_id": pm.id}, {"name": "Other"}])
        site, far = self.env["cm.location"].create([{"name": p.name, "project_id": p.id, "site_type": "site"} for p in (mine, other)])
        vendor = self.env["res.partner"].create({"name": "RentCo"})
        Machine, Rental = self.env["maintenance.equipment"].with_user(pm), self.env["cm.equipment.rental"].with_user(pm)
        terms = {"vendor_id": vendor.id, "rate": 3000, "start_date": "2026-12-01"}
        machine = Machine.create({"name": "Tipper", "ownership_type": "hired", "site_id": site.id, "rental_ids": [(0, 0, terms)]})
        machine.write({"hourly_cost": 2500})
        machine.rental_ids.write({"rate": 3200})
        Rental.create({"equipment_id": machine.id, **terms})
        with self.assertRaises(ValidationError):
            Machine.create({"name": "Nowhere"})
        foreign = self.env["maintenance.equipment"].create({"name": "Foreign", "ownership_type": "hired", "site_id": far.id})
        rental = self.env["cm.equipment.rental"].create({"equipment_id": foreign.id, **terms})
        foreign.message_subscribe(pm.partner_id.ids)  # following a machine gives no right to change it
        for call in (lambda: Machine.create({"name": "X", "site_id": far.id}), lambda: foreign.with_user(pm).write({"site_id": site.id}),
                     lambda: Rental.create({"equipment_id": foreign.id, **terms}), lambda: Rental.create({"equipment_id": foreign.id, "site_id": site.id, **terms}),
                     lambda: rental.with_user(pm).write({"rate": 1}), lambda: machine.with_user(pm).unlink(),
                     lambda: machine.with_user(engineer).write({"hourly_cost": 1}), lambda: machine.rental_ids.with_user(engineer).write({"rate": 1})):
            with self.assertRaises(AccessError), self.cr.savepoint():
                call()


@tagged("post_install", "-at_install")
class TestManagerFleetOnThePhone(TransactionCase):
    def test_machine_with_its_rental(self):
        if "cm.desk" not in self.env:
            self.skipTest("the phone app is not installed")
        pm = new_test_user(self.env, "eq_pm", groups="cm_base.group_pm")
        project = self.env["project.project"].create({"name": "Mine", "user_id": pm.id})
        site = self.env["cm.location"].create({"name": "Site", "project_id": project.id, "site_type": "site"})
        vendor = self.env["res.partner"].create({"name": "RentCo"})
        desk = self.env["cm.desk"].with_user(pm)
        pages = {i["title"]: {**i["ref"], "kind": "form"} for g in desk.menu() if g["title"] == "Equipment" for i in g["items"]}
        rental = {"rows": [{"id": False, "values": {"vendor_id": vendor.id, "rate": 3000, "basis": "day", "start_date": "2026-12-01"}}], "removed": []}
        ref = pages["Machines"]
        ref["id"] = desk.save(ref, {"name": "Tipper", "ownership_type": "hired", "site_id": site.id, "rental_ids": rental})["id"]
        machine = self.env["maintenance.equipment"].browse(ref["id"])
        self.assertEqual((machine.site_id, machine.rental_ids.rate, machine.rental_ids.basis), (site, 3000, "day"))
        page = {**pages["Rental Agreements"], "id": machine.rental_ids.id}
        self.assertTrue(desk.form(page)["editable"])
        desk.save(page, {"rate": 3500})
        self.assertEqual(machine.rental_ids.rate, 3500)
