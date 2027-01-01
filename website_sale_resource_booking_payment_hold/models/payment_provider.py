# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

# R105: BTCPay's default monitoring window, in hours. The code is compared as
# text, so that this module needs no BTCPay module.
BTCPAY_CODE = "btcpayserver"
BTCPAY_HOLD_HOURS = 24


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    booking_hold_hours = fields.Integer(
        string="Hold shop bookings while the payment is confirmed (hours)",
        default=0,
        help="When a payment for a shop order with bookings becomes pending, "
        "its bookings stay held for this many hours from that moment. "
        "0 keeps the usual hold of the bookable product.",
    )

    @api.model
    def _get_default_booking_hold_hours(self, code):
        """R105: the hold of a new provider with code `code`."""
        return BTCPAY_HOLD_HOURS if code == BTCPAY_CODE else 0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "booking_hold_hours" not in vals:
                vals["booking_hold_hours"] = self._get_default_booking_hold_hours(
                    vals.get("code") or self.env.context.get("default_code")
                )
        return super().create(vals_list)

    @api.model
    def _booking_hold_set_defaults(self):
        """R105, on install: existing providers get the hold of their code."""
        providers = self.with_context(active_test=False).search(
            [("code", "=", BTCPAY_CODE)]
        )
        providers.write({"booking_hold_hours": BTCPAY_HOLD_HOURS})
