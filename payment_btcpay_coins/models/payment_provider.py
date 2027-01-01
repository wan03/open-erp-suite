# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from datetime import timedelta
from urllib.parse import quote

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    GreenfieldError,
)

from .payment_method import GENERIC_CODE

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

SNAPSHOT_MAX_AGE = timedelta(hours=2)
RATE_TTL = timedelta(minutes=10)
RATE_FALLBACK = timedelta(hours=24)
AUDITED_FIELDS = (
    "btcpay_location",
    "btcpay_api_key",
    "btcpay_store_id",
    "btcpay_webhook_id",
    "btcpay_webhook_secret",
    "payment_method_ids",
    "btcpay_payment_window",
    "btcpay_monitoring_hours",
    "btcpay_speed_policy",
    "btcpay_late_payment",
    "btcpay_send_buyer_data",
    "state",
    "btcpay_review_user_id",
)
CREDENTIAL_FIELDS = {"btcpay_location", "btcpay_api_key", "btcpay_store_id"}


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    # === R21-R25 === #
    btcpay_payment_window = fields.Integer(string="Time to pay (minutes)", default=15)
    btcpay_monitoring_hours = fields.Integer(
        string="Watch for late payments for (hours)", default=24
    )
    btcpay_speed_policy = fields.Selection(
        selection=[
            ("MediumSpeed", "Normal"),
            ("LowMediumSpeed", "Safer"),
            ("LowSpeed", "Safest"),
        ],
        string="Required confirmations",
        default="MediumSpeed",
    )
    btcpay_speed_summary = fields.Char(
        string="What each coin waits for", compute="_compute_btcpay_speed_summary"
    )
    btcpay_late_payment = fields.Selection(
        selection=[
            ("review", "Review them before accepting them"),
            (
                "credit",
                "Accept them automatically (the business bears the change of rate)",
            ),
        ],
        string="Full payments that arrive late",
        default="review",
    )
    btcpay_send_buyer_data = fields.Boolean(
        string="Send the customer's name and email to BTCPay"
    )
    btcpay_review_user_id = fields.Many2one(
        "res.users",
        string="Review responsible",
        help="Gets a to-do for every crypto payment that needs a decision.",
    )

    # === R4: store snapshot === #
    btcpay_store_method_codes = fields.Char(
        string="Methods enabled in the BTCPay store", readonly=True, copy=False
    )
    btcpay_store_methods_read_at = fields.Datetime(
        string="Store methods read on", readonly=True, copy=False
    )
    btcpay_snapshot_warning = fields.Char(
        string="Store coins warning", compute="_compute_btcpay_snapshot_warning"
    )
    btcpay_rate_warning = fields.Char(
        string="Rates warning", compute="_compute_btcpay_rate_warning"
    )

    # === R66 === #
    btcpay_api_key_hint = fields.Char(
        string="API key hint",
        compute="_compute_btcpay_hints",
        groups="base.group_system",
    )
    btcpay_webhook_secret_hint = fields.Char(
        string="Webhook secret hint",
        compute="_compute_btcpay_hints",
        groups="base.group_system",
    )

    btcpay_availability_ids = fields.One2many(
        "payment.btcpay.coin.availability", "provider_id", string="Coins"
    )
    btcpay_audit_ids = fields.One2many(
        "payment.btcpay.audit", "provider_id", string="Change log"
    )

    # === COMPUTE === #

    @api.depends("btcpay_speed_policy")
    def _compute_btcpay_speed_summary(self):
        texts = {
            "MediumSpeed": self.env._(
                "Bitcoin: 1 confirmation · USDT: 6 blocks · USDT (Liquid): 1 "
                "confirmation · Monero: according to the store setting in BTCPay · "
                "Lightning: instant"
            ),
            "LowMediumSpeed": self.env._(
                "Bitcoin: 2 confirmations · USDT: 12 blocks · USDT (Liquid): 2 "
                "confirmations · Monero: according to the store setting in BTCPay · "
                "Lightning: instant"
            ),
            "LowSpeed": self.env._(
                "Bitcoin: 6 confirmations · USDT: 20 blocks · USDT (Liquid): 6 "
                "confirmations · Monero: according to the store setting in BTCPay · "
                "Lightning: instant"
            ),
        }
        for provider in self:
            provider.btcpay_speed_summary = texts.get(provider.btcpay_speed_policy, "")

    @api.depends("btcpay_store_methods_read_at")
    @api.depends_context("tz")
    def _compute_btcpay_snapshot_warning(self):
        tz = pytz.timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")
        for provider in self:
            if provider.code != "btcpayserver" or provider._btcpay_snapshot_fresh():
                provider.btcpay_snapshot_warning = False
            elif not provider.btcpay_store_methods_read_at:
                provider.btcpay_snapshot_warning = self.env._(
                    "The list of coins enabled in BTCPay has not been read yet."
                )
            else:
                local = pytz.utc.localize(
                    provider.btcpay_store_methods_read_at
                ).astimezone(tz)
                provider.btcpay_snapshot_warning = self.env._(
                    "The list of coins enabled in BTCPay has not been updated since "
                    "%(date)s.",
                    date=local.strftime("%d/%m/%Y %H:%M"),
                )

    def _compute_btcpay_rate_warning(self):
        Cache = self.env["payment.btcpay.rate.cache"].sudo()
        for provider in self:
            pairs = Cache.search(
                [("provider_id", "=", provider.id), ("error", "!=", False)]
            ).mapped("pair")
            provider.btcpay_rate_warning = (
                " ".join(
                    self.env._(
                        "BTCPay has no exchange rate for %(pair)s. Check the store's "
                        "rate rules in BTCPay.",
                        pair=pair,
                    )
                    for pair in sorted(pairs)
                )
                or False
            )

    def _compute_btcpay_hints(self):
        for provider in self:
            provider.btcpay_api_key_hint = provider._btcpay_hint(
                provider.btcpay_api_key
            )
            provider.btcpay_webhook_secret_hint = provider._btcpay_hint(
                provider.btcpay_webhook_secret
            )

    def _btcpay_hint(self, secret):
        if not secret:
            return False
        return self.env._("Ends in …%(end)s", end=secret[-4:])

    # === CONSTRAINTS === #

    @api.constrains("btcpay_payment_window", "btcpay_monitoring_hours", "code")
    def _check_btcpay_windows(self):
        for provider in self.filtered(lambda p: p.code == "btcpayserver"):
            if not 5 <= provider.btcpay_payment_window <= 120:
                raise ValidationError(
                    self.env._("The time to pay must be between 5 and 120 minutes.")
                )
            if not 1 <= provider.btcpay_monitoring_hours <= 168:
                raise ValidationError(
                    self.env._(
                        "Late payments can be watched for between 1 and 168 hours."
                    )
                )

    @api.constrains("payment_method_ids", "code")
    def _check_btcpay_only_coins(self):
        """R2: a BTCPay provider takes coins and the base's generic method only."""
        for provider in self.filtered(lambda p: p.code == "btcpayserver"):
            methods = provider.with_context(active_test=False).payment_method_ids
            if methods.filtered(
                lambda m: not m.is_btcpay_coin and m.code != GENERIC_CODE
            ):
                raise ValidationError(
                    self.env._("This provider only accepts BTCPay coins.")
                )

    # === CRUD === #

    def _get_default_payment_method_codes(self):
        """R7: the two Bitcoin coins instead of the base's generic method."""
        self.ensure_one()
        if self.code != "btcpayserver":
            return super()._get_default_payment_method_codes()
        return {"btcpay_btc", "btcpay_btc_ln"}

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers.filtered(
            lambda p: p.code == "btcpayserver"
        )._btcpay_sync_availability()
        return providers

    def _btcpay_audit_value(self, fname):
        self.ensure_one()
        field = self._fields[fname]
        value = self.sudo().with_context(active_test=False)[fname]
        if field.type == "many2many":
            return ", ".join(value.mapped("name"))
        if field.type == "many2one":
            return value.display_name or ""
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, value or "")
        if field.type == "boolean":
            return self.env._("Yes") if value else self.env._("No")
        return "" if value is False else str(value)

    def write(self, vals):
        audited = [f for f in AUDITED_FIELDS if f in vals]
        btcpay = self.filtered(lambda p: p.code == "btcpayserver")
        before = {p.id: {f: p._btcpay_audit_value(f) for f in audited} for p in btcpay}
        res = super().write(vals)
        Audit = self.env["payment.btcpay.audit"].sudo()
        for provider in btcpay:
            for fname in audited:
                new = provider._btcpay_audit_value(fname)
                if new != before[provider.id][fname]:
                    Audit._log(
                        provider, self._name, fname, before[provider.id][fname], new
                    )
        btcpay = self.filtered(lambda p: p.code == "btcpayserver")
        if "payment_method_ids" in vals or "code" in vals:
            btcpay._btcpay_sync_availability()
        if vals.get("state") in ("test", "enabled"):
            # R57: the responsible defaults to the user who enables the provider.
            btcpay.filtered(
                lambda p: not p.btcpay_review_user_id
            ).btcpay_review_user_id = self.env.user
        if CREDENTIAL_FIELDS & set(vals):
            for provider in btcpay.filtered(lambda p: p._btcpay_credentials_complete()):
                provider._btcpay_try_refresh_store_methods()
        return res

    def _btcpay_sync_availability(self):
        """R3: one active row per linked coin; rows of unlinked coins archived."""
        Row = (
            self.env["payment.btcpay.coin.availability"]
            .sudo()
            .with_context(active_test=False)
        )
        for provider in self:
            coins = provider.with_context(
                active_test=False
            ).payment_method_ids.filtered("is_btcpay_coin")
            rows = Row.search([("provider_id", "=", provider.id)])
            for coin in coins:
                row = rows.filtered(lambda r, c=coin: r.payment_method_id == c)
                if not row:
                    Row.create(
                        {
                            "provider_id": provider.id,
                            "payment_method_id": coin.id,
                            "place_ids": [(6, 0, Row._btcpay_default_places(coin).ids)],
                        }
                    )
                elif not row.active:
                    row.active = True
            rows.filtered(
                lambda r, coins=coins: r.active and r.payment_method_id not in coins
            ).write({"active": False})

    # === R4: store snapshot === #

    def _btcpay_snapshot_codes(self):
        self.ensure_one()
        return {
            c.strip()
            for c in (self.btcpay_store_method_codes or "").split(",")
            if c.strip()
        }

    def _btcpay_snapshot_fresh(self):
        self.ensure_one()
        read_at = self.btcpay_store_methods_read_at
        return bool(read_at) and fields.Datetime.now() - read_at <= SNAPSHOT_MAX_AGE

    def _btcpay_refresh_store_methods(self):
        self.ensure_one()
        client = self._btcpay_client()
        answer = client._request(
            "GET", client._store_path("/payment-methods?onlyEnabled=true")
        )
        codes = [
            item["paymentMethodId"]
            for item in answer or []
            if isinstance(item, dict)
            and item.get("paymentMethodId")
            and item.get("enabled", True)
        ]
        self.sudo().with_context(btcpay_skip_webhook_sync=True).write(
            {
                "btcpay_store_method_codes": ",".join(codes),
                "btcpay_store_methods_read_at": fields.Datetime.now(),
            }
        )

    def _btcpay_try_refresh_store_methods(self):
        try:
            self._btcpay_refresh_store_methods()
        except GreenfieldError as error:
            _logger.warning(
                "BTCPay: could not read the methods of store %s: %s",
                self.btcpay_store_id,
                error,
            )

    @api.model
    def _cron_btcpay_refresh_store_methods(self):
        providers = self.sudo().search(
            [("code", "=", "btcpayserver"), ("state", "!=", "disabled")]
        )
        for provider in providers.filtered(lambda p: p._btcpay_credentials_complete()):
            provider._btcpay_try_refresh_store_methods()

    def action_btcpay_test_connection(self):
        """R4: the connection test also reads the store snapshot."""
        res = super().action_btcpay_test_connection()
        self._btcpay_try_refresh_store_methods()
        return res

    # === R5: rates === #

    def _btcpay_rate_info(self, crypto, currency_name):
        """BTCPay's answer for the pair, from the cache when recent enough.

        :return: ``{"rate": float, "error": str}``, or None when BTCPay never
                 answered (the coin is then offered, R5).
        """
        self.ensure_one()
        pair = f"{crypto}_{currency_name}"
        Cache = self.env["payment.btcpay.rate.cache"].sudo()
        row = Cache.search(
            [("provider_id", "=", self.id), ("pair", "=", pair)], limit=1
        )
        now = fields.Datetime.now()
        if row and row.read_at >= now - RATE_TTL:
            return {"rate": row.rate, "error": row.error}
        if not self._btcpay_credentials_complete():
            return None
        client = self._btcpay_client()
        try:
            answer = client._request(
                "GET", client._store_path(f"/rates?currencyPair={quote(pair)}")
            )
        except GreenfieldError as error:
            _logger.warning("BTCPay: could not read the rate %s: %s", pair, error)
            if row and row.read_at >= now - RATE_FALLBACK:
                return {"rate": row.rate, "error": row.error}
            return None
        item = next(
            (
                i
                for i in answer or []
                if isinstance(i, dict) and i.get("currencyPair") in (pair, None)
            ),
            {},
        )
        errors = [str(e) for e in item.get("errors") or []]
        try:
            rate = float(item.get("rate") or 0.0)
        except (TypeError, ValueError):
            rate = 0.0
        if not rate and not errors:
            errors = ["no rate"]
        values = {"rate": 0.0 if errors else rate, "error": "; ".join(errors) or False}
        if not getattr(self.env.cr, "readonly", False):
            values["read_at"] = now
            if row:
                row.write(values)
            else:
                Cache.create({"provider_id": self.id, "pair": pair, **values})
        return {"rate": values["rate"], "error": values["error"]}

    # === R4-R6, R11: which coins are offered === #

    def _btcpay_coin_is_offered(self, row, place_code, currency, amount):
        self.ensure_one()
        coin = row.payment_method_id
        if place_code not in row.place_ids.mapped("code"):
            return False
        if self._btcpay_snapshot_fresh() and not (
            set(coin._btcpay_method_code_list()) & self._btcpay_snapshot_codes()
        ):
            return False
        if currency and coin.btcpay_crypto_code:
            info = self._btcpay_rate_info(coin.btcpay_crypto_code, currency.name)
            if info is not None and (info["error"] or not info["rate"]):
                return False
        if amount is not None and (row.minimum_amount or row.maximum_amount):
            company = self.company_id
            amount_company = (currency or company.currency_id)._convert(
                amount, company.currency_id, company, fields.Date.context_today(self)
            )
            cmp = company.currency_id.compare_amounts
            if row.minimum_amount and cmp(amount_company, row.minimum_amount) < 0:
                return False
            if row.maximum_amount and cmp(amount_company, row.maximum_amount) > 0:
                return False
        return True

    def _btcpay_offered_coins(self, place_code, currency=None, amount=None):
        """The coins (and the generic method, R7) this provider offers for a
        payment at ``place_code`` in ``currency`` for ``amount``."""
        self.ensure_one()
        provider = self.sudo()
        methods = provider.payment_method_ids
        coins = self.env["payment.method"]
        rows = provider.btcpay_availability_ids.filtered(
            lambda r: r.active and r.payment_method_id in methods
        ).sorted(lambda r: (r.sequence, r.payment_method_id.sequence, r.id))
        for row in rows:
            if provider._btcpay_coin_is_offered(row, place_code, currency, amount):
                coins |= row.payment_method_id
        generic = methods.filtered(lambda m: m.code == GENERIC_CODE)
        if generic and coins:
            coins |= generic
        return coins

    def _btcpay_method_codes_for(self, coin, place_code, currency=None, amount=None):
        """R8: the BTCPay method ids to send for ``coin``."""
        self.ensure_one()
        if coin.code == GENERIC_CODE:
            codes = []
            for each in self._btcpay_offered_coins(place_code, currency, amount):
                if each.is_btcpay_coin:
                    codes += self._btcpay_method_codes_for(each, place_code)
            return codes
        codes = coin._btcpay_method_code_list()
        if self._btcpay_snapshot_fresh():
            snapshot = self._btcpay_snapshot_codes()
            codes = [c for c in codes if c in snapshot]
        return codes

    # === PAYMENT FORM === #

    @api.model
    def _get_compatible_providers(self, *args, **kwargs):
        """R11: a BTCPay provider without any coin for the page is hidden."""
        providers = super()._get_compatible_providers(*args, **kwargs)
        if kwargs.get("force_tokenization") or kwargs.get("is_validation"):
            return providers
        btcpay = providers.filtered(lambda p: p.code == "btcpayserver")
        if not btcpay:
            return providers
        amount = args[2] if len(args) > 2 else kwargs.get("amount")
        currency_id = kwargs.get("currency_id") or (args[3] if len(args) > 3 else None)
        currency = self.env["res.currency"].browse(currency_id) if currency_id else None
        place = self.env["payment.transaction"]._btcpay_place_from_page(kwargs)
        hidden = btcpay.filtered(
            lambda p: not p._btcpay_offered_coins(place, currency, amount)
        )
        return providers - hidden
