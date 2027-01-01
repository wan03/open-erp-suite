# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""The read-only calls M6 makes to the store's BTCPay Server (spec R49, R87),
all through one method that opens connections (R5, R89)."""

import re
from urllib.parse import quote

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import config

API_PREFIX = "/api/v1"
# The call can run while the customer's payment page waits for the
# post-processing of the payment (Community's status poll): a server that
# does not answer must not hold it long. The receipt then waits (R39).
TIMEOUT = 10
PAGE_SIZE = 100
_SEGMENT = r"[A-Za-z0-9_\-]+"
# R49, R87: the only calls M6 makes, all GET (our design: nothing else can
# leave the module, whatever key the provider holds)
READ_PATHS = [
    re.compile(rf"^/stores/{_SEGMENT}/invoices$"),
    re.compile(rf"^/stores/{_SEGMENT}/invoices/{_SEGMENT}$"),
    re.compile(rf"^/stores/{_SEGMENT}/invoices/{_SEGMENT}/payment-methods$"),
    re.compile(rf"^/stores/{_SEGMENT}/payment-methods/BTC-CHAIN/wallet$"),
    re.compile(rf"^/stores/{_SEGMENT}/payment-methods/BTC-CHAIN/wallet/transactions$"),
]


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    btcpay_crypto_api_key = fields.Char(
        string="Read-only API key",
        copy=False,
        groups="base.group_system",
        help="Key of the BTCPay store used to read invoices, payments and the "
        "on-chain wallet for the crypto sub-ledger. Reading needs only the "
        "permissions btcpay.store.canviewinvoices and btcpay.store.canviewwallet: "
        "use a key without any other permission. When empty, the provider's API "
        "key is used.",
    )

    # ------------------------------------------------------------------
    # messages (R4)
    @api.model
    def _crypto_btcpay_message_blocked(self):
        return self.env._("Network call blocked during tests")

    @api.model
    def _crypto_btcpay_message_unreachable(self, detail):
        return self.env._("BTCPay Server did not answer (%s).", detail)

    @api.model
    def _crypto_btcpay_message_path(self, call):
        return self.env._("Path not allowed by design: %s", call)

    @api.model
    def _crypto_btcpay_message_status(self, status, path):
        return self.env._(
            "BTCPay Server answered with status %(status)s to the request %(path)s.",
            status=status,
            path=path,
        )

    @api.model
    def _crypto_btcpay_message_answer(self, path):
        return self.env._("BTCPay Server's answer to %s cannot be read.", path)

    @api.model
    def _crypto_btcpay_message_setup(self, provider):
        return self.env._(
            "The provider %s has no BTCPay Server address, store or key.", provider
        )

    # ------------------------------------------------------------------
    # the one method that opens a connection (R5, R89)
    def _crypto_http_request(self, method, url, headers=None, params=None, body=None):
        """Send one HTTP request for a crypto module and return ``(HTTP
        status, parsed JSON body or None)``. Each provider's glue answers for
        its own providers. Tests replace this method with a fake server; while
        tests run, the real one refuses (R89)."""
        self.ensure_one()
        if self.code != "btcpayserver":
            parent = getattr(super(), "_crypto_http_request", None)
            if parent is None:
                raise UserError(
                    self.env._("The provider %s has no crypto source.", self.name)
                )
            return parent(method, url, headers=headers, params=params, body=body)
        if config["test_enable"]:
            raise UserError(self._crypto_btcpay_message_blocked())
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                params=params,
                json=body,
                timeout=TIMEOUT,
            )
        except requests.exceptions.RequestException as error:
            raise UserError(
                self._crypto_btcpay_message_unreachable(type(error).__name__)
            ) from error
        try:
            content = response.json() if response.content else None
        except ValueError:
            content = None
        return response.status_code, content

    # ------------------------------------------------------------------
    # the Greenfield API calls (R49, R87)
    def _crypto_btcpay_store_path(self, suffix):
        self.ensure_one()
        return f"/stores/{quote(self.sudo().btcpay_store_id or '', safe='')}{suffix}"

    def _crypto_btcpay_call(self, path, params=None, method="GET"):
        """One read-only call of the Greenfield API on the provider's
        server, with the read-only key (or the provider's); returns the
        parsed body. Raises ``UserError`` with the reason."""
        self.ensure_one()
        if method != "GET" or not any(pattern.match(path) for pattern in READ_PATHS):
            raise UserError(self._crypto_btcpay_message_path(f"{method} {path}"))
        provider = self.sudo()
        key = provider.btcpay_crypto_api_key or provider.btcpay_api_key
        if not (provider.btcpay_location and provider.btcpay_store_id and key):
            raise UserError(self._crypto_btcpay_message_setup(provider.name))
        url = f"{provider.btcpay_location.rstrip('/')}{API_PREFIX}{path}"
        status, content = provider._crypto_http_request(
            "GET",
            url,
            headers={"Authorization": f"token {key}", "Accept": "application/json"},
            params=params,
        )
        if not status or status >= 300:
            raise UserError(self._crypto_btcpay_message_status(status, path))
        if content is None:
            raise UserError(self._crypto_btcpay_message_answer(path))
        return content

    def _crypto_btcpay_invoice(self, invoice_id):
        invoice = self._crypto_btcpay_call(
            self._crypto_btcpay_store_path(f"/invoices/{invoice_id}")
        )
        if not isinstance(invoice, dict):
            raise UserError(self._crypto_btcpay_message_answer(invoice_id))
        return invoice

    def _crypto_btcpay_payment_methods(self, invoice_id):
        """R49: the payment methods of an invoice, with the payments that
        count for it."""
        path = self._crypto_btcpay_store_path(f"/invoices/{invoice_id}/payment-methods")
        methods = self._crypto_btcpay_call(
            path, params={"onlyAccountedPayments": "true"}
        )
        if not isinstance(methods, list):
            raise UserError(self._crypto_btcpay_message_answer(path))
        return [method for method in methods if isinstance(method, dict)]

    def _crypto_btcpay_invoices(self, start, end):
        """R87: the settled invoices created between two Unix times, read in
        pages of 100."""
        path = self._crypto_btcpay_store_path("/invoices")
        skip = 0
        invoices = []
        while True:
            page = self._crypto_btcpay_call(
                path,
                params={
                    "startDate": str(start),
                    "endDate": str(end),
                    "status": "Settled",
                    "skip": str(skip),
                    "take": str(PAGE_SIZE),
                },
            )
            if not isinstance(page, list):
                raise UserError(self._crypto_btcpay_message_answer(path))
            invoices += [invoice for invoice in page if isinstance(invoice, dict)]
            if len(page) < PAGE_SIZE:
                return invoices
            skip += PAGE_SIZE

    def _crypto_btcpay_wallet_transactions(self):
        """R87: the confirmed transactions of the store's on-chain wallet."""
        path = self._crypto_btcpay_store_path(
            "/payment-methods/BTC-CHAIN/wallet/transactions"
        )
        transactions = self._crypto_btcpay_call(
            path, params={"statusFilter": "Confirmed"}
        )
        if not isinstance(transactions, list):
            raise UserError(self._crypto_btcpay_message_answer(path))
        return [tx for tx in transactions if isinstance(tx, dict)]

    def _crypto_btcpay_wallet_balance(self):
        """R87: the confirmed balance of the store's on-chain wallet."""
        path = self._crypto_btcpay_store_path("/payment-methods/BTC-CHAIN/wallet")
        wallet = self._crypto_btcpay_call(path)
        if not isinstance(wallet, dict):
            raise UserError(self._crypto_btcpay_message_answer(path))
        return wallet.get("confirmedBalance")
