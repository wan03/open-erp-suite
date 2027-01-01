# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models

from .payment_transaction import COUNTER_PLACES


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    btcpay_counter_warning = fields.Text(
        string="Slow coins at the counter",
        compute="_compute_btcpay_counter_warning",
    )

    @api.depends(
        "btcpay_availability_ids.active",
        "btcpay_availability_ids.place_ids",
        "btcpay_availability_ids.payment_method_id",
    )
    @api.depends_context("lang")
    def _compute_btcpay_counter_warning(self):
        """R116: a coin that is slow to confirm (not offered at the counter by
        default, R12) but that an administrator put at the counter. A
        warning, not a block."""
        for provider in self:
            rows = provider.btcpay_availability_ids.filtered(
                lambda r: r.active
                and not r.payment_method_id.btcpay_at_counter
                and set(r.place_ids.mapped("code")) & set(COUNTER_PLACES)
            )
            provider.btcpay_counter_warning = (
                "\n".join(
                    self.env._(
                        "%(coin)s can take more than 10 minutes to confirm; it is "
                        "not fit for taking payments at the counter.",
                        coin=row.payment_method_id.with_context(
                            lang=self.env.lang
                        ).name,
                    )
                    for row in rows
                )
                or False
            )
