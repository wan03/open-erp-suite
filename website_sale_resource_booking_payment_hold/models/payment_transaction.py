# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import api, fields, models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    @api.model_create_multi
    def create(self, vals_list):
        transactions = super().create(vals_list)
        transactions._booking_hold_on_payment_start()
        return transactions

    def _set_pending(self, *, state_message=None, extra_allowed_states=()):
        transactions = super()._set_pending(
            state_message=state_message, extra_allowed_states=extra_allowed_states
        )
        transactions._booking_hold_while_pending()
        return transactions

    def _check_amount_and_confirm_order(self):
        """R109: tell staff when a payment confirms an order whose booking
        was released before the payment arrived."""
        released = {
            order: order._booking_hold_released_bookings()
            for order in self.sudo().sale_order_ids.filtered(
                lambda so: so.state in ("draft", "sent")
            )
        }
        confirmed = super()._check_amount_and_confirm_order()
        for order in confirmed.sudo():
            bookings = released.get(order)
            if bookings:
                order._booking_hold_notify_released(bookings)
        return confirmed

    def _booking_hold_bookings(self):
        """Bookings held by the shop orders of these transactions."""
        orders = (
            self.sudo()
            .filtered(lambda tx: tx.operation not in ("refund", "validation"))
            .sale_order_ids.filtered(
                lambda so: so.website_id and so.state in ("draft", "sent")
            )
        )
        return orders.order_line.resource_booking_ids.filtered("expiration")

    def _booking_hold_on_payment_start(self):
        """R106: each held booking is held for the product's booking timeout
        from now, unless it is already held longer."""
        now = fields.Datetime.now()
        for booking in self._booking_hold_bookings():
            timeout = booking.sale_order_line_id.product_id.resource_booking_timeout
            booking._booking_hold_until(now + timedelta(hours=timeout or 0))

    def _booking_hold_while_pending(self):
        """R107: while a payment is pending, its held bookings are held for
        the provider's hours from now, unless they are already held longer."""
        now = fields.Datetime.now()
        for transaction in self:
            hours = transaction.provider_id.booking_hold_hours
            if hours > 0:
                for booking in transaction._booking_hold_bookings():
                    booking._booking_hold_until(now + timedelta(hours=hours))
