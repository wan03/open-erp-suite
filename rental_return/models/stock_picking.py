# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    def _rental_return_rental(self):
        """R11: the rental this done move returns items of, if any."""
        self.ensure_one()
        lines = self.move_orig_ids.sale_line_id.filtered(
            lambda line: line.rental_type == "new_rental"
        )
        if not lines:
            return self.env["sale.rental"]
        rental = (
            self.env["sale.rental"]
            .sudo()
            .search([("start_order_line_id", "in", lines.ids)], limit=1)
        )
        warehouse = rental.start_order_id.warehouse_id
        if (
            rental
            and self.product_id == rental.rented_product_id
            and self.location_dest_id == warehouse.rental_in_location_id
        ):
            return rental
        return self.env["sale.rental"]


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _rental_return_events(self):
        """{rental: quantity returned} of this done transfer."""
        self.ensure_one()
        events = {}
        for move in self.move_ids.filtered(lambda m: m.state == "done"):
            rental = move._rental_return_rental()
            if rental:
                qty = move.product_uom._compute_quantity(
                    move.quantity, rental.rented_product_id.uom_id
                )
                events[rental] = events.get(rental, 0.0) + qty
        return events

    def _action_done(self):
        res = super(
            StockPicking, self.with_context(rental_return_in_action_done=True)
        )._action_done()
        moment = self.env.context.get("rental_return_moment")
        for picking in self.filtered(lambda p: p.state == "done"):
            events = picking._rental_return_events()
            if not events:
                continue
            if moment:
                # R14 step 1: the wizard's moment is the return moment
                picking.with_context(rental_return_in_action_done=True).write(
                    {"date_done": moment}
                )
            # R11, R75: one return event per rental and transfer
            for rental, qty in events.items():
                rental._rental_return_on_return_event(picking, qty, picking.date_done)
        return res

    def write(self, vals):
        corrected = self.browse()
        if "date_done" in vals and not self.env.context.get(
            "rental_return_in_action_done"
        ):
            corrected = self.filtered(
                lambda p: p.state == "done"
                and p.date_done != fields.Datetime.to_datetime(vals["date_done"])
                and p._rental_return_events()
            )
            charges = (
                self.env["rental.charge"]
                .sudo()
                .search(
                    [
                        ("picking_id", "in", corrected.ids),
                        ("state", "in", ("confirmed", "invoiced")),
                    ],
                    limit=1,
                )
            )
            if charges:
                raise UserError(
                    self.env._(
                        "The return already has confirmed charges: its date "
                        "cannot be changed."
                    )
                )
        res = super().write(vals)
        for picking in corrected:
            rentals = self.env["sale.rental"].union(*picking._rental_return_events())
            rentals._rental_return_on_event_moment_change(picking)
        return res
