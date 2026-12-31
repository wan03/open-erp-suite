# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Conversion rules, the queue and the engine (spec R53, R54, R56, R57,
R59)."""

import datetime
import json
import logging
from decimal import ROUND_DOWN, Decimal

import psycopg2

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules import module as odoo_module

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    decimal_text,
    local_datetime,
    quantity_to_decimal,
    quantize_money,
    to_decimal,
    utc_naive,
)

from .errors import KEY_REFUSALS, CryptoConnectorError

_logger = logging.getLogger(__name__)

PROTECTED = [
    "coin_id",
    "exchange_account_id",
    "target_kind",
    "target_currency_id",
    "target_coin_id",
    "share_pct",
    "trigger",
    "threshold_unit",
    "threshold_amount",
    "threshold_quantity_text",
    "interval_number",
    "interval_unit",
    "time_of_day",
    "min_keep_text",
    "active",
]
# states of a conversion that has not reached the exchange yet
PRE_SEND = ("draft", "quoted", "price_moved", "limit_reached", "waiting_funds")
IN_FLIGHT = ("submitted", "partially_filled")
REFERENCE_MAX_AGE = datetime.timedelta(minutes=10)
FUNDS_RETRY = datetime.timedelta(minutes=60)


def _commit(env):
    """Commit between the engine's steps (R60: the client reference is saved
    before the order is sent, and the answer before anything else), except
    while tests run. Outside a scheduled job, the cron helper just commits."""
    if not odoo_module.current_test:
        env["ir.cron"].sudo()._commit_progress()


class AccountCryptoConversionRule(models.Model):
    _name = "account.crypto.conversion.rule"
    _description = "Conversion rule"
    _inherit = ["mail.thread", "account.crypto.protected.mixin"]
    _order = "company_id, coin_id"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", required=True, tracking=True
    )
    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account",
        required=True,
        check_company=True,
        tracking=True,
    )
    target_kind = fields.Selection(
        [("money", "Money"), ("coin", "Another crypto asset")],
        string="Sell into",
        required=True,
        default="money",
        tracking=True,
    )
    target_currency_id = fields.Many2one(
        "res.currency", string="Target currency", tracking=True
    )
    target_coin_id = fields.Many2one(
        "account.crypto.coin", string="Target crypto asset", tracking=True
    )
    share_pct = fields.Float(
        string="Share of each receipt to convert (%)",
        digits=(16, 2),
        default=100.0,
        tracking=True,
    )
    trigger = fields.Selection(
        [
            ("on_receipt", "On receipt"),
            ("threshold", "Above an amount"),
            ("schedule", "Scheduled"),
        ],
        required=True,
        default="on_receipt",
        tracking=True,
    )
    threshold_unit = fields.Selection(
        [("amount", "Company currency amount"), ("quantity", "Crypto quantity")],
        default="amount",
        tracking=True,
    )
    threshold_amount = fields.Monetary(tracking=True)
    threshold_quantity_text = fields.Char(string="Threshold quantity", tracking=True)
    interval_number = fields.Integer(string="Every", default=1, tracking=True)
    interval_unit = fields.Selection(
        [("days", "Days"), ("weeks", "Weeks")], default="days", tracking=True
    )
    time_of_day = fields.Float(
        help="Hour of the day in the company's time zone.", tracking=True
    )
    next_run = fields.Datetime(readonly=True, copy=False)
    min_keep_text = fields.Char(
        string="Minimum balance to keep",
        help="Quantity at the exchange place that is never sold.",
        tracking=True,
    )
    active = fields.Boolean(default=True, tracking=True)
    status_message = fields.Char(string="Status", compute="_compute_status_message")
    last_run_message = fields.Char(readonly=True, copy=False)
    last_run_at = fields.Datetime(readonly=True, copy=False)
    queue_display = fields.Char(
        string="Conversion queue", compute="_compute_queue_display"
    )
    conversion_ids = fields.One2many("account.crypto.conversion", "rule_id")
    refused_conversion_id = fields.Many2one(
        "account.crypto.conversion",
        string="Conversion refused by the exchange",
        readonly=True,
        copy=False,
        help="The exchange refused this conversion's order; the same queue is not "
        "sent again until the queue, the rule or the market changes, or a person "
        "retries.",
    )
    refused_fingerprint = fields.Char(readonly=True, copy=False)

    _one_active_rule = models.UniqueIndex(
        "(company_id, coin_id) WHERE active IS TRUE",
        "A company has one active conversion rule per crypto asset.",
    )

    # ------------------------------------------------------------------
    @api.depends("coin_id", "target_currency_id", "target_coin_id", "target_kind")
    def _compute_display_name(self):
        for rule in self:
            target = rule._crypto_target_code()
            rule.display_name = f"{rule.coin_id.code or ''} → {target}"

    def _crypto_target_code(self):
        self.ensure_one()
        if self.target_kind == "coin":
            return self.target_coin_id.code or ""
        return self.target_currency_id.name or ""

    @api.constrains(
        "share_pct",
        "target_kind",
        "target_currency_id",
        "target_coin_id",
        "trigger",
        "threshold_amount",
        "threshold_quantity_text",
        "threshold_unit",
        "interval_number",
        "time_of_day",
        "min_keep_text",
    )
    def _check_values(self):
        for rule in self:
            if not 1 <= rule.share_pct <= 100:
                raise ValidationError(
                    self.env._("The share to convert is between 1 and 100 %.")
                )
            if rule.target_kind == "money" and not rule.target_currency_id:
                raise ValidationError(self.env._("Choose the target currency."))
            if rule.target_kind == "coin" and (
                not rule.target_coin_id or rule.target_coin_id == rule.coin_id
            ):
                raise ValidationError(
                    self.env._("Choose another crypto asset as the target.")
                )
            if rule.trigger == "threshold":
                if rule.threshold_unit == "quantity":
                    if rule.coin_id._crypto_parse(rule.threshold_quantity_text) <= 0:
                        raise ValidationError(
                            self.env._("The threshold quantity must be positive.")
                        )
                elif rule.threshold_amount <= 0:
                    raise ValidationError(
                        self.env._("The threshold amount must be positive.")
                    )
            if rule.trigger == "schedule" and (
                rule.interval_number < 1 or not 0 <= rule.time_of_day < 24
            ):
                raise ValidationError(
                    self.env._(
                        "A schedule runs every one or more days or weeks, at an hour "
                        "between 00:00 and 23:59."
                    )
                )
            if rule.min_keep_text:
                rule.coin_id._crypto_parse(rule.min_keep_text)

    def _crypto_protected_fields(self):
        return PROTECTED

    @api.model_create_multi
    def create(self, vals_list):
        """A new active rule is an activation: with the two-person rule, or
        when made by a treasury manager, the rule is created inactive and
        its activation waits for approval (R62)."""
        activate = []
        guarded = not self.env.context.get("crypto_change_apply")
        Request = self.env["account.crypto.change.request"]
        for vals in vals_list:
            company = self.env["res.company"].browse(
                vals.get("company_id") or self.env.company.id
            )
            wait = (
                guarded
                and vals.get("active", True)
                and (company.crypto_two_person or not Request._crypto_is_admin())
            )
            if wait:
                vals["active"] = False
            activate.append(wait)
        rules = super().create(vals_list)
        for rule, wait in zip(rules, activate, strict=True):
            rule._crypto_schedule_next()
            if wait:
                rule.write({"active": True})
        return rules

    def write(self, vals):
        if len(self) > 1 and set(vals) & set(PROTECTED):
            for rule in self:
                rule.write(vals)
            return True
        if len(self) == 1:
            vals = self._crypto_guarded_write(vals)
            if not vals:
                return True
        result = super().write(vals)
        if {"trigger", "interval_number", "interval_unit", "time_of_day"} & set(vals):
            for rule in self:
                rule._crypto_schedule_next(reset=True)
        return result

    # ------------------------------------------------------------------
    # status shown on the rule
    def _crypto_blocker(self):
        """Why the engine leaves this rule alone, or False (R56)."""
        self.ensure_one()
        company = self.company_id
        account = self.exchange_account_id
        coin = self.coin_id
        if not company.crypto_live_conversions:
            return self.env._("Real conversions are turned off")
        if (
            self.env["account.crypto.coin.setting"]._crypto_on_receipt(company, coin)
            != "convert"
        ):
            return self.env._(
                "%s is set to hold: the system never sells it.", coin.code
            )
        if not self.active:
            return self.env._("The rule is not active")
        if not account.enabled:
            return self.env._("The exchange account is not active")
        if account.key_refused_at:
            # issue #292: nothing, not even a simulation, until a check passes
            return self.env._(
                "The exchange refused the key of %s: check its permissions.",
                account.name,
            )
        if not account._crypto_place_for(coin):
            return self.env._("The exchange account has no place for %s.", coin.code)
        if self.target_kind == "money" and not account._crypto_journal_for(
            self.target_currency_id
        ):
            return self.env._(
                "The exchange account has no money journal in %s.",
                self.target_currency_id.name,
            )
        if self.target_kind == "coin" and not account._crypto_place_for(
            self.target_coin_id
        ):
            return self.env._(
                "The exchange account has no place for %s.", self.target_coin_id.code
            )
        return False

    def _compute_status_message(self):
        for rule in self:
            rule.status_message = (
                (rule._crypto_blocker() if rule.id else False)
                or (rule.refused_conversion_id and rule._crypto_hold_message())
                or rule.last_run_message
                or False
            )

    def _compute_queue_display(self):
        for rule in self:
            rule.queue_display = (
                f"{rule.coin_id._crypto_format(rule._crypto_queue())} "
                f"{rule.coin_id.code}"
                if rule.coin_id and rule.id
                else ""
            )

    def _crypto_note(self, message):
        self.ensure_one()
        self.sudo().write(
            {"last_run_message": message, "last_run_at": fields.Datetime.now()}
        )

    # ------------------------------------------------------------------
    # the queue (R53)
    @api.model
    def _crypto_queued_atomic(self, company, coin):
        Movement = self.env["account.crypto.movement"]
        Movement.flush_model(
            ["company_id", "coin_id", "kind", "state", "crypto_queue_atomic"]
        )
        self.env.cr.execute(
            """
            SELECT COALESCE(SUM(crypto_queue_atomic::numeric), 0)
              FROM account_crypto_movement
             WHERE company_id = %s AND coin_id = %s AND kind = 'receipt'
               AND state = 'posted' AND crypto_queue_atomic IS NOT NULL
            """,
            [company.id, coin.id],
        )
        return int(self.env.cr.fetchone()[0])

    @api.model
    def _crypto_taken_atomic(self, company, coin):
        """What conversions took from the queue: the quantity sent of those
        still at the exchange, and what filled of those that are closed."""
        conversions = (
            self.env["account.crypto.conversion"]
            .sudo()
            .search([("company_id", "=", company.id), ("coin_id", "=", coin.id)])
        )
        taken = 0
        for conversion in conversions:
            if conversion.closed:
                taken += int(conversion.filled_atomic or 0)
            elif conversion.state in IN_FLIGHT:
                taken += max(
                    int(conversion.quantity_atomic or 0),
                    int(conversion.filled_atomic or 0),
                )
        return taken

    def _crypto_queue(self):
        self.ensure_one()
        return max(
            self._crypto_queued_atomic(self.company_id, self.coin_id)
            - self._crypto_taken_atomic(self.company_id, self.coin_id),
            0,
        )

    # ------------------------------------------------------------------
    # schedule (R54)
    def _crypto_local_now(self):
        return local_datetime(fields.Datetime.now(), self.company_id._crypto_tz())

    def _crypto_interval(self):
        days = self.interval_number or 1
        if self.interval_unit == "weeks":
            days *= 7
        return datetime.timedelta(days=days)

    def _crypto_schedule_next(self, reset=False):
        self.ensure_one()
        if self.trigger != "schedule":
            if self.next_run:
                self.sudo().with_context(crypto_change_apply=True).next_run = False
            return
        if self.next_run and not reset:
            return
        tz = self.company_id._crypto_tz()
        local_now = self._crypto_local_now().replace(tzinfo=None)
        hours = int(self.time_of_day)
        minutes = int(round((self.time_of_day - hours) * 60))
        local = datetime.datetime.combine(
            local_now.date(), datetime.time(hours, min(minutes, 59))
        )
        if local <= local_now:
            local += datetime.timedelta(days=1)
        self.sudo().with_context(crypto_change_apply=True).next_run = utc_naive(
            local, tz
        )

    def _crypto_advance_schedule(self):
        self.ensure_one()
        if self.trigger != "schedule" or not self.next_run:
            return
        now = fields.Datetime.now()
        tz = self.company_id._crypto_tz()
        local = local_datetime(self.next_run, tz).replace(tzinfo=None)
        while utc_naive(local, tz) <= now:
            local += self._crypto_interval()
        self.sudo().with_context(crypto_change_apply=True).next_run = utc_naive(
            local, tz
        )

    # ------------------------------------------------------------------
    # values
    def _crypto_rate(self, currency, date):
        return self.env["account.crypto.movement"]._crypto_rate(
            currency, self.company_id, date
        )

    def _crypto_today(self):
        return self._crypto_local_now().date()

    def _crypto_unit_value(self, reference):
        """Company currency per whole coin at the reference price."""
        self.ensure_one()
        today = self._crypto_today()
        if self.target_kind == "money":
            return CONTEXT.multiply(
                reference, self._crypto_rate(self.target_currency_id, today)
            )
        price = self.env["account.crypto.price"]._crypto_latest(
            self.company_id, self.target_coin_id, fields.Datetime.now()
        )
        if not price:
            raise UserError(
                self.env._("There is no price of %s.", self.target_coin_id.code)
            )
        return CONTEXT.multiply(
            CONTEXT.multiply(reference, price._crypto_value()),
            self._crypto_rate(price.quote_currency_id, today),
        )

    def _crypto_value_of(self, atomic, unit_value):
        return quantize_money(
            CONTEXT.multiply(
                quantity_to_decimal(atomic, self.coin_id.decimals), unit_value
            ),
            self.company_id.currency_id,
        )

    def _crypto_fit(self, atomic, limit, unit_value, step):
        """The largest step-rounded quantity, at most ``atomic``, whose value
        is at most ``limit`` (R57)."""
        if unit_value <= 0:
            return atomic
        if self._crypto_value_of(atomic, unit_value) <= limit:
            return atomic
        whole = CONTEXT.divide(to_decimal(limit), unit_value)
        fitted = int(
            whole.scaleb(self.coin_id.decimals).to_integral_value(rounding=ROUND_DOWN)
        )
        fitted = min(fitted - fitted % step, atomic)
        while fitted > 0 and self._crypto_value_of(fitted, unit_value) > limit:
            fitted -= step
        return max(fitted, 0)

    def _crypto_reference(self, ticker):
        """R57: the ticker's bid when the quote is taken, or the price of the
        last receipt when the ticker is older than ten minutes."""
        bid = to_decimal(ticker.get("bid")) if ticker else Decimal(0)
        when = ticker.get("time") if ticker else None
        if bid > 0 and when and fields.Datetime.now() - when <= REFERENCE_MAX_AGE:
            return bid
        receipt = (
            self.env["account.crypto.movement"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("coin_id", "=", self.coin_id.id),
                    ("kind", "=", "receipt"),
                    ("state", "=", "posted"),
                    ("price_id", "!=", False),
                ],
                order="time desc, id desc",
                limit=1,
            )
        )
        if receipt:
            return receipt.price_id._crypto_value()
        return bid

    def _crypto_market(self, account):
        code = self.coin_id.code
        target = self._crypto_target_code()
        markets = account._crypto_markets([code]) or {}
        found = markets.get(code)
        if isinstance(found, dict):
            found = [found]
        for market in found or []:
            if market.get("target") == target:
                return market
        return None

    # ------------------------------------------------------------------
    # the engine (R59)
    @api.model
    def _cron_run_conversions(self):
        """Cron "Criptoactivos: ejecutar conversiones": follow the orders at
        the exchanges, then run every active rule whose trigger is due."""
        Conversion = self.env["account.crypto.conversion"].sudo()
        for conversion in Conversion.search(
            [("closed", "=", False), ("state", "in", IN_FLIGHT)], order="id"
        ):
            conversion._crypto_step(conversion._crypto_poll)
        for conversion in Conversion.search(
            [("closed", "=", True), ("needs_posting", "=", True)], order="id"
        ):
            conversion._crypto_step(conversion._crypto_post_movement)
        for rule in self.sudo().search([("active", "=", True)], order="id"):
            rule._crypto_run()
        accounts = (
            self.env["account.crypto.exchange.account"]
            .sudo()
            .search([("enabled", "=", True), ("dry_run", "=", False)])
        )
        for account in accounts:
            if account._crypto_is_live():
                self._crypto_step_call(account._crypto_scan_unknown_orders, account)
        return True

    def _crypto_step_call(self, func, record):
        """Run one step in a savepoint; an error is logged, never raised,
        and the other rules still run."""
        try:
            with self.env.cr.savepoint():
                result = func()
        except Exception as error:  # any error: logged, the next rule still runs
            message = str(error.args[0] if error.args else error)
            account = getattr(record, "exchange_account_id", None)
            if record._name == "account.crypto.exchange.account":
                account = record
            if account:
                message = account._crypto_scrub(message)
            _logger.info("Crypto conversion step failed on %s: %s", record, message)
            self.env["account.crypto.log"]._crypto_log(
                "error",
                message,
                record=record,
                company=record.company_id,
            )
            if (
                account
                and isinstance(error, CryptoConnectorError)
                and error.code in KEY_REFUSALS
                and not error.retryable
            ):
                # issue #292: a refused key stops the account, on any call
                account.sudo()._crypto_key_refused(error.code, message)
            if record._name == self._name:
                record._crypto_note(message)
            _commit(self.env)
            return None
        _commit(self.env)
        return result

    def _crypto_run(self):
        """One run of a rule: prepare (and reserve) a conversion, send it,
        then follow it, each step committed on its own (R59, R60)."""
        self.ensure_one()
        conversion = self._crypto_step_call(self._crypto_prepare, self)
        if not conversion:
            return None
        conversion._crypto_step(conversion._crypto_send)
        # follow at once only an order the exchange acknowledged; after an
        # unclear answer, the next run asks by client reference (R60)
        if (
            conversion.order_ref
            and conversion.state in IN_FLIGHT
            and not conversion.closed
        ):
            conversion._crypto_step(conversion._crypto_poll)
        return conversion

    def action_run_now(self):
        for rule in self:
            rule._crypto_run()
        return True

    def action_retry(self):
        """Issue #292: a person retries a queue the exchange refused; the
        log names them."""
        if not self.env.user.has_group("account_crypto_ledger.group_crypto_manager"):
            raise AccessError(
                self.env._("Only crypto treasury managers retry a refused queue.")
            )
        for rule in self:
            refused = rule.refused_conversion_id
            if refused:
                self.env["account.crypto.log"]._crypto_log(
                    "retry",
                    self.env._(
                        "%(user)s retried the queue the exchange refused in "
                        "%(name)s.",
                        user=self.env.user.name,
                        name=refused.name,
                    ),
                    record=rule,
                    company=rule.company_id,
                    details={"conversion": refused.name},
                )
                rule._crypto_lift_hold()
        return self.action_run_now()

    # ------------------------------------------------------------------
    # a refused order holds its queue (issue #292)
    def _crypto_refusal_fingerprint(self, queue, market):
        """What must change before a refused queue is sent again: the
        queue, the rule's settings or the market."""
        self.ensure_one()
        settings = {}
        for name in PROTECTED:
            value = self[name]
            settings[name] = value.id if isinstance(value, models.BaseModel) else value
        return json.dumps(
            {
                "queue": str(queue),
                "rule": settings,
                "market": {
                    str(key): str(value) for key, value in (market or {}).items()
                },
            },
            sort_keys=True,
            default=str,
        )

    def _crypto_hold_message(self):
        self.ensure_one()
        refused = self.refused_conversion_id
        return self.env._(
            "The exchange refused %(name)s: %(reason)s. The same queue is not sent "
            "again until the queue, the rule or the market changes, or a person "
            "retries.",
            name=refused.name,
            reason=(refused.error or "").rstrip(". "),
        )

    def _crypto_hold_refused(self, conversion, code, message):
        self.ensure_one()
        self.sudo().with_context(crypto_change_apply=True).write(
            {
                "refused_conversion_id": conversion.id,
                "refused_fingerprint": self._crypto_refusal_fingerprint(
                    int(conversion.queue_atomic or 0), conversion.market_data
                ),
            }
        )
        summary = self._crypto_hold_message()
        self.env["account.crypto.log"]._crypto_log(
            "refusal",
            summary,
            record=conversion,
            company=self.company_id,
            details={"code": code, "message": message},
        )
        self._crypto_note(summary)

    def _crypto_lift_hold(self):
        self.ensure_one()
        if self.refused_conversion_id or self.refused_fingerprint:
            self.sudo().with_context(crypto_change_apply=True).write(
                {"refused_conversion_id": False, "refused_fingerprint": False}
            )

    def _crypto_held(self, queue, market):
        """Whether the queue the exchange refused is unchanged; once
        anything changed, the hold is lifted."""
        self.ensure_one()
        if not self.refused_conversion_id:
            return False
        if self.refused_fingerprint == self._crypto_refusal_fingerprint(queue, market):
            self._crypto_note(self._crypto_hold_message())
            return True
        self._crypto_lift_hold()
        return False

    def _crypto_lock(self):
        """Two workers never prepare the same rule at once."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute(
                    "SELECT id FROM account_crypto_conversion_rule WHERE id = %s "
                    "FOR NO KEY UPDATE NOWAIT",
                    [self.id],
                )
        except psycopg2.errors.LockNotAvailable:
            return False
        return True

    def _crypto_open_conversion(self):
        return (
            self.env["account.crypto.conversion"]
            .sudo()
            .search([("rule_id", "=", self.id), ("closed", "=", False)], limit=1)
        )

    def _crypto_due(self, queue, queue_value):
        if self.trigger == "on_receipt":
            return True
        if self.trigger == "threshold":
            if self.threshold_unit == "quantity":
                return queue >= self.coin_id._crypto_parse(self.threshold_quantity_text)
            return queue_value >= to_decimal(self.threshold_amount)
        return bool(self.next_run and fields.Datetime.now() >= self.next_run)

    def _crypto_prepare(self):
        """Steps 1 to 4 of R59; returns the conversion reserved for sending,
        or None."""
        self.ensure_one()
        if not self._crypto_lock():
            return None
        conversion = self._crypto_open_conversion()
        if conversion.state in IN_FLIGHT:
            return None  # at the exchange: followed by _crypto_poll
        blocker = self._crypto_blocker()
        if blocker:
            self._crypto_note(blocker)
            return None
        account = self.exchange_account_id.sudo()
        funds = self._crypto_funds(account, conversion)
        if not funds:
            return None
        queue, usable = funds
        sizing = self._crypto_size(account, queue, usable)
        if not sizing:
            return None
        market, quantity, step, minimum = sizing
        if not conversion and self._crypto_held(queue, market):
            return None
        ticker = account._crypto_ticker(self.coin_id.code, self._crypto_target_code())
        self._crypto_log_ticker(account, ticker)
        reference = self._crypto_reference(ticker)
        if reference <= 0:
            raise UserError(self.env._("The exchange gave no price."))
        unit_value = self._crypto_unit_value(reference)
        queue_value = self._crypto_value_of(queue, unit_value)
        if not conversion and not self._crypto_due(queue, queue_value):
            self._crypto_note(self.env._("The trigger is not due yet."))
            return None
        if self.trigger == "schedule" and not conversion:
            self._crypto_advance_schedule()
        if account.limit_max_conversion:
            quantity = self._crypto_fit(
                quantity, to_decimal(account.limit_max_conversion), unit_value, step
            )
        value = self._crypto_value_of(quantity, unit_value)
        if account.limit_min_conversion and value < to_decimal(
            account.limit_min_conversion
        ):
            self._crypto_note(
                self.env._(
                    "The queue is worth %(value)s, below the minimum per "
                    "conversion: waiting for more.",
                    value=value,
                )
            )
            return None
        if not conversion:
            Conversion = self.env["account.crypto.conversion"].sudo()
            last = Conversion.search(
                [("rule_id", "=", self.id)], order="id desc", limit=1
            )
            if self._crypto_unchanged_simulation(last, quantity, queue):
                self._crypto_note(
                    self.env._("Already simulated; the queue has not changed.")
                )
                return None
            conversion = Conversion._crypto_create(self, queue, {"state": "draft"})
        conversion.write(
            {
                "quantity_atomic": str(quantity),
                "queue_atomic": str(queue),
                "reference_price": decimal_text(reference),
                "market": market.get("market"),
                "market_data": {
                    str(key): str(value) for key, value in market.items()
                },
            }
        )
        return self._crypto_quote_and_reserve(
            account, conversion, (quantity, reference, unit_value, step, minimum)
        )

    def _crypto_funds(self, account, conversion):
        """The queue and the quantity the place can give (step 1 of R59), or
        None when there is nothing to sell yet."""
        coin = self.coin_id
        place = account._crypto_place_for(coin)
        queue = self._crypto_queue()
        balance = place._crypto_quantities().get(place.id, 0)
        keep = coin._crypto_parse(self.min_keep_text) if self.min_keep_text else 0
        usable = max(balance - keep, 0)
        if queue <= 0:
            if conversion:
                conversion._crypto_finish(
                    "cancelled", self.env._("The queue is empty.")
                )
            self._crypto_note(self.env._("Nothing to convert."))
            return None
        if usable <= 0:
            values = {
                "state": "waiting_funds",
                "funds_seen_atomic": str(balance),
                "waiting_since": fields.Datetime.now(),
            }
            if not conversion:
                self.env["account.crypto.conversion"].sudo()._crypto_create(
                    self, queue, values
                )
            elif conversion.state != "waiting_funds":
                conversion.write(values)
            self._crypto_note(
                self.env._(
                    "Waiting for funds: %(place)s holds no %(coin)s to sell.",
                    place=place.name,
                    coin=coin.code,
                )
            )
            return None
        if (
            conversion.state == "waiting_funds"
            and balance <= int(conversion.funds_seen_atomic or 0)
            and conversion.waiting_since
            and fields.Datetime.now() - conversion.waiting_since < FUNDS_RETRY
        ):
            return None
        return queue, usable

    def _crypto_size(self, account, queue, usable):
        """The market and the quantity that fits its step and minimum, or
        None."""
        market = self._crypto_market(account)
        if not market or market.get("status") != "online":
            self._crypto_note(
                self.env._(
                    "The exchange does not offer %(coin)s/%(target)s for this account.",
                    coin=self.coin_id.code,
                    target=self._crypto_target_code(),
                )
            )
            return None
        step = int(market.get("quantity_step") or 1)
        minimum = int(market.get("min_quantity") or 0)
        quantity = min(queue, usable)
        quantity -= quantity % step
        if quantity <= 0 or quantity < minimum:
            self._crypto_note(
                self.env._("The queue is below the market's minimum quantity.")
            )
            return None
        return market, quantity, step, minimum

    def _crypto_log_ticker(self, account, ticker):
        self.env["account.crypto.log"]._crypto_log(
            "ticker",
            self.env._(
                "Ticker %(coin)s/%(target)s: bid %(bid)s.",
                coin=self.coin_id.code,
                target=self._crypto_target_code(),
                bid=decimal_text(ticker.get("bid") or 0),
            ),
            record=account,
            company=self.company_id,
            details={
                key: decimal_text(ticker[key])
                for key in ("bid", "ask", "last")
                if ticker.get(key) is not None
            },
        )

    def _crypto_quote_and_reserve(self, account, conversion, sizing):
        """Steps 2 to 4 of R59: the day's room, the quote, then a simulation
        in dry run or the reservation that allows sending."""
        quantity, reference, unit_value, step, minimum = sizing
        fitted = self._crypto_fit_day(conversion, quantity, unit_value, step, minimum)
        if not fitted:
            return None
        live = account._crypto_is_live()
        if live and not account._crypto_checked_today():
            if not account._crypto_run_access_check():
                account._crypto_back_to_dry_run(
                    self.env._("the daily access check did not pass.")
                )
                live = False
        if not conversion._crypto_take_quote(fitted, reference):
            return None
        if not live:
            conversion._crypto_simulate()
            self._crypto_note(self.env._("Simulated (dry run)."))
            return None
        if not conversion._crypto_reserve(unit_value, step, minimum):
            return None
        self._crypto_note(self.env._("Order sent for %s.", conversion.quantity_display))
        return conversion

    def _crypto_unchanged_simulation(self, last, quantity, queue=None):
        """In dry run, the same queue is simulated once, not every run."""
        if not last or last.state != "simulated":
            return False
        if queue is not None and int(last.queue_atomic or 0) != queue:
            return False
        return int(last.quantity_atomic or 0) == quantity

    def _crypto_fit_day(self, conversion, quantity, unit_value, step, minimum):
        """R57: reduce the quantity to fit the day's room, or leave it for
        the next day."""
        account = self.exchange_account_id
        if not account.limit_max_day:
            return quantity
        used = account._crypto_used_on(self._crypto_today(), exclude=conversion)
        room = to_decimal(account.limit_max_day) - used
        fitted = self._crypto_fit(quantity, room, unit_value, step) if room > 0 else 0
        too_small = (
            fitted <= 0
            or fitted < minimum
            or (
                account.limit_min_conversion
                and self._crypto_value_of(fitted, unit_value)
                < to_decimal(account.limit_min_conversion)
            )
        )
        if too_small:
            conversion.write({"state": "limit_reached"})
            self._crypto_note(
                self.env._(
                    "Daily limit reached: the conversion waits for the next day."
                )
            )
            return 0
        if fitted != quantity:
            conversion.write({"quantity_atomic": str(fitted)})
        return fitted
