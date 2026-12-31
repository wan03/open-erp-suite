# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero
from odoo.tools.misc import formatLang


class RentalReturnWizard(models.TransientModel):
    """R14: record a return, damaged items and lost items of a rental
    order."""

    _name = "rental.return.wizard"
    _description = "Record return"

    order_id = fields.Many2one("sale.order", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id")
    currency_id = fields.Many2one(related="order_id.currency_id")
    mode = fields.Selection(
        [("return", "Record return"), ("damage_loss", "Record damage or loss")],
        required=True,
        default="return",
    )
    moment = fields.Datetime(
        string="Return moment", required=True, default=fields.Datetime.now
    )
    line_ids = fields.One2many("rental.return.wizard.line", "wizard_id", string="Items")
    show_late_fee = fields.Boolean(compute="_compute_show_late_fee")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        order = self.env["sale.order"].browse(res.get("order_id"))
        if order and "line_ids" in fields_list and not res.get("line_ids"):
            mode = res.get("mode") or "return"
            rentals = order._rental_wizard_rentals(mode)
            if mode == "return":
                # R14: tracked items are returned in Inventory.
                rentals = rentals.filtered(lambda r: not r.is_tracked)
            res["line_ids"] = [
                Command.create({"rental_id": rental.id}) for rental in rentals
            ]
        return res

    @api.depends("line_ids.late_fee_estimate", "moment")
    def _compute_show_late_fee(self):
        for wizard in self:
            wizard.show_late_fee = any(
                line.rental_id._rental_return_estimate_late_fee(wizard.moment, 0)
                is not None
                for line in wizard.line_ids
            )

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _check_values(self):
        self.ensure_one()
        if self.moment > fields.Datetime.now():
            raise UserError(self.env._("The return moment cannot be in the future."))
        lines = self.line_ids.filtered(
            lambda line: line.qty_good or line.qty_damaged or line.qty_lost
        )
        if not lines:
            raise UserError(
                self.env._("Enter the quantities returned, damaged or lost.")
            )
        for line in lines:
            rental = line.rental_id
            rounding = rental.rented_product_id.uom_id.rounding
            product = rental.rented_product_id.display_name
            if min(line.qty_good, line.qty_damaged, line.qty_lost) < 0:
                raise UserError(self.env._("Quantities cannot be negative."))
            delivered_at = (
                rental._rental_out_moves()
                .filtered(lambda m: m.state == "done")
                .mapped(lambda m: m.picking_id.date_done or m.date)
            )
            if delivered_at and self.moment < min(delivered_at):
                raise UserError(
                    self.env._(
                        "The return moment cannot be before the delivery of "
                        "%(product)s.",
                        product=product,
                    )
                )
            if self.mode == "return":
                total = line.qty_good + line.qty_damaged + line.qty_lost
                if (
                    float_compare(
                        total, rental.qty_pending, precision_rounding=rounding
                    )
                    > 0
                ):
                    raise UserError(
                        self.env._(
                            "%(product)s: only %(qty)s item(s) are pending.",
                            product=product,
                            qty=rental._rental_format_qty(rental.qty_pending),
                        )
                    )
            else:
                if (
                    float_compare(
                        line.qty_lost, rental.qty_pending, precision_rounding=rounding
                    )
                    > 0
                ):
                    raise UserError(
                        self.env._(
                            "%(product)s: only %(qty)s item(s) are pending.",
                            product=product,
                            qty=rental._rental_format_qty(rental.qty_pending),
                        )
                    )
                if (
                    float_compare(
                        line.qty_damaged,
                        rental.qty_returned,
                        precision_rounding=rounding,
                    )
                    > 0
                ):
                    raise UserError(
                        self.env._(
                            "%(product)s: only %(qty)s item(s) have been returned.",
                            product=product,
                            qty=rental._rental_format_qty(rental.qty_returned),
                        )
                    )
            if line.qty_damaged:
                if line.damage_amount < 0 or not (line.damage_reason or "").strip():
                    raise UserError(
                        self.env._(
                            "%(product)s: damaged items need an amount (0 or "
                            "more) and a reason.",
                            product=product,
                        )
                    )
                rental.company_id._rental_charge_treatment("damage")
            if line.qty_lost:
                if line.loss_amount < 0:
                    raise UserError(self.env._("The loss amount cannot be negative."))
                if (
                    not line.currency_id.is_zero(
                        line.loss_amount - line.loss_default_amount
                    )
                    and not (line.loss_reason or "").strip()
                ):
                    raise UserError(
                        self.env._(
                            "%(product)s: give a reason for a loss amount other "
                            "than the replacement value.",
                            product=product,
                        )
                    )
                rental.company_id._rental_charge_treatment("loss")
        return lines

    # ------------------------------------------------------------------
    # Confirmation
    # ------------------------------------------------------------------

    def action_confirm(self):
        self.ensure_one()
        lines = self._check_values()
        Charge = self.env["rental.charge"]
        charges = Charge
        events = {}
        # 1. returned items, good and damaged, on the return transfers
        if self.mode == "return":
            events = self._validate_returns(lines)
            charges |= Charge.sudo().search(
                [("picking_id", "in", list({p.id for p in events.values()}))]
            )
        for line in lines:
            rental = line.rental_id
            # R19
            if line.qty_damaged:
                rental._rental_damaged_transfer(line.qty_damaged)
            # 2. lost items (R20)
            if line.qty_lost:
                _loss, loss_charges = rental._rental_declare_loss(
                    line.qty_lost, self.moment, line.loss_amount, line.loss_reason
                )
                charges |= loss_charges
            # 3. the damage charge (R22)
            if line.qty_damaged:
                description = self.env._(
                    "Rental damage charge — %(product)s: %(qty)s item(s). %(reason)s",
                    product=rental.rented_product_id.display_name,
                    qty=rental._rental_format_qty(line.qty_damaged),
                    reason=line.damage_reason.strip(),
                )
                charges |= Charge._rental_create_charge(
                    rental,
                    "damage",
                    line.qty_damaged,
                    line.damage_amount,
                    description,
                    extra_vals={
                        "picking_id": events[rental].id if rental in events else False
                    },
                )
        # 5. one message on the order
        self._post_summary(lines, charges)
        return {"type": "ir.actions.act_window_close"}

    def _validate_returns(self, lines):
        """R14 step 1: the good and damaged quantities are done on the open
        return transfers, oldest first; each transfer is validated with a
        backorder for the rest, at the wizard's moment. Returns
        {rental: transfer validated}."""
        Move = self.env["stock.move"].sudo()
        to_do = {}
        for line in lines:
            qty = line.qty_good + line.qty_damaged
            rental = line.rental_id
            rounding = rental.rented_product_id.uom_id.rounding
            if float_is_zero(qty, precision_rounding=rounding):
                continue
            for move in rental._rental_open_return_moves().sudo():
                if float_is_zero(qty, precision_rounding=rounding):
                    break
                take = min(qty, move.product_qty)
                to_do[move] = (rental, take)
                qty -= take
            if float_compare(qty, 0, precision_rounding=rounding) > 0:
                raise UserError(
                    self.env._(
                        "%(product)s: no open return transfer for these items.",
                        product=rental.rented_product_id.display_name,
                    )
                )
        pickings = Move.union(*to_do).picking_id
        events = {}
        for move in pickings.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        ):
            if move in to_do:
                rental, take = to_do[move]
                if move.state not in ("assigned", "partially_available"):
                    move._action_assign()
                move.write(
                    {
                        "quantity": move.product_id.uom_id._compute_quantity(
                            take, move.product_uom
                        ),
                        "picked": True,
                    }
                )
                events.setdefault(rental, move.picking_id)
            else:
                move.write({"quantity": 0.0, "picked": False})
        pickings.sorted(lambda p: (p.scheduled_date, p.id)).with_context(
            skip_backorder=True,
            skip_sanity_check=False,
            rental_return_moment=self.moment,
        ).button_validate()
        return events

    def _post_summary(self, lines, charges):
        rental = lines[:1].rental_id
        items = Markup()
        for line in lines:
            items += Markup("<li>%s</li>") % self.env._(
                "%(product)s: %(good)s in good condition, %(damaged)s damaged, "
                "%(lost)s lost",
                product=line.rental_id.rented_product_id.display_name,
                good=line.rental_id._rental_format_qty(line.qty_good),
                damaged=line.rental_id._rental_format_qty(line.qty_damaged),
                lost=line.rental_id._rental_format_qty(line.qty_lost),
            )
        charge_items = Markup()
        for charge in charges:
            charge_items += Markup("<li>%s: %s</li>") % (
                charge.description,
                formatLang(self.env, charge.amount, currency_obj=charge.currency_id),
            )
        title = (
            self.env._(
                "Return recorded, moment %(moment)s:",
                moment=rental._rental_format_moment(self.moment),
            )
            if self.mode == "return"
            else self.env._(
                "Damage or loss recorded, moment %(moment)s:",
                moment=rental._rental_format_moment(self.moment),
            )
        )
        body = Markup("<p>%s</p><ul>%s</ul>") % (escape(title), items)
        if charges:
            body += Markup("<p>%s</p><ul>%s</ul>") % (
                self.env._("Charges created:"),
                charge_items,
            )
        else:
            body += Markup("<p>%s</p>") % self.env._("No charge created.")
        self.order_id.sudo().message_post(body=body)


class RentalReturnWizardLine(models.TransientModel):
    _name = "rental.return.wizard.line"
    _description = "Record return: item"

    wizard_id = fields.Many2one(
        "rental.return.wizard", required=True, ondelete="cascade"
    )
    rental_id = fields.Many2one("sale.rental", required=True, ondelete="cascade")
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    product_id = fields.Many2one(
        "product.product", related="rental_id.rented_product_id", string="Product"
    )
    qty_delivered = fields.Float(
        related="rental_id.qty_delivered_rental", string="Delivered"
    )
    qty_pending = fields.Float(related="rental_id.qty_pending", string="Pending")
    qty_returned_before = fields.Float(
        related="rental_id.qty_returned", string="Returned"
    )
    qty_good = fields.Float(string="Returned in good condition", digits="Product Unit")
    qty_damaged = fields.Float(string="Returned damaged", digits="Product Unit")
    qty_lost = fields.Float(string="Lost", digits="Product Unit")
    note = fields.Char()
    damage_amount = fields.Monetary()
    damage_reason = fields.Char()
    loss_default_amount = fields.Monetary(compute="_compute_loss_default_amount")
    loss_amount = fields.Monetary(
        compute="_compute_loss_amount", store=True, readonly=False
    )
    loss_reason = fields.Char()
    late_fee_estimate = fields.Monetary(
        string="Estimated late fee", compute="_compute_late_fee_estimate"
    )

    @api.depends("rental_id", "qty_lost", "wizard_id.moment")
    def _compute_loss_default_amount(self):
        for line in self:
            rental = line.rental_id
            company = rental.company_id
            value = rental.rented_product_id.product_tmpl_id.with_company(
                company
            ).rental_replacement_value
            amount = value * line.qty_lost
            currency = line.currency_id or company.currency_id
            date = (line.wizard_id.moment or fields.Datetime.now()).date()
            # R8: from the company's currency to the order's, half up
            line.loss_default_amount = currency.round(
                company.currency_id._convert(amount, currency, company, date)
            )

    @api.depends("loss_default_amount")
    def _compute_loss_amount(self):
        for line in self:
            line.loss_amount = line.loss_default_amount

    @api.depends("rental_id", "qty_good", "qty_damaged", "qty_lost", "wizard_id.moment")
    def _compute_late_fee_estimate(self):
        for line in self:
            estimate = None
            if line.rental_id and line.wizard_id.moment:
                estimate = line.rental_id._rental_return_estimate_late_fee(
                    line.wizard_id.moment,
                    line.qty_good + line.qty_damaged + line.qty_lost,
                )
            line.late_fee_estimate = estimate or 0.0
