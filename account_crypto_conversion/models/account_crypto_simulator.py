# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The simulator connector (spec R90): no connection, ever. Its ticker and
quote use the latest price record of the coin (or a price typed on the
account), it fills at once, charges a fee set on the form, keeps its money
balances and orders in its own tables, and can be told to misbehave."""

from decimal import ROUND_DOWN, Decimal

from odoo import fields, models

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    decimal_text,
    quantity_to_decimal,
    to_decimal,
)

from .errors import CryptoConnectorError

HUNDRED = Decimal(100)


class AccountCryptoSimulatorOrder(models.Model):
    _name = "account.crypto.simulator.order"
    _description = "Simulator order"
    _order = "id"

    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="exchange_account_id.company_id", store=True)
    client_ref = fields.Char(required=True)
    order_ref = fields.Char(required=True)
    coin = fields.Char(required=True)
    target = fields.Char(required=True)
    quantity_atomic = fields.Char(required=True)
    filled_atomic = fields.Char(default="0")
    price = fields.Char()
    gross = fields.Char()
    fee = fields.Char()
    state = fields.Selection(
        [
            ("open", "Open"),
            ("filled", "Filled"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="open",
    )
    closed_time = fields.Datetime()

    _client_ref_unique = models.Constraint(
        "UNIQUE(exchange_account_id, client_ref)",
        "The simulator never creates two orders with the same client reference.",
    )


class AccountCryptoSimulatorBalance(models.Model):
    _name = "account.crypto.simulator.balance"
    _description = "Simulator balance"

    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="exchange_account_id.company_id", store=True)
    asset = fields.Char(required=True)
    amount_text = fields.Char(string="Amount", required=True, default="0")

    _asset_unique = models.Constraint(
        "UNIQUE(exchange_account_id, asset)", "One balance per asset."
    )


class AccountCryptoExchangeAccountSimulator(models.Model):
    _inherit = "account.crypto.exchange.account"

    def _crypto_sim_coin(self, code):
        return self.env["account.crypto.coin"].search([("code", "=", code)], limit=1)

    def _crypto_sim_guard(self):
        if self.sim_auth_error:
            # an exchange would echo what it refused; the connector scrubs it
            raw = self.env._(
                "Key refused by the exchange: %s", self.sudo().api_key or ""
            )
            raise CryptoConnectorError("auth", self._crypto_scrub(raw), False)

    def _crypto_sim_price(self, coin_code, target):
        if self.sim_price:
            return to_decimal(self.sim_price)
        coin = self._crypto_sim_coin(coin_code)
        currency = self.env["res.currency"].search([("name", "=", target)], limit=1)
        Price = self.env["account.crypto.price"].sudo()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("coin_id", "=", coin.id),
            ("time", "<=", fields.Datetime.now()),
        ]
        if currency:
            domain.append(("quote_currency_id", "=", currency.id))
        price = Price.search(domain, order="time desc, id desc", limit=1)
        if not price:
            raise CryptoConnectorError(
                "unavailable",
                self.env._(
                    "The simulator has no price for %(coin)s/%(target)s.",
                    coin=coin_code,
                    target=target,
                ),
                True,
            )
        return price._crypto_value()

    def _crypto_check_access(self):
        if self.connector != "simulator":
            return super()._crypto_check_access()
        self._crypto_sim_guard()
        return {
            "can_read": True,
            "can_trade": bool(self.sim_can_trade),
            "can_withdraw": {"yes": True, "no": False}.get(self.sim_withdraw),
            "detail": self.env._("Simulator: no connection to any exchange."),
        }

    def _crypto_markets(self, coins):
        if self.connector != "simulator":
            return super()._crypto_markets(coins)
        self._crypto_sim_guard()
        targets = [
            (journal.currency_id or journal.company_id.currency_id).name
            for journal in self.journal_ids
        ] or [self.company_id.currency_id.name]
        targets += [
            code for code in self.place_ids.coin_id.mapped("code") if code not in coins
        ]
        result = {}
        for coin in coins:
            result[coin] = [
                {
                    "market": f"{coin}{target}",
                    "target": target,
                    "min_quantity": 1,
                    "quantity_step": 1,
                    "price_decimals": 8,
                    "status": "online",
                }
                for target in targets
            ]
        return result

    def _crypto_ticker(self, coin, target):
        if self.connector != "simulator":
            return super()._crypto_ticker(coin, target)
        self._crypto_sim_guard()
        price = self._crypto_sim_price(coin, target)
        return {
            "bid": price,
            "ask": price,
            "last": price,
            "time": fields.Datetime.now(),
        }

    def _crypto_quote(self, coin, quantity, target):
        if self.connector != "simulator":
            return super()._crypto_quote(coin, quantity, target)
        self._crypto_sim_guard()
        bid = self._crypto_sim_price(coin, target)
        price = CONTEXT.multiply(
            bid,
            Decimal(1)
            + CONTEXT.divide(to_decimal(self.sim_price_move_pct or 0), HUNDRED),
        )
        decimals = self._crypto_sim_coin(coin).decimals
        gross = CONTEXT.multiply(quantity_to_decimal(quantity, decimals), price)
        fee = CONTEXT.divide(
            CONTEXT.multiply(gross, to_decimal(self.sim_fee_pct or 0)), HUNDRED
        )
        return {
            "quote_ref": None,
            "price": price,
            "gross": gross,
            "fee": fee,
            "fee_asset": target,
            "expires_at": None,
            "firm": False,
        }

    def _crypto_sell(self, coin, quantity, target, quote, client_ref, validate_only):
        if self.connector != "simulator":
            return super()._crypto_sell(
                coin, quantity, target, quote, client_ref, validate_only
            )
        self._crypto_sim_guard()
        decimals = self._crypto_sim_coin(coin).decimals
        detail = f"sell {quantity_to_decimal(quantity, decimals)} {coin}{target}"
        Order = self.env["account.crypto.simulator.order"].sudo()
        existing = Order.search(
            [("exchange_account_id", "=", self.id), ("client_ref", "=", client_ref)],
            limit=1,
        )
        if existing:  # idempotent on client_ref (F.2)
            return {"order_ref": existing.order_ref, "accepted": True, "detail": detail}
        if self.sim_insufficient_funds:
            raise CryptoConnectorError(
                "insufficient_funds",
                self.env._("Insufficient funds (simulator)."),
                False,
            )
        if validate_only:
            return {"order_ref": None, "accepted": True, "detail": detail}
        price = to_decimal(quote.get("price")) if quote else None
        if not price:
            price = self._crypto_sim_price(coin, target)
        filled = quantity
        state = "filled"
        if self.sim_partial_pct:
            filled = int(
                (
                    Decimal(quantity) * to_decimal(self.sim_partial_pct) / HUNDRED
                ).to_integral_value(rounding=ROUND_DOWN)
            )
            state = "expired"
        gross = CONTEXT.multiply(quantity_to_decimal(filled, decimals), price)
        fee = CONTEXT.divide(
            CONTEXT.multiply(gross, to_decimal(self.sim_fee_pct or 0)), HUNDRED
        )
        order = Order.create(
            {
                "exchange_account_id": self.id,
                "client_ref": client_ref,
                "order_ref": "/",
                "coin": coin,
                "target": target,
                "quantity_atomic": str(quantity),
                "filled_atomic": str(filled),
                "price": decimal_text(price),
                "gross": decimal_text(gross),
                "fee": decimal_text(fee),
                "state": state,
                "closed_time": fields.Datetime.now(),
            }
        )
        order.order_ref = f"SIM-{order.id}"
        self._crypto_sim_credit(target, gross - fee)
        if self.sim_timeout_next:
            self.sudo().sim_timeout_next = False
            raise CryptoConnectorError(
                "unknown", self.env._("The exchange did not answer in time."), True
            )
        return {"order_ref": order.order_ref, "accepted": True, "detail": detail}

    def _crypto_sim_credit(self, asset, amount):
        Balance = self.env["account.crypto.simulator.balance"].sudo()
        balance = Balance.search(
            [("exchange_account_id", "=", self.id), ("asset", "=", asset)], limit=1
        )
        if not balance:
            balance = Balance.create({"exchange_account_id": self.id, "asset": asset})
        balance.amount_text = decimal_text(to_decimal(balance.amount_text) + amount)

    def _crypto_status(self, order_ref, client_ref):
        if self.connector != "simulator":
            return super()._crypto_status(order_ref, client_ref)
        self._crypto_sim_guard()
        Order = self.env["account.crypto.simulator.order"].sudo()
        domain = [("exchange_account_id", "=", self.id)]
        if order_ref:
            domain.append(("order_ref", "=", order_ref))
        else:
            domain.append(("client_ref", "=", client_ref))
        order = Order.search(domain, limit=1)
        if not order:
            return {
                "state": "rejected",
                "filled": 0,
                "average_price": None,
                "gross": Decimal(0),
                "fees": [],
                "fills": [],
                "closed_time": None,
                "order_ref": None,
            }
        filled = int(order.filled_atomic or 0)
        fills = []
        if filled:
            fills.append(
                {
                    "ref": f"SIMT-{order.id}",
                    "time": order.closed_time,
                    "quantity": filled,
                    "price": to_decimal(order.price),
                    "fee": to_decimal(order.fee),
                    "fee_asset": order.target,
                }
            )
        return {
            "state": order.state,
            "filled": filled,
            "average_price": to_decimal(order.price) if order.price else None,
            "gross": to_decimal(order.gross),
            "fees": [{"asset": order.target, "amount": to_decimal(order.fee)}]
            if filled
            else [],
            "fills": fills,
            "closed_time": order.closed_time if order.state != "open" else None,
            "order_ref": order.order_ref,
        }

    def _crypto_cancel(self, order_ref):
        if self.connector != "simulator":
            return super()._crypto_cancel(order_ref)
        order = (
            self.env["account.crypto.simulator.order"]
            .sudo()
            .search(
                [("exchange_account_id", "=", self.id), ("order_ref", "=", order_ref)],
                limit=1,
            )
        )
        if order.state != "open":
            return False
        order.write({"state": "cancelled", "closed_time": fields.Datetime.now()})
        return True

    def _crypto_fees(self, coin, target):
        if self.connector != "simulator":
            return super()._crypto_fees(coin, target)
        pct = to_decimal(self.sim_fee_pct or 0)
        return {"maker": pct, "taker": pct, "volume": None, "currency": None}

    def _crypto_balances(self):
        if self.connector != "simulator":
            return super()._crypto_balances()
        self._crypto_sim_guard()
        result = {}
        quantities = self.place_ids._crypto_quantities()
        for place in self.place_ids:
            result[place.coin_id.code] = quantity_to_decimal(
                quantities.get(place.id, 0), place.coin_id.decimals
            )
        for balance in self.sim_balance_ids:
            result[balance.asset] = to_decimal(balance.amount_text)
        return result

    def _crypto_movements(self, since, until):
        if self.connector != "simulator":
            return super()._crypto_movements(since, until)
        self._crypto_sim_guard()
        rows = []
        orders = self.sim_order_ids.filtered(
            lambda order: order.closed_time
            and since <= order.closed_time <= until
            and int(order.filled_atomic or 0)
        )
        for order in orders:
            coin = self._crypto_sim_coin(order.coin)
            ref = f"SIMT-{order.id}"
            rows.append(
                {
                    "ref": f"{ref}-1",
                    "time": order.closed_time,
                    "kind": "trade",
                    "asset": order.coin,
                    "amount": -quantity_to_decimal(
                        int(order.filled_atomic), coin.decimals
                    ),
                    "fee": Decimal(0),
                    "balance": None,
                    "order_ref": ref,
                }
            )
            rows.append(
                {
                    "ref": f"{ref}-2",
                    "time": order.closed_time,
                    "kind": "trade",
                    "asset": order.target,
                    "amount": to_decimal(order.gross) - to_decimal(order.fee),
                    "fee": to_decimal(order.fee),
                    "balance": None,
                    "order_ref": ref,
                }
            )
        return rows

    def _crypto_allowed_paths(self):
        if self.connector != "simulator":
            return super()._crypto_allowed_paths()
        return set()  # the simulator never opens a connection

    def _crypto_supports_validation(self):
        if self.connector != "simulator":
            return super()._crypto_supports_validation()
        return True
