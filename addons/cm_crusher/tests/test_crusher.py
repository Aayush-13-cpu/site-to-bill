from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


class TestCrusher(TransactionCase):
    """M07: production adds grade stock, dispatch decreases it, cost/t reconciles."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Test Project Crusher"})
        cls.crusher_loc = cls.env["cm.location"].create({
            "name": "Test Crusher",
            "project_id": cls.project.id,
            "site_type": "crusher",
            "permit_number": "EXT-001",
            "permit_expiry": "2082-10-01",
            "royalty_rate": 50,
        })

    def _make_batch(self, grades, raw=100):
        lines = [(0, 0, {"grade": g, "tonnes": t}) for g, t in grades]
        batch = self.env["cm.crusher.batch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-15",
            "raw_tonnes": raw,
            "run_hours": 8,
            "production_line_ids": lines,
            "wear_parts_cost": 10000,
            "labour_cost": 20000,
            "overhead_cost": 5000,
        })
        return batch

    def test_production_adds_grade_stock(self):
        """Confirming a batch increases grade stock by produced tonnes."""
        batch = self._make_batch([("20mm", 40), ("10mm", 35), ("dust", 20)])
        self.assertEqual(batch.state, "draft")
        batch.action_confirm()
        self.assertEqual(batch.state, "confirmed")
        stock_20 = self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "20mm")]
        )
        self.assertAlmostEqual(stock_20.qty_on_hand, 40)

    def test_cost_per_tonne_reconciles(self):
        """cost_per_tonne = total_cost / total_produced. Royalty = raw × rate."""
        batch = self._make_batch([("GSB", 80)], raw=100)
        # royalty = 100 × 50 = 5000
        self.assertAlmostEqual(batch.royalty_cost, 5000)
        # total = 10000 + 20000 + 5000 + 5000 = 40000; produced = 80
        self.assertAlmostEqual(batch.total_cost, 40000)
        self.assertAlmostEqual(batch.cost_per_tonne, 500)

    def test_dispatch_decreases_stock(self):
        """Dispatching X tonnes reduces grade stock by X and creates a stock.picking."""
        batch = self._make_batch([("20mm", 60)])
        batch.action_confirm()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-16",
            "vehicle": "Ba-1-Kha-1234",
            "grade": "20mm",
            "tonnes": 15,
            "weighbridge_slip": "WB-001",
            "transfer_rate": 800,
        })
        dispatch.action_dispatch()
        self.assertEqual(dispatch.state, "dispatched")
        stock = self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "20mm")]
        )
        self.assertAlmostEqual(stock.qty_on_hand, 45)  # 60 - 15
        self.assertTrue(dispatch.stock_picking_id)

    def test_dispatch_blocked_when_insufficient_stock(self):
        """Dispatch raises UserError when grade stock < requested tonnes."""
        self.env["cm.crusher.grade.stock"].search(
            [("location_id", "=", self.crusher_loc.id), ("grade", "=", "10mm")]
        ).unlink()
        dispatch = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-17",
            "vehicle": "Ba-1-Kha-5678",
            "grade": "10mm",
            "tonnes": 5,
        })
        with self.assertRaises(UserError):
            dispatch.action_dispatch()

    def test_dispatch_linked_picking_created(self):
        """Dispatching creates exactly one stock.picking."""
        batch = self._make_batch([("dust", 30)])
        batch.action_confirm()
        d = self.env["cm.crusher.dispatch"].create({
            "location_id": self.crusher_loc.id,
            "date": "2082-04-18",
            "vehicle": "Ba-1-Kha-9999",
            "grade": "dust",
            "tonnes": 10,
        })
        d.action_dispatch()
        self.assertTrue(d.stock_picking_id.id)
        self.assertEqual(d.stock_picking_id.state, "done")

    def test_permit_expiry_alert(self):
        """Permit expiry alert fires within 30 days."""
        from datetime import date, timedelta
        near_loc = self.env["cm.location"].create({
            "name": "Near Expiry Crusher",
            "project_id": self.project.id,
            "site_type": "crusher",
            "permit_expiry": (date.today() + timedelta(days=15)).isoformat(),
        })
        self.assertTrue(near_loc.permit_expiry_alert)

    def test_stock_not_negative(self):
        """Grade stock constraint prevents negative on-hand value."""
        stock = self.env["cm.crusher.grade.stock"].create({
            "location_id": self.crusher_loc.id,
            "grade": "neg-test",
            "qty_on_hand": 10,
        })
        with self.assertRaises(Exception):
            stock.write({"qty_on_hand": -1})
            stock.flush_recordset()
