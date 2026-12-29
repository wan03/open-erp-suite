# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests.common import new_test_user

from .common import ScheduleCase


class TestAccess(ScheduleCase):
    def test_31_user_reads_planner_writes(self):
        """Acceptance 31 (R25): read for users, write for planners."""
        self.put_on_schedule(self.pma_top)
        user = new_test_user(
            self.env, login="ft_mrp_user", groups="mrp.group_mrp_user", tz="UTC"
        )
        data = self.area.with_user(user).schedule_get_data()
        self.assertFalse(data["area"]["may_edit"])
        self.assertFalse(data["area"]["may_recompute"])
        cells = [c for row in data["rows"] for c in row["cells"]]
        self.assertTrue(cells)
        self.assertFalse(any(c["forecast_editable"] for c in cells))
        pma = self.pma_top.with_user(user)
        with self.assertRaises(AccessError):
            pma.schedule_set_forecast(self.d("2027-04-01"), 10)
        with self.assertRaises(AccessError):
            pma.schedule_remove()
        with self.assertRaises(AccessError):
            self.area.with_user(user).schedule_set_period("week", 4)
        with self.assertRaises(AccessError):
            self.env["mrp.schedule.add.product"].with_user(user).create(
                {
                    "mrp_area_id": self.area.id,
                    "product_ids": [Command.set(self.leg.ids)],
                }
            ).action_apply()
        with self.assertRaises(AccessError):
            self.env["mrp.schedule.row.settings"].with_user(user).with_context(
                default_product_mrp_area_id=self.pma_top.id
            ).create({"mrp_minimum_stock": 5}).action_save()
        with self.assertRaises(AccessError):
            self.env["mrp.schedule.forecast.fill"].with_user(user).create(
                {"mrp_area_id": self.area.id, "basis": "fixed", "quantity": 1}
            ).action_apply()
        self.assertEqual(self.pma_top.mrp_minimum_stock, 0)
        self.assertFalse(self.estimates_of(self.top))
        # Ordering stays open to users.
        self.PlannedOrder.create(
            {
                "product_mrp_area_id": self.pma_top.id,
                "due_date": "2027-04-20",
                "order_release_date": "2027-04-20",
                "mrp_qty": 5,
                "fixed": False,
            }
        )
        action = pma.schedule_action_order(self.d("2027-04-01"))
        self.assertEqual(action["res_model"], "mrp.inventory.procure")
        # A planner outside the run group.
        planner = new_test_user(
            self.env, login="ft_planner2", groups="mrp.group_mrp_manager", tz="UTC"
        )
        data = self.area.with_user(planner).schedule_get_data()
        self.assertTrue(data["area"]["may_edit"])
        self.assertFalse(data["area"]["may_recompute"])
        self.assertTrue(all(c["forecast_editable"] for c in data["rows"][0]["cells"]))
        self.pma_top.with_user(planner).schedule_set_forecast(self.d("2027-04-01"), 10)
        self.assertEqual(self.estimates_of(self.top).product_uom_qty, 10)
        self.area.with_user(planner).schedule_set_period("week", 4)
        self.assertEqual(self.area.schedule_period, "week")
        self.assertEqual(self.area.schedule_period_count, 4)
        with self.assertRaises(AccessError):
            self.area.with_user(planner).schedule_recompute()
        self.assertTrue(self.area.with_user(self.planner).schedule_recompute())

    def test_32_companies(self):
        """Acceptance 32 (R26): other company's area, estimates' company."""
        company2 = self.env["res.company"].create({"name": "Fictional Branch Co"})
        wh = self.env["stock.warehouse"].search([("company_id", "=", company2.id)])
        if not wh:
            wh = self.env["stock.warehouse"].create(
                {"name": "Branch", "code": "BR", "company_id": company2.id}
            )
        area_b = self.env["mrp.area"].create(
            {
                "name": "Branch area",
                "warehouse_id": wh.id,
                "location_id": wh.lot_stock_id.id,
            }
        )
        user = new_test_user(
            self.env,
            login="ft_branch",
            groups="mrp.group_mrp_manager",
            company_id=company2.id,
            company_ids=[Command.set(company2.ids)],
            tz="UTC",
        )
        with self.assertRaises(AccessError):
            self.area.with_user(user).schedule_get_data()
        product = self.env["product.product"].create(
            {"name": "Branch shelf", "type": "consu", "is_storable": True}
        )
        pma = self.Pma.create({"product_id": product.id, "mrp_area_id": area_b.id})
        pma.schedule_active = True
        data = area_b.with_user(user).schedule_get_data()
        self.assertEqual(len(data["rows"]), 1)
        pma.with_user(user).schedule_set_forecast(data["periods"][1]["start"], 40)
        estimate = self.estimates_of(product)
        self.assertEqual(estimate.company_id, company2)
        self.assertEqual(estimate.location_id, wh.lot_stock_id)


class TestLoadCost(ScheduleCase):
    def prepare(self, pma):
        pma.write(
            {
                "schedule_active": True,
                "schedule_opening_qty": 5,
                "schedule_snapshot_at": "2027-03-10 08:00:00",
            }
        )
        self.make_estimate(pma.product_id, self.stock, "2027-04-01", "2027-04-30", 30)
        self.PlannedOrder.create(
            {
                "product_mrp_area_id": pma.id,
                "due_date": "2027-04-10",
                "order_release_date": "2027-03-10",
                "mrp_qty": 4,
                "fixed": False,
            }
        )
        self.Move.create(
            {
                "product_mrp_area_id": pma.id,
                "mrp_type": "d",
                "mrp_origin": "fc",
                "mrp_qty": -1,
                "mrp_date": "2027-04-02",
            }
        )

    def count_queries(self):
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.cr.sql_log_count
        self.area.schedule_get_data()
        return self.cr.sql_log_count - before

    def test_33_queries_do_not_grow_with_rows(self):
        """Acceptance 33 (R28): 20 rows cost at most 2 queries more than 2."""
        self.area.schedule_run_at = "2027-03-10 08:00:00"
        self.prepare(self.pma_top)
        self.prepare(self.pma_leg)
        self.area.schedule_get_data()  # warm the caches that do not depend on rows
        two = self.count_queries()
        for index in range(18):
            product = self.env["product.product"].create(
                {
                    "name": f"Fictional part {index}",
                    "default_code": f"FT-P{index:02d}",
                    "type": "consu",
                    "is_storable": True,
                }
            )
            self.prepare(
                self.Pma.create({"product_id": product.id, "mrp_area_id": self.area.id})
            )
        self.assertEqual(len(self.area.schedule_get_data()["rows"]), 20)
        twenty = self.count_queries()
        self.assertLessEqual(twenty - two, 2, f"2 rows: {two}, 20 rows: {twenty}")
