# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""One sale of one coin through a connector, from quote to final state
(spec R58-R61)."""

import logging
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    decimal_text,
    format_quantity,
    local_datetime,
    quantity_to_decimal,
    quantize_money,
    to_decimal,
)

from .account_crypto_conversion_rule import IN_FLIGHT, PRE_SEND
from .errors import KEY_REFUSALS, ORDER_REFUSALS, CryptoConnectorError

_logger = logging.getLogger(__name__)

STATES = [
    ("draft", "Draft"),
    ("quoted", "Quoted"),
    ("submitted", "Submitted"),
    ("partially_filled", "Partially filled"),
    ("filled", "Filled"),
    ("simulated", "Simulated"),
    ("price_moved", "Price out of range"),
    ("limit_reached", "Daily limit reached"),
    ("waiting_funds", "Waiting for funds"),
    ("failed", "Failed"),
    ("cancelled", "Cancelled"),
]
HUNDRED = Decimal(100)


class AccountCryptoConversion(models.Model):
    _name = "account.crypto.conversion"
    _description = "Crypto conversion"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(default="/", readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, default=lambda s: s.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    rule_id = fields.Many2one(
        "account.crypto.conversion.rule", readonly=True, index=True
    )
    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account", required=True, readonly=True, index=True
    )
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", required=True, readonly=True
    )
    place_id = fields.Many2one("account.crypto.place", readonly=True)
    target_currency_id = fields.Many2one(
        "res.currency", string="Target currency", readonly=True
    )
    target_coin_id = fields.Many2one(
        "account.crypto.coin", string="Target crypto asset", readonly=True
    )
    target_code = fields.Char(string="Target", readonly=True)
    market = fields.Char(readonly=True)
    market_data = fields.Json(
        string="Market when prepared",
        readonly=True,
        copy=False,
        help="The market as the connector described it when the conversion was "
        "prepared; a refused order holds its queue until it changes.",
    )
    quantity_atomic = fields.Char(
        string="Quantity requested (atomic units)", default="0", readonly=True
    )
    queue_atomic = fields.Char(string="Queue when created", readonly=True)
    quantity_display = fields.Char(
        string="Quantity requested", compute="_compute_displays"
    )
    client_ref = fields.Char(
        string="Client reference", readonly=True, copy=False, index=True
    )
    quote_ref = fields.Char(string="Quote reference", readonly=True)
    quote_price = fields.Char(readonly=True)
    quote_gross = fields.Char(string="Quoted gross", readonly=True)
    quote_fee = fields.Char(string="Quoted fee", readonly=True)
    quote_fee_asset = fields.Char(readonly=True)
    quote_expires_at = fields.Datetime(readonly=True)
    quote_firm = fields.Boolean(readonly=True)
    reference_price = fields.Char(readonly=True)
    state = fields.Selection(
        STATES, required=True, default="draft", readonly=True, tracking=True
    )
    closed = fields.Boolean(
        readonly=True,
        copy=False,
        help="The conversion is final: nothing more happens at the exchange.",
    )
    attempts = fields.Integer(readonly=True)
    order_ref = fields.Char(string="Order reference", readonly=True, copy=False)
    submitted_at = fields.Datetime(readonly=True, copy=False)
    submitted_date = fields.Date(readonly=True, copy=False)
    limit_value = fields.Monetary(
        string="Value counted in the daily limit", readonly=True, copy=False
    )
    filled_atomic = fields.Char(
        string="Filled (atomic units)", default="0", readonly=True, copy=False
    )
    filled_display = fields.Char(string="Filled", compute="_compute_displays")
    average_price = fields.Char(readonly=True, copy=False)
    gross = fields.Char(readonly=True, copy=False)
    fee_total = fields.Char(string="Fees", readonly=True, copy=False)
    fees = fields.Json(string="Fees by asset", readonly=True, copy=False)
    closed_time = fields.Datetime(readonly=True, copy=False)
    fill_ids = fields.One2many(
        "account.crypto.conversion.fill", "conversion_id", string="Fills"
    )
    movement_id = fields.Many2one("account.crypto.movement", readonly=True, copy=False)
    needs_posting = fields.Boolean(readonly=True, copy=False)
    error = fields.Text(readonly=True, copy=False)
    funds_seen_atomic = fields.Char(readonly=True, copy=False)
    waiting_since = fields.Datetime(readonly=True, copy=False)

    _one_open_per_rule = models.UniqueIndex(
        "(rule_id) WHERE closed IS NOT TRUE AND rule_id IS NOT NULL",
        "A rule has one conversion in progress at a time.",
    )
    _client_ref_unique = models.UniqueIndex(
        "(client_ref) WHERE client_ref IS NOT NULL",
        "Each conversion has its own client reference.",
    )

    @api.depends("quantity_atomic", "filled_atomic", "coin_id")
    def _compute_displays(self):
        for conversion in self:
            coin = conversion.coin_id
            conversion.quantity_display = (
                f"{format_quantity(conversion.quantity_atomic or 0, coin.decimals)} "
                f"{coin.code}"
                if coin
                else ""
            )
            conversion.filled_display = (
                f"{format_quantity(conversion.filled_atomic or 0, coin.decimals)} "
                f"{coin.code}"
                if coin
                else ""
            )

    # ------------------------------------------------------------------
    @api.model
    def _crypto_create(self, rule, queue, values):
        account = rule.exchange_account_id
        conversion = self.sudo().create(
            {
                "company_id": rule.company_id.id,
                "rule_id": rule.id,
                "exchange_account_id": account.id,
                "coin_id": rule.coin_id.id,
                "place_id": account._crypto_place_for(rule.coin_id).id,
                "target_currency_id": rule.target_kind == "money"
                and rule.target_currency_id.id,
                "target_coin_id": rule.target_kind == "coin" and rule.target_coin_id.id,
                "target_code": rule._crypto_target_code(),
                "quantity_atomic": str(queue),
                "queue_atomic": str(queue),
                **values,
            }
        )
        # R58, R74: the client reference is saved before any call
        conversion.write(
            {
                "name": self.env["ir.sequence"]
                .sudo()
                .next_by_code("account.crypto.conversion")
                or "/",
                "client_ref": f"oes{rule.company_id.id}-{conversion.id}",
            }
        )
        return conversion

    def _crypto_log(self, kind, summary, details=None):
        self.ensure_one()
        self.env["account.crypto.log"]._crypto_log(
            kind,
            summary,
            record=self,
            company=self.company_id,
            details=details or {},
        )

    def _crypto_scrub(self, text):
        return self.exchange_account_id._crypto_scrub(text)

    def _crypto_finish(self, state, message=None, **values):
        self.ensure_one()
        values.update({"state": state, "closed": True})
        if message is not None:
            values["error"] = message
        self.write(values)

    def _crypto_after_refusal(self, code, message):
        """Issue #292: what follows a final refusal of the exchange. A
        refused key or permission stops the exchange account; a refused
        order (``min_size``, ``invalid``) holds the rule's queue."""
        self.ensure_one()
        if code in KEY_REFUSALS:
            self.exchange_account_id._crypto_key_refused(code, message)
        elif code in ORDER_REFUSALS and self.rule_id:
            self.rule_id._crypto_hold_refused(self, code, message)

    def _crypto_step(self, func):
        rule = self.env["account.crypto.conversion.rule"]
        return rule._crypto_step_call(func, self)

    # ------------------------------------------------------------------
    # quote (R59 steps 3 and 4)
    def _crypto_take_quote(self, quantity, reference):
        """Take a quote and check it against the reference price; returns
        whether it can be used."""
        self.ensure_one()
        account = self.exchange_account_id
        max_attempts = account.max_attempts or 3
        while True:
            quote = account._crypto_quote(self.coin_id.code, quantity, self.target_code)
            price = to_decimal(quote.get("price"))
            expires = quote.get("expires_at")
            if not expires and account.quote_validity:
                expires = fields.Datetime.add(
                    fields.Datetime.now(), seconds=account.quote_validity
                )
            values = {
                "quote_ref": quote.get("quote_ref") or False,
                "quote_price": decimal_text(price),
                "quote_gross": decimal_text(quote.get("gross") or 0),
                "quote_fee": decimal_text(quote.get("fee") or 0),
                "quote_fee_asset": quote.get("fee_asset") or False,
                "quote_expires_at": expires or False,
                "quote_firm": bool(quote.get("firm")),
            }
            self._crypto_log(
                "quote",
                self.env._(
                    "Quote for %(qty)s: %(price)s %(target)s per unit, gross "
                    "%(gross)s, fee %(fee)s.",
                    qty=self.quantity_display,
                    price=values["quote_price"],
                    target=self.target_code,
                    gross=values["quote_gross"],
                    fee=values["quote_fee"],
                ),
                details=values | {"quote_expires_at": str(expires or "")},
            )
            deviation = (
                abs(CONTEXT.divide(price - reference, reference)) * HUNDRED
                if reference
                else HUNDRED
            )
            if deviation > to_decimal(account.max_deviation_pct or 0):
                attempts = self.attempts + 1
                values.update({"attempts": attempts})
                if attempts >= max_attempts:
                    message = self.env._("The price moved more than allowed")
                    values.update({"state": "failed", "closed": True, "error": message})
                    self.write(values)
                    self._crypto_log(
                        "error",
                        self.env._(
                            "%(name)s failed: %(msg)s.", name=self.name, msg=message
                        ),
                    )
                    account._crypto_alert_admins(
                        self.env._("Conversion failed"),
                        self.env._(
                            "%(name)s: %(msg)s (%(dev)s %%).",
                            name=self.name,
                            msg=message,
                            dev=decimal_text(round(deviation, 2)),
                        ),
                        record=self,
                    )
                else:
                    values.update(
                        {
                            "state": "price_moved",
                            "error": self.env._(
                                "The quote differs %(dev)s %% from the reference "
                                "price.",
                                dev=decimal_text(round(deviation, 2)),
                            ),
                        }
                    )
                    self.write(values)
                return False
            firm_expired = (
                values["quote_firm"] and expires and expires <= fields.Datetime.now()
            )
            if firm_expired:
                # R59 step 4: an expired firm quote counts as an attempt
                attempts = self.attempts + 1
                self.write(values | {"attempts": attempts})
                if attempts >= max_attempts:
                    self._crypto_finish(
                        "failed", self.env._("The quotes expired before sending.")
                    )
                    return False
                continue
            values.update({"state": "quoted", "error": False})
            self.write(values)
            return True

    def _crypto_quote_dict(self):
        return {
            "quote_ref": self.quote_ref or None,
            "price": to_decimal(self.quote_price),
            "gross": to_decimal(self.quote_gross),
            "fee": to_decimal(self.quote_fee),
            "fee_asset": self.quote_fee_asset,
            "expires_at": self.quote_expires_at or None,
            "firm": self.quote_firm,
            "reference_price": to_decimal(self.reference_price),
            "max_deviation_pct": to_decimal(self.exchange_account_id.max_deviation_pct),
        }

    # ------------------------------------------------------------------
    # dry run (R56)
    def _crypto_simulate(self):
        self.ensure_one()
        account = self.exchange_account_id
        quantity = int(self.quantity_atomic)
        detail = ""
        if account._crypto_supports_validation():
            try:
                result = account._crypto_sell(
                    self.coin_id.code,
                    quantity,
                    self.target_code,
                    self._crypto_quote_dict(),
                    self.client_ref,
                    True,
                )
                detail = self._crypto_scrub(result.get("detail") or "")
            except CryptoConnectorError as error:
                message = self._crypto_scrub(error.message)
                self._crypto_finish("failed", message)
                self._crypto_log("error", message, {"code": error.code})
                if not error.retryable:
                    self._crypto_after_refusal(error.code, message)
                return
            if not result.get("accepted"):
                message = detail or self.env._("The exchange did not accept the order.")
                self._crypto_finish("failed", message)
                self._crypto_log("error", message)
                self._crypto_after_refusal("invalid", message)
                return
        self._crypto_finish("simulated", False)
        self._crypto_log(
            "simulated_order",
            self.env._(
                "Simulated order: sell %(qty)s for %(target)s at %(price)s, gross "
                "%(gross)s, fee %(fee)s.",
                qty=self.quantity_display,
                target=self.target_code,
                price=self.quote_price,
                gross=self.quote_gross,
                fee=self.quote_fee,
            ),
            {"detail": detail, "client_ref": self.client_ref},
        )

    # ------------------------------------------------------------------
    # reservation and sending (R57, R59 step 5, R60)
    def _crypto_reserve(self, unit_value, step, minimum):
        """Take the account's lock, check the day's room again with every
        conversion already at the exchange, then mark the conversion
        submitted; only one worker can do that (compare and set)."""
        self.ensure_one()
        account = self.exchange_account_id
        rule = self.rule_id
        cr = self.env.cr
        self.flush_recordset()
        # writing the row makes a concurrent reservation wait, then fail
        cr.execute(
            "UPDATE account_crypto_exchange_account "
            "SET limits_reserved_at = (now() at time zone 'UTC') WHERE id = %s",
            [account.id],
        )
        account.invalidate_recordset(["limits_reserved_at"])
        quantity = int(self.quantity_atomic)
        if account.limit_max_day:
            fitted = rule._crypto_fit_day(self, quantity, unit_value, step, minimum)
            if not fitted:
                return False
            if fitted != quantity:
                quantity = fitted
                reference = to_decimal(self.reference_price)
                if not self._crypto_take_quote(quantity, reference):
                    return False
        today = rule._crypto_today()
        value = rule._crypto_value_of(quantity, unit_value)
        self.flush_recordset()
        cr.execute(
            "UPDATE account_crypto_conversion "
            "SET state = 'submitted', submitted_at = (now() at time zone 'UTC'), "
            "submitted_date = %s, limit_value = %s, error = NULL "
            "WHERE id = %s AND state IN %s AND closed IS NOT TRUE RETURNING id",
            [today, float(value), self.id, PRE_SEND],
        )
        won = bool(cr.fetchall())
        self.invalidate_recordset()
        if not won:
            return False
        self._crypto_log(
            "order_sent",
            self.env._(
                "Order to sell %(qty)s for %(target)s sent with reference %(ref)s.",
                qty=self.quantity_display,
                target=self.target_code,
                ref=self.client_ref,
            ),
            {"client_ref": self.client_ref, "value": str(value)},
        )
        return True

    def _crypto_send(self):
        """Send the order once. After a timeout or any unclear answer the
        engine never sends again: it asks the exchange by client reference
        on the next run (R60)."""
        self.ensure_one()
        if self.state != "submitted" or self.order_ref:
            return
        account = self.exchange_account_id
        try:
            result = account._crypto_sell(
                self.coin_id.code,
                int(self.quantity_atomic),
                self.target_code,
                self._crypto_quote_dict(),
                self.client_ref,
                False,
            )
        except CryptoConnectorError as error:
            message = self._crypto_scrub(error.message)
            self._crypto_log("error", message, {"code": error.code})
            if error.retryable:
                self.write({"error": message})
                return
            if error.code == "insufficient_funds":
                place = self.place_id
                self.write(
                    {
                        "state": "waiting_funds",
                        "error": message,
                        "limit_value": 0.0,
                        "submitted_date": False,
                        "funds_seen_atomic": str(
                            place._crypto_quantities().get(place.id, 0)
                        ),
                        "waiting_since": fields.Datetime.now(),
                    }
                )
                return
            self._crypto_finish("failed", message, limit_value=0.0)
            self._crypto_after_refusal(error.code, message)
            return
        except Exception as error:
            # a crash or an unclear answer: the order may exist; never resend
            message = self._crypto_scrub(str(error))
            self.write({"error": message})
            self._crypto_log(
                "error",
                self.env._(
                    "No clear answer to the order; its status will be asked by "
                    "client reference: %s",
                    message,
                ),
            )
            return
        if not result.get("accepted"):
            message = self._crypto_scrub(result.get("detail") or "") or self.env._(
                "The exchange did not accept the order."
            )
            self._crypto_finish("failed", message, limit_value=0.0)
            self._crypto_log("error", message)
            self._crypto_after_refusal("invalid", message)
            return
        self.write({"order_ref": result.get("order_ref") or False, "error": False})
        self._crypto_log(
            "order_sent",
            self.env._(
                "The exchange accepted the order %(ref)s: %(detail)s",
                ref=result.get("order_ref") or "",
                detail=self._crypto_scrub(result.get("detail") or ""),
            ),
            {"order_ref": result.get("order_ref") or ""},
        )

    # ------------------------------------------------------------------
    # following the order (R59 step 6, R60)
    def _crypto_poll(self):
        self.ensure_one()
        if self.closed or self.state not in IN_FLIGHT:
            return
        account = self.exchange_account_id
        status = account._crypto_status(self.order_ref or None, self.client_ref)
        state = status.get("state") or "unknown"
        filled = int(status.get("filled") or 0)
        self._crypto_log(
            "status",
            self.env._(
                "Status of %(ref)s: %(state)s, filled %(filled)s.",
                ref=self.order_ref or self.client_ref,
                state=state,
                filled=format_quantity(filled, self.coin_id.decimals),
            ),
            {"state": state, "filled": filled},
        )
        values = {}
        if status.get("order_ref") and not self.order_ref:
            values["order_ref"] = status["order_ref"]
        if state == "unknown":
            if values:
                self.write(values)
            return
        if state in ("open", "partially_filled"):
            values.update(
                {
                    "state": "partially_filled" if filled else "submitted",
                    "filled_atomic": str(filled),
                }
            )
            self.write(values)
            return
        if state == "filled" or (state in ("cancelled", "expired") and filled):
            self._crypto_record(status, values)
            self._crypto_post_movement()
            return
        # rejected, or cancelled / expired with nothing filled
        reason = self._crypto_scrub(
            status.get("detail")
            or dict(
                [
                    ("rejected", self.env._("The exchange rejected the order.")),
                    ("cancelled", self.env._("The order was cancelled.")),
                    ("expired", self.env._("The order expired unfilled.")),
                ]
            ).get(state, state)
        )
        values.update({"filled_atomic": "0", "limit_value": 0.0})
        self.write(values)
        self._crypto_finish("failed", reason)
        self._crypto_log("error", reason)

    def _crypto_record(self, status, values):
        """Store fills, average price and fees; the conversion is final."""
        filled = int(status.get("filled") or 0)
        fees = [
            {"asset": fee.get("asset"), "amount": decimal_text(fee.get("amount") or 0)}
            for fee in status.get("fees") or []
        ]
        gross = to_decimal(status.get("gross") or 0)
        average = to_decimal(status.get("average_price") or 0)
        if not average and filled:
            average = CONTEXT.divide(
                gross, quantity_to_decimal(filled, self.coin_id.decimals)
            )
        fee_total = sum(
            (
                to_decimal(fee["amount"])
                for fee in fees
                if fee["asset"] == self.target_code
            ),
            Decimal(0),
        )
        Fill = self.env["account.crypto.conversion.fill"].sudo()
        known = set(self.fill_ids.mapped("ref"))
        for fill in status.get("fills") or []:
            if fill.get("ref") in known:
                continue
            Fill.create(
                {
                    "conversion_id": self.id,
                    "ref": fill.get("ref"),
                    "time": fill.get("time"),
                    "quantity_atomic": str(int(fill.get("quantity") or 0)),
                    "price": decimal_text(fill.get("price") or 0),
                    "fee": decimal_text(fill.get("fee") or 0),
                    "fee_asset": fill.get("fee_asset"),
                }
            )
        state = "filled" if status.get("state") == "filled" else "partially_filled"
        values.update(
            {
                "state": state,
                "closed": True,
                "filled_atomic": str(filled),
                "average_price": decimal_text(average),
                "gross": decimal_text(gross),
                "fees": fees,
                "fee_total": decimal_text(fee_total),
                "closed_time": status.get("closed_time") or fields.Datetime.now(),
                "needs_posting": True,
            }
        )
        self.write(values)

    # ------------------------------------------------------------------
    # the movement (R61)
    def _crypto_post_movement(self):
        """Post the sale in the sub-ledger, once. A failure leaves the
        conversion final with ``needs_posting``; the next run tries again
        and never sends anything to the exchange."""
        self.ensure_one()
        if self.movement_id or not self.needs_posting:
            return
        try:
            with self.env.cr.savepoint():
                movement = self._crypto_make_movement()
        except (UserError, ValueError) as error:
            message = self._crypto_scrub(str(error.args[0] if error.args else error))
            self.write({"error": message})
            self._crypto_log("error", message)
            return
        rule = self.rule_id
        today_value = self.limit_value
        if self.target_currency_id:
            today_value = movement.fair_value
        self.write(
            {
                "movement_id": movement.id,
                "needs_posting": False,
                "error": False,
                "limit_value": today_value,
            }
        )
        if rule:
            rule._crypto_note(
                self.env._(
                    "%(name)s: %(movement)s posted.",
                    name=self.name,
                    movement=movement.name,
                )
            )

    def _crypto_make_movement(self):
        Movement = self.env["account.crypto.movement"].sudo()
        company = self.company_id
        coin = self.coin_id
        filled = int(self.filled_atomic or 0)
        if filled <= 0:
            raise UserError(self.env._("Nothing was filled."))
        when = self.closed_time or fields.Datetime.now()
        date = local_datetime(when, company._crypto_tz()).date()
        gross = to_decimal(self.gross)
        average = to_decimal(self.average_price)
        fees = self.fees or []
        target_fees = sum(
            (
                to_decimal(fee["amount"])
                for fee in fees
                if fee["asset"] == self.target_code
            ),
            Decimal(0),
        )
        coin_fees = sum(
            (to_decimal(fee["amount"]) for fee in fees if fee["asset"] == coin.code),
            Decimal(0),
        )
        other = [
            fee for fee in fees if fee["asset"] not in (self.target_code, coin.code)
        ]
        if other:
            raise UserError(
                self.env._(
                    "Fees in %s cannot be posted automatically; record them by hand.",
                    ", ".join(sorted({fee["asset"] for fee in other})),
                )
            )
        common = {
            "company_id": company.id,
            "time": when,
            "document_ref": f"{self._name},{self.id}",
            "external_refs": {"order": self.order_ref} if self.order_ref else {},
        }
        place = self.place_id
        movements = Movement
        lines = []
        if self.target_currency_id:
            currency = self.target_currency_id
            journal = self.exchange_account_id._crypto_journal_for(currency)
            if not journal:
                raise UserError(
                    self.env._(
                        "The exchange account has no money journal in %s.",
                        currency.name,
                    )
                )
            rate = Movement._crypto_rate(currency, company, date)
            net = quantize_money(gross - target_fees, currency)
            price = (
                self.env["account.crypto.price"]
                .sudo()
                .create(
                    {
                        "company_id": company.id,
                        "coin_id": coin.id,
                        "quote_currency_id": currency.id,
                        "price_text": decimal_text(average),
                        "time": when,
                        "source": "exchange_fill",
                        "reference": self.order_ref or self.client_ref,
                    }
                )
            )
            proceeds = quantize_money(CONTEXT.multiply(net, rate), company.currency_id)
            movements |= Movement.create(
                dict(
                    common,
                    kind="conversion_out",
                    place_id=place.id,
                    quantity_atomic=str(-filled),
                    price_id=price.id,
                    fair_value=float(
                        quantize_money(
                            CONTEXT.multiply(gross, rate), company.currency_id
                        )
                    ),
                    proceeds=float(proceeds),
                    fee_value=float(
                        quantize_money(
                            CONTEXT.multiply(target_fees, rate), company.currency_id
                        )
                    ),
                    fee_asset=currency.name if target_fees else False,
                    target_currency_id=currency.id,
                )
            )
            lines.append(
                {
                    "account": journal.default_account_id,
                    "balance": proceeds,
                    "currency": currency,
                    "amount_currency": net,
                    "name": self.env._(
                        "Conversion %(name)s of %(coin)s",
                        name=self.name,
                        coin=coin.code,
                    ),
                }
            )
        else:
            target = self.target_coin_id
            target_place = self.exchange_account_id._crypto_place_for(target)
            received = int(
                (gross - target_fees).scaleb(target.decimals).to_integral_value()
            )
            if received <= 0:
                raise UserError(self.env._("Nothing was received."))
            target_price = self.env["account.crypto.price"]._crypto_latest(
                company, target, when
            )
            if not target_price:
                raise UserError(self.env._("There is no price of %s.", target.code))
            fair = Movement._crypto_value(target, received, target_price, company, date)
            out = Movement.create(
                dict(
                    common,
                    kind="conversion_out",
                    place_id=place.id,
                    quantity_atomic=str(-filled),
                    fair_value=float(fair),
                    proceeds=float(fair),
                    target_coin_id=target.id,
                )
            )
            incoming = Movement.create(
                dict(
                    common,
                    kind="conversion_in",
                    place_id=target_place.id,
                    quantity_atomic=str(received),
                    price_id=target_price.id,
                    fair_value=float(fair),
                    cost=float(fair),
                    paired_movement_id=out.id,
                )
            )
            out.paired_movement_id = incoming
            movements |= out | incoming
        if coin_fees:
            fee_atomic = int(coin_fees.scaleb(coin.decimals).to_integral_value())
            fee_price = (
                self.env["account.crypto.price"]
                .sudo()
                .create(
                    {
                        "company_id": company.id,
                        "coin_id": coin.id,
                        "quote_currency_id": (
                            self.target_currency_id or company.currency_id
                        ).id,
                        "price_text": decimal_text(average),
                        "time": when,
                        "source": "exchange_fill",
                        "reference": self.order_ref or self.client_ref,
                    }
                )
                if self.target_currency_id
                else movements[0].price_id
            )
            movements |= Movement.create(
                dict(
                    common,
                    kind="exchange_fee",
                    place_id=place.id,
                    quantity_atomic=str(-fee_atomic),
                    price_id=fee_price.id,
                    fair_value=float(
                        Movement._crypto_value(
                            coin, fee_atomic, fee_price, company, date
                        )
                    ),
                )
            )
        movements.with_context(
            crypto_operation=self.env._("Conversion %s", self.name)
        )._crypto_post(lines, ref=self.name)
        return movements[0]

    # ------------------------------------------------------------------
    # actions
    def action_cancel(self):
        """A conversion not yet sent is cancelled at once; an order at the
        exchange is asked to be cancelled, then followed (R59)."""
        for conversion in self.sudo():
            if conversion.closed:
                raise UserError(self.env._("This conversion is already final."))
            if conversion.state in PRE_SEND:
                conversion._crypto_finish(
                    "cancelled", self.env._("Cancelled by %s.", self.env.user.name)
                )
                conversion._crypto_log(
                    "cancellation",
                    self.env._(
                        "%(name)s cancelled by %(user)s.",
                        name=conversion.name,
                        user=self.env.user.name,
                    ),
                )
                continue
            if not conversion.order_ref:
                raise UserError(
                    self.env._(
                        "The exchange has not given an order reference yet; try "
                        "again after the next run."
                    )
                )
            done = conversion.exchange_account_id._crypto_cancel(conversion.order_ref)
            conversion._crypto_log(
                "cancellation",
                self.env._(
                    "Cancellation of %(ref)s asked by %(user)s: %(done)s.",
                    ref=conversion.order_ref,
                    user=self.env.user.name,
                    done=self.env._("accepted") if done else self.env._("refused"),
                ),
            )
            conversion._crypto_step(conversion._crypto_poll)
        return True

    def action_open_movement(self):
        self.ensure_one()
        return self.movement_id._crypto_action_open()

    def action_open_log(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Crypto log"),
            "res_model": "account.crypto.log",
            "view_mode": "list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
        }


class AccountCryptoConversionFill(models.Model):
    _name = "account.crypto.conversion.fill"
    _description = "Conversion fill"
    _order = "time, id"

    conversion_id = fields.Many2one(
        "account.crypto.conversion", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="conversion_id.company_id", store=True)
    ref = fields.Char(string="Exchange reference", readonly=True)
    time = fields.Datetime(readonly=True)
    quantity_atomic = fields.Char(string="Quantity (atomic units)", readonly=True)
    quantity_display = fields.Char(
        string="Quantity", compute="_compute_quantity_display"
    )
    price = fields.Char(readonly=True)
    fee = fields.Char(readonly=True)
    fee_asset = fields.Char(readonly=True)

    @api.depends("quantity_atomic", "conversion_id.coin_id")
    def _compute_quantity_display(self):
        for fill in self:
            coin = fill.conversion_id.coin_id
            fill.quantity_display = format_quantity(
                fill.quantity_atomic or 0, coin.decimals
            )
