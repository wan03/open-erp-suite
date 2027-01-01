# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json
import re

import psycopg2

from odoo import http
from odoo.http import request

from odoo.addons.payment.logging import get_payment_logger

from .. import const, utils

_logger = get_payment_logger(__name__, sensitive_keys=const.SENSITIVE_KEYS)

TRADE_NO_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")


class BinanceMerchantController(http.Controller):
    @http.route(
        const.RETURN_ROUTE,
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
        save_session=True,
    )
    def binance_merchant_return(self, ref=None, **kwargs):
        """R40: the customer comes back from Binance. The return carries no
        status: a pending transaction is queried, whatever else the URL says.
        Unknown references get the same answer as known ones."""
        if isinstance(ref, str) and TRADE_NO_RE.match(ref):
            tx_sudo = (
                request.env["payment.transaction"].sudo()._binance_find_by_trade_no(ref)
            )
            if tx_sudo and tx_sudo._binance_should_query_on_return():
                tx_sudo._binance_query()
        return request.redirect("/payment/status")

    @http.route(
        f"{const.PAY_ROUTE}/<string:trade_no>",
        type="http",
        auth="public",
        methods=["GET"],
        website=True,
        sitemap=False,
    )
    def binance_merchant_pay(self, trade_no, access_token=None, **kwargs):
        """R80, R81: our own payment page. Without the transaction's token the
        answer is a plain 404 that says nothing about the order."""
        tx_sudo = (
            request.env["payment.transaction"]
            .sudo()
            ._binance_find_for_page(trade_no, access_token)
        )
        if not tx_sudo:
            raise request.not_found()
        if tx_sudo.state != "pending":
            return request.redirect("/payment/status")
        return request.render(
            "payment_binance_merchant.pay_page", tx_sudo._binance_pay_page_values()
        )

    @http.route(
        f"{const.STATE_ROUTE}/<string:trade_no>",
        type="http",
        auth="public",
        methods=["GET"],
        sitemap=False,
        readonly=True,
    )
    def binance_merchant_state(self, trade_no, access_token=None, **kwargs):
        """R80: the payment page polls this; it answers only the state."""
        tx_sudo = (
            request.env["payment.transaction"]
            .sudo()
            ._binance_find_for_page(trade_no, access_token)
        )
        if not tx_sudo:
            raise request.not_found()
        return request.make_response(
            json.dumps({"state": tx_sudo.state}),
            headers=[
                ("Content-Type", "application/json"),
                ("Cache-Control", "no-store"),
            ],
        )

    @http.route(
        const.WEBHOOK_ROUTE,
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def binance_merchant_webhook(self):
        """R50-R57: check the signature over the raw body before reading it."""
        raw_body = request.httprequest.get_data(cache=True)
        headers = request.httprequest.headers
        reason = self._binance_signature_problem(raw_body, headers)
        if reason:
            _logger.warning("Binance webhook rejected: %s", reason)
            return self._binance_answer("FAIL", reason)
        try:
            payload = utils.loads(raw_body)
        except (ValueError, UnicodeDecodeError):
            return self._binance_answer("FAIL", "The body is not JSON.")
        if not isinstance(payload, dict):
            return self._binance_answer("FAIL", "The body is not a JSON object.")
        try:
            with request.env.cr.savepoint():
                request.env["payment.transaction"].sudo()._binance_handle_notification(
                    payload
                )
        except (ValueError, UnicodeDecodeError):
            return self._binance_answer("FAIL", "The data member is not JSON.")
        except psycopg2.OperationalError:
            _logger.warning("Binance webhook hit a temporary database error.")
            return self._binance_answer("FAIL", "Temporary error, try again.")
        return self._binance_answer("SUCCESS")

    @staticmethod
    def _binance_signature_problem(raw_body, headers):
        """R51, R52: return why the signature is not acceptable, or None."""
        provider_model = request.env["payment.provider"].sudo()
        timestamp = headers.get("BinancePay-Timestamp")
        nonce = headers.get("BinancePay-Nonce")
        if not timestamp or not nonce:
            return "Missing timestamp or nonce."
        new_signature = headers.get("BinancePay-Signature-New")
        new_serial = headers.get("BinancePay-Certificate-SN-New")
        if new_signature or new_serial:
            if not (new_signature and new_serial):
                return "Incomplete signature headers."
            public_key = provider_model._binance_find_public_key(new_serial, "new")
            signature = new_signature
        else:
            if provider_model._binance_new_certificates_on():
                return "The new signature is required."
            old_signature = headers.get("BinancePay-Signature")
            old_serial = headers.get("BinancePay-Certificate-SN")
            if not (old_signature and old_serial):
                return "Missing signature."
            public_key = provider_model._binance_find_public_key(old_serial, "old")
            signature = old_signature
        if not public_key:
            return "Unknown certificate serial."
        if not utils.verify_webhook_signature(
            public_key, timestamp, nonce, raw_body, signature
        ):
            return "Invalid signature."
        return None

    @staticmethod
    def _binance_answer(code, message=None):
        """R55: always HTTP 200 with a JSON body."""
        body = json.dumps(
            {"returnCode": code, "returnMessage": message}, separators=(",", ":")
        )
        return request.make_response(
            body, headers=[("Content-Type", "application/json")]
        )
