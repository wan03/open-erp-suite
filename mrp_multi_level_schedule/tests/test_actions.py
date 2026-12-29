# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError

from .common import ScheduleCase


class TestScreenActions(ScheduleCase):
    """R10, R24: the server side of the screen's row and toolbar actions."""

    def test_default_area(self):
        """R24: the first area of the current company by name, then id."""
        result = self.env["mrp.area"].schedule_get_areas()
        ids = [area["id"] for area in result["areas"]]
        self.assertIn(self.area.id, ids)
        self.assertIn(self.area2.id, ids)
        # Sorted by name as the database collates it, then id.
        ordered = self.env["mrp.area"].search([("id", "in", ids)], order="name, id")
        self.assertEqual(ids, ordered.ids)
        expected = self.env["mrp.area"].search(
            [("company_id", "=", self.env.company.id)], order="name, id", limit=1
        )
        self.assertEqual(result["default_id"], expected.id)

    def test_row_actions(self):
        """R24: planned orders, projection and settings of a row."""
        self.put_on_schedule(self.pma_top)
        action = self.pma_top.schedule_action_open_planned_orders()
        self.assertEqual(action["res_model"], "mrp.planned.order")
        own = [("product_mrp_area_id", "=", self.pma_top.id)]
        self.assertEqual(action["domain"], own)
        action = self.pma_top.schedule_action_open_projection()
        self.assertEqual(action["res_model"], "mrp.inventory")
        self.assertEqual(action["domain"], own)
        action = self.pma_top.schedule_action_settings()
        self.assertEqual(action["res_model"], "mrp.schedule.row.settings")
        self.assertEqual(
            action["context"]["default_product_mrp_area_id"], self.pma_top.id
        )

    def test_mixed_cell_estimates(self):
        """R10: a mixed cell links to the estimates behind it."""
        self.put_on_schedule(self.pma_top)
        first = self.make_estimate(
            self.top, self.stock, "2027-03-16", "2027-04-14", 300
        )
        self.make_estimate(self.top, self.stock, "2027-05-01", "2027-05-31", 62)
        action = self.pma_top.schedule_action_estimates("2027-04-01")
        self.assertEqual(action["res_model"], "stock.demand.estimate")
        self.assertEqual(action["domain"], [("id", "in", first.ids)])
        with self.assertRaises(UserError):
            self.pma_top.schedule_action_estimates("2027-04-02")

    def test_area_header_data(self):
        """R24, R27: the header shows the strategy and the run state."""
        data = self.area.schedule_get_data()["area"]
        self.assertEqual(data["id"], self.area.id)
        self.assertEqual(data["period_kind"], "month")
        self.assertEqual(data["period_count"], 3)
        self.assertEqual(data["strategy"], "all")
        self.assertTrue(data["strategy_label"])
        self.assertTrue(data["needs_run"])
        self.assertFalse(data["run_at"])
        self.assertTrue(data["may_edit"])
        self.assertTrue(data["may_recompute"])

    def test_excluded_marker(self):
        """R24: rows excluded from MRP are marked."""
        self.put_on_schedule(self.pma_top)
        self.pma_top.mrp_exclude = True
        row = self.row(self.area.schedule_get_data(), self.top)
        self.assertTrue(row["excluded"])
