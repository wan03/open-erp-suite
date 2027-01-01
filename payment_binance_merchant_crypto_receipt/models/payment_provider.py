# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The order query M7 makes to Binance Pay (spec R51, R88), through one
method that opens connections (R5, R89)."""

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import config

from odoo.addons.payment_binance_merchant import const, utils


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    # ------------------------------------------------------------------
    # messages (R4)
    @api.model
    def _crypto_binance_message_blocked(self):
        return self.env._("Network call blocked during tests")

    @api.model
    def _crypto_binance_message_answer(self, prepay_id):
        return self.env._("Binance Pay did not return the data of order %s.", prepay_id)

    @api.model
    def _crypto_binance_message_path(self, call):
        return self.env._("Path not allowed by design: %s", call)

    # ------------------------------------------------------------------
    # the one method that opens a connection (R5, R89)
    def _crypto_http_request(self, method, url, headers=None, params=None, body=None):
        """Send one request for a crypto module. For a Binance Pay provider,
        ``url`` is the API path and ``body`` the payload of a signed call of
        the provider module; the answer is the provider module's
        ``BinanceAnswer``. Tests replace this method with a fake server;
        while tests run, the real one refuses (R89)."""
        self.ensure_one()
        if self.code != const.PROVIDER_CODE:
            parent = getattr(super(), "_crypto_http_request", None)
            if parent is None:
                raise UserError(
                    self.env._("The provider %s has no crypto source.", self.name)
                )
            return parent(method, url, headers=headers, params=params, body=body)
        if method != "POST" or url != const.ENDPOINT_QUERY_ORDER:
            # our design: M7 only reads orders
            raise UserError(self._crypto_binance_message_path(f"{method} {url}"))
        if config["test_enable"]:
            raise UserError(self._crypto_binance_message_blocked())
        try:
            return self._binance_post(
                url, body or {}, reference=(body or {}).get("prepayId")
            )
        except utils.BinanceUnreachable as error:
            raise UserError(self._binance_unreachable_message()) from error

    def _crypto_binance_order(self, prepay_id):
        """R51: the ``data`` of Binance Pay's order query v2 for an order.
        Raises ``UserError`` with the reason when Binance Pay does not answer
        or refuses."""
        self.ensure_one()
        provider = self.sudo()
        answer = provider._crypto_http_request(
            "POST", const.ENDPOINT_QUERY_ORDER, body={"prepayId": prepay_id}
        )
        if not answer.ok:
            raise UserError(provider._binance_error_message(answer))
        data = answer.data
        if not isinstance(data, dict) or not data:
            raise UserError(self._crypto_binance_message_answer(prepay_id))
        return data
