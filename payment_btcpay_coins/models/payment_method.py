# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

GENERIC_CODE = "btcpayserver"


class PaymentMethod(models.Model):
    _inherit = "payment.method"

    is_btcpay_coin = fields.Boolean(string="BTCPay coin", readonly=True)
    btcpay_method_codes = fields.Char(
        string="BTCPay method ids",
        readonly=True,
        help="Comma-separated ids of the ways of paying in BTCPay (R1).",
    )
    btcpay_crypto_code = fields.Char(string="Crypto code for rates", readonly=True)
    btcpay_network = fields.Char(string="Network", readonly=True)
    btcpay_refund_route = fields.Selection(
        selection=[
            ("btcpay", "BTCPay (the customer claims with a link)"),
            ("manual", "By hand from the business's wallet"),
        ],
        string="Refund route",
        readonly=True,
    )
    btcpay_address_rule = fields.Selection(
        selection=[
            ("monero", "Monero"),
            ("tron", "Tron"),
            ("evm", "Ethereum-compatible"),
            ("liquid", "Liquid"),
        ],
        string="Address rule",
        readonly=True,
    )
    btcpay_wait_kind = fields.Selection(
        selection=[
            ("bitcoin", "Bitcoin"),
            ("lightning", "Lightning"),
            ("usdt", "USDT"),
            ("monero", "Monero"),
        ],
        string="Confirmation speed",
        readonly=True,
    )
    btcpay_at_counter = fields.Boolean(
        string="Offered at the counter by default",
        readonly=True,
        help="New availability rows of this coin include the point of sale and "
        "self-order places (R12).",
    )

    # === HELPERS === #

    def _btcpay_method_code_list(self):
        self.ensure_one()
        return [
            c.strip() for c in (self.btcpay_method_codes or "").split(",") if c.strip()
        ]

    def _btcpay_is_generic(self):
        self.ensure_one()
        return self.code == GENERIC_CODE

    @api.model
    def _btcpay_coin_of_method_code(self, method_code):
        """The coin whose BTCPay method ids include ``method_code``."""
        coins = self.with_context(active_test=False).search(
            [("is_btcpay_coin", "=", True)]
        )
        return coins.filtered(lambda c: method_code in c._btcpay_method_code_list())[:1]

    def _btcpay_wait_text(self):
        """How long a payment with this coin usually takes, for R41."""
        self.ensure_one()
        if self.btcpay_wait_kind == "bitcoin":
            return self.env._("up to an hour")
        if self.btcpay_wait_kind == "monero":
            return self.env._("up to 20 minutes")
        return self.env._("a few minutes")

    def _btcpay_coin_line(self, provider, currency=None):
        """The line shown under the coin on the payment form (R10)."""
        self.ensure_one()
        minutes = provider.btcpay_payment_window
        if self._btcpay_is_generic():
            coins = provider._btcpay_offered_coins(
                self.env.context.get("btcpay_place") or "link",
                currency,
                self.env.context.get("btcpay_amount"),
            ).filtered("is_btcpay_coin")
            return self.env._(
                "Accepted coins: %(coins)s.", coins=", ".join(coins.mapped("name"))
            )
        if not self.is_btcpay_coin:
            return ""
        if self.btcpay_wait_kind == "bitcoin":
            return self.env._(
                "Confirmed on the Bitcoin network (usually between 10 and 60 minutes). "
                "The rate is held for %(minutes)s minutes.",
                minutes=minutes,
            )
        if self.btcpay_wait_kind == "lightning":
            return self.env._(
                "Instant payment with a Lightning wallet. The rate is held for "
                "%(minutes)s minutes.",
                minutes=minutes,
            )
        if self.btcpay_wait_kind == "monero":
            return self.env._(
                "Confirmed on the Monero network (usually between 2 and 20 minutes). "
                "The rate is held for %(minutes)s minutes.",
                minutes=minutes,
            )
        return self.env._(
            "USDT on the %(network)s network. Send only from that network. Confirmed "
            "in a few minutes. The rate is held for %(minutes)s minutes.",
            network=self.btcpay_network,
            minutes=minutes,
        )

    # === CONSTRAINTS AND CRUD === #

    @api.constrains("provider_ids")
    def _check_btcpay_providers_only_coins(self):
        """R2, from the method's side."""
        for method in self:
            if method.is_btcpay_coin or method.code == GENERIC_CODE:
                continue
            if any(p.code == "btcpayserver" for p in method.provider_ids):
                raise ValidationError(
                    self.env._("This provider only accepts BTCPay coins.")
                )

    def write(self, vals):
        providers_before = self.provider_ids if "provider_ids" in vals else None
        res = super().write(vals)
        if providers_before is not None:
            (providers_before | self.provider_ids).filtered(
                lambda p: p.code == "btcpayserver"
            )._btcpay_sync_availability()
        return res

    # === PAYMENT FORM === #

    @api.model
    def _get_compatible_payment_methods(
        self,
        provider_ids,
        partner_id,
        currency_id=None,
        force_tokenization=False,
        is_express_checkout=False,
        report=None,
        **kwargs,
    ):
        """R4-R6, R11, R20: drop the coins that no BTCPay provider of the page
        offers at the page's place."""
        methods = super()._get_compatible_payment_methods(
            provider_ids,
            partner_id,
            currency_id=currency_id,
            force_tokenization=force_tokenization,
            is_express_checkout=is_express_checkout,
            report=report,
            **kwargs,
        )
        if force_tokenization or is_express_checkout:
            return methods
        crypto = methods.filtered(lambda m: m.is_btcpay_coin or m.code == GENERIC_CODE)
        if not crypto:
            return methods
        providers = (
            self.env["payment.provider"]
            .browse(provider_ids)
            .filtered(lambda p: p.code == "btcpayserver")
        )
        currency = self.env["res.currency"].browse(currency_id) if currency_id else None
        place = self.env["payment.transaction"]._btcpay_place_from_page(kwargs)
        amount = self.env.context.get("btcpay_amount")
        offered = self.browse()
        for provider in providers:
            offered |= provider._btcpay_offered_coins(place, currency, amount)
        return methods - (crypto - offered)
