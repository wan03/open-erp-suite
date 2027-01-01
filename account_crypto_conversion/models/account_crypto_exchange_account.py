# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Exchange accounts and the interface connectors implement (spec F.1, F.2,
R55, R56, R57, R63-R65)."""

import logging
import time
from datetime import timedelta
from decimal import Decimal

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.modules import module as odoo_module
from odoo.tools import config, format_datetime

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    local_datetime,
    to_decimal,
)

from .account_crypto_change_request import ADMIN_GROUP, MASK
from .errors import KEY_REFUSALS, CryptoConnectorError

_logger = logging.getLogger(__name__)

PROTECTED = [
    "connector",
    "api_key",
    "api_secret",
    "environment",
    "dry_run",
    "enabled",
    "limit_max_conversion",
    "limit_max_day",
    "limit_min_conversion",
    "max_deviation_pct",
    "quote_validity",
    "max_attempts",
    "place_ids",
]
SECRETS = ["api_key", "api_secret"]
LIMITS = [
    "limit_max_conversion",
    "limit_max_day",
    "limit_min_conversion",
    "max_deviation_pct",
    "quote_validity",
    "max_attempts",
]
# request parameters never written to the log (R66)
HIDDEN_PARAMS = {
    "nonce",
    "signature",
    "sign",
    "api_key",
    "apikey",
    "api-key",
    "api-sign",
    "key",
    "secret",
    "otp",
    "token",
    "password",
    "authorization",
}
CHECK_MAX_AGE = timedelta(hours=24)


class AccountCryptoExchangeAccount(models.Model):
    """One account of the business at an exchange (R52)."""

    _name = "account.crypto.exchange.account"
    _description = "Exchange account"
    _inherit = [
        "mail.thread",
        "mail.activity.mixin",
        "account.crypto.protected.mixin",
    ]
    _order = "company_id, name"
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    connector = fields.Selection(
        [("simulator", "Simulator (no exchange)")],
        required=True,
        default="simulator",
        tracking=True,
    )
    environment = fields.Selection(
        [("production", "Production")],
        required=True,
        default="production",
        tracking=True,
    )
    api_key = fields.Char(
        string="API key",
        copy=False,
        exportable=False,
        groups=ADMIN_GROUP,
    )
    api_secret = fields.Char(
        string="API secret",
        copy=False,
        exportable=False,
        groups=ADMIN_GROUP,
    )
    api_key_input = fields.Char(
        string="New API key",
        compute="_compute_key_inputs",
        inverse="_inverse_key_inputs",
        copy=False,
        exportable=False,
        groups=ADMIN_GROUP,
        help="Typed once; never shown again after saving.",
    )
    api_secret_input = fields.Char(
        string="New API secret",
        compute="_compute_key_inputs",
        inverse="_inverse_key_inputs",
        copy=False,
        exportable=False,
        groups=ADMIN_GROUP,
        help="Typed once; never shown again after saving.",
    )
    key_saved_at = fields.Datetime(readonly=True, copy=False)
    key_saved_by_id = fields.Many2one(
        "res.users", string="Key saved by", readonly=True, copy=False
    )
    key_status = fields.Char(string="Key", compute="_compute_key_status")
    dry_run = fields.Boolean(
        string="Dry run",
        default=True,
        tracking=True,
        help="While on, conversions are quoted and logged but no order reaches "
        "the exchange (R56).",
    )
    enabled = fields.Boolean(string="Active", default=False, tracking=True)
    place_ids = fields.One2many(
        "account.crypto.place",
        "exchange_account_id",
        string="Places",
        help="One place of kind exchange per crypto asset the account trades.",
    )
    journal_ids = fields.Many2many(
        "account.journal",
        string="Money journals",
        check_company=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]",
        help="One bank journal per currency the account sells into.",
    )
    limit_max_conversion = fields.Monetary(
        string="Maximum per conversion", tracking=True
    )
    limit_max_day = fields.Monetary(string="Maximum per day", tracking=True)
    limit_min_conversion = fields.Monetary(
        string="Minimum per conversion", tracking=True
    )
    max_deviation_pct = fields.Float(
        string="Maximum price deviation (%)", digits=(16, 4), tracking=True
    )
    quote_validity = fields.Integer(
        string="Quote validity (seconds)",
        tracking=True,
        help="Used when the exchange's quote has no expiry.",
    )
    max_attempts = fields.Integer(
        string="Maximum attempts per conversion", default=3, tracking=True
    )
    access_checked_at = fields.Datetime(
        string="Last access check", readonly=True, copy=False
    )
    access_passed = fields.Boolean(
        string="Access check passed", readonly=True, copy=False
    )
    access_can_read = fields.Boolean(string="Can read", readonly=True, copy=False)
    access_can_trade = fields.Boolean(string="Can trade", readonly=True, copy=False)
    access_can_withdraw = fields.Selection(
        [("no", "No"), ("yes", "Yes"), ("unknown", "Cannot tell")],
        string="Can withdraw",
        readonly=True,
        copy=False,
    )
    access_detail = fields.Text(readonly=True, copy=False)
    access_warning = fields.Char(compute="_compute_access_warning")
    key_refused_at = fields.Datetime(
        string="Key refused on",
        readonly=True,
        copy=False,
        help="The exchange refused the key or one of its permissions; the account "
        "went back to dry run and sends nothing until an access check passes.",
    )
    key_refused_reason = fields.Text(
        string="Refusal by the exchange", readonly=True, copy=False
    )
    withdraw_attested = fields.Boolean(
        string="I confirm that this key has no withdrawal permission",
        copy=False,
        tracking=True,
    )
    withdraw_attested_by_id = fields.Many2one(
        "res.users", string="Confirmed by", readonly=True, copy=False
    )
    withdraw_attested_at = fields.Datetime(
        string="Confirmed at", readonly=True, copy=False
    )
    unknown_orders = fields.Json(readonly=True, copy=False)
    unknown_orders_text = fields.Text(
        string="Unknown orders on the exchange", compute="_compute_unknown_orders_text"
    )
    movements_scanned_until = fields.Datetime(readonly=True, copy=False)
    limits_reserved_at = fields.Datetime(
        readonly=True,
        copy=False,
        help="Last time a conversion reserved room in the daily limit.",
    )
    conversion_ids = fields.One2many(
        "account.crypto.conversion", "exchange_account_id", string="Conversions"
    )
    conversion_count = fields.Integer(compute="_compute_conversion_count")
    # simulator (R90) ---------------------------------------------------
    sim_price = fields.Char(
        string="Simulator price",
        help="Price per unit in the target; empty: the latest price record of the "
        "crypto asset.",
    )
    sim_fee_pct = fields.Float(string="Simulator fee (%)", digits=(16, 4))
    sim_price_move_pct = fields.Float(
        string="Next quotes: price moved (%)",
        digits=(16, 4),
        help="Quotes differ from the ticker by this percentage (negative: lower).",
    )
    sim_partial_pct = fields.Float(
        string="Next orders: partial fill (%)",
        digits=(16, 4),
        help="Orders fill this percentage, then expire.",
    )
    sim_timeout_next = fields.Boolean(
        string="Next order: time out",
        help="The next order is recorded but the call times out.",
    )
    sim_insufficient_funds = fields.Boolean(string="Next orders: insufficient funds")
    sim_auth_error = fields.Boolean(string="Next calls: key refused")
    sim_withdraw = fields.Selection(
        [("no", "No"), ("yes", "Yes"), ("unknown", "Cannot tell")],
        string="Access check: can withdraw",
        default="no",
    )
    sim_can_trade = fields.Boolean(string="Access check: can trade", default=True)
    sim_order_ids = fields.One2many(
        "account.crypto.simulator.order", "exchange_account_id", string="Orders"
    )
    sim_balance_ids = fields.One2many(
        "account.crypto.simulator.balance", "exchange_account_id", string="Balances"
    )

    # ------------------------------------------------------------------
    def _crypto_protected_fields(self):
        return PROTECTED

    def _crypto_secret_fields(self):
        return SECRETS

    def _compute_key_inputs(self):
        for account in self:
            account.api_key_input = False
            account.api_secret_input = False

    def _inverse_key_inputs(self):
        for account in self:
            values = {}
            if account.api_key_input:
                values["api_key"] = account.api_key_input.strip()
            if account.api_secret_input:
                values["api_secret"] = account.api_secret_input.strip()
            if values:
                account.write(values)

    @api.depends("key_saved_at", "key_saved_by_id")
    def _compute_key_status(self):
        for account in self:
            if account.key_saved_at:
                account.key_status = self.env._(
                    "Key saved on %(date)s by %(user)s",
                    date=format_datetime(self.env, account.key_saved_at),
                    user=account.key_saved_by_id.name or "",
                )
            else:
                account.key_status = self.env._("No key saved")

    @api.depends(
        "access_checked_at", "access_can_withdraw", "access_can_trade", "dry_run"
    )
    def _compute_access_warning(self):
        for account in self:
            warning = False
            if account.access_checked_at:
                if account.access_can_withdraw == "yes":
                    warning = account._crypto_withdraw_message()
                elif not account.access_can_trade:
                    warning = self.env._(
                        "This key cannot create orders; the account cannot leave "
                        "dry run."
                    )
            account.access_warning = warning

    def _crypto_withdraw_message(self):
        return self.env._(
            "This key can withdraw funds. Create a key without withdrawal permission."
        )

    @api.depends("unknown_orders")
    def _compute_unknown_orders_text(self):
        for account in self:
            rows = account.unknown_orders or []
            account.unknown_orders_text = "\n".join(
                f"{row.get('time', '')} {row.get('ref', '')} {row.get('asset', '')} "
                f"{row.get('amount', '')}"
                for row in rows
            )

    def _compute_conversion_count(self):
        for account in self:
            account.conversion_count = len(account.conversion_ids)

    def export_data(self, fields_to_export):
        """Keys never leave through an export (R63)."""
        for path in fields_to_export:
            if path.split("/")[0] in SECRETS + ["api_key_input", "api_secret_input"]:
                raise AccessError(self.env._("API keys cannot be exported."))
        return super().export_data(fields_to_export)

    # ------------------------------------------------------------------
    # writing, with the protected settings of R62
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "dry_run" in vals and not vals["dry_run"]:
                raise UserError(
                    self.env._("A new exchange account always starts in dry run.")
                )
            if vals.get("api_key") or vals.get("api_secret"):
                vals.setdefault("key_saved_at", fields.Datetime.now())
                vals.setdefault("key_saved_by_id", self.env.user.id)
        accounts = super(
            AccountCryptoExchangeAccount,
            self.with_context(crypto_change_apply=True),
        ).create(vals_list)
        return accounts.with_env(self.env)

    def write(self, vals):
        if len(self) > 1 and set(vals) & set(PROTECTED + ["withdraw_attested"]):
            for account in self:
                account.write(vals)
            return True
        if not self:
            return super().write(vals)
        if "dry_run" in vals and not vals["dry_run"] and self.dry_run:
            self._crypto_check_leave_dry_run(vals)
        if vals.get("withdraw_attested") and not self.withdraw_attested:
            self._crypto_check_admin()
            vals = dict(
                vals,
                withdraw_attested_by_id=self.env.user.id,
                withdraw_attested_at=fields.Datetime.now(),
            )
        elif "withdraw_attested" in vals and not vals["withdraw_attested"]:
            vals = dict(vals, withdraw_attested_by_id=False, withdraw_attested_at=False)
        vals = self._crypto_guarded_write(vals)
        if not vals:
            return True
        if "api_key" in vals or "api_secret" in vals:
            requester = self.env.context.get("crypto_requester_id") or self.env.user.id
            vals = dict(
                vals,
                key_saved_at=fields.Datetime.now(),
                key_saved_by_id=requester,
                # a new key must be checked again (R64)
                access_checked_at=False,
                access_passed=False,
                access_can_read=False,
                access_can_trade=False,
                access_can_withdraw=False,
                access_detail=False,
                withdraw_attested=False,
                withdraw_attested_by_id=False,
                withdraw_attested_at=False,
            )
            if not self.dry_run and "dry_run" not in vals:
                vals["dry_run"] = True
        return super().write(vals)

    def _crypto_check_admin(self):
        if not self.env["account.crypto.change.request"]._crypto_is_admin():
            raise AccessError(
                self.env._(
                    "Only crypto treasury administrators change exchange accounts."
                )
            )

    def _crypto_check_leave_dry_run(self, vals=None):
        """R57, R64: limits set and a passed access check, before any real
        order."""
        self.ensure_one()
        values = {name: (vals or {}).get(name, self[name]) for name in LIMITS}
        missing = [
            self._fields[name].get_description(self.env)["string"]
            for name in LIMITS
            if not values[name] or values[name] <= 0
        ]
        if missing:
            raise UserError(
                self.env._(
                    "Set every limit before leaving dry run:\n%s", "\n".join(missing)
                )
            )
        if self.key_refused_at:
            # issue #292: only a passed access check lifts a refusal
            raise UserError(
                self.env._(
                    "The exchange refused this key on %(date)s: %(reason)s. Check "
                    "its permissions before leaving dry run.",
                    date=format_datetime(self.env, self.key_refused_at),
                    reason=(self.key_refused_reason or "").rstrip(". "),
                )
            )
        if not self.access_checked_at:
            raise UserError(
                self.env._("Check the key's permissions before leaving dry run.")
            )
        if self.access_can_withdraw == "yes":
            raise UserError(self._crypto_withdraw_message())
        if not self.access_can_trade:
            raise UserError(
                self.env._(
                    "This key cannot create orders; the account cannot leave dry run."
                )
            )
        attested = (vals or {}).get("withdraw_attested", self.withdraw_attested)
        if self.access_can_withdraw == "unknown" and not attested:
            raise UserError(
                self.env._(
                    "The exchange does not tell whether this key can withdraw. Tick "
                    "“I confirm that this key has no withdrawal permission” before "
                    "leaving dry run."
                )
            )

    # ------------------------------------------------------------------
    # the access check (R64)
    def action_check_access(self):
        self._crypto_check_admin()
        for account in self:
            if account._crypto_run_access_check() and account.key_refused_at:
                account._crypto_lift_refusal()
        return True

    def _crypto_lift_refusal(self):
        """Issue #292: a check a person ran has passed after a refusal. The
        engine may simulate again; the account stays in dry run until a
        person turns it off (R62 when the two-person rule is on)."""
        self.ensure_one()
        self.sudo().with_context(crypto_change_apply=True).write(
            {"key_refused_at": False, "key_refused_reason": False}
        )
        self.env["account.crypto.log"]._crypto_log(
            "access_check",
            self.env._(
                "%(user)s checked the permissions of %(account)s after the "
                "exchange refused the key: passed. The account stays in dry run "
                "until a person turns it off.",
                user=self.env.user.name,
                account=self.name,
            ),
            record=self,
            company=self.company_id,
        )

    def _crypto_run_access_check(self):
        """Run ``_crypto_check_access`` and store the result; returns whether
        the account may send real orders."""
        self.ensure_one()
        Log = self.env["account.crypto.log"]
        try:
            result = self._crypto_check_access()
            withdraw = result.get("can_withdraw")
            values = {
                "access_can_read": bool(result.get("can_read")),
                "access_can_trade": bool(result.get("can_trade")),
                "access_can_withdraw": "unknown"
                if withdraw is None
                else ("yes" if withdraw else "no"),
                "access_detail": self._crypto_scrub(result.get("detail") or ""),
            }
        except CryptoConnectorError as error:
            values = {
                "access_can_read": False,
                "access_can_trade": False,
                "access_can_withdraw": False,
                "access_detail": self._crypto_scrub(error.message),
            }
        values["access_passed"] = bool(
            values["access_can_trade"] and values["access_can_withdraw"] != "yes"
        )
        values["access_checked_at"] = fields.Datetime.now()
        self.sudo().with_context(crypto_change_apply=True).write(values)
        Log._crypto_log(
            "access_check",
            self.env._(
                "Access check of %(account)s: %(result)s.",
                account=self.name,
                result=self.env._("passed")
                if self._crypto_access_ok(fresh=False)
                else self.env._("not passed"),
            ),
            record=self,
            company=self.company_id,
            details={
                "can_read": values["access_can_read"],
                "can_trade": values["access_can_trade"],
                "can_withdraw": values["access_can_withdraw"],
                "detail": values["access_detail"],
            },
        )
        return self._crypto_access_ok(fresh=False)

    def _crypto_access_ok(self, fresh=True):
        """The last check passed (and, with ``fresh``, is less than 24 hours
        old) (R56, R64)."""
        self.ensure_one()
        if not self.access_checked_at or not self.access_passed:
            return False
        if self.access_can_withdraw == "unknown" and not self.withdraw_attested:
            return False
        if fresh and fields.Datetime.now() - self.access_checked_at >= CHECK_MAX_AGE:
            return False
        return True

    def _crypto_checked_today(self):
        """R64: a passed check of less than 24 hours, made today in the
        company's time zone (the engine checks again before the first live
        order of a day)."""
        self.ensure_one()
        if not self._crypto_access_ok(fresh=True):
            return False
        tz = self.company_id._crypto_tz()
        today = local_datetime(fields.Datetime.now(), tz).date()
        return local_datetime(self.access_checked_at, tz).date() == today

    def _crypto_used_on(self, date, exclude=None):
        """Value of the conversions of a day counted in the daily maximum:
        those that reached submitted or later (R57)."""
        self.ensure_one()
        domain = [
            ("exchange_account_id", "=", self.id),
            ("submitted_date", "=", date),
            ("state", "in", ("submitted", "partially_filled", "filled")),
        ]
        if exclude:
            domain.append(("id", "not in", exclude.ids))
        conversions = self.env["account.crypto.conversion"].sudo().search(domain)
        return sum(
            (to_decimal(conversion.limit_value) for conversion in conversions),
            Decimal(0),
        )

    def _crypto_back_to_dry_run(self, reason):
        """A failed check puts the account back in dry run and alerts the
        administrators (R64). Going back to the safe state needs nobody's
        approval."""
        self.ensure_one()
        self.sudo().with_context(crypto_change_apply=True).write({"dry_run": True})
        self.env["account.crypto.log"]._crypto_log(
            "access_check",
            self.env._(
                "%(account)s is back in dry run: %(reason)s",
                account=self.name,
                reason=reason,
            ),
            record=self,
            company=self.company_id,
        )
        self._crypto_alert_admins(
            self.env._("Exchange account back in dry run"), reason
        )

    def _crypto_key_refused(self, code, message):
        """Issue #292: after a final ``auth`` or ``permission`` error, the
        account goes back to dry run and out of real sales, the
        administrators get an activity that says why and the log records
        it. Done once: while the refusal stands, the engine leaves the
        account's rules alone (``_crypto_blocker``). Returns whether the
        account was stopped now."""
        self.ensure_one()
        if code not in KEY_REFUSALS or self.key_refused_at:
            return False
        message = self._crypto_scrub(message or "")
        self.sudo().with_context(crypto_change_apply=True).write(
            {
                "dry_run": True,
                "access_passed": False,
                "key_refused_at": fields.Datetime.now(),
                "key_refused_reason": message,
            }
        )
        reason = self.env._(
            "the exchange refused the key or one of its permissions (%(code)s): "
            "%(message)s. Check the key and its permissions with “Check "
            "permissions”; then a person can turn off dry run.",
            code=code,
            message=message.rstrip(". "),
        )
        self.env["account.crypto.log"]._crypto_log(
            "refusal",
            self.env._(
                "%(account)s goes back to dry run: %(reason)s",
                account=self.name,
                reason=reason,
            ),
            record=self,
            company=self.company_id,
            details={"code": code, "message": message},
        )
        self._crypto_alert_admins(
            self.env._("The exchange refused the key"),
            self.env._(
                "%(account)s goes back to dry run: %(reason)s",
                account=self.name,
                reason=reason,
            ),
        )
        return True

    def _crypto_admin_users(self):
        self.ensure_one()
        return (
            self.env.ref(ADMIN_GROUP)
            .sudo()
            .all_user_ids.filtered(
                lambda user: user.active and self.company_id in user.company_ids
            )
        )

    def _crypto_alert_admins(self, summary, note, record=None):
        self.ensure_one()
        record = (record or self).sudo()
        for user in self._crypto_admin_users():
            record.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=summary,
                note=note,
                user_id=user.id,
            )

    # ------------------------------------------------------------------
    # keys never leave the account (R63)
    def _crypto_scrub(self, text):
        if not text:
            return text or ""
        text = str(text)
        for account in self:
            secrets = account.sudo().read(SECRETS)[0] if account.id else {}
            for name in SECRETS:
                value = secrets.get(name)
                if value and len(value) >= 4:
                    text = text.replace(value, MASK)
        return text

    def _crypto_clean_params(self, params):
        if not params:
            return {}
        if isinstance(params, list | tuple):
            params = dict(params)
        if not isinstance(params, dict):
            return {"body": self._crypto_scrub(str(params))}
        return {
            key: self._crypto_scrub(str(value))
            for key, value in params.items()
            if str(key).lower() not in HIDDEN_PARAMS
        }

    # ------------------------------------------------------------------
    # HTTP (R5, R65, R66, R89)
    def _crypto_base_url(self):
        return ""

    def _crypto_http_request(
        self,
        method,
        path,
        params=None,
        data=None,
        headers=None,
        timeout=15,
        log_kind=None,
        log_params=None,
    ):
        """The only way connectors reach the network. Refuses any path that
        is not in ``_crypto_allowed_paths()`` before any network access (R65)
        and logs every call without keys, signatures or nonces (R66)."""
        self.ensure_one()
        if path not in (self._crypto_allowed_paths() or set()):
            raise CryptoConnectorError(
                "permission",
                self.env._("Path not allowed by design: %s", path),
                False,
            )
        start = time.monotonic()
        status = 0
        try:
            response = self._crypto_http_send(
                method,
                self._crypto_base_url() + path,
                params=params,
                data=data,
                headers=headers or {},
                timeout=timeout,
            )
            status = getattr(response, "status_code", 0) or 0
            return response
        except requests.Timeout as error:
            raise CryptoConnectorError(
                "unknown", self.env._("The exchange did not answer in time."), True
            ) from error
        except requests.RequestException as error:
            raise CryptoConnectorError(
                "unavailable", self._crypto_scrub(str(error)), True
            ) from error
        finally:
            self.env["account.crypto.log"]._crypto_log(
                log_kind or self.env.context.get("crypto_log_kind") or "status",
                self.env._(
                    "%(method)s %(path)s: HTTP %(status)s",
                    method=method,
                    path=path,
                    status=status or "-",
                ),
                record=self,
                company=self.company_id,
                request_method=method,
                request_path=path,
                request_params=self._crypto_clean_params(
                    log_params if log_params is not None else (params or data)
                ),
                http_status=status,
                duration=round(time.monotonic() - start, 3),
            )

    def _crypto_http_send(self, method, url, **kwargs):
        """The network transport. Tests replace it with a fake server; while
        Odoo runs tests, it refuses to open a connection (R89)."""
        if config["test_enable"] or odoo_module.current_test:
            raise CryptoConnectorError(
                "unavailable",
                self.env._("Network call blocked during tests"),
                False,
            )
        timeout = kwargs.pop("timeout", None) or 30
        return requests.request(  # pragma: no cover
            method, url, timeout=timeout, **kwargs
        )

    # ------------------------------------------------------------------
    # the interface of F.2; connector modules override each method and
    # dispatch on ``connector``
    def _crypto_not_implemented(self, method):
        connectors = dict(self._fields["connector"]._description_selection(self.env))
        raise CryptoConnectorError(
            "invalid",
            self.env._(
                "The connector %(connector)s does not implement %(method)s.",
                connector=connectors.get(self.connector, self.connector),
                method=method,
            ),
            False,
        )

    def _crypto_check_access(self):
        return self._crypto_not_implemented("_crypto_check_access")

    def _crypto_markets(self, coins):
        return self._crypto_not_implemented("_crypto_markets")

    def _crypto_ticker(self, coin, target):
        return self._crypto_not_implemented("_crypto_ticker")

    def _crypto_quote(self, coin, quantity, target):
        return self._crypto_not_implemented("_crypto_quote")

    def _crypto_sell(self, coin, quantity, target, quote, client_ref, validate_only):
        return self._crypto_not_implemented("_crypto_sell")

    def _crypto_status(self, order_ref, client_ref):
        return self._crypto_not_implemented("_crypto_status")

    def _crypto_cancel(self, order_ref):
        return self._crypto_not_implemented("_crypto_cancel")

    def _crypto_fees(self, coin, target):
        return self._crypto_not_implemented("_crypto_fees")

    def _crypto_balances(self):
        return self._crypto_not_implemented("_crypto_balances")

    def _crypto_movements(self, since, until):
        return self._crypto_not_implemented("_crypto_movements")

    def _crypto_allowed_paths(self):
        """The only endpoint paths the connector may call; none of them can
        move funds out of the account (R65). There is no withdrawal method
        in this interface, on purpose."""
        return set()

    def _crypto_supports_validation(self):
        """Whether ``_crypto_sell`` accepts ``validate_only`` (R56)."""
        return False

    # ------------------------------------------------------------------
    def _crypto_is_live(self):
        """Real orders only outside dry run; the simulator is always in dry
        run outside tests (R56, R90)."""
        self.ensure_one()
        if self.dry_run:
            return False
        if self.connector == "simulator" and not self.env.context.get(
            "crypto_simulator_live"
        ):
            return False
        return True

    def _crypto_place_for(self, coin):
        self.ensure_one()
        return self.place_ids.filtered(lambda place: place.coin_id == coin)[:1]

    def _crypto_journal_for(self, currency):
        self.ensure_one()
        return self.journal_ids.filtered(
            lambda journal: (journal.currency_id or journal.company_id.currency_id)
            == currency
        )[:1]

    def _crypto_scan_unknown_orders(self):
        """R60: trades on the exchange that no conversion knows are written
        to the log and shown on the account."""
        self.ensure_one()
        now = fields.Datetime.now()
        since = self.movements_scanned_until or (now - timedelta(days=1))
        try:
            rows = self._crypto_movements(since, now)
        except CryptoConnectorError as error:
            _logger.info("Movements of %s not read: %s", self.id, error.code)
            return
        Conversion = self.env["account.crypto.conversion"].sudo()
        known = set(
            Conversion.search([("exchange_account_id", "=", self.id)]).mapped(
                "order_ref"
            )
        )
        known |= set(
            self.env["account.crypto.conversion.fill"]
            .sudo()
            .search([("conversion_id.exchange_account_id", "=", self.id)])
            .mapped("ref")
        )
        coins = set(self.place_ids.coin_id.mapped("code"))
        found = list(self.unknown_orders or [])
        seen = {row.get("ref") for row in found}
        for row in rows or []:
            if row.get("kind") != "trade" or row.get("asset") not in coins:
                continue
            ref = row.get("order_ref") or row.get("ref")
            if not ref or ref in known or ref in seen:
                continue
            item = {
                "ref": ref,
                "time": fields.Datetime.to_string(row.get("time"))
                if row.get("time")
                else "",
                "asset": row.get("asset"),
                "amount": str(row.get("amount")),
            }
            found.append(item)
            seen.add(ref)
            self.env["account.crypto.log"]._crypto_log(
                "unknown_order",
                self.env._(
                    "Unknown order on the exchange: %(ref)s (%(amount)s %(asset)s).",
                    ref=ref,
                    amount=item["amount"],
                    asset=item["asset"],
                ),
                record=self,
                company=self.company_id,
                details=item,
            )
        self.sudo().with_context(crypto_change_apply=True).write(
            {"unknown_orders": found, "movements_scanned_until": now}
        )

    def action_unknown_orders_reviewed(self):
        self._crypto_check_admin()
        for account in self:
            self.env["account.crypto.log"]._crypto_log(
                "unknown_order",
                self.env._(
                    "%(user)s reviewed the unknown orders: %(refs)s",
                    user=self.env.user.name,
                    refs=", ".join(
                        row.get("ref", "") for row in account.unknown_orders
                    ),
                ),
                record=account,
                company=account.company_id,
            )
            account.sudo().write({"unknown_orders": False})
        return True

    def action_open_conversions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Conversions"),
            "res_model": "account.crypto.conversion",
            "view_mode": "list,form",
            "domain": [("exchange_account_id", "=", self.id)],
        }

    def action_open_log(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Crypto log"),
            "res_model": "account.crypto.log",
            "view_mode": "list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
        }
