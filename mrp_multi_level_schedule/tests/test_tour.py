# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestScheduleTour(HttpCase):
    """Acceptance tests 34 and 35 (R23, R24, R11, R18, R19, R20, R25).

    A browser cannot run at the spec's frozen date, so the area uses week
    periods: a forecast of 280 in the second week is 40 a day; 100 on hand
    covers two and a half days, so the run plans 20 + 4 x 40 = 180 in five
    planned orders, whatever day the test runs on.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wh = cls.env.ref("stock.warehouse0")
        cls.wh.calendar_id = False
        cls.area = cls.env.ref("mrp_multi_level.mrp_area_stock_wh0")
        cls.area.write(
            {
                "schedule_period": "week",
                "schedule_period_count": 3,
                "schedule_needs_run": True,
                "schedule_run_at": False,
                "estimate_demand_and_other_sources_strat": "all",
            }
        )
        # Keep this the only area of the company, so that it opens by default.
        (
            cls.env["mrp.area"].search([("company_id", "=", cls.env.company.id)])
            - cls.area
        ).write({"active": False})
        vendor = cls.env["res.partner"].create({"name": "Fictional Supplies"})
        cls.top = cls.env["product.product"].create(
            {
                "name": "Top",
                "default_code": "FT-TOP",
                "type": "consu",
                "is_storable": True,
                "route_ids": [
                    Command.set(cls.env.ref("purchase_stock.route_warehouse0_buy").ids)
                ],
                "seller_ids": [
                    Command.create({"partner_id": vendor.id, "delay": 0, "price": 1})
                ],
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.top, cls.wh.lot_stock_id, 100
        )
        cls.pma = cls.env["product.mrp.area"].create(
            {
                "product_id": cls.top.id,
                "mrp_area_id": cls.area.id,
                "schedule_active": True,
            }
        )
        cls.env.ref("base.user_admin").tz = "UTC"

    def test_34_planner_journey(self):
        """Acceptance 34: type a forecast, recompute, order, filter."""
        self.start_tour(
            "/odoo", "mrp_multi_level_schedule_planner_tour", login="admin"
        )
        estimate = self.env["stock.demand.estimate"].search(
            [("product_id", "=", self.top.id)]
        )
        self.assertEqual(estimate.product_uom_qty, 280)
        orders = self.pma.planned_order_ids
        self.assertEqual(sum(orders.mapped("mrp_qty")), 180)
        self.assertEqual(sum(orders.mapped("qty_released")), 180)
        self.assertTrue(self.area.schedule_needs_run)

    def test_35_user_reads_only(self):
        """Acceptance 35: a Manufacturing user sees a read-only schedule."""
        new_test_user(
            self.env,
            login="ft_mrp_user",
            groups="mrp.group_mrp_user",
            tz="UTC",
        )
        self.start_tour(
            "/odoo", "mrp_multi_level_schedule_user_tour", login="ft_mrp_user"
        )
        self.assertFalse(
            self.env["stock.demand.estimate"].search(
                [("product_id", "=", self.top.id)]
            )
        )
