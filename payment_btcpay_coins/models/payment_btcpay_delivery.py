# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from datetime import timedelta

from odoo import api, fields, models

KEEP_DAYS = 90


class PaymentBtcpayDelivery(models.Model):
    """Webhook deliveries already processed, to answer duplicates (R62)."""

    _name = "payment.btcpay.delivery"
    _description = "BTCPay webhook delivery"
    _order = "received_at desc, id desc"

    provider_id = fields.Many2one(
        "payment.provider",
        required=True,
        ondelete="cascade",
        index=True,
    )
    original_delivery_id = fields.Char(
        string="Original delivery", required=True, index=True
    )
    delivery_id = fields.Char(string="Last delivery")
    event_type = fields.Char(string="Event")
    btcpay_invoice_id = fields.Char(string="BTCPay invoice")
    received_at = fields.Datetime(
        string="Received on", required=True, default=fields.Datetime.now
    )
    result = fields.Selection(
        selection=[("processed", "Processed")], required=True, default="processed"
    )

    _provider_delivery_unique = models.Constraint(
        "UNIQUE(provider_id, original_delivery_id)",
        "A delivery is logged once per provider.",
    )

    @api.model
    def _btcpay_log(self, delivery):
        """Log a processed delivery.

        :param tuple delivery: as the webhook route puts it in the context:
            provider id, original delivery id, delivery id, event type and
            BTCPay invoice id.
        """
        provider_id, original_id, delivery_id, event_type, invoice_id = delivery
        return self.sudo().create(
            {
                "provider_id": provider_id,
                "original_delivery_id": original_id,
                "delivery_id": delivery_id,
                "event_type": event_type,
                "btcpay_invoice_id": invoice_id,
                "result": "processed",
            }
        )

    @api.model
    def _cron_cleanup(self):
        limit = fields.Datetime.now() - timedelta(days=KEEP_DAYS)
        self.sudo().search([("received_at", "<", limit)]).unlink()
