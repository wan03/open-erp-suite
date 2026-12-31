# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Browser tour of "Update Times" on a rental delivered and returned in
several parts (issue #279, point 3)."""

from odoo import fields
from odoo.tests import tagged

from odoo.addons.sale_rental.tests.test_tours import RentalTourCommon

NEW_END = fields.Date.to_date("2026-04-12")


@tagged("post_install", "-at_install")
class TestUpdateTimesTour(RentalTourCommon):
    def test_update_times_after_partial_return(self):
        """#279-3: two of three items delivered, one back: the new end date
        is accepted and moves the open return, not the done one."""
        order = self.rental.start_order_id
        in_location = self.warehouse.rental_in_location_id
        returns = order.order_line.move_ids.filtered(
            lambda m: m.location_dest_id == in_location
        )
        done_return = returns.filtered(lambda m: m.state == "done")
        open_return = returns.filtered(lambda m: m.state not in ("done", "cancel"))
        self.assertEqual(len(done_return), 1)
        self.assertEqual(len(open_return), 1)
        done_date = done_return.date
        self.start_tour(
            f"/odoo/action-sale.action_orders/{order.id}",
            "rental_base_update_times_split_tour",
            login="admin",
        )
        self.assertEqual(order.order_line.end_date, NEW_END)
        self.assertEqual(open_return.date.date(), NEW_END)
        self.assertEqual(done_return.date, done_date)
