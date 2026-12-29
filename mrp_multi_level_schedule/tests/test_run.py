# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, fields

from .common import ScheduleCase


class TestRunAndOrder(ScheduleCase):
    def picking(self, product, qty, src, dest, picking_type, when):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
                "scheduled_date": when,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom": product.uom_id.id,
                            "product_uom_qty": qty,
                            "location_id": src.id,
                            "location_dest_id": dest.id,
                            "date": when,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.date = when
        return picking

    def scenario_25(self):
        self.put_on_schedule(self.pma_top)
        self.set_on_hand(self.top, 100)
        self.picking(
            self.top, 30, self.stock, self.customers, self.wh.out_type_id,
            "2027-03-20 10:00:00",
        )  # fmt: skip
        self.picking(
            self.top, 50, self.suppliers, self.stock, self.wh.in_type_id,
            "2027-03-25 10:00:00",
        )  # fmt: skip
        self.pma_top.with_user(self.planner).schedule_set_forecast(
            self.d("2027-04-01"), 300
        )
        self.assertTrue(self.area.schedule_needs_run)
        self.area.with_user(self.planner).schedule_recompute()

    def scenario_26(self):
        self.put_on_schedule(self.pma_leg)
        self.pma_leg.with_user(self.planner).schedule_set_forecast(
            self.d("2027-03-01"), 310
        )
        self.run_area(self.area)

    def test_25_end_to_end(self):
        """Acceptance 25 (R11, R14, R16, R18): a real run of one area."""
        self.scenario_25()
        row = self.row(self.area.schedule_get_data(), self.top)
        self.assertTrue(row["computed"])
        lines = row["lines"]
        self.assertEqual(lines["opening"], [100, 120, 0])
        self.assertEqual(lines["forecast"], [0, 300, 0])
        self.assertEqual(lines["forecast_counted"], [0, 300, 0])
        self.assertEqual(lines["confirmed"], [30, 0, 0])
        self.assertEqual(lines["incoming"], [50, 0, 0])
        self.assertEqual(lines["planned"], [0, 180, 0])
        self.assertEqual(lines["closing"], [120, 0, 0])
        orders = self.pma_top.planned_order_ids
        self.assertEqual(len(orders), 18)
        self.assertEqual(min(orders.mapped("due_date")), self.d("2027-04-13"))
        self.assertEqual(row["cells"][1]["planned_state"], "planned")
        self.assertFalse(self.area.schedule_needs_run)

    def test_26_counted_forecast_from_today(self):
        """Acceptance 26 (R14): the run counts the forecast from today."""
        self.scenario_26()
        row = self.row(self.area.schedule_get_data(), self.leg)
        self.assertEqual(row["lines"]["forecast"][0], 310)
        self.assertEqual(row["lines"]["forecast_counted"][0], 220)
        self.assertEqual(row["lines"]["planned"][0], 220)
        self.assertEqual(row["lines"]["closing"][0], 0)
        self.assertEqual(row["cells"][0]["planned_state"], "to_release")

    def test_27_component_demand(self):
        """Acceptance 27 (R14): component demand from a parent's plan."""
        self.put_on_schedule(self.pma_table, self.pma_leg)
        self.pma_table.with_user(self.planner).schedule_set_forecast(
            self.d("2027-04-01"), 30
        )
        self.run_area(self.area)
        data = self.area.schedule_get_data()
        table = self.row(data, self.table)
        self.assertEqual(table["lines"]["planned"][1], 30)
        leg = self.row(data, self.leg)
        self.assertTrue(leg["show_component_line"])
        self.assertEqual(leg["lines"]["component"][1], 120)
        self.assertEqual(leg["lines"]["planned"][1], 120)
        self.assertEqual(leg["lines"]["closing"][1], 0)

    def test_28_needs_run(self):
        """Acceptance 28 (R17): estimate changes and runs set the flag."""
        self.area.schedule_needs_run = False
        self.area2.schedule_needs_run = False
        self.make_estimate(self.leg, self.shelf, "2027-04-01", "2027-04-30", 9)
        self.assertTrue(self.area.schedule_needs_run)
        self.area.schedule_needs_run = False
        other = self.make_estimate(self.leg, self.stock2, "2027-04-01", "2027-04-30", 9)
        self.assertFalse(self.area.schedule_needs_run)
        self.assertTrue(self.area2.schedule_needs_run)
        other.location_id = self.stock
        self.assertTrue(self.area.schedule_needs_run)
        self.run_area(self.area2)
        self.assertTrue(self.area.schedule_needs_run)
        self.assertFalse(self.area2.schedule_needs_run)
        self.assertFalse(self.area.schedule_run_at)
        self.assertEqual(self.area2.schedule_run_at, fields.Datetime.now())
        self.area2.schedule_needs_run = True
        self.env["mrp.multi.level"].create({}).run_mrp_multi_level()
        self.assertFalse(self.area.schedule_needs_run)
        self.assertFalse(self.area2.schedule_needs_run)
        self.assertEqual(self.area.schedule_run_at, fields.Datetime.now())

    def test_28b_other_estimate_changes(self):
        """R17.2: quantity, dates, archive and delete set the flag."""
        estimate = self.make_estimate(
            self.leg, self.stock, "2027-04-01", "2027-04-30", 9
        )
        for vals in (
            {"product_uom_qty": 10},
            {"manual_date_to": "2027-04-29"},
            {"active": False},
        ):
            self.area.schedule_needs_run = False
            estimate.write(vals)
            self.assertTrue(self.area.schedule_needs_run, vals)
        self.area.schedule_needs_run = False
        estimate.unlink()
        self.assertTrue(self.area.schedule_needs_run)

    def test_29_order_a_cell(self):
        """Acceptance 29 (R20, R22): order the planned orders of a cell."""
        self.scenario_25()
        action = self.pma_top.with_user(self.planner).schedule_action_order(
            self.d("2027-04-01")
        )
        self.assertEqual(action["res_model"], "mrp.inventory.procure")
        ctx = action["context"]
        self.assertEqual(ctx["active_model"], "mrp.planned.order")
        orders = self.pma_top.planned_order_ids
        self.assertEqual(sorted(ctx["active_ids"]), sorted(orders.ids))
        wizard = (
            self.env["mrp.inventory.procure"]
            .with_user(self.planner)
            .with_context(**ctx)
            .create({})
        )
        self.assertEqual(len(wizard.item_ids), 18)
        self.assertEqual(sum(wizard.item_ids.mapped("qty")), 180)
        self.assertFalse(self.area.schedule_needs_run)
        wizard.make_procurement()
        lines = self.env["purchase.order.line"].search(
            [("product_id", "=", self.top.id)]
        )
        self.assertEqual(sum(lines.mapped("product_qty")), 180)
        self.assertEqual(lines.order_id.partner_id, self.vendor)
        self.assertEqual(set(orders.mapped("qty_released")), {10})
        self.assertTrue(self.area.schedule_needs_run)
        row = self.row(self.area.schedule_get_data(), self.top)
        self.assertEqual(row["lines"]["planned"][1], 0)

    def test_30_order_what_is_due(self):
        """Acceptance 30 (R21): only orders released by today."""
        self.scenario_26()
        action = self.area.with_user(self.planner).schedule_action_order_due(
            self.pma_leg.ids
        )
        self.assertEqual(action["res_model"], "mrp.inventory.procure")
        orders = self.PlannedOrder.browse(action["context"]["active_ids"])
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders.order_release_date, self.d("2027-03-10"))
        self.assertEqual(orders.mrp_qty, 10)
        # All rows when none is given.
        action = self.area.with_user(self.planner).schedule_action_order_due()
        self.assertEqual(action["context"]["active_ids"], orders.ids)

    def test_30b_nothing_due(self):
        """Acceptance 30 (R21): nothing due gives a notification."""
        self.scenario_25()
        action = self.area.with_user(self.planner).schedule_action_order_due(
            self.pma_top.ids
        )
        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "display_notification")
