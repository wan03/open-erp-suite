# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

import ipaddress
import re
from urllib.parse import urlsplit

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount, urls

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    WEBHOOK_EVENTS,
    GreenfieldError,
)

from .payment_btcpay_check import CHECKS
from .payment_btcpay_policy_choice import POLICIES, REFUND_VARIANTS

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

CHECK_TIMEOUT = 10  # seconds, each call of the connection test (R96)
WEBHOOK_PATH = "/payment/btcpay/webhook"
MIN_VERSION = (2, 0, 0)
# R96: the checks each check depends on; a check whose dependency failed or was
# not checked is shown as "Not checked".
CHECK_DEPENDS = {
    "C1": (),
    "C2": ("C1",),
    "C3": ("C2",),
    "C4": ("C3",),
    "C5": ("C3",),
    "C6": ("C3",),
    "C7": ("C5",),
    "C8": ("C2",),
    "C9": ("C5",),
    "C10": ("C5",),
    "C11": ("C5",),
    "C12": (),
}
# R97: the checklist steps that are read from the stored results.
STEP_CHECKS = {
    "btcpay_step_address": ("C1",),
    "btcpay_step_connected": ("C3", "C4", "C5"),
    "btcpay_step_webhook": ("C7", "C8"),
    "btcpay_step_coins": ("C9",),
    "btcpay_step_rates": ("C10",),
}
# C9: coins that need a BTCPay plugin, by crypto code, with the plugin's name.
PLUGIN_NAMES = {"XMR": "Monero", "USDT": "USDt"}
LOCAL_SUFFIXES = (".local", ".lan", ".localhost", ".internal", ".home.arpa")
SEVERITY = {"ok": 0, "warning": 1, "error": 2}

IDENTIFICATION_OPTIONS = [
    ("none", "Ask for no additional data"),
    (
        "threshold",
        "Ask for the full name and the ID card number or RNC when the payment is "
        "above an amount",
    ),
]
NOTICE_OPTIONS = [
    ("show", "Show the notice under the coins"),
    ("hide", "Do not show the notice"),
]
REFUND_OPTIONS = [
    (
        "document_amount",
        "The amount of the document in its currency, converted to crypto at the "
        "rate of the day of the refund",
    ),
    ("crypto_amount", "The same quantity of crypto the customer paid"),
]
FEE_OPTIONS = [
    ("never", "Do not charge it"),
    ("btcpay", "Let BTCPay charge it according to its settings"),
]


def _is_ip_address(host):
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _parse_version(text):
    match = re.match(r"\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", text or "")
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    # === Section 8: legal and tax choices of the provider's company === #

    btcpay_crypto_identification = fields.Selection(
        IDENTIFICATION_OPTIONS,
        string="Identification of the customer in crypto payments",
        compute="_compute_btcpay_policies",
    )
    btcpay_identification_amount = fields.Monetary(
        string="Identification above",
        currency_field="main_currency_id",
        compute="_compute_btcpay_policies",
    )
    btcpay_crypto_notice = fields.Selection(
        NOTICE_OPTIONS,
        string="Notice about crypto currencies",
        compute="_compute_btcpay_policies",
    )
    btcpay_refund_basis = fields.Selection(
        REFUND_OPTIONS,
        string="Basis of the refunds of accepted payments",
        compute="_compute_btcpay_policies",
    )
    btcpay_network_fee = fields.Selection(
        FEE_OPTIONS,
        string="Network fee charged to the customer",
        compute="_compute_btcpay_policies",
    )
    btcpay_missing_policies = fields.Char(
        string="Missing legal and tax choices", compute="_compute_btcpay_policies"
    )
    btcpay_notice_text = fields.Text(
        string="Notice text",
        translate=True,
        help="Shown to customers under the coins when the notice is shown. Leave "
        "it empty to show the standard text.",
    )

    # === R96: connection test === #

    btcpay_check_ids = fields.One2many(
        "payment.btcpay.check", "provider_id", string="Connection test results"
    )
    btcpay_checked_at = fields.Datetime(
        string="Last connection test", readonly=True, copy=False
    )
    btcpay_checked_by_id = fields.Many2one(
        "res.users", string="Tested by", readonly=True, copy=False
    )

    # === R97: checklist === #

    btcpay_step_address = fields.Boolean(
        string="1. BTCPay address", compute="_compute_btcpay_steps"
    )
    btcpay_step_connected = fields.Boolean(
        string="2. Connected", compute="_compute_btcpay_steps"
    )
    btcpay_step_webhook = fields.Boolean(
        string="3. Webhook", compute="_compute_btcpay_steps"
    )
    btcpay_step_coins = fields.Boolean(
        string="4. Coins enabled in BTCPay", compute="_compute_btcpay_steps"
    )
    btcpay_step_rates = fields.Boolean(
        string="5. Exchange rates", compute="_compute_btcpay_steps"
    )
    btcpay_step_policies = fields.Boolean(
        string="6. Legal and tax choices", compute="_compute_btcpay_steps"
    )
    btcpay_step_test_payment = fields.Boolean(
        string="7. Test payment", compute="_compute_btcpay_steps"
    )
    btcpay_step_enabled = fields.Boolean(
        string="8. Enabled", compute="_compute_btcpay_steps"
    )

    # === R99: Monero and USDT warnings === #

    btcpay_monero_warning = fields.Char(
        string="Monero warning", compute="_compute_btcpay_coin_warnings"
    )
    btcpay_usdt_warning = fields.Char(
        string="USDT warning", compute="_compute_btcpay_coin_warnings"
    )

    # === COMPUTE === #

    def _compute_btcpay_policies(self):
        Choice = self.env["payment.btcpay.policy.choice"]
        none = Choice.browse()
        for provider in self:
            choices = provider._btcpay_policy_choices()
            identification = choices.get("crypto_identification", none)
            provider.btcpay_crypto_identification = identification.option
            provider.btcpay_identification_amount = identification.threshold_amount
            provider.btcpay_crypto_notice = choices.get("crypto_notice", none).option
            provider.btcpay_refund_basis = choices.get("refund_basis", none).option
            provider.btcpay_network_fee = choices.get("network_fee", none).option
            provider.btcpay_missing_policies = (
                Choice._missing_labels(provider.company_id) or False
            )

    @api.depends("btcpay_check_ids.result", "btcpay_check_ids.check", "state")
    def _compute_btcpay_steps(self):
        Tx = self.env["payment.transaction"].sudo()
        for provider in self:
            results = {c.check: c.result for c in provider.btcpay_check_ids}
            for fname, codes in STEP_CHECKS.items():
                provider[fname] = bool(results) and all(
                    results.get(code) in ("ok", "warning") for code in codes
                )
            provider.btcpay_step_policies = not provider._btcpay_missing_policies()
            provider.btcpay_step_test_payment = bool(
                provider.id
                and Tx.search_count(
                    [
                        ("provider_id", "=", provider.id),
                        ("state", "=", "done"),
                        ("operation", "!=", "refund"),
                        ("btcpay_test_mode", "=", True),
                    ],
                    limit=1,
                )
            )
            provider.btcpay_step_enabled = provider.state == "enabled"

    @api.depends("payment_method_ids", "code")
    def _compute_btcpay_coin_warnings(self):
        for provider in self:
            coins = provider.payment_method_ids.filtered("is_btcpay_coin")
            cryptos = set(coins.mapped("btcpay_crypto_code"))
            btcpay = provider.code == "btcpayserver"
            provider.btcpay_monero_warning = (
                self.env._(
                    "Monero uses one wallet for the whole BTCPay server. Use a server "
                    "of your own, not one shared with other businesses."
                )
                if btcpay and "XMR" in cryptos
                else False
            )
            provider.btcpay_usdt_warning = (
                self.env._(
                    "Each open payment reserves one address of your list in BTCPay. "
                    "Load as many addresses as payments you expect at the same time."
                )
                if btcpay and "USDT" in cryptos
                else False
            )

    # === POLICY HELPERS === #

    def _btcpay_policy_choices(self):
        self.ensure_one()
        return self.env["payment.btcpay.policy.choice"]._current_choices(
            self.company_id
        )

    def _btcpay_missing_policies(self):
        self.ensure_one()
        return self.env["payment.btcpay.policy.choice"]._missing_policies(
            self.company_id
        )

    def _btcpay_default_notice(self):
        return self.env._(
            "Crypto currencies are not legal tender in the Dominican Republic and "
            "are not backed by the Central Bank. Their value can change. By paying "
            "with them you accept that risk."
        )

    def _btcpay_notice(self):
        """R72: the notice shown to customers."""
        self.ensure_one()
        return (self.btcpay_notice_text or "").strip() or self._btcpay_default_notice()

    def _btcpay_identification_needed(self, partner, amount, currency):
        """R71: the identification choice when this payment needs the
        customer's full name and tax id and ``partner`` lacks them, else False."""
        self.ensure_one()
        choice = self._btcpay_policy_choices().get("crypto_identification")
        if not choice or choice.option != "threshold" or not amount:
            return False
        company = self.company_id
        currency = currency or company.currency_id
        amount_company = currency._convert(
            amount, company.currency_id, company, fields.Date.context_today(self)
        )
        if (
            company.currency_id.compare_amounts(amount_company, choice.threshold_amount)
            <= 0
        ):
            return False
        partner = partner.sudo() if partner else partner
        if (
            partner
            and (partner.name or "").strip()
            and (partner.vat or partner.commercial_partner_id.vat)
        ):
            return False
        return choice

    def _btcpay_identification_message(self, choice):
        return self.env._(
            "For crypto payments of more than %(amount)s we need your full name and "
            "your ID card number or RNC.",
            amount=format_amount(self.env, choice.threshold_amount, choice.currency_id),
        )

    def _btcpay_form_notes(self, payment_methods):
        """R72, R78: what the payment form shows under the coins of the BTCPay
        providers of the page."""
        notes = {"test_banner": False, "notices": []}
        for provider in self.filtered(lambda p: p.code == "btcpayserver"):
            if not provider.payment_method_ids & payment_methods:
                continue
            choices = provider._btcpay_policy_choices()
            if provider.state == "test" and len(choices) < len(POLICIES):
                notes["test_banner"] = True
            notice = choices.get("crypto_notice")
            if not notice or notice.option == "show":
                text = provider._btcpay_notice()
                if text not in notes["notices"]:
                    notes["notices"].append(text)
        return notes

    # === PAYMENT FORM === #

    @api.model
    def _get_compatible_providers(self, *args, **kwargs):
        """R71: a BTCPay provider is not offered for a payment above the
        identification amount to a customer without a full name and a tax id;
        the page shows why instead."""
        providers = super()._get_compatible_providers(*args, **kwargs)
        if kwargs.get("force_tokenization") or kwargs.get("is_validation"):
            return providers
        btcpay = providers.filtered(lambda p: p.code == "btcpayserver")
        if not btcpay:
            return providers
        names = ("company_id", "partner_id", "amount", "currency_id")
        values = dict(zip(names, args, strict=False))
        values.update({k: kwargs[k] for k in names if k in kwargs})
        partner = self.env["res.partner"].browse(values.get("partner_id") or [])
        currency_id = values.get("currency_id")
        currency = self.env["res.currency"].browse(currency_id) if currency_id else None
        report = kwargs.get("report")
        blocked = self.browse()
        for provider in btcpay:
            choice = provider._btcpay_identification_needed(
                partner, values.get("amount"), currency
            )
            if not choice:
                continue
            blocked |= provider
            message = provider._btcpay_identification_message(choice)
            if report is not None:
                report.setdefault("btcpay_identification", {})[provider] = message
            payment_utils.add_to_report(
                report, provider, available=False, reason=message
            )
        return providers - blocked

    # === CRUD === #

    def _btcpay_check_can_enable(self):
        """R77: no enabled BTCPay provider while a legal choice is missing."""
        Choice = self.env["payment.btcpay.policy.choice"]
        for provider in self.filtered(
            lambda p: p.code == "btcpayserver" and p.state == "enabled"
        ):
            missing = Choice._missing_labels(provider.company_id)
            if missing:
                raise UserError(
                    self.env._(
                        "Before enabling crypto payments, choose an option in: "
                        "%(policies)s.",
                        policies=missing,
                    )
                )

    def _btcpay_sync_refund_variant(self):
        """R73: the refund basis of the company sets the refund variant."""
        for provider in self.filtered(lambda p: p.code == "btcpayserver"):
            basis = provider._btcpay_policy_choices().get("refund_basis")
            variant = REFUND_VARIANTS.get(basis.option) if basis else None
            if variant and provider.btcpay_refund_variant != variant:
                provider.with_context(
                    btcpay_policy_internal=True, btcpay_skip_webhook_sync=True
                ).write({"btcpay_refund_variant": variant})

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers._btcpay_sync_refund_variant()
        providers._btcpay_check_can_enable()
        return providers

    def write(self, vals):
        res = super().write(vals)
        if "btcpay_refund_variant" in vals and not self.env.context.get(
            "btcpay_policy_internal"
        ):
            for provider in self.filtered(lambda p: p.code == "btcpayserver"):
                basis = provider._btcpay_policy_choices().get("refund_basis")
                if basis and provider.btcpay_refund_variant != REFUND_VARIANTS.get(
                    basis.option
                ):
                    raise UserError(
                        self.env._(
                            "What a refund returns is set by the legal and tax "
                            "choice «%(policy)s». Make a new choice to change it.",
                            policy=basis._policy_label("refund_basis"),
                        )
                    )
        if {"company_id", "code"} & set(vals):
            self._btcpay_sync_refund_variant()
        if {"state", "company_id", "code"} & set(vals):
            self._btcpay_check_can_enable()
        return res

    # === R96: connection test === #

    def _btcpay_client(self):
        """Every call of the connection test has a 10-second timeout (R96)."""
        client = super()._btcpay_client()
        if self.env.context.get("btcpay_connection_test"):
            client.timeout = CHECK_TIMEOUT
        return client

    def _btcpay_linked_coins(self):
        self.ensure_one()
        return self.payment_method_ids.filtered("is_btcpay_coin").sorted(
            lambda c: (c.sequence, c.id)
        )

    def action_btcpay_run_connection_test(self):
        """R96: run the twelve checks and store their results.

        The form's «Run the connection test» button calls this instead of the
        base's ``action_btcpay_test_connection``, which stops at the first
        failure and may register a new webhook; this test only reads (R100).
        The base's method is kept unchanged for the modules that call it. The
        store snapshot of R4 is refreshed by check C9.
        """
        self._btcpay_check_is_btcpay()
        provider = self.with_context(btcpay_connection_test=True)
        results = provider._btcpay_run_checks()
        provider._btcpay_store_check_results(results)
        errors = sum(1 for result, _message in results.values() if result == "error")
        warnings = sum(
            1 for result, _message in results.values() if result == "warning"
        )
        if errors:
            message = self.env._(
                "Connection test finished: %(errors)s error(s) and %(warnings)s "
                "warning(s). See the Diagnosis tab.",
                errors=errors,
                warnings=warnings,
            )
        elif warnings:
            message = self.env._(
                "Connection test finished with %(warnings)s warning(s). See the "
                "Diagnosis tab.",
                warnings=warnings,
            )
        else:
            message = self.env._("Connection test passed.")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("BTCPay"),
                "message": message,
                "type": "danger" if errors else "warning" if warnings else "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _btcpay_run_checks(self):
        """R96: the checks in order, as ``{code: (result, message)}``."""
        self.ensure_one()
        labels = dict(
            self.env["payment.btcpay.check"]
            ._fields["check"]
            ._description_selection(self.env)
        )
        data = {"client": self._btcpay_client()}
        results = {}
        for code, _label in CHECKS:
            failed = [
                dep
                for dep in CHECK_DEPENDS[code]
                if results[dep][0] in ("error", "skipped")
            ]
            if failed:
                results[code] = (
                    "skipped",
                    self.env._(
                        "Not checked because «%(check)s» did not pass.",
                        check=labels[failed[0]],
                    ),
                )
                continue
            check = getattr(self, f"_btcpay_check_{code.lower()}")
            try:
                result, messages = check(data)
            except GreenfieldError as error:
                result, messages = "error", [self._btcpay_call_error_message(error)]
            results[code] = (result, "\n".join(messages))
        return results

    def _btcpay_store_check_results(self, results):
        self.ensure_one()
        provider = self.sudo()
        provider.btcpay_check_ids.unlink()
        self.env["payment.btcpay.check"].sudo().create(
            [
                {
                    "provider_id": self.id,
                    "sequence": index,
                    "check": code,
                    "result": results[code][0],
                    "message": results[code][1],
                }
                for index, (code, _label) in enumerate(CHECKS, start=1)
            ]
        )
        errors = [code for code, (result, _m) in results.items() if result == "error"]
        provider.with_context(btcpay_skip_webhook_sync=True).write(
            {
                "btcpay_checked_at": fields.Datetime.now(),
                "btcpay_checked_by_id": self.env.user.id,
                "btcpay_connection_status": (
                    self.env._(
                        "❌ Connection test: %(count)s check(s) failed. See the "
                        "Diagnosis tab.",
                        count=len(errors),
                    )
                    if errors
                    else self.env._("✅ Connection test passed.")
                ),
            }
        )

    # --- messages shared by the checks --- #

    def _btcpay_unreachable_reason(self, error):
        cause = error.__cause__
        if isinstance(cause, requests.exceptions.SSLError):
            return None
        if isinstance(cause, requests.exceptions.Timeout):
            return self.env._(
                "no answer within %(seconds)s seconds", seconds=CHECK_TIMEOUT
            )
        if isinstance(cause, requests.exceptions.ConnectionError):
            return self.env._("the server does not answer")
        return self.env._("network error")

    def _btcpay_tls_message(self):
        return self.env._(
            "The HTTPS certificate of %(address)s is not valid. Renew or correct it "
            "on the BTCPay server.",
            address=self.btcpay_location,
        )

    def _btcpay_call_error_message(self, error):
        """A failed call to BTCPay, without its answer (which could echo data)."""
        if error.status is None:
            reason = self._btcpay_unreachable_reason(error)
            if reason is None:
                return self._btcpay_tls_message()
            return self.env._(
                "The connection with BTCPay was lost (%(reason)s). Run the test "
                "again in a few minutes.",
                reason=reason,
            )
        return self.env._(
            "BTCPay answered with an error (HTTP %(status)s). Run the test again in "
            "a few minutes; if it goes on, look at the BTCPay server's logs.",
            status=error.status,
        )

    # --- the checks: each returns (result, [messages]) --- #

    def _btcpay_check_c1(self, data):
        """C1: the address is https:// and a host, with no query."""
        parts = urlsplit((self.btcpay_location or "").strip())
        schemes = ("https", "http") if self.state == "test" else ("https",)
        if parts.scheme not in schemes or not parts.hostname:
            return "error", [
                self.env._("The BTCPay address must start with https://.")
                + " "
                + self.env._(
                    "Write it as in your browser's address bar when you open "
                    "BTCPay, for example https://btcpay.example.com."
                )
            ]
        if parts.query or parts.fragment:
            return "error", [
                self.env._(
                    "The BTCPay address must not contain «?» or «#». Write only "
                    "https:// and the name of the server."
                )
            ]
        if parts.scheme == "http":
            return "warning", [
                self.env._(
                    "The address uses http://, allowed in test mode only. Use "
                    "https:// before enabling the provider."
                )
            ]
        return "ok", [self.btcpay_location]

    def _btcpay_check_c2(self, data):
        """C2: the server answers its health check."""
        try:
            health = data["client"]._request("GET", "/health")
        except GreenfieldError as error:
            reason = (
                self._btcpay_unreachable_reason(error)
                if error.status is None
                else self.env._("HTTP answer %(status)s", status=error.status)
            )
            if reason is None:
                return "error", [self._btcpay_tls_message()]
            return "error", [
                self.env._(
                    "Could not connect to %(address)s: %(reason)s. Check the "
                    "address and that the server is running.",
                    address=self.btcpay_location,
                    reason=reason,
                )
            ]
        if isinstance(health, dict) and health.get("synchronized") is False:
            return "warning", [
                self.env._(
                    "BTCPay is synchronising with the network; payments may take a "
                    "while to show. Wait until the synchronisation ends."
                )
            ]
        return "ok", [self.env._("BTCPay Server answers.")]

    def _btcpay_check_c3(self, data):
        """C3: the API key is valid."""
        if not self.btcpay_api_key or not self.btcpay_store_id:
            return "error", [
                self.env._(
                    "There is no API key or store yet. Click «Connect BTCPay "
                    "Server» and authorise this database on your store."
                )
            ]
        try:
            data["client"].get_current_api_key()
        except GreenfieldError as error:
            if error.status in (401, 403):
                return "error", [
                    self.env._(
                        "The API key is not valid or was deleted. Connect BTCPay again."
                    )
                ]
            raise
        return "ok", [self.env._("The API key is valid.")]

    def _btcpay_check_c4(self, data):
        """C4: the six permissions, scoped to the store (base check)."""
        _ok, missing, server_wide = data["client"].check_permissions(
            self.btcpay_store_id
        )
        if missing:
            return "error", [
                self.env._(
                    "The key lacks permissions: %(permissions)s. Connect BTCPay again.",
                    permissions=", ".join(missing),
                )
            ]
        if server_wide:
            return "warning", [
                self.env._(
                    "The key works for every store of the server; it is safer to "
                    "limit it to this store. Connect BTCPay again and choose only "
                    "this store."
                )
            ]
        return "ok", [self.env._("The key has every permission needed.")]

    def _btcpay_check_c5(self, data):
        """C5: the store exists and the key can read it."""
        missing = self.env._(
            "The store %(store)s does not exist or the key has no access to it. "
            "Connect BTCPay again and choose the store.",
            store=self.btcpay_store_id,
        )
        try:
            store = data["client"].get_store() or {}
        except GreenfieldError as error:
            if error.status in (403, 404):
                return "error", [missing]
            raise
        if store.get("id") != self.btcpay_store_id:
            return "error", [missing]
        data["store"] = store
        self.sudo()._btcpay_update_status(store_name=store.get("name") or False)
        return "ok", [self.env._("Store: %(name)s.", name=store.get("name") or "")]

    def _btcpay_check_c6(self, data):
        """C6: BTCPay 2.0 or later; the nodes of the linked coins are up."""
        info = data["client"]._request("GET", "/server/info") or {}
        data["supported"] = (
            set(info.get("supportedPaymentMethods") or [])
            if "supportedPaymentMethods" in info
            else None
        )
        version = str(info.get("version") or "")
        parsed = _parse_version(version)
        result, messages = "ok", []
        if parsed is None:
            result = "warning"
            messages.append(
                self.env._(
                    "BTCPay did not give its version. Check that the server runs "
                    "BTCPay Server 2.0 or later."
                )
            )
        elif parsed < MIN_VERSION:
            result = "error"
            messages.append(
                self.env._(
                    "BTCPay Server 2.0 or later is needed (it has %(version)s). "
                    "Update the server.",
                    version=version,
                )
            )
        statuses = {}
        for item in info.get("syncStatus") or []:
            if isinstance(item, dict) and item.get("paymentMethodId"):
                statuses[item["paymentMethodId"]] = bool(item.get("available"))
        for coin in self._btcpay_linked_coins():
            known = [
                statuses[code]
                for code in coin._btcpay_method_code_list()
                if code in statuses
            ]
            if known and not any(known):
                result = "error"
                messages.append(
                    self.env._(
                        "%(coin)s: the BTCPay node or wallet is not available. "
                        "Check the node and the wallet in BTCPay.",
                        coin=coin.name,
                    )
                )
        if info.get("fullySynched") is False and result == "ok":
            result = "warning"
            messages.append(
                self.env._(
                    "BTCPay is synchronising with the network; payments may take a "
                    "while to show. Wait until the synchronisation ends."
                )
            )
        if result == "ok":
            messages.append(self.env._("BTCPay Server %(version)s.", version=version))
        return result, messages

    def _btcpay_check_c7(self, data):
        """C7: the webhook exists, points to this database, is enabled and
        receives the base's events."""
        reregister = self.env._(
            "The automatic notice (webhook) does not exist or does not point to "
            "this database. Click «Register the webhook again»."
        )
        if not self.btcpay_webhook_id:
            return "error", [reregister]
        endpoint = urls.urljoin(self.get_base_url(), WEBHOOK_PATH)
        if self.btcpay_webhook_id == "manual":
            return "warning", [
                self.env._(
                    "The webhook was created by hand in BTCPay and cannot be read "
                    "from here. Check in BTCPay that it points to %(url)s and "
                    "receives the invoice and payout events.",
                    url=endpoint,
                )
            ]
        try:
            hook = data["client"].get_webhook(self.btcpay_webhook_id) or {}
        except GreenfieldError as error:
            if error.status in (403, 404):
                return "error", [reregister]
            raise
        if endpoint not in (hook.get("url") or ""):
            return "error", [reregister]
        authorized = hook.get("authorizedEvents") or {}
        events = set(authorized.get("specificEvents") or [])
        if not hook.get("enabled", True) or not (
            authorized.get("everything") or set(WEBHOOK_EVENTS) <= events
        ):
            return "error", [
                self.env._(
                    "The webhook does not receive every event needed, or it is "
                    "disabled. Click «Register the webhook again»."
                )
            ]
        return "ok", [self.env._("Webhook %(id)s is active.", id=hook.get("id"))]

    def _btcpay_check_c8(self, data):
        """C8: BTCPay can reach this database."""
        url = self.get_base_url()
        parts = urlsplit(url or "")
        host = (parts.hostname or "").lower()
        local = (
            not host
            or host == "localhost"
            or host.endswith(LOCAL_SUFFIXES)
            or "." not in host
        )
        if _is_ip_address(host):
            local = not ipaddress.ip_address(host).is_global
        if parts.scheme != "https" or local:
            return "error", [
                self.env._(
                    "BTCPay will not be able to notify this database: the address "
                    "%(url)s cannot be reached from the Internet. Give this database "
                    "a public https:// address and set it in the system parameter "
                    "web.base.url.",
                    url=url,
                )
            ]
        return "ok", [url]

    def _btcpay_check_c9(self, data):
        """C9: the linked coins are enabled on the store; refreshes the store
        snapshot (R4)."""
        self._btcpay_refresh_store_methods()
        enabled = self._btcpay_snapshot_codes()
        supported = data.get("supported")
        result, messages = "ok", []
        for coin in self._btcpay_linked_coins():
            codes = set(coin._btcpay_method_code_list())
            if codes & enabled:
                continue
            result = "error"
            plugin = PLUGIN_NAMES.get(coin.btcpay_crypto_code)
            if plugin and supported is not None and not codes & supported:
                messages.append(
                    self.env._(
                        "The %(plugin)s plugin is not installed in BTCPay. Install "
                        "it from the plugins of BTCPay Server.",
                        plugin=plugin,
                    )
                )
            else:
                messages.append(
                    self.env._(
                        "%(coin)s is not enabled on the BTCPay store. Enable it in "
                        "the store's wallets, or unlink the coin here.",
                        coin=coin.name,
                    )
                )
        if result == "ok":
            messages.append(
                self.env._(
                    "Enabled on the store: %(methods)s.",
                    methods=", ".join(sorted(enabled)) or "-",
                )
            )
        return result, messages

    def _btcpay_check_c10(self, data):
        """C10: BTCPay prices every linked coin in the company currency and in
        the provider's currencies (R5)."""
        currencies = self.main_currency_id | self.available_currency_ids.filtered(
            "active"
        )
        cryptos = []
        for coin in self._btcpay_linked_coins():
            if coin.btcpay_crypto_code and coin.btcpay_crypto_code not in cryptos:
                cryptos.append(coin.btcpay_crypto_code)
        pairs = [(c, cur.name) for c in cryptos for cur in currencies]
        self.env["payment.btcpay.rate.cache"].sudo().search(
            [
                ("provider_id", "=", self.id),
                ("pair", "in", [f"{c}_{cur}" for c, cur in pairs]),
            ]
        ).unlink()
        result, messages, good = "ok", [], []
        for crypto, currency in pairs:
            pair = f"{crypto}_{currency}"
            info = self._btcpay_rate_info(crypto, currency)
            if info is None:
                result = "error"
                messages.append(
                    self.env._(
                        "Could not read the rate %(pair)s from BTCPay. Run the test "
                        "again in a few minutes.",
                        pair=pair,
                    )
                )
            elif info["error"] or not info["rate"]:
                result = "error"
                messages.append(
                    self.env._(
                        "BTCPay has no exchange rate for %(pair)s. Set a rate rule in "
                        "the BTCPay store.",
                        pair=pair,
                    )
                )
            else:
                good.append(pair)
        if result == "ok":
            messages.append(
                self.env._("Rates found: %(pairs)s.", pairs=", ".join(good) or "-")
            )
        return result, messages

    def _btcpay_check_c11(self, data):
        """C11: the store settings fit the network fee choice (R74) and the
        zero tolerance this system sends."""
        store = data["store"]
        result, messages = "ok", []
        fee = self._btcpay_policy_choices().get("network_fee")
        if fee and fee.option == "never" and store.get("networkFeeMode") != "Never":
            result = "error"
            messages.append(
                self.env._(
                    "The store charges the network fee to the customer, but you "
                    "chose not to charge it. Change it in BTCPay: Store settings › "
                    "Checkout."
                )
            )
        try:
            tolerance = float(store.get("paymentTolerance") or 0.0)
        except (TypeError, ValueError):
            tolerance = 0.0
        if tolerance > 0:
            result = "error" if result == "error" else "warning"
            messages.append(
                self.env._(
                    "The store accepts incomplete payments; this system sends a "
                    "tolerance of 0 with each payment. Set it to 0 in BTCPay to "
                    "avoid confusion."
                )
            )
        if result == "ok":
            messages.append(self.env._("The store settings fit."))
        return result, messages

    def _btcpay_check_c12(self, data):
        """C12: the legal and tax choices (R77)."""
        missing = self.env["payment.btcpay.policy.choice"]._missing_labels(
            self.company_id
        )
        if missing:
            return ("error" if self.state == "enabled" else "warning"), [
                self.env._(
                    "Legal and tax choices are missing: %(policies)s. Make them in "
                    "Settings › Crypto payments › Legal and tax choices.",
                    policies=missing,
                )
            ]
        return "ok", [self.env._("Every legal and tax choice is made.")]

    # === BUTTONS === #

    def action_btcpay_open_guide(self):
        """R98: the setup guide."""
        return self.env["ir.actions.actions"]._for_xml_id(
            "payment_btcpay_setup.action_payment_btcpay_setup_guide"
        )

    def action_btcpay_open_policy_choices(self):
        """R76: the legal and tax choices of the provider's company."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "payment_btcpay_setup.action_payment_btcpay_policy_choice"
        )
        action["domain"] = [("company_id", "=", self.company_id.id)]
        action["context"] = {"default_company_id": self.company_id.id}
        return action
