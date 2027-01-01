# Copyright 2014-2021 Akretion France (http://www.akretion.com)
# @author Alexis de Lattre <alexis.delattre@akretion.com>
# Copyright 2016-2021 Sodexis (http://sodexis.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class StockRule(models.Model):
    _inherit = "stock.rule"

    def _get_rental_of_delivery(self, move):
        """The rental whose delivery ``move`` is, if this rule returns it."""
        if (
            self.location_src_id
            and self.location_src_id == move.warehouse_id.rental_out_location_id
            and move.sale_line_id.rental_type == "new_rental"
        ):
            return (
                self.env["sale.rental"]
                .sudo()
                .search([("start_order_line_id", "=", move.sale_line_id.id)], limit=1)
            )
        return self.env["sale.rental"]

    def _run_push(self, move):
        """Items delivered after the rented items were sold are not
        expected back."""
        rental = self._get_rental_of_delivery(move)
        if rental and rental.sell_order_line_ids.filtered(
            lambda line: line.state == "sale"
        ):
            return self.env["stock.move"]
        return super()._run_push(move)

    def _push_prepare_move_copy_values(self, move_to_copy, new_date):
        """Inherit to write the end date of the rental, extensions included,
        on the return move"""
        res = super()._push_prepare_move_copy_values(move_to_copy, new_date)
        location_id = res.get("location_id", False)
        if (
            location_id
            and location_id == move_to_copy.warehouse_id.rental_out_location_id.id
            and move_to_copy.sale_line_id
            and move_to_copy.sale_line_id.rental_type == "new_rental"
        ):
            rental = self._get_rental_of_delivery(move_to_copy)
            rental_end_date = rental.end_date or move_to_copy.sale_line_id.end_date
            res["date"] = fields.Datetime.to_datetime(rental_end_date)
        return res
