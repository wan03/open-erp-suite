# Copyright 2014-2021 Akretion (http://www.akretion.com)
# @author Alexis de Lattre <alexis.delattre@akretion.com>
# Copyright 2016-2021 Sodexis (http://sodexis.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _action_cancel(self):
        """When a confirmed sale of rented items is cancelled, the items
        still with the customer are expected back again."""
        rentals = self.order_line.filtered(
            lambda line: line.sell_rental_id and line.state == "sale"
        ).sell_rental_id
        res = super()._action_cancel()
        if rentals:
            rentals.sudo()._restore_rental_returns()
        return res

    def action_cancel(self):
        """
        When the user cancels a rental extension, Odoo writes the initial
        end date on every open return move of the rental
        """
        res = super().action_cancel()
        for order in self:
            for line in order.order_line.filtered(
                lambda lin: lin.rental_type == "rental_extension"
                and lin.extension_rental_id
            ):
                initial_end_date = line.extension_rental_id.end_date
                line.extension_rental_id.sudo()._get_rental_open_return_moves().write(
                    {
                        "date": fields.Datetime.to_datetime(initial_end_date),
                    }
                )
        return res


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    rental = fields.Boolean(default=False)
    can_sell_rental = fields.Boolean(string="Can Sell from Rental")
    rental_type = fields.Selection(
        [("new_rental", "New Rental"), ("rental_extension", "Rental Extension")],
    )
    extension_rental_id = fields.Many2one(
        "sale.rental",
        string="Rental to Extend",
        check_company=True,
    )
    rental_qty = fields.Float(
        string="Rental Quantity",
        digits="Product Unit of Measure",
        help="Indicate the number of items that will be rented.",
    )
    sell_rental_id = fields.Many2one(
        "sale.rental",
        string="Rental to Sell",
        check_company=True,
    )

    _rental_qty_positive = models.Constraint(
        "CHECK(rental_qty >= 0)",
        "The rental quantity must be positive or null.",
    )

    @api.constrains(
        "rental_type",
        "extension_rental_id",
        "start_date",
        "end_date",
        "rental_qty",
        "product_uom_qty",
        "product_id",
    )
    def _check_sale_line_rental(self):
        for line in self:
            if line.rental_type == "rental_extension":
                if not line.extension_rental_id:
                    raise ValidationError(
                        self.env._(
                            "Missing 'Rental to Extend' on the sale order line "
                            "with rental service %(name)s",
                            name=line.product_id.display_name,
                        )
                    )

                if line.rental_qty != line.extension_rental_id.rental_qty:
                    raise ValidationError(
                        self.env._(
                            "On the sale order line with rental service %(name)s, "
                            "you are trying to extend a rental with a rental "
                            "quantity %(qty)s that is different from the quantity "
                            "of the original rental %(rental_qty)s. "
                            "This is not supported.",
                            name=line.product_id.display_name,
                            qty=line.rental_qty,
                            rental_qty=line.extension_rental_id.rental_qty,
                        )
                    )
            if line.rental_type in ("new_rental", "rental_extension"):
                if not line.product_id.rented_product_id:
                    raise ValidationError(
                        self.env._(
                            "On the 'new rental' sale order line with product "
                            "'%(name)s', we should have a rental service product !",
                            name=line.product_id.display_name,
                        )
                    )
                if line.product_uom_qty != line.rental_qty * line.number_of_days:
                    raise ValidationError(
                        self.env._(
                            "On the sale order line with product '%(name)s' "
                            "the Product Quantity (%(uom_qty)s) should be the "
                            "number of days (%(days)s) "
                            "multiplied by the Rental Quantity (%(rental_qty)s).",
                            name=line.product_id.display_name,
                            uom_qty=line.product_uom_qty,
                            days=line.number_of_days,
                            rental_qty=line.rental_qty,
                        )
                    )
                # the module sale_start_end_dates checks that, when we have
                # must_have_dates, we have start + end dates
            elif line.sell_rental_id and line.state in ("draft", "sent"):
                line._check_sell_rental_qty()

    def _check_sell_rental_qty(self):
        """A sale of rented items is for every item of the rental still with
        the customer or still to be delivered, and no more: the sale cancels
        every open return of the rental. Checked on quotations, and again
        when the order is confirmed, since items may have come back in the
        meantime."""
        for line in self.filtered("sell_rental_id"):
            rental = line.sell_rental_id
            uom = rental.rented_product_id.uom_id
            qty = line.product_uom_id._compute_quantity(line.product_uom_qty, uom)
            left = rental._get_rental_sellable_qty()
            if uom.compare(qty, left):
                raise ValidationError(
                    self.env._(
                        "The sale order line with product %(product)s sells "
                        "%(qty)s %(uom)s of the rental %(rental)s, but "
                        "%(left)s %(uom)s are still with the customer or still "
                        "to be delivered. Sell exactly that quantity.",
                        product=line.product_id.display_name,
                        qty=f"{qty:g}",
                        uom=uom.name,
                        rental=rental.display_name,
                        left=f"{left:g}",
                    )
                )

    def _prepare_rental(self):
        self.ensure_one()
        return {"start_order_line_id": self.id}

    def _prepare_new_rental_procurement_values(self):
        self.ensure_one()
        vals = {
            "company_id": self.order_id.company_id,
            "sale_line_id": self.id,
            "date_planned": self.start_date,
            "date_deadline": self.start_date,
            "route_ids": self.route_ids or self.order_id.warehouse_id.rental_route_id,
            "warehouse_id": self.order_id.warehouse_id or False,
            "partner_id": self.order_id.partner_shipping_id.id,
            "reference_ids": self.order_id.stock_reference_ids,
        }
        return vals

    def _get_rental_procured_qty(self):
        """Quantity of the rented product already sent to Rental Out for this
        line (moves that are not cancelled)."""
        self.ensure_one()
        rented_product = self.product_id.rented_product_id
        out_location = self.order_id.warehouse_id.rental_out_location_id
        moves = self.move_ids.filtered(
            lambda move: move.state != "cancel"
            and move.product_id == rented_product
            and move.location_dest_id == out_location
        )
        return sum(moves.mapped("product_qty"))

    def _run_rental_procurement(self, vals, qty=None):
        self.ensure_one()
        procurements = [
            self.env["stock.rule"].Procurement(
                self.product_id.rented_product_id,
                self.rental_qty if qty is None else qty,
                self.product_id.rented_product_id.uom_id,
                self.order_id.warehouse_id.rental_out_location_id,
                self.name,
                self.order_id.name,
                self.order_id.company_id,
                vals,
            )
        ]
        self.env["stock.rule"].run(procurements)

    def _create_sale_rental(self, order_line):
        existing_rental = self.env["sale.rental"].search(
            [
                ("start_order_line_id", "=", order_line.id),
            ],
            limit=1,
        )

        if not existing_rental:
            self.env["sale.rental"].create(order_line._prepare_rental())

    def _action_launch_stock_rule(self, previous_product_uom_qty=False):
        errors = []
        for line in self:
            if line.rental_type == "new_rental" and line.product_id.rented_product_id:
                references = line.order_id.stock_reference_ids
                if not references:
                    self.env["stock.reference"].create(line._prepare_reference_vals())
                # Only the quantity not procured yet: this method runs again
                # when the quantity of a confirmed line changes.
                qty = line.rental_qty - line._get_rental_procured_qty()
                rounding = line.product_id.rented_product_id.uom_id.rounding
                if float_compare(qty, 0, precision_rounding=rounding) > 0:
                    vals = line._prepare_new_rental_procurement_values()
                    try:
                        line._run_rental_procurement(vals, qty=qty)
                    except UserError as error:
                        errors.append(str(error))

                self._create_sale_rental(line)

            elif (
                line.rental_type == "rental_extension"
                and line.product_id.rented_product_id
                and line.extension_rental_id
            ):
                # Every return still to come, whatever part of the rental
                # it brings back. Returns created later take the rental's
                # end date (see stock.rule).
                end_datetime = fields.Datetime.to_datetime(line.end_date)
                line.extension_rental_id.sudo()._get_rental_open_return_moves().write(
                    {
                        "date": end_datetime,
                    }
                )
            elif line.sell_rental_id:
                line._sell_rented_items()

        if errors:
            raise UserError("\n".join(errors))

        # call super() at the end, to make procurement_jit work
        res = super()._action_launch_stock_rule(
            previous_product_uom_qty=previous_product_uom_qty
        )
        return res

    def _sell_rented_items(self):
        """Check that some items of the rental to sell are with the customer
        or on their way, and stop waiting for the return of any of them."""
        self.ensure_one()
        rental = self.sell_rental_id
        uom = rental.rented_product_id.uom_id
        # The order of the rental may be another salesperson's.
        qties = rental.sudo()._get_rental_quantities()
        if uom.is_zero(qties["delivered"]):
            raise UserError(
                self.env._(
                    "Cannot sell the rental %(name)s because it has not been delivered",
                    name=rental.display_name,
                )
            )
        if uom.is_zero(qties["with_customer"]) and uom.is_zero(qties["to_deliver"]):
            raise UserError(
                self.env._(
                    "Cannot sell the rental %(name)s because none of its items "
                    "is still out: they have all been returned, sold or "
                    "scrapped.",
                    name=rental.display_name,
                )
            )
        self._check_sell_rental_qty()
        rental.sudo()._get_rental_open_return_moves()._action_cancel()

    def _prepare_procurement_values(self):
        """
        Overriding this function to change the route
        on selling rental product
        """
        vals = super()._prepare_procurement_values()
        if self.sell_rental_id:
            vals.update(
                {"route_ids": self.order_id.warehouse_id.sell_rented_product_route_id}
            )
        return vals

    @api.onchange("product_id", "rental_qty")
    def rental_product_id_change(self):
        res = {}
        if self.product_id:
            if self.product_id.rented_product_id:
                self.rental = True
                self.can_sell_rental = False
                self.sell_rental_id = False
                if not self.rental_type:
                    self.rental_type = "new_rental"
                elif (
                    self.rental_type == "new_rental"
                    and self.rental_qty
                    and self.order_id.warehouse_id
                ):
                    product_uom = self.product_id.rented_product_id.uom_id
                    warehouse = self.order_id.warehouse_id
                    rental_in_location = warehouse.rental_in_location_id
                    rented_product_ctx = self.with_context(
                        location=rental_in_location.id
                    ).product_id.rented_product_id
                    in_location_available_qty = (
                        rented_product_ctx.qty_available
                        - rented_product_ctx.outgoing_qty
                    )
                    compare_qty = float_compare(
                        in_location_available_qty,
                        self.rental_qty,
                        precision_rounding=product_uom.rounding,
                    )
                    if compare_qty == -1:
                        res["warning"] = {
                            "title": self.env._("Not enough stock !"),
                            "message": self.env._(
                                "You want to rent %(rental_qty).2f  %(uom_name)s but "
                                "you only have %(available_qty).2f %(uom_name)s "
                                "currently available on the  stock location "
                                "'%(rental_name)s' ! Make sure that you get some units "
                                "back in the mean time or re-supply the stock "
                                "location '%(rental_name)s'.",
                                rental_qty=self.rental_qty,
                                uom_name=product_uom.name,
                                available_qty=in_location_available_qty,
                                rental_name=rental_in_location.name,
                            ),
                        }
            elif self.product_id.rental_service_ids:
                self.can_sell_rental = True
                self.rental = False
                self.rental_type = False
                self.rental_qty = 0
                self.extension_rental_id = False
            else:
                self.rental_type = False
                self.rental = False
                self.rental_qty = 0
                self.extension_rental_id = False
                self.can_sell_rental = False
                self.sell_rental_id = False
        else:
            self.rental_type = False
            self.rental = False
            self.rental_qty = 0
            self.extension_rental_id = False
            self.can_sell_rental = False
            self.sell_rental_id = False
        return res

    @api.onchange("extension_rental_id")
    def extension_rental_id_change(self):
        if (
            self.product_id
            and self.rental_type == "rental_extension"
            and self.extension_rental_id
        ):
            if self.extension_rental_id.rental_product_id != self.product_id:
                raise UserError(
                    self.env._(
                        "The Rental Service of the Rental Extension you just "
                        "selected is '%s' and it's not the same as the "
                        "Product currently selected in this Sale Order Line.",
                        self.extension_rental_id.rental_product_id.display_name,
                    )
                )
            initial_end_date = self.extension_rental_id.end_date
            self.start_date = initial_end_date + relativedelta(days=1)
            self.rental_qty = self.extension_rental_id.rental_qty

    @api.onchange("sell_rental_id")
    def sell_rental_id_change(self):
        """Propose every item of the rental still with the customer or still
        to be delivered."""
        if self.sell_rental_id:
            rental = self.sell_rental_id
            qty = rental._get_rental_sellable_qty()
            uom = self.product_uom_id or rental.rented_product_id.uom_id
            self.product_uom_qty = rental.rented_product_id.uom_id._compute_quantity(
                qty, uom
            )

    @api.onchange("rental_qty", "number_of_days", "product_id")
    def rental_qty_number_of_days_change(self):
        if self.product_id.rented_product_id:
            qty = self.rental_qty * self.number_of_days
            self.product_uom_qty = qty

    @api.onchange("rental_type")
    def rental_type_change(self):
        if self.rental_type == "new_rental":
            self.extension_rental_id = False
