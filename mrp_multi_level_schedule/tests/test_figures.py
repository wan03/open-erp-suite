# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields

from .common import ScheduleCase


class TestFigures(ScheduleCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pma_top.write(
            {
                "schedule_active": True,
                "mrp_minimum_stock": 20,
                "schedule_opening_qty": 100,
                "schedule_snapshot_at": "2027-03-10 08:00:00",
            }
        )
        cls.area.schedule_run_at = "2027-03-10 08:00:00"

        def line(qty, when, origin, kind=None):
            cls.Move.create(
                {
                    "product_mrp_area_id": cls.pma_top.id,
                    "mrp_type": kind or ("d" if qty < 0 else "s"),
                    "mrp_origin": origin,
                    "mrp_qty": qty,
                    "mrp_date": when,
                    "name": "Fictional line",
                }
            )

        line(-50, "2027-03-15", "fc")
        line(-40, "2027-03-20", "mv")
        line(-10, "2027-04-05", "mrp")
        line(30, "2027-04-10", "mv")
        line(-7, "2027-06-15", "mv")
        for due, qty, released, release in (
            ("2027-04-20", 60, 0, "2027-04-15"),
            ("2027-03-31", 25, 25, "2027-03-05"),
            ("2027-05-02", 40, 10, "2027-03-08"),
        ):
            cls.PlannedOrder.create(
                {
                    "product_mrp_area_id": cls.pma_top.id,
                    "due_date": due,
                    "order_release_date": release,
                    "mrp_qty": qty,
                    "qty_released": released,
                    "fixed": False,
                    "name": "Fictional order",
                }
            )

    def top_row(self):
        return self.row(self.area.schedule_get_data(), self.top)

    def test_20_lines(self):
        """Acceptance 20 (R14): the lines of a row from the last run."""
        row = self.top_row()
        self.assertTrue(row["computed"])
        self.assertEqual(
            row["lines"],
            {
                "opening": [100, 10, 90],
                "forecast": [0, 0, 0],
                "forecast_counted": [50, 0, 0],
                "confirmed": [40, 0, 0],
                "component": [0, 10, 0],
                "incoming": [0, 30, 0],
                "planned": [0, 60, 30],
                "closing": [10, 90, 120],
            },
        )
        self.assertEqual(
            row["totals"],
            {
                "forecast": 0,
                "forecast_counted": 50,
                "confirmed": 40,
                "component": 10,
                "incoming": 30,
                "planned": 90,
            },
        )
        self.assertTrue(row["show_component_line"])
        self.assertEqual(row["safety_stock"], 20)
        self.assertEqual(row["supply_method"], "buy")
        self.assertEqual(row["product_mrp_area_id"], self.pma_top.id)
        self.assertEqual(row["uom"], self.uom_unit.name)
        self.assertFalse(row["excluded"])

    def test_21_highlights(self):
        """Acceptance 21 (R15): below safety, release state, exceeded."""
        cells = self.top_row()["cells"]
        self.assertEqual([c["below_safety"] for c in cells], [True, False, False])
        self.assertEqual(
            [c["planned_state"] for c in cells], ["none", "planned", "to_release"]
        )
        self.assertEqual([c["exceeded"] for c in cells], [True, False, False])

    def test_21b_filters(self):
        """R24: the filters keep rows with the flag in some period."""
        self.put_on_schedule(self.pma_leg)
        area = self.area
        for name in ("to_release", "below_safety", "exceeded"):
            rows = area.schedule_get_data(filters=[name])["rows"]
            self.assertEqual([r["product_id"] for r in rows], [self.top.id], name)
        rows = area.schedule_get_data(search="ft-le")["rows"]
        self.assertEqual([r["product_id"] for r in rows], [self.leg.id])
        rows = area.schedule_get_data(search="Top")["rows"]
        self.assertEqual([r["product_id"] for r in rows], [self.top.id])

    def test_22_past_dates_in_period_1(self):
        """Acceptance 22 (R14): a line dated before period 1 counts in it."""
        self.Move.create(
            {
                "product_mrp_area_id": self.pma_top.id,
                "mrp_type": "d",
                "mrp_origin": "mv",
                "mrp_qty": -5,
                "mrp_date": "2027-03-01",
            }
        )
        self.assertEqual(self.top_row()["lines"]["confirmed"][0], 45)
        self.Move.create(
            {
                "product_mrp_area_id": self.pma_top.id,
                "mrp_type": "d",
                "mrp_origin": "mv",
                "mrp_qty": -3,
                "mrp_date": "2027-01-20",
            }
        )
        self.assertEqual(self.top_row()["lines"]["confirmed"][0], 48)

    def test_22b_component_line_hidden(self):
        """R14.4: no component line for a product used in no bill."""
        self.Move.search([("mrp_origin", "=", "mrp")]).unlink()
        self.top.llc = 0
        self.assertFalse(self.top_row()["show_component_line"])
        self.top.llc = 1
        self.assertTrue(self.top_row()["show_component_line"])

    def test_22c_snapshot_older_than_run(self):
        """R16: a snapshot older than the area's last run is not computed."""
        self.area.schedule_run_at = "2027-03-10 09:00:00"
        row = self.top_row()
        self.assertFalse(row["computed"])
        self.assertEqual(row["lines"]["opening"], [None, None, None])
        self.assertEqual(row["lines"]["forecast"], [0, 0, 0])


class TestSnapshot(ScheduleCase):
    def test_23_opening_snapshot(self):
        """Acceptance 23 (R16): the opening is the run's, until the next run."""
        self.put_on_schedule(self.pma_top)
        self.set_on_hand(self.top, 100)
        self.run_area(self.area)
        self.assertEqual(self.pma_top.schedule_opening_qty, 100)
        now = fields.Datetime.now()
        self.assertEqual(self.pma_top.schedule_snapshot_at, now)
        self.assertEqual(self.area.schedule_run_at, now)
        self.done_move(self.top, self.stock, self.customers, 30, now)
        row = self.row(self.area.schedule_get_data(), self.top)
        self.assertEqual(row["lines"]["opening"][0], 100)
        # A later run happens in a new request, with fresh caches.
        self.env.invalidate_all()
        self.run_area(self.area)
        row = self.row(self.area.schedule_get_data(), self.top)
        self.assertEqual(row["lines"]["opening"][0], 70)

    def test_24_new_row_not_computed(self):
        """Acceptance 24 (R16): a row added after the run is not computed."""
        self.put_on_schedule(self.pma_top)
        self.run_area(self.area)
        bench = self.env["product.product"].create(
            {"name": "Bench", "type": "consu", "is_storable": True}
        )
        pma = self.Pma.create({"product_id": bench.id, "mrp_area_id": self.area.id})
        pma.schedule_active = True
        data = self.area.schedule_get_data()
        row = self.row(data, bench)
        self.assertFalse(row["computed"])
        for name, values in row["lines"].items():
            if name == "forecast":
                self.assertEqual(values, [0, 0, 0])
            else:
                self.assertEqual(values, [None, None, None], name)
        for cell in row["cells"]:
            self.assertFalse(cell["below_safety"])
            self.assertFalse(cell["exceeded"])
            self.assertEqual(cell["planned_state"], "none")
        self.assertTrue(self.row(data, self.top)["computed"])
