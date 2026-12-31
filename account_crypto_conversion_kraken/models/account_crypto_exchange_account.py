# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The Kraken connector: the interface of spec F.2 implemented with Kraken's
Spot REST API (section H.5, R68 to R74)."""

import binascii
import logging
import time
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from urllib.parse import urlencode

from odoo import fields, models

from odoo.addons.account_crypto_conversion.models.errors import CryptoConnectorError
from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    decimal_text,
    format_quantity,
    quantity_to_decimal,
    to_decimal,
)

from .kraken import (
    ALLOWED_PATHS,
    BASE_URL,
    CLIENT_REF_MAX,
    LEDGER_KINDS,
    PAIR_STATUS,
    READ_PERMISSIONS,
    TIMEOUT,
    TRADE_PERMISSION,
    USER_AGENT,
    WITHDRAW_PERMISSIONS,
    kraken_code,
    kraken_error_code,
    kraken_sign,
    our_code,
)

_logger = logging.getLogger(__name__)

HUNDRED = Decimal(100)
EPOCH = datetime(1970, 1, 1)
RATE_LIMIT_PAUSE = timedelta(minutes=5)
FEES_CACHE = timedelta(hours=1)
NOT_FOUND_AFTER = timedelta(minutes=10)
TRADES_PER_CALL = 20
MAX_LEDGER_PAGES = 500
# R69, R70: the last nonce and the pause after a rate limit, also kept in
# this process, so that what a step noted still holds here when the step is
# then rolled back (the exchange has seen the nonce all the same)
_PAUSES = {}
_NONCES = {}


def _unix(value):
    """Unix seconds of a naive UTC datetime."""
    return int((value - EPOCH).total_seconds())


def _utc(value):
    """Naive UTC datetime of Unix seconds (Kraken's times)."""
    return datetime.fromtimestamp(float(value), timezone.utc).replace(
        tzinfo=None, microsecond=0
    )


class AccountCryptoExchangeAccount(models.Model):
    _inherit = "account.crypto.exchange.account"

    connector = fields.Selection(
        selection_add=[("kraken", "Kraken")], ondelete={"kraken": "set default"}
    )
    kraken_last_nonce = fields.Char(
        string="Last nonce sent to Kraken", readonly=True, copy=False
    )
    kraken_paused_until = fields.Datetime(
        string="Kraken calls paused until",
        readonly=True,
        copy=False,
        help="After a rate limit, no private call is made for five minutes.",
    )
    kraken_fees_cache = fields.Json(readonly=True, copy=False)
    kraken_market_ids = fields.One2many(
        "account.crypto.kraken.market",
        "exchange_account_id",
        string="Kraken markets",
        readonly=True,
    )
    kraken_markets_at = fields.Datetime(
        string="Markets updated on", readonly=True, copy=False
    )

    # ------------------------------------------------------------------
    # small helpers
    def _crypto_kraken_store(self, values):
        """Write the connector's own bookkeeping (not protected settings)."""
        self.sudo().with_context(crypto_change_apply=True, tracking_disable=True).write(
            values
        )

    def _crypto_kraken_coin(self, code):
        return self.env["account.crypto.coin"].search([("code", "=", code)], limit=1)

    def _crypto_kraken_unclear(self, message):
        return CryptoConnectorError("unknown", message, True)

    # ------------------------------------------------------------------
    # pause after a rate limit (R70)
    def _crypto_kraken_pause_key(self):
        return (self.env.cr.dbname, self.id)

    def _crypto_kraken_paused_until(self):
        self.ensure_one()
        times = [
            when
            for when in (
                self.kraken_paused_until,
                _PAUSES.get(self._crypto_kraken_pause_key()),
            )
            if when
        ]
        until = max(times) if times else None
        if until and fields.Datetime.now() < until:
            return until
        return None

    def _crypto_kraken_pause(self):
        self.ensure_one()
        until = fields.Datetime.now() + RATE_LIMIT_PAUSE
        _PAUSES[self._crypto_kraken_pause_key()] = until
        self.env.cr.execute(
            "UPDATE account_crypto_exchange_account SET kraken_paused_until = %s "
            "WHERE id = %s",
            [until, self.id],
        )
        self.invalidate_recordset(["kraken_paused_until"])

    def _crypto_kraken_clear_pause(self):
        for account in self:
            _PAUSES.pop(account._crypto_kraken_pause_key(), None)
            if account.kraken_paused_until:
                account._crypto_kraken_store({"kraken_paused_until": False})

    def _crypto_kraken_forget(self):
        """Forget what this process remembers of the accounts (tests start
        each case from the database alone)."""
        for account in self:
            _NONCES.pop(account._crypto_kraken_pause_key(), None)
        self._crypto_kraken_clear_pause()

    # ------------------------------------------------------------------
    # requests (R68, R69, R70)
    def _crypto_kraken_nonce(self):
        """A nonce larger than any sent with this key: the time in
        milliseconds, or the last nonce + 1, taken under a row lock so that
        two workers never send the same or a smaller one (R69)."""
        self.ensure_one()
        self.flush_recordset(["kraken_last_nonce"])
        cr = self.env.cr
        cr.execute(
            "SELECT kraken_last_nonce FROM account_crypto_exchange_account "
            "WHERE id = %s FOR UPDATE",
            [self.id],
        )
        row = cr.fetchone()
        last = int(row[0]) if row and row[0] and str(row[0]).isdigit() else 0
        key = self._crypto_kraken_pause_key()
        last = max(last, _NONCES.get(key, 0))
        nonce = max(int(time.time() * 1000), last + 1)
        _NONCES[key] = nonce
        cr.execute(
            "UPDATE account_crypto_exchange_account SET kraken_last_nonce = %s "
            "WHERE id = %s",
            [str(nonce), self.id],
        )
        self.invalidate_recordset(["kraken_last_nonce"])
        return nonce

    def _crypto_kraken_keys(self):
        self.ensure_one()
        keys = self.sudo().read(["api_key", "api_secret"])[0]
        if not keys["api_key"] or not keys["api_secret"]:
            raise CryptoConnectorError(
                "auth", self.env._("No API key is saved for this account."), False
            )
        return keys["api_key"], keys["api_secret"]

    def _crypto_kraken_public(self, name, params=None, log_kind=None):
        """``GET /0/public/<name>?<query>`` (R68)."""
        self.ensure_one()
        path = f"/0/public/{name}"
        response = self._crypto_http_request(
            "GET",
            path,
            params=params or None,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
            log_kind=log_kind,
        )
        return self._crypto_kraken_result(response, path)

    def _crypto_kraken_private(self, name, values=(), log_kind=None):
        """``POST /0/private/<name>``, form-encoded, the nonce first, signed
        (R68, R69). The log keeps the parameters without the nonce, the key
        or the signature (R66)."""
        self.ensure_one()
        path = f"/0/private/{name}"
        if path not in self._crypto_allowed_paths():
            # refused before anything is signed or sent (R65)
            self._crypto_http_request("POST", path)
        until = self._crypto_kraken_paused_until()
        if until:
            # nothing is sent: an order cannot exist, so this is final.
            # TODO: question 2 of the PR (R55 calls rate_limit retryable)
            raise CryptoConnectorError(
                "rate_limit",
                self.env._(
                    "Kraken limited the calls of this account; nothing is sent "
                    "to Kraken until %s (UTC).",
                    fields.Datetime.to_string(until),
                ),
                False,
            )
        key, secret = self._crypto_kraken_keys()
        values = list(values)
        nonce = self._crypto_kraken_nonce()
        body = urlencode([("nonce", nonce), *values])
        try:
            signature = kraken_sign(secret, path, nonce, body)
        except (binascii.Error, ValueError) as error:
            raise CryptoConnectorError(
                "auth",
                self.env._("The API secret is not the base64 text Kraken gives."),
                False,
            ) from error
        response = self._crypto_http_request(
            "POST",
            path,
            data=body,
            headers={
                "API-Key": key,
                "API-Sign": signature,
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
                "User-Agent": USER_AGENT,
            },
            timeout=TIMEOUT,
            log_kind=log_kind,
            log_params=dict(values),
        )
        return self._crypto_kraken_result(response, path)

    def _crypto_kraken_result(self, response, path):
        """``result`` of a Kraken answer; a non-empty ``error`` list is a
        failure even with HTTP 200, warnings are logged and ignored (R70)."""
        status = getattr(response, "status_code", 0) or 0
        if status != 200:
            raise self._crypto_kraken_unclear(
                self.env._(
                    "Kraken answered %(path)s with HTTP %(status)s.",
                    path=path,
                    status=status,
                )
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise self._crypto_kraken_unclear(
                self.env._("Kraken's answer to %s is not JSON.", path)
            ) from error
        if not isinstance(payload, dict):
            raise self._crypto_kraken_unclear(
                self.env._("Kraken's answer to %s is not JSON.", path)
            )
        errors = payload.get("error") or []
        if isinstance(errors, str):
            errors = [errors]
        errors = [str(error) for error in errors]
        warnings = [error for error in errors if error.startswith("W")]
        failures = [error for error in errors if not error.startswith("W")]
        if warnings:
            text = self._crypto_scrub(", ".join(warnings))
            _logger.info("Kraken warning on %s: %s", path, text)
            self.env["account.crypto.log"]._crypto_log(
                "status",
                self.env._(
                    "Kraken warning on %(path)s: %(warnings)s", path=path, warnings=text
                ),
                record=self,
                company=self.company_id,
                request_path=path,
            )
        if failures:
            code = kraken_error_code(failures[0])
            if code == "rate_limit":
                self._crypto_kraken_pause()
            # R55: the message is the exchange's text, never a key
            raise CryptoConnectorError(
                code, self._crypto_scrub("Kraken: " + ", ".join(failures))
            )
        result = payload.get("result")
        if result is None:
            raise self._crypto_kraken_unclear(
                self.env._("Kraken's answer to %s has no result.", path)
            )
        return result

    # ------------------------------------------------------------------
    # assets and markets (R71, R72)
    def _crypto_kraken_assets(self):
        assets = self._crypto_kraken_public("Assets")
        if not isinstance(assets, dict):
            raise self._crypto_kraken_unclear(
                self.env._("Kraken's answer to %s has no result.", "/0/public/Assets")
            )
        return assets

    @staticmethod
    def _crypto_kraken_asset_id(assets, code):
        """Kraken's asset id for our coin or currency code: by altname,
        BTC being XBT (R71)."""
        wanted = kraken_code(code)
        for asset_id, info in assets.items():
            if (info or {}).get("altname") == wanted:
                return asset_id
        return wanted if wanted in assets else None

    def _crypto_kraken_targets(self, coin):
        """What a coin can be sold into on this account: the currencies of
        its money journals, then the other coins it holds."""
        targets = []
        for journal in self.journal_ids:
            code = (journal.currency_id or journal.company_id.currency_id).name
            if code not in targets:
                targets.append(code)
        for code in self.place_ids.coin_id.mapped("code"):
            if code != coin and code not in targets:
                targets.append(code)
        return targets

    def _crypto_kraken_pairs(self, names):
        """AssetPairs for the given altnames; a name Kraken does not know
        is skipped (Kraken refuses the whole call when one is unknown)."""
        if not names:
            return {}
        try:
            return self._crypto_kraken_public("AssetPairs", {"pair": ",".join(names)})
        except CryptoConnectorError as error:
            if error.code != "invalid":
                raise
        pairs = {}
        if len(names) > 1:
            for name in names:
                try:
                    pairs.update(
                        self._crypto_kraken_public("AssetPairs", {"pair": name})
                    )
                except CryptoConnectorError as error:
                    if error.code != "invalid":
                        raise
        return pairs

    def _crypto_markets(self, coins):
        if self.connector != "kraken":
            return super()._crypto_markets(coins)
        self.ensure_one()
        assets = self._crypto_kraken_assets()
        result = {}
        wanted = []
        for code in coins:
            result[code] = []
            coin = self._crypto_kraken_coin(code)
            base = self._crypto_kraken_asset_id(assets, code)
            place = self._crypto_place_for(coin) if coin else None
            if place and (place.kraken_asset or False) != (base or False):
                # the place keeps the Kraken asset it resolved (R71)
                place.sudo().kraken_asset = base or False
            if not coin or not base:
                continue
            for target in self._crypto_kraken_targets(code):
                quote = self._crypto_kraken_asset_id(assets, target)
                if quote:
                    name = assets[base].get("altname", "") + assets[quote].get(
                        "altname", ""
                    )
                    wanted.append((code, coin, target, base, quote, name))
        pairs = self._crypto_kraken_pairs(sorted({item[5] for item in wanted}))
        for code, coin, target, base, quote, _name in wanted:
            for pair_id, pair in pairs.items():
                if pair.get("base") == base and pair.get("quote") == quote:
                    result[code].append(
                        self._crypto_kraken_market(
                            coin, target, pair_id, pair, assets[base], assets[quote]
                        )
                    )
                    break
        return result

    def _crypto_kraken_market(self, coin, target, pair_id, pair, base, quote):
        lot_decimals = int(pair.get("lot_decimals") or 0)
        minimum = to_decimal(pair.get("ordermin") or 0).scaleb(coin.decimals)
        status = PAIR_STATUS.get(pair.get("status"), "offline")
        if (base or {}).get("status") != "enabled" or (quote or {}).get(
            "status"
        ) != "enabled":
            status = "offline"
        return {
            "market": pair.get("altname") or pair_id,
            "target": target,
            "min_quantity": int(minimum.to_integral_value(rounding=ROUND_UP)),
            "quantity_step": 10 ** max(coin.decimals - lot_decimals, 0),
            "price_decimals": int(pair.get("pair_decimals") or 0),
            "status": status,
            # Kraken's own, used by the connector
            "pair_id": pair_id,
            "lot_decimals": lot_decimals,
            "cost_min": to_decimal(pair.get("costmin") or 0),
            "kraken_asset": pair.get("base"),
        }

    def _crypto_kraken_pair(self, coin, target):
        for market in self._crypto_markets([coin]).get(coin) or []:
            if market["target"] == target:
                return market
        raise CryptoConnectorError(
            "invalid", self._crypto_kraken_no_market(coin, target), False
        )

    def _crypto_kraken_no_market(self, coin, target):
        return self.env._(
            "Kraken does not offer %(coin)s/%(target)s for this account.",
            coin=coin,
            target=target,
        )

    def action_kraken_refresh_markets(self):
        """ "Actualizar mercados": for each place, the Kraken asset, the
        market for each target, the minimums and the status (R72)."""
        self._crypto_check_admin()
        Market = self.env["account.crypto.kraken.market"].sudo()
        for account in self.filtered(lambda account: account.connector == "kraken"):
            coins = account.place_ids.coin_id.mapped("code")
            markets = account._crypto_markets(coins) if coins else {}
            account.kraken_market_ids.sudo().unlink()
            values = []
            for place in account.place_ids:
                coin = place.coin_id
                found = markets.get(coin.code) or []
                if not found:
                    values.append(
                        {
                            "exchange_account_id": account.id,
                            "place_id": place.id,
                            "kraken_asset": place.kraken_asset,
                            "status": "offline",
                        }
                    )
                for market in found:
                    values.append(
                        {
                            "exchange_account_id": account.id,
                            "place_id": place.id,
                            "kraken_asset": market["kraken_asset"],
                            "target": market["target"],
                            "market": market["market"],
                            "min_quantity": f"{format_quantity(market['min_quantity'], coin.decimals)} {coin.code}",  # noqa: E501
                            "cost_min": f"{decimal_text(market['cost_min'])} "
                            f"{market['target']}",
                            "status": market["status"],
                        }
                    )
            Market.create(values)
            account._crypto_kraken_store({"kraken_markets_at": fields.Datetime.now()})
        return True

    # ------------------------------------------------------------------
    # the interface of F.2 (R71)
    def _crypto_base_url(self):
        if self.connector != "kraken":
            return super()._crypto_base_url()
        return BASE_URL

    def _crypto_allowed_paths(self):
        if self.connector != "kraken":
            return super()._crypto_allowed_paths()
        return set(ALLOWED_PATHS)

    def _crypto_supports_validation(self):
        if self.connector != "kraken":
            return super()._crypto_supports_validation()
        return True

    def _crypto_check_access(self):
        if self.connector != "kraken":
            return super()._crypto_check_access()
        result = self._crypto_kraken_private("GetApiKeyInfo", log_kind="access_check")
        permissions = result.get("permissions") or []
        if isinstance(permissions, dict):
            permissions = [name for name, given in permissions.items() if given]
        permissions = [str(name) for name in permissions]
        detail = self.env._(
            "Permissions of the key: %s.", ", ".join(permissions) or "-"
        )
        if not result.get("ip_allowlist"):
            detail += "\n" + self.env._(
                "Recommended: limit the key to the server's IP address."
            )
        return {
            "can_read": all(name in permissions for name in READ_PERMISSIONS),
            "can_trade": TRADE_PERMISSION in permissions,
            "can_withdraw": any(name in permissions for name in WITHDRAW_PERMISSIONS),
            "detail": detail,
        }

    def _crypto_ticker(self, coin, target):
        if self.connector != "kraken":
            return super()._crypto_ticker(coin, target)
        market = self._crypto_kraken_pair(coin, target)
        result = self._crypto_kraken_public(
            "Ticker", {"pair": market["market"]}, log_kind="ticker"
        )
        data = result.get(market["pair_id"]) or result.get(market["market"])
        if not data and len(result) == 1:
            data = next(iter(result.values()))
        try:
            return {
                "bid": to_decimal(data["b"][0]),
                "ask": to_decimal(data["a"][0]),
                "last": to_decimal(data["c"][0]),
                # the ticker carries no time: the time of the call
                "time": fields.Datetime.now(),
            }
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise self._crypto_kraken_unclear(
                self.env._("Kraken gave no price for %s.", market["market"])
            ) from error

    def _crypto_fees(self, coin, target):
        if self.connector != "kraken":
            return super()._crypto_fees(coin, target)
        market = self._crypto_kraken_pair(coin, target)
        name = market["market"]
        now = fields.Datetime.now()
        cache = dict(self.kraken_fees_cache or {})
        entry = cache.get(name)
        at = fields.Datetime.to_datetime(entry["at"]) if entry else None
        if not entry or not at or at > now or now - at >= FEES_CACHE:
            result = self._crypto_kraken_private("TradeVolume", [("pair", name)])
            taker = self._crypto_kraken_fee(result.get("fees"), market)
            if taker is None:
                raise self._crypto_kraken_unclear(
                    self.env._("Kraken gave no fee for %s.", name)
                )
            maker = self._crypto_kraken_fee(result.get("fees_maker"), market)
            entry = {
                "taker": str(taker),
                "maker": str(taker if maker is None else maker),
                "volume": None
                if result.get("volume") is None
                else str(result.get("volume")),
                "currency": result.get("currency"),
                "at": fields.Datetime.to_string(now),
            }
            cache[name] = entry
            self._crypto_kraken_store({"kraken_fees_cache": cache})
        return {
            "maker": to_decimal(entry["maker"]),
            "taker": to_decimal(entry["taker"]),
            "volume": None if entry["volume"] is None else to_decimal(entry["volume"]),
            "currency": entry["currency"],
        }

    @staticmethod
    def _crypto_kraken_fee(fees, market):
        fees = fees or {}
        found = fees.get(market["pair_id"]) or fees.get(market["market"])
        if not found or found.get("fee") is None:
            return None
        return to_decimal(found["fee"])

    def _crypto_quote(self, coin, quantity, target):
        if self.connector != "kraken":
            return super()._crypto_quote(coin, quantity, target)
        ticker = self._crypto_ticker(coin, target)
        fees = self._crypto_fees(coin, target)
        decimals = self._crypto_kraken_coin(coin).decimals
        bid = ticker["bid"]
        gross = CONTEXT.multiply(quantity_to_decimal(quantity, decimals), bid)
        # Kraken has no firm quotes: the bid, and the taker fee in the target
        return {
            "quote_ref": None,
            "price": bid,
            "gross": gross,
            "fee": CONTEXT.divide(CONTEXT.multiply(gross, fees["taker"]), HUNDRED),
            "fee_asset": target,
            "expires_at": None,
            "firm": False,
        }

    def _crypto_sell(self, coin, quantity, target, quote, client_ref, validate_only):
        if self.connector != "kraken":
            return super()._crypto_sell(
                coin, quantity, target, quote, client_ref, validate_only
            )
        self.ensure_one()
        ref = client_ref or ""
        if not ref or len(ref) > CLIENT_REF_MAX or not ref.isascii():
            raise CryptoConnectorError(
                "invalid",
                self.env._(
                    "Kraken takes a client reference of at most 18 ASCII "
                    "characters; %s is not sent.",
                    ref,
                ),
                False,
            )
        market = self._crypto_kraken_pair(coin, target)
        if market["status"] != "online":
            raise CryptoConnectorError(
                "invalid", self._crypto_kraken_no_market(coin, target), False
            )
        decimals = self._crypto_kraken_coin(coin).decimals
        lot_decimals = market["lot_decimals"]
        volume = quantity_to_decimal(quantity, decimals)
        if quantity <= 0 or volume != volume.quantize(
            Decimal(1).scaleb(-lot_decimals), rounding=ROUND_DOWN
        ):
            raise CryptoConnectorError(
                "invalid",
                self.env._(
                    "The quantity %(quantity)s %(coin)s does not fit the steps of "
                    "the market %(market)s.",
                    quantity=decimal_text(volume),
                    coin=coin,
                    market=market["market"],
                ),
                False,
            )
        price = self._crypto_kraken_limit_price(quote, market)
        cost_min = market["cost_min"]
        if cost_min and CONTEXT.multiply(volume, price) < cost_min:
            raise CryptoConnectorError(
                "min_size",
                self.env._(
                    "The sale is worth less than the minimum of %(minimum)s "
                    "%(target)s of the market %(market)s.",
                    minimum=decimal_text(cost_min),
                    target=target,
                    market=market["market"],
                ),
                False,
            )
        deadline = fields.Datetime.now() + timedelta(seconds=30)
        values = [
            ("ordertype", "limit"),
            ("type", "sell"),
            ("volume", f"{volume:.{lot_decimals}f}"),
            ("pair", market["market"]),
            ("price", f"{price:.{market['price_decimals']}f}"),
            ("timeinforce", "IOC"),
            ("oflags", "fciq"),
            ("cl_ord_id", ref),
            ("deadline", deadline.strftime("%Y-%m-%dT%H:%M:%SZ")),
        ]
        if validate_only:
            values.append(("validate", "true"))
        else:
            self._crypto_kraken_note_sent(ref)
        result = self._crypto_kraken_private(
            "AddOrder",
            values,
            log_kind="simulated_order" if validate_only else "order_sent",
        )
        txids = result.get("txid") or []
        if isinstance(txids, str):
            txids = [txids]
        return {
            "order_ref": None if validate_only or not txids else txids[0],
            "accepted": True,
            "detail": (result.get("descr") or {}).get("order") or "",
        }

    def _crypto_kraken_limit_price(self, quote, market):
        """The reference price less the maximum deviation, rounded down to
        the market's price decimals: Kraken itself refuses to sell below the
        tolerated price (R71)."""
        reference = to_decimal(quote.get("reference_price") or quote.get("price"))
        deviation = quote.get("max_deviation_pct")
        if deviation is None:
            deviation = self.max_deviation_pct
        price = CONTEXT.multiply(
            reference, Decimal(1) - CONTEXT.divide(to_decimal(deviation), HUNDRED)
        ).quantize(Decimal(1).scaleb(-market["price_decimals"]), rounding=ROUND_DOWN)
        if price <= 0:
            raise CryptoConnectorError(
                "invalid", self.env._("There is no price to sell at."), False
            )
        return price

    def _crypto_kraken_conversion(self, client_ref, order_ref=None):
        Conversion = self.env["account.crypto.conversion"].sudo()
        domain = [("exchange_account_id", "=", self.id)]
        if client_ref:
            domain.append(("client_ref", "=", client_ref))
        elif order_ref:
            domain.append(("order_ref", "=", order_ref))
        else:
            return Conversion
        return Conversion.search(domain, limit=1)

    def _crypto_kraken_note_sent(self, client_ref):
        """When the order went out by our clock, for the ten minutes after
        which an order Kraken does not know is taken as never placed."""
        conversion = self._crypto_kraken_conversion(client_ref)
        if conversion:
            conversion.write({"kraken_sent_at": fields.Datetime.now()})

    def _crypto_status(self, order_ref, client_ref):
        if self.connector != "kraken":
            return super()._crypto_status(order_ref, client_ref)
        self.ensure_one()
        conversion = self._crypto_kraken_conversion(client_ref, order_ref)
        if order_ref:
            result = self._crypto_kraken_private(
                "QueryOrders", [("txid", order_ref), ("trades", "true")]
            )
            data = (result or {}).get(order_ref)
            if not data:
                return self._crypto_kraken_unknown()
            return self._crypto_kraken_order_status(order_ref, data, conversion)
        txid, data = self._crypto_kraken_find(client_ref, conversion)
        if data:
            return self._crypto_kraken_order_status(txid, data, conversion)
        sent = conversion and (
            conversion.kraken_sent_at
            or conversion.submitted_at
            or conversion.create_date
        )
        if sent and fields.Datetime.now() - sent >= NOT_FOUND_AFTER:
            # the order never reached the book (R71)
            return dict(
                self._crypto_kraken_unknown(),
                state="rejected",
                detail=self.env._(
                    "Kraken has no order with the reference %s ten minutes after "
                    "it was sent: it never reached the book.",
                    client_ref,
                ),
            )
        return self._crypto_kraken_unknown()

    @staticmethod
    def _crypto_kraken_unknown():
        return {
            "state": "unknown",
            "filled": 0,
            "average_price": Decimal(0),
            "gross": Decimal(0),
            "fees": [],
            "fills": [],
            "closed_time": None,
        }

    def _crypto_kraken_find(self, client_ref, conversion):
        """An order by its client reference: the open orders, then the
        closed ones since the conversion was created (R60, R71)."""
        values = [("cl_ord_id", client_ref), ("trades", "true")]
        result = self._crypto_kraken_private("OpenOrders", values)
        found = self._crypto_kraken_pick((result or {}).get("open"), client_ref)
        if found[1]:
            return found
        values = [("cl_ord_id", client_ref)]
        if conversion:
            values.append(("start", str(_unix(conversion.create_date) - 60)))
        values.append(("trades", "true"))
        result = self._crypto_kraken_private("ClosedOrders", values)
        return self._crypto_kraken_pick((result or {}).get("closed"), client_ref)

    def _crypto_kraken_pick(self, orders, client_ref):
        """Our order among those Kraken returned for our client reference:
        one that carries the reference, or the only one Kraken returned
        without it. Several that cannot be told apart are an unclear
        answer: asked again, never taken as found nor as missing."""
        orders = orders or {}
        ours = [
            (txid, data)
            for txid, data in orders.items()
            if data.get("cl_ord_id") == client_ref
        ]
        unnamed = [
            (txid, data)
            for txid, data in orders.items()
            if data.get("cl_ord_id") in (None, "")
        ]
        if len(ours) == 1:
            return ours[0]
        if not ours and len(unnamed) == 1:
            return unnamed[0]
        if ours or unnamed:
            raise self._crypto_kraken_unclear(
                self.env._(
                    "Kraken returned several orders for the reference %s.", client_ref
                )
            )
        return None, None

    def _crypto_kraken_order_status(self, txid, data, conversion):
        coin, target = self._crypto_kraken_order_assets(data, conversion)
        executed = to_decimal(data.get("vol_exec") or 0)
        volume = to_decimal(data.get("vol") or 0)
        filled = int(
            executed.scaleb(coin.decimals).to_integral_value(rounding=ROUND_DOWN)
        )
        status = data.get("status")
        if status in ("pending", "open"):
            state = "partially_filled" if filled else "open"
        elif status == "closed":
            # with IOC, a closed order that did not fill entirely had the
            # rest cancelled: final, with what it filled (R59 step 6).
            # TODO: question 1 of the PR (R71 says partially_filled, final)
            state = "filled" if filled and executed >= volume else "cancelled"
        elif status == "canceled":
            state = "cancelled"
        elif status == "expired":
            state = "expired"
        else:
            state = "unknown"
        fills = []
        if state != "unknown":
            trades = data.get("trades") or []
            fills = self._crypto_kraken_fills(txid, trades, coin, target)
        status_dict = {
            "state": state,
            "filled": filled,
            "average_price": to_decimal(data.get("price") or 0),
            "gross": to_decimal(data.get("cost") or 0),
            "fees": [{"asset": target, "amount": to_decimal(data.get("fee") or 0)}],
            "fills": fills,
            "closed_time": _utc(data["closetm"]) if data.get("closetm") else None,
            "order_ref": txid,
        }
        if data.get("reason"):
            status_dict["detail"] = "Kraken: " + str(data["reason"])
        return status_dict

    def _crypto_kraken_order_assets(self, data, conversion):
        """The coin and target of an order: the conversion's, or the
        market named in the order."""
        if conversion:
            return conversion.coin_id, conversion.target_code
        name = (data.get("descr") or {}).get("pair")
        coins = self.place_ids.coin_id.mapped("code")
        for code, markets in (self._crypto_markets(coins) if coins else {}).items():
            for market in markets:
                if name in (market["market"], market["pair_id"]):
                    return self._crypto_kraken_coin(code), market["target"]
        raise self._crypto_kraken_unclear(
            self.env._(
                "Kraken's order %s is on a market this account does not use.", name
            )
        )

    def _crypto_kraken_fills(self, txid, trade_ids, coin, target):
        fills = []
        trade_ids = [str(trade_id) for trade_id in trade_ids]
        for start in range(0, len(trade_ids), TRADES_PER_CALL):
            chunk = trade_ids[start : start + TRADES_PER_CALL]
            result = self._crypto_kraken_private(
                "QueryTrades", [("txid", ",".join(chunk))]
            )
            for trade_id in chunk:
                trade = (result or {}).get(trade_id)
                if not trade or trade.get("ordertxid") != txid:
                    continue
                fills.append(
                    {
                        "ref": trade_id,
                        "time": _utc(trade["time"]),
                        "quantity": int(
                            to_decimal(trade.get("vol") or 0)
                            .scaleb(coin.decimals)
                            .to_integral_value(rounding=ROUND_DOWN)
                        ),
                        "price": to_decimal(trade.get("price") or 0),
                        "fee": to_decimal(trade.get("fee") or 0),
                        "fee_asset": target,
                    }
                )
        return fills

    def _crypto_cancel(self, order_ref):
        if self.connector != "kraken":
            return super()._crypto_cancel(order_ref)
        result = self._crypto_kraken_private(
            "CancelOrder", [("txid", order_ref)], log_kind="cancellation"
        )
        return int((result or {}).get("count") or 0) >= 1

    def _crypto_balances(self):
        if self.connector != "kraken":
            return super()._crypto_balances()
        result = self._crypto_kraken_private("Balance", [("assetVersion", "1")])
        balances = {}
        for code, amount in (result or {}).items():
            ours = our_code(code)
            balances[ours] = balances.get(ours, Decimal(0)) + to_decimal(amount)
        return balances

    def _crypto_movements(self, since, until):
        if self.connector != "kraken":
            return super()._crypto_movements(since, until)
        assets = self._crypto_kraken_assets()
        values = [
            ("asset", "all"),
            ("start", str(_unix(since))),
            ("end", str(_unix(until))),
            ("with_cursor", "true"),
        ]
        rows = []
        cursor = None
        seen = set()
        for _page in range(MAX_LEDGER_PAGES):
            page = values + ([("cursor", cursor)] if cursor else [])
            result = self._crypto_kraken_private("Ledgers", page) or {}
            for ledger_id, entry in (result.get("ledger") or {}).items():
                asset = entry.get("asset")
                info = assets.get(asset) or {}
                rows.append(
                    {
                        "ref": ledger_id,
                        "time": _utc(entry.get("time") or 0),
                        "kind": LEDGER_KINDS.get(entry.get("type"), "other"),
                        "asset": our_code(info.get("altname") or asset),
                        "amount": to_decimal(entry.get("amount") or 0),
                        "fee": to_decimal(entry.get("fee") or 0),
                        "balance": None
                        if entry.get("balance") is None
                        else to_decimal(entry["balance"]),
                        "order_ref": entry.get("refid") or None,
                    }
                )
            cursor = (result.get("cursor") or {}).get("next")
            if not cursor or cursor in seen:
                break
            seen.add(cursor)
        rows.sort(key=lambda row: (row["time"], row["ref"]))
        return rows
