# Copyright 2014-2021 Akretion France (http://www.akretion.com)
# @author Alexis de Lattre <alexis.delattre@akretion.com>
# Copyright 2016-2021 Sodexis (http://sodexis.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models

logger = logging.getLogger(__name__)


class SaleRental(models.Model):
    _name = "sale.rental"
    _description = "Rental"
    _order = "id desc"

    @api.depends(
        "start_order_line_id",
        "extension_order_line_ids.end_date",
        "extension_order_line_ids.state",
        "start_order_line_id.end_date",
        "state",
    )
    def _compute_display_name(self):
        for rental in self:
            name = "[{}] {} - {} > {} ({})".format(
                rental.partner_id.display_name,
                rental.rented_product_id.display_name,
                rental.start_date,
                rental.end_date,
                rental._fields["state"].convert_to_export(rental.state, rental),
            )
            rental.display_name = name

    def _get_rental_scrapped_qty(self, out_moves, in_moves):
        """Quantity of the rented product scrapped from the rental out
        location in a delivery or return picking of this rental. A picking
        that also holds moves of the same product for another order line is
        skipped: its scraps cannot be told apart."""
        self.ensure_one()
        product = self.rented_product_id
        out_location = self.start_order_id.warehouse_id.rental_out_location_id
        qty = 0.0
        for picking in (out_moves | in_moves).picking_id:
            moves = picking.move_ids.filtered(lambda m: m.product_id == product)
            others = moves.filtered(lambda m: not m.scrap_id).sale_line_id
            if others != self.start_order_line_id:
                continue
            scraps = moves.filtered(
                lambda m: m.scrap_id and m.location_id == out_location
            )
            qty += self._get_rental_done_qty(scraps)
        return qty

    @api.model
    def _get_rental_done_qty(self, moves):
        """Done quantity of ``moves``, in the unit of their product."""
        return sum(
            move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id)
            for move in moves
            if move.state == "done"
        )

    def _get_rental_moves(self):
        """The moves of the rented product that are not cancelled, by kind:
        ``out`` the deliveries to the rental out location, ``in`` the returns
        from it, ``sell`` the deliveries of a sale of the rented items."""
        self.ensure_one()
        line = self.start_order_line_id
        product = line.product_id.rented_product_id
        out_location = line.order_id.warehouse_id.rental_out_location_id
        in_location = line.order_id.warehouse_id.rental_in_location_id
        out_moves = line.move_ids.filtered(
            lambda m: m.state != "cancel"
            and m.product_id == product
            and m.location_dest_id == out_location
        )
        # Return moves keep the order line. Their link to the delivery is not
        # enough: Odoo drops it when the reserved unit is taken, by a scrap
        # for instance.
        in_moves = (
            out_moves.move_dest_ids
            | line.move_ids.filtered(
                lambda m: m.product_id == product
                and m.location_id == out_location
                and m.location_dest_id == in_location
            )
        ).filtered(lambda m: m.state != "cancel")
        sell_moves = self.sell_order_line_ids.move_ids.filtered(
            lambda m: m.state != "cancel"
            and m.product_id == product
            and m.location_id == out_location
        )
        return {"out": out_moves, "in": in_moves, "sell": sell_moves}

    @api.model
    def _get_rental_open_qty(self, moves):
        """Quantity of ``moves`` still to be done, in the unit of their
        product."""
        return sum(
            moves.filtered(lambda m: m.state not in ("done", "cancel")).mapped(
                "product_qty"
            )
        )

    def _get_rental_open_return_moves(self):
        """The return moves of the rental that are neither done nor
        cancelled."""
        self.ensure_one()
        return self._get_rental_moves()["in"].filtered(
            lambda m: m.state not in ("done", "cancel")
        )

    def _get_rental_quantities(self, moves=None):
        """Quantities of the rented product over every move of the rental,
        in the unit of the product: delivered, still to deliver, returned,
        sold, scrapped, and still with the customer (delivered items neither
        returned, sold nor scrapped)."""
        self.ensure_one()
        moves = moves or self._get_rental_moves()
        delivered = self._get_rental_done_qty(moves["out"])
        returned = self._get_rental_done_qty(moves["in"])
        sold = self._get_rental_done_qty(moves["sell"])
        scrapped = self._get_rental_scrapped_qty(moves["out"], moves["in"])
        return {
            "delivered": delivered,
            "to_deliver": self._get_rental_open_qty(moves["out"]),
            "returned": returned,
            "sold": sold,
            "scrapped": scrapped,
            "with_customer": max(delivered - returned - sold - scrapped, 0.0),
        }

    def _get_rental_sellable_qty(self):
        """Items of the rental that a sale of its items is for: those still
        with the customer and those still to be delivered, in the unit of
        the rented product."""
        self.ensure_one()
        qties = self.sudo()._get_rental_quantities()
        return qties["with_customer"] + qties["to_deliver"]

    def _get_rental_push_rule(self, out_move):
        """The rule that returns the items of ``out_move``, as Odoo finds it
        when the move is done (``stock.move._push_apply``)."""
        warehouse = (
            out_move.warehouse_id or out_move.picking_id.picking_type_id.warehouse_id
        )
        return (
            self.env["stock.rule"]
            .sudo()
            ._get_push_rule(
                out_move.product_id,
                out_move.location_dest_id,
                {
                    "route_ids": out_move.route_ids,
                    "warehouse_id": warehouse,
                    "packaging_uom_id": out_move.packaging_uom_id,
                },
            )
        )

    def _restore_rental_returns(self):
        """After a sale of their items is cancelled, expect back the items
        still with the customer: those delivered and not returned, sold,
        scrapped or lost, less those an open return already brings back. The
        return is made as Odoo makes it when the items are delivered, and is
        due at the end date of the rental with its extensions."""
        moves_to_confirm = self.env["stock.move"]
        for rental in self.sudo():
            if not rental.start_order_line_id or rental.state == "cancel":
                continue
            if rental.sell_order_line_ids.filtered(lambda line: line.state == "sale"):
                continue
            uom = rental.rented_product_id.uom_id
            moves = rental._get_rental_moves()
            qty = rental._get_rental_quantities(moves)[
                "with_customer"
            ] - rental._get_rental_open_qty(moves["in"])
            if uom.compare(qty, 0) <= 0:
                continue
            out_move = (
                moves["out"]
                .filtered(lambda m: m.state == "done")
                .sorted(lambda m: (m.date, m.id))[-1:]
            )
            rule = rental._get_rental_push_rule(out_move)
            if not out_move or not rule:
                logger.warning(
                    "No return rule for rental %s: its items are not expected back",
                    rental.id,
                )
                continue
            end_datetime = fields.Datetime.to_datetime(rental.end_date)
            vals = rule._push_prepare_move_copy_values(out_move, end_datetime)
            vals.update({"product_uom_qty": qty, "product_uom": uom.id})
            new_move = out_move.copy(vals)
            if not new_move.location_id.should_bypass_reservation():
                out_move.write({"move_dest_ids": [Command.link(new_move.id)]})
            moves_to_confirm |= new_move
        if moves_to_confirm:
            moves_to_confirm._action_confirm()._action_assign()
        return moves_to_confirm

    def _get_rental_state(self):
        """State from the quantities of the rented product, over all the
        moves of the rental. The rental is out while some delivered items are
        neither returned, sold nor scrapped, or while some are still to be
        delivered; it is back in (or sold) once every delivered item is."""
        self.ensure_one()
        line = self.start_order_line_id
        if line.state == "cancel":
            return "cancel"
        uom = line.product_id.rented_product_id.uom_id
        moves = self._get_rental_moves()
        qties = self._get_rental_quantities(moves)
        if uom.is_zero(qties["delivered"]):
            return "ordered"
        if moves["out"].filtered(lambda m: m.state != "done") or not uom.is_zero(
            qties["with_customer"]
        ):
            if moves["sell"].filtered(lambda m: m.state != "done"):
                return "sell_progress"
            return "out"
        if qties["sold"]:
            return "sold"
        return "in"

    @api.depends(
        "sell_order_line_ids.move_ids.state",
        "start_order_line_id.order_id.state",
        "start_order_line_id.move_ids.state",
        "start_order_line_id.move_ids.move_dest_ids.state",
        "start_order_line_id.move_ids.picking_id.move_ids.state",
    )
    def _compute_rental_quantities(self):
        for rental in self:
            if rental.start_order_line_id:
                moves = rental._get_rental_moves()
                qties = rental._get_rental_quantities(moves)
            else:
                moves = dict.fromkeys(("out", "in", "sell"), self.env["stock.move"])
                qties = dict.fromkeys(
                    (
                        "delivered",
                        "to_deliver",
                        "returned",
                        "sold",
                        "scrapped",
                        "with_customer",
                    ),
                    0.0,
                )
            rental.out_move_ids = moves["out"]
            rental.in_move_ids = moves["in"]
            rental.sell_move_ids = moves["sell"]
            rental.out_picking_ids = moves["out"].picking_id
            rental.in_picking_ids = moves["in"].picking_id
            rental.sell_picking_ids = moves["sell"].picking_id
            rental.qty_delivered = qties["delivered"]
            rental.qty_to_deliver = qties["to_deliver"]
            rental.qty_scrapped = qties["scrapped"]
            rental.qty_with_customer = qties["with_customer"]

    @api.depends(
        "sell_order_line_ids.move_ids.state",
        "start_order_line_id.order_id.state",
        "start_order_line_id.move_ids.state",
        "start_order_line_id.move_ids.move_dest_ids.state",
    )
    def _compute_rental_returned_sold_qty(self):
        """A method of its own: rental_return redefines these two fields as
        stored fields, computed with its other quantities."""
        for rental in self:
            qties = {"returned": 0.0, "sold": 0.0}
            if rental.start_order_line_id:
                qties = rental._get_rental_quantities()
            rental.qty_returned = qties["returned"]
            rental.qty_sold = qties["sold"]

    @api.depends(
        "sell_order_line_ids.move_ids.state",
        "start_order_line_id.order_id.state",
        "start_order_line_id.move_ids.state",
        "start_order_line_id.move_ids.move_dest_ids.state",
        "start_order_line_id.move_ids.picking_id.move_ids.state",
    )
    def _compute_move_and_state(self):
        for rental in self:
            in_move = False
            out_move = False
            sell_move = False
            state = False
            if rental.start_order_line_id:
                for move in rental.start_order_line_id.move_ids:
                    if move.state != "cancel" and move.picking_code == "outgoing":
                        out_move = move
                    if move.move_dest_ids:
                        out_move = move
                        in_move = move.move_dest_ids[0]
                if (
                    rental.sell_order_line_ids
                    and rental.sell_order_line_ids[0].move_ids
                ):
                    sell_move = rental.sell_order_line_ids[0].move_ids[-1]
                state = rental._get_rental_state()
            rental.in_move_id = in_move
            rental.out_move_id = out_move
            rental.state = state
            rental.sell_move_id = sell_move

    @api.depends(
        "extension_order_line_ids.end_date",
        "extension_order_line_ids.state",
        "start_order_line_id.end_date",
    )
    def _compute_end_date(self):
        for rental in self:
            end_date = False
            if rental.start_order_line_id:
                end_date = rental.start_order_line_id.end_date

            for extension in rental.extension_order_line_ids:
                if (
                    extension.state in ("sale", "done")
                    and end_date
                    and extension.end_date
                    and extension.end_date > end_date
                ):
                    end_date = extension.end_date
            rental.end_date = end_date

    start_order_line_id = fields.Many2one(
        "sale.order.line", string="Rental SO Line", readonly=True
    )
    start_date = fields.Date(
        related="start_order_line_id.start_date", readonly=True, store=True
    )
    rental_product_id = fields.Many2one(
        "product.product",
        related="start_order_line_id.product_id",
        string="Rental Service",
        store=True,
    )
    rented_product_id = fields.Many2one(
        "product.product",
        related="start_order_line_id.product_id.rented_product_id",
        string="Rented Product",
        store=True,
    )
    rental_qty = fields.Float(related="start_order_line_id.rental_qty", store=True)
    start_order_id = fields.Many2one(
        "sale.order",
        related="start_order_line_id.order_id",
        string="Rental SO",
        store=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="start_order_line_id.company_id",
        string="Company",
        store=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        related="start_order_line_id.order_id.partner_id",
        string="Customer",
        store=True,
    )
    out_move_id = fields.Many2one(
        "stock.move",
        compute="_compute_move_and_state",
        string="Outgoing Move",
        store=True,
    )
    in_move_id = fields.Many2one(
        "stock.move",
        compute="_compute_move_and_state",
        string="Incoming Move",
        store=True,
    )
    out_state = fields.Selection(related="out_move_id.state", string="Out Move State")
    in_state = fields.Selection(related="in_move_id.state", string="In Move State")
    out_picking_id = fields.Many2one(
        "stock.picking",
        related="out_move_id.picking_id",
        string="Delivery Order",
    )
    in_picking_id = fields.Many2one(
        "stock.picking",
        related="in_move_id.picking_id",
        string="Receipt",
    )
    out_move_ids = fields.Many2many(
        "stock.move",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Delivery Moves",
    )
    in_move_ids = fields.Many2many(
        "stock.move",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Return Moves",
    )
    sell_move_ids = fields.Many2many(
        "stock.move",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Selling Moves",
    )
    out_picking_ids = fields.Many2many(
        "stock.picking",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Deliveries",
    )
    in_picking_ids = fields.Many2many(
        "stock.picking",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Returns",
    )
    sell_picking_ids = fields.Many2many(
        "stock.picking",
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Sale Deliveries",
    )
    qty_delivered = fields.Float(
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Delivered",
        digits="Product Unit",
        help="Items of the rental delivered to the customer.",
    )
    qty_to_deliver = fields.Float(
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="To Deliver",
        digits="Product Unit",
        help="Items of the rental not delivered yet.",
    )
    qty_returned = fields.Float(
        compute="_compute_rental_returned_sold_qty",
        compute_sudo=True,
        string="Returned",
        digits="Product Unit",
        help="Items the customer brought back.",
    )
    qty_sold = fields.Float(
        compute="_compute_rental_returned_sold_qty",
        compute_sudo=True,
        string="Sold",
        digits="Product Unit",
        help="Rented items sold to the customer and delivered as sold.",
    )
    qty_scrapped = fields.Float(
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="Scrapped",
        digits="Product Unit",
        help="Rented items scrapped from a delivery or return of the rental.",
    )
    qty_with_customer = fields.Float(
        compute="_compute_rental_quantities",
        compute_sudo=True,
        string="With the Customer",
        digits="Product Unit",
        help="Delivered items not yet returned, sold or scrapped.",
    )
    extension_order_line_ids = fields.One2many(
        "sale.order.line",
        "extension_rental_id",
        string="Rental Extensions",
    )
    sell_order_line_ids = fields.One2many(
        "sale.order.line", "sell_rental_id", string="Sell Rented Product"
    )
    sell_move_id = fields.Many2one(
        "stock.move",
        compute="_compute_move_and_state",
        string="Selling Move",
        store=True,
    )
    sell_state = fields.Selection(
        related="sell_move_id.state", string="Sell Move State"
    )
    sell_picking_id = fields.Many2one(
        "stock.picking",
        related="sell_move_id.picking_id",
        string="Sell Delivery Order",
    )
    end_date = fields.Date(
        compute="_compute_end_date",
        store=True,
        help="End Date of the Rental (extensions included), \
        taking into account all the extensions sold to the customer.",
    )
    state = fields.Selection(
        [
            ("ordered", "Ordered"),
            ("out", "Out"),
            ("sell_progress", "Sell in progress"),
            ("sold", "Sold"),
            ("in", "Back In"),
            ("cancel", "Cancelled"),
        ],
        compute="_compute_move_and_state",
        store=True,
    )

    def _get_reminder_days(self):
        try:
            reminder_days = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_param("sale_rental.reminder_days")
            )
            return int(reminder_days or 0)
        except (TypeError, ValueError, OverflowError):
            return 0

    @api.model
    def cron_send_return_reminders(self):
        """Send reminder emails X days before end_date."""
        send_reminder = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sale_rental.send_return_reminder")
        )
        if not send_reminder or send_reminder == "False":
            return

        reminder_days = self._get_reminder_days()

        today = fields.Date.today()
        target_date = today + relativedelta(days=reminder_days)

        domain = [
            ("state", "in", ["out", "sell_progress"]),
            ("end_date", "=", target_date),
            ("partner_id", "!=", False),
        ]

        rentals = self.search(domain)
        if not rentals:
            return

        template = self.env.ref(
            "sale_rental.mail_template_rental_return_reminder",
            raise_if_not_found=False,
        )
        if not template:
            logger.warning(
                "Email template your_module.mail_template_rental_return_reminder not "
                "found."
            )
            return

        for rental in rentals:
            try:
                template.send_mail(rental.id, force_send=True)
            except Exception as e:
                logger.exception(
                    "Failed to send return reminder for rental %s: %s", rental.id, e
                )
