# Part of rental-vertical See LICENSE file for full copyright and licensing details.

import datetime
from math import ceil

from odoo import api, exceptions, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, float_round


class SaleOrder(models.Model):
    _inherit = "sale.order"

    default_start_date = fields.Date(
        compute="_compute_default_start_date",
        readonly=False,
        store=True,
    )

    default_end_date = fields.Date(
        compute="_compute_default_end_date",
        readonly=False,
        store=True,
    )

    is_rental_order = fields.Boolean(
        compute="_compute_is_rental_order",
        store=True,
    )

    # Rental orders take their default dates from their lines. Other orders
    # keep sale_start_end_dates' behaviour (dates set by the user).
    @api.depends("order_line.start_date", "default_end_date", "is_rental_order")
    def _compute_default_start_date(self):
        rental_orders = self.filtered("is_rental_order")
        res = super(SaleOrder, self - rental_orders)._compute_default_start_date()
        for order in rental_orders:
            dates = [line.start_date for line in order.order_line if line.start_date]
            if dates:
                order.default_start_date = min(dates)
        return res

    @api.depends("order_line.end_date", "default_start_date", "is_rental_order")
    def _compute_default_end_date(self):
        rental_orders = self.filtered("is_rental_order")
        res = super(SaleOrder, self - rental_orders)._compute_default_end_date()
        for order in rental_orders:
            dates = [line.end_date for line in order.order_line if line.end_date]
            if dates:
                order.default_end_date = max(dates)
        return res

    @api.depends("partner_id", "company_id")
    @api.depends_context("partner_id", "company_id", "company")
    def _compute_sale_type_id(self):
        """Keep the order type of rental orders sticky when dependencies change.

        sale_order_type recomputes ``type_id`` from ``partner_id`` /
        ``company_id`` and always assigns a value, which silently replaces
        the type set by the menu action (``default_type_id``) or a manual
        selection as soon as the customer is entered or changed. Restore
        the v12 behavior: the type is only determined while it is not set
        yet (action context default first, then partner sale type, then
        the first configured type) and is not overwritten afterwards.

        This applies only to orders started from a rental menu (a rental
        type as ``default_type_id``) or whose type is a rental type. Other
        orders keep sale_order_type's behaviour.
        """
        sticky = self.filtered(lambda order: order._is_rental_type_sticky())
        res = super(SaleOrder, self - sticky)._compute_sale_type_id()
        for record in sticky:
            if record.type_id:
                continue
            sale_type = record.default_get(["type_id"]).get("type_id", False)
            if not sale_type:
                sale_type = (
                    record.partner_id.with_company(record.company_id).sale_type
                    or record.partner_id.commercial_partner_id.with_company(
                        record.company_id
                    ).sale_type
                )
            if not sale_type:
                sale_type = record._default_type_id()
            record.type_id = sale_type
        return res

    def _is_rental_type_sticky(self):
        self.ensure_one()
        default_type = self.env["sale.order.type"].browse(
            self.env.context.get("default_type_id")
        )
        return bool(
            self.type_id.is_rental_type
            or (default_type.exists() and default_type.is_rental_type)
        )

    @api.depends("type_id", "type_id.is_rental_type")
    def _compute_is_rental_order(self):
        rental_type = self.sudo().env.ref(
            "rental_base.rental_sale_type", raise_if_not_found=False
        )
        for order in self:
            order.is_rental_order = bool(
                order.type_id.is_rental_type
                or (rental_type and order.type_id.id == rental_type.id)
            )

    is_rental_line = fields.Boolean(
        compute="_compute_is_rental_line",
        store=False,
    )
    is_of_rental_type = fields.Selection(
        [("new_rental", "New Rental"), ("rental_extension", "Rental Extension")],
        string="Rental Type (Mirror)",
        compute="_compute_is_of_rental_type",
        store=False,
    )
    is_can_sell_rental = fields.Boolean(
        compute="_compute_is_can_sell_rental",
        store=False,
    )

    @api.depends("order_line.rental")
    def _compute_is_rental_line(self):
        for order in self:
            order.is_rental_line = any(line.rental for line in order.order_line)

    @api.depends("order_line.rental_type", "order_line.rental")
    def _compute_is_of_rental_type(self):
        for order in self:
            rental_line = next(
                (line for line in order.order_line if line.rental and line.rental_type),
                False,
            )
            order.is_of_rental_type = rental_line.rental_type if rental_line else False

    @api.depends("order_line.can_sell_rental")
    def _compute_is_can_sell_rental(self):
        for order in self:
            order.is_can_sell_rental = any(
                line.can_sell_rental for line in order.order_line
            )

    def unlink(self):
        for rec in self:
            rentals = self.env["sale.rental"].search(
                [
                    ("start_order_line_id", "in", rec.order_line.ids),
                ]
            )
            rentals.unlink()
        return super().unlink()


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    rental_qty_uom = fields.Many2one(
        string="Product Unit of Measure",
        related="product_id.rented_product_id.uom_id",
    )

    start_date = fields.Date()

    end_date = fields.Date()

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
                            'Missing "Rental to Extend" on the sale order line '
                            "with rental service %s.",
                            line.product_id.name,
                        )
                    )

                if line.rental_qty != line.extension_rental_id.rental_qty:
                    raise ValidationError(
                        self.env._(
                            "On the sale order line with rental service %(product)s, "
                            "you are trying to extend a rental with a rental "
                            "quantity (%(qty)s) that is different from the quantity "
                            "of the original rental (%(rental_qty)s). "
                            "This is not supported.",
                            product=line.product_id.name,
                            qty=line.rental_qty,
                            rental_qty=line.extension_rental_id.rental_qty,
                        )
                    )
            if line.rental_type in ("new_rental", "rental_extension"):
                if not line.product_id.rented_product_id:
                    raise ValidationError(
                        self.env._(
                            'On the "new rental" sale order line with product '
                            '"%s", we should have a rental service product!',
                            line.product_id.name,
                        )
                    )
                if (
                    not self.env.context.get("allow_write", False)
                    and line.start_date
                    and line.end_date
                    and line.start_date <= line.end_date
                ):
                    number_of_time_unit = line._get_number_of_time_unit()
                    if (
                        number_of_time_unit
                        and line.product_uom_qty
                        != line.rental_qty * number_of_time_unit
                    ):
                        raise ValidationError(
                            self.env._(
                                "On the sale order line with product '%(product)s' "
                                "the Product Quantity (%(qty)s) should be the "
                                "number of time units (%(units)s) "
                                "multiplied by the Rental Quantity (%(rental_qty)s).",
                                product=line.product_id.name,
                                qty=line.product_uom_qty,
                                units=number_of_time_unit,
                                rental_qty=line.rental_qty,
                            )
                        )
            elif line.sell_rental_id:
                if line.product_uom_qty != line.sell_rental_id.rental_qty:
                    raise ValidationError(
                        self.env._(
                            "On the sale order line with product %(product)s "
                            "you are trying to sell a rented product with a "
                            "quantity (%(qty)s) that is different from the rented "
                            "quantity (%(rental_qty)s). This is not supported.",
                            product=line.product_id.name,
                            qty=line.product_uom_qty,
                            rental_qty=line.sell_rental_id.rental_qty,
                        )
                    )

    # use this field to show the widget radio for field rental
    order_type = fields.Selection(
        selection=[("normal", "Normal"), ("rental", "Rental")],
        compute="_compute_order_type",
        inverse="_inverse_order_type",
    )

    @api.depends("rental")
    def _compute_order_type(self):
        for rec in self:
            rec.order_type = "rental" if rec.rental else "normal"

    def _inverse_order_type(self):
        for rec in self:
            rec.rental = rec.order_type == "rental"

    @api.onchange("order_type")
    def _onchange_order_type(self):
        self.rental = self.order_type == "rental"

    @api.model
    def _search_time_uom(self, factor_low, factor_high):
        """Fallback when this module's own Month/Week uoMs are not present
        (deployment dedupes them against migrated customer uoMs). The migrated
        uoMs keep the same factor windows; smallest id wins to prefer first-created.

        Since 19.0 units have no category: time units are the units derived
        from the hour, and their factor is a number of hours."""
        return self.env["uom.uom"].search(
            [
                ("id", "child_of", self.env.ref("uom.product_uom_hour").id),
                ("factor", ">", factor_low),
                ("factor", "<", factor_high),
            ],
            order="id",
            limit=1,
        )

    @api.model
    def _get_time_uom(self):
        # The deployment may keep migrated customer UoMs (same factor, different
        # id) instead of this module's records. Resolve by factor within the
        # expected window so the migrated UoMs are found; fall back to the
        # module's own records. The windows are those of the former versions
        # (20 to 50 days for a month, 5 to 10 days for a week), in hours.
        uom_month = self._search_time_uom(160, 400) or self.env.ref(
            "rental_base.product_uom_month", raise_if_not_found=False
        )
        uom_week = self._search_time_uom(40, 80) or self.env.ref(
            "rental_base.product_uom_week", raise_if_not_found=False
        )
        uom_day = self.env.ref("uom.product_uom_day")
        uom_hour = self.env.ref("uom.product_uom_hour")
        return {
            "month": uom_month,
            "week": uom_week,
            "day": uom_day,
            "hour": uom_hour,
        }

    def _get_number_of_time_unit(self):
        self.ensure_one()
        number = False
        if not self.start_date or not self.end_date:
            return number
        time_uoms = self._get_time_uom()
        uom = self.product_uom_id
        # Since 19.0 the factor of a unit is only comparable with the factors of
        # units of the same kind (a unit and an hour both have the factor 1).
        if not uom or not uom._has_common_reference(time_uoms["hour"]):
            return number

        def same_factor(time_uom):
            # Compare by factor instead of record id: deployments may keep
            # migrated customer UoMs (same factor, different id) next to this
            # module's records.
            return (
                time_uom
                and float_compare(uom.factor, time_uom.factor, precision_digits=2) == 0
            )

        days = (self.end_date - self.start_date).days + 1
        if same_factor(time_uoms["day"]):
            number = days
        elif same_factor(time_uoms["hour"]):
            number = days * 8
        elif same_factor(time_uoms["month"]):
            number = float_round(days / 30.4167, precision_rounding=1)
            # A rental shorter than half a month is charged one month, not 0.
            if days > 0:
                number = max(number, 1)
        elif same_factor(time_uoms["week"]):
            number = ceil(days / 7)
        return number

    def update_start_end_date(self, date_start, date_end):
        for line in self:
            # update sale order lines
            date_start = fields.Date.to_date(date_start)
            date_end = fields.Date.to_date(date_end)
            start_changed = date_start != line.start_date
            end_changed = date_end != line.end_date
            update_date_start_later = False
            if date_start > line.end_date:
                update_date_start_later = True
            else:
                line.with_context(allow_write=True).start_date = date_start
            line.with_context(allow_write=True).end_date = date_end
            if update_date_start_later:
                line.with_context(allow_write=True).start_date = date_start
            datetime_start = fields.Datetime.to_datetime(date_start)
            datetime_end = fields.Datetime.to_datetime(date_end)
            # update rental
            if line.rental:
                # The return move only exists once the items are delivered
                # (sale_rental's push rule gives it the line's end date then).
                rentals = (
                    self.env["sale.rental"]
                    .search(
                        [
                            ("start_order_line_id", "=", line.id),
                            ("state", "!=", "cancel"),
                        ]
                    )
                    .filtered(
                        lambda rental: rental.out_move_id.state != "cancel"
                        and rental.in_move_id.state != "cancel"
                    )
                )
                if rentals and date_start and rentals[0].out_move_id:
                    rental = rentals[0]
                    date_move_out = fields.Date.to_date(rental.out_move_id.date)
                    # Once delivered, the move's date is the delivery date: only
                    # a new start date of the line is refused.
                    if date_start != date_move_out and (
                        start_changed or rental.out_move_id.state != "done"
                    ):
                        if rental.out_move_id.state not in [
                            "draft",
                            "confirmed",
                            "waiting",
                            "assigned",
                        ]:
                            raise exceptions.UserError(
                                self.env._(
                                    "Outgoing shipment is in state %s. You "
                                    "cannot change the start date anymore.",
                                    rental.out_move_id.state,
                                )
                            )
                        rental.out_move_id.date = datetime_start
                if rentals and date_end and rentals[0].in_move_id:
                    rental = rentals[0]
                    date_move_in = fields.Date.to_date(rental.in_move_id.date)
                    if date_end != date_move_in and (
                        end_changed or rental.in_move_id.state != "done"
                    ):
                        if rental.in_move_id.state not in [
                            "draft",
                            "confirmed",
                            "waiting",
                            "assigned",
                        ]:
                            raise exceptions.UserError(
                                self.env._(
                                    "Incoming shipment is in state %s. You "
                                    "cannot change the end date anymore.",
                                    rental.in_move_id.state,
                                )
                            )
                        rental.in_move_id.date = datetime_end

    def write(self, values):
        """
        Both fields start_date and end_date were made editable in state draft,
        sent and sale, in order to allow the creation of new sale order lines
        with start and end dates.
        However, it is forbidden to write the dates of already existing sale
        order lines.
        To update these existing lines, the method 'update_start_end_date'
        should be called.
        :param values: dictionary
        :return: Boolean
        """
        for sol in self:
            # Only rental lines: the dates of other lines (services with start
            # and end dates of sale_start_end_dates) stay editable.
            if sol.rental and sol.order_id.state not in ("draft", "sent"):
                messages = []
                if "start_date" in values and not self.env.context.get(
                    "allow_write", False
                ):
                    if (
                        isinstance(values["start_date"], str)
                        and sol.start_date
                        != datetime.datetime.strptime(
                            values["start_date"], "%Y-%m-%d"
                        ).date()
                    ) or (
                        isinstance(values["start_date"], datetime.date)
                        and sol.start_date != values["start_date"]
                    ):
                        messages.append(
                            self.env._(
                                "You are not allowed to change the 'start date' "
                                "in an order line of a confirmed order."
                            )
                        )
                if "end_date" in values and not self.env.context.get(
                    "allow_write", False
                ):
                    if (
                        isinstance(values["end_date"], str)
                        and sol.end_date
                        != datetime.datetime.strptime(
                            values["end_date"], "%Y-%m-%d"
                        ).date()
                    ) or (
                        isinstance(values["end_date"], datetime.date)
                        and sol.end_date != values["end_date"]
                    ):
                        messages.append(
                            self.env._(
                                "You are not allowed to change the 'end date' "
                                "in an order line of a confirmed order."
                            )
                        )
                if messages:
                    messages.append(
                        self.env._(
                            "\nOrder: %(order)s\n"
                            "Line with product: '%(product)s'\n\n"
                            "Please use instead the button 'Update Times' "
                            "in the order to correctly update the order "
                            "line's times, its timeline entry, contract and "
                            "its stock moves and pickings as required.",
                            order=sol.order_id.name,
                            product=sol.product_id.display_name,
                        )
                    )
                    raise exceptions.UserError("\n".join(messages))
        return super().write(values)
