# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

import json

from odoo import http
from odoo.http import request

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_btcpayserver.controllers.main import BTCPayController

_logger = get_payment_logger(
    __name__,
    sensitive_keys=[
        "apiKey",
        "secret",
        "btcpay_api_key",
        "btcpay_webhook_secret",
        "Authorization",
    ],
)

MAX_WEBHOOK_BODY = 64 * 1024  # R61


class BTCPayCoinsController(BTCPayController):
    @http.route()
    def checkout(self, reference=None, access_token=None, **data):
        """R9, R70: refuse a stale checkout, or a coin no longer offered,
        before any call to BTCPay."""
        tx_sudo = self._find_transaction(reference)
        if (
            tx_sudo
            and tx_sudo.state == "draft"
            and payment_utils.check_access_token(
                access_token, "btcpay_checkout", tx_sudo.id, tx_sudo.reference
            )
        ):
            refusal = tx_sudo._btcpay_checkout_refusal()
            if refusal:
                self._lock_transaction(tx_sudo)
                customer_tx = tx_sudo._btcpay_customer_env()
                customer_tx._set_error(customer_tx._btcpay_refusal_message(refusal))
                _logger.info(
                    "BTCPay: refused the checkout of transaction %s (%s)",
                    tx_sudo.reference,
                    refusal,
                )
                return request.render(
                    "payment_btcpay_coins.checkout_refused",
                    {"message": tx_sudo._btcpay_refusal_message(refusal)},
                    status=409,
                )
        return super().checkout(reference=reference, access_token=access_token, **data)

    @http.route()
    def btcpay_webhook(self, **post):
        """R61: size limit. R62: duplicate deliveries are answered without
        processing; a delivery is logged in the same database transaction as
        its processing."""
        httprequest = request.httprequest
        if (httprequest.content_length or 0) > MAX_WEBHOOK_BODY:
            return request.make_response("payload too large", status=413)
        raw_body = httprequest.get_data()
        if len(raw_body) > MAX_WEBHOOK_BODY:
            return request.make_response("payload too large", status=413)
        try:
            data = json.loads(raw_body)
        except (json.JSONDecodeError, TypeError, UnicodeDecodeError):
            data = None
        if not isinstance(data, dict):
            return super().btcpay_webhook(**post)
        provider = self._find_webhook_provider(
            data.get("storeId"), raw_body, httprequest.headers.get("BTCPay-Sig")
        )
        delivery_id = data.get("deliveryId")
        original_id = data.get("originalDeliveryId") or delivery_id
        if not provider or not isinstance(original_id, str) or not original_id:
            return super().btcpay_webhook(**post)
        Delivery = request.env["payment.btcpay.delivery"].sudo()
        logged = Delivery.search(
            [
                ("provider_id", "=", provider.id),
                ("original_delivery_id", "=", original_id),
                ("result", "=", "processed"),
            ],
            limit=1,
        )
        if logged:
            _logger.info("BTCPay: delivery %s was already processed", original_id)
            logged.delivery_id = delivery_id
            return ""
        event_type = str(data.get("type") or "")[:64]
        delivery = (
            provider.id,
            original_id,
            delivery_id if isinstance(delivery_id, str) else False,
            event_type,
            str(data.get("invoiceId") or "")[:64] or False,
        )
        # A delivery of an invoice is logged by the transaction it updates,
        # once processed: one the base refuses (answered 200, as BTCPay must
        # not retry it) stays unlogged, so that it is processed when BTCPay
        # delivers it again (#295).
        for_transaction = bool(data.get("invoiceId")) and not event_type.startswith(
            "Payout"
        )
        request.update_context(btcpay_delivery=delivery)
        response = super().btcpay_webhook(**post)
        status = getattr(response, "status_code", 200)
        if 200 <= status < 300 and not for_transaction:
            Delivery._btcpay_log(delivery)
        return response
