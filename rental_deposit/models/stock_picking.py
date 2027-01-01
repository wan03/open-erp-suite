# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _rental_deposit_orders_handed_over(self):
        """R88: the rental orders whose items these transfers hand over."""
        orders = self.env["sale.order"]
        for move in self.move_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            line = move.sale_line_id
            if line.rental_type != "new_rental":
                continue
            warehouse = line.order_id.warehouse_id
            if move.location_dest_id == warehouse.rental_out_location_id:
                orders |= line.order_id
        return orders

    def _action_done(self):
        """R88: a delivery of rented items waits for the deposit, unless a
        manager authorised it."""
        for order in self._rental_deposit_orders_handed_over():
            amount = order._rental_deposit_blocking()
            if amount:
                raise UserError(order._rental_deposit_block_message(amount))
        return super()._action_done()
