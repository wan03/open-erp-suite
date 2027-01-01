# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 39 to 47 of specs/payment_crypto_treasury.md (M4, the
Kraken connector), with a fake Kraken (R89)."""

import contextlib
from datetime import datetime, timedelta
from decimal import Decimal

import requests

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account_crypto_conversion.models.errors import CryptoConnectorError
from odoo.addons.account_crypto_conversion_kraken.models.kraken import kraken_sign

from .common import (
    KEY,
    NOW_MS,
    ORDER,
    PERMISSIONS,
    SECRET,
    TRADE,
    Errors,
    FakeResponse,
    KrakenCommon,
    order,
    trade,
)

# R71: the only paths the connector may call
ALLOWED = {
    "/0/public/Assets",
    "/0/public/AssetPairs",
    "/0/public/Ticker",
    "/0/private/GetApiKeyInfo",
    "/0/private/Balance",
    "/0/private/TradeVolume",
    "/0/private/AddOrder",
    "/0/private/QueryOrders",
    "/0/private/OpenOrders",
    "/0/private/ClosedOrders",
    "/0/private/QueryTrades",
    "/0/private/CancelOrder",
    "/0/private/Ledgers",
}
# R71, R65: Kraken's documented endpoints that move or prepare to move funds
FUNDS_OUT = {
    "/0/private/Withdraw",
    "/0/private/WithdrawCancel",
    "/0/private/WithdrawInfo",
    "/0/private/WithdrawMethods",
    "/0/private/WithdrawAddresses",
    "/0/private/WalletTransfer",
    "/0/private/AccountTransfer",
    "/0/private/Earn/Allocate",
    "/0/private/Earn/Deallocate",
    "/0/private/Stake",
    "/0/private/Unstake",
    "/0/private/DepositAddresses",
    "/funding/v1/withdrawals",
}
# R70: each Kraken error, its R55 code, and whether it is retryable
ERRORS = [
    ("EAPI:Invalid key", "auth", False),
    ("EAPI:Invalid signature", "auth", False),
    ("EGeneral:Permission denied", "permission", False),
    ("EAPI:Invalid nonce", "nonce", True),
    ("EOrder:Insufficient funds", "insufficient_funds", False),
    ("EOrder:Order minimum not met", "min_size", False),
    ("EOrder:Cost minimum not met", "min_size", False),
    ("EAPI:Rate limit exceeded", "rate_limit", True),
    ("EOrder:Rate limit exceeded", "rate_limit", True),
    ("EService: Throttled", "rate_limit", True),
    ("EGeneral:Temporary lockout", "rate_limit", True),
    ("EGeneral:Invalid arguments", "invalid", False),
    ("EQuery:Unknown asset pair", "invalid", False),
    ("EService:Unavailable", "unavailable", True),
    ("EService:Busy", "unavailable", True),
    ("EService:Deadline elapsed", "unknown", True),
    ("EOrder:Unknown order", "unknown", True),
]


@tagged("post_install", "-at_install")
class TestKraken(KrakenCommon):
    def conversion(self):
        return self.Conversion.search([("rule_id", "=", self.rule.id)], order="id")[-1:]

    # ------------------------------------------------------------------
    # test 39 and R68: requests and signature
    def test_39_signature(self):
        """R69 (test 39): the signing function gives Kraken's published
        example signature."""
        self.assertEqual(
            kraken_sign(
                SECRET,
                "/0/private/AddOrder",
                1616492376594,
                "nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500"
                "&type=buy&volume=1.25",
            ),
            "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32b"
            "Ab0nmbRn6H8ndwLUQ==",
        )

    def test_r68_requests(self):
        """R68, R69: private calls are POST, form-encoded, start with the
        nonce and carry the key, the signature (checked by the fake as
        Kraken does) and a User-Agent naming the module; public calls are
        GET; base URL api.kraken.com; timeout 15 seconds."""
        self.kraken._crypto_balances()
        self.kraken._crypto_markets(["BTC"])
        private = self.fake.calls("Balance")[0]
        self.assertEqual(private["method"], "POST")
        self.assertEqual(private["base"], "https://api.kraken.com")
        self.assertEqual(private["timeout"], 15)
        self.assertTrue(private["body"].startswith("nonce="))
        self.assertEqual(private["fields"]["assetVersion"], "1")
        headers = private["headers"]
        self.assertEqual(headers["API-Key"], KEY)
        self.assertTrue(headers["API-Sign"])
        self.assertIn("application/x-www-form-urlencoded", headers["Content-Type"])
        self.assertIn("account_crypto_conversion_kraken", headers["User-Agent"])
        self.assertNotIn(self.company.name, headers["User-Agent"])
        public = self.fake.calls("Assets")[0]
        self.assertEqual(public["method"], "GET")
        self.assertEqual(public["timeout"], 15)
        self.assertNotIn("API-Key", public["headers"])
        self.assertIn(
            "account_crypto_conversion_kraken", public["headers"]["User-Agent"]
        )

    def test_r66_log_without_secrets(self):
        """R63, R66, R69: the log of every call keeps the path and the
        parameters, never the key, the signature or the nonce."""
        self.kraken._crypto_balances()
        rows = self.Log.search([("request_path", "=", "/0/private/Balance")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.request_params, {"assetVersion": "1"})
        sign = self.fake.calls("Balance")[0]["headers"]["API-Sign"]
        nonce = self.fake.calls("Balance")[0]["fields"]["nonce"]
        for row in self.Log.search([]):
            text = f"{row.summary} {row.details} {row.request_params}"
            for secret in (KEY, SECRET, sign, nonce):
                self.assertNotIn(secret, text)

    # ------------------------------------------------------------------
    # test 40: nonces
    def test_40_nonces(self):
        """R69 (test 40): with time frozen at 1800021600000 ms, two private
        calls send 1800021600000 and 1800021600001; with the stored last
        nonce at 1800021600005, the next call sends 1800021600006."""
        self.kraken._crypto_balances()
        self.kraken._crypto_balances()
        nonces = [call["fields"]["nonce"] for call in self.fake.calls("Balance")]
        self.assertEqual(nonces, [str(NOW_MS), str(NOW_MS + 1)])
        self.kraken.sudo().kraken_last_nonce = str(NOW_MS + 5)
        self.kraken._crypto_balances()
        self.assertEqual(
            self.fake.calls("Balance")[-1]["fields"]["nonce"], str(NOW_MS + 6)
        )
        # a later clock wins over the stored nonce
        self.tick("2027-01-15 14:00:01")
        self.kraken._crypto_balances()
        self.assertEqual(
            self.fake.calls("Balance")[-1]["fields"]["nonce"], str(NOW_MS + 1000)
        )
        self.assertEqual(self.kraken.sudo().kraken_last_nonce, str(NOW_MS + 1000))

    # ------------------------------------------------------------------
    # test 41: access check
    def test_41_access_check(self):
        """R71, R64, R73 (test 41): permissions read from GetApiKeyInfo."""
        access = self.kraken._crypto_check_access()
        sent = self.fake.calls("GetApiKeyInfo")[0]["fields"]
        self.assertEqual(sent.keys(), {"nonce"})
        self.assertTrue(access["can_read"])
        self.assertTrue(access["can_trade"])
        self.assertIs(access["can_withdraw"], False)
        self.assertNotIn("Recomendado", access["detail"])
        self.kraken.action_check_access()
        self.kraken.write({"enabled": True, "dry_run": False})
        self.assertFalse(self.kraken.dry_run, "the account may leave dry run")
        self.kraken.dry_run = True
        for extra in (
            "withdraw-funds",
            "add-withdraw-address",
            "update-withdraw-address",
            "earn-funds",
        ):
            with self.subTest(permission=extra):
                self.fake.permissions = [*PERMISSIONS, extra]
                self.assertIs(self.kraken._crypto_check_access()["can_withdraw"], True)
                self.kraken.action_check_access()
                with self.assertRaisesRegex(
                    UserError,
                    "Esta clave puede retirar fondos. Cree una clave sin permiso "
                    "de retiro.",
                ):
                    self.kraken.dry_run = False
                self.assertTrue(self.kraken.dry_run)
        # without modify-trades, it cannot trade; without the query rights,
        # it cannot read
        self.fake.permissions = ["query-funds", "query-ledger"]
        access = self.kraken._crypto_check_access()
        self.assertFalse(access["can_trade"])
        self.assertFalse(access["can_read"])
        # no IP allow-list: allowed, with the recommendation
        self.fake.permissions = list(PERMISSIONS)
        self.fake.ip_allowlist = []
        access = self.kraken._crypto_check_access()
        self.assertIs(access["can_withdraw"], False)
        self.assertIn(
            "Recomendado: limite la clave a la IP del servidor.", access["detail"]
        )
        self.kraken.action_check_access()
        self.kraken.dry_run = False
        self.assertFalse(self.kraken.dry_run)
        self.assertIn(
            "Recomendado: limite la clave a la IP del servidor.",
            self.kraken.access_detail,
        )

    def test_41_key_refused(self):
        """R70, R73: a key Kraken refuses (or one that needs a two-factor
        password, which the connector never sends) fails the access check
        with Kraken's text."""
        self.fake.answers["GetApiKeyInfo"] = Errors("EAPI:Invalid key")
        self.kraken.action_check_access()
        self.assertFalse(self.kraken.access_passed)
        self.assertIn("EAPI:Invalid key", self.kraken.access_detail)
        self.assertNotIn("otp", self.fake.calls("GetApiKeyInfo")[0]["fields"])

    # ------------------------------------------------------------------
    # test 42: markets
    def test_42_markets(self):
        """R71, R72 (test 42): markets from Assets and AssetPairs."""
        markets = self.kraken._crypto_markets(["BTC"])
        self.assertEqual(len(markets["BTC"]), 1)
        market = markets["BTC"][0]
        self.assertEqual(market["market"], "XBTUSD")
        self.assertEqual(market["target"], "USD")
        self.assertEqual(market["min_quantity"], 5000)
        self.assertEqual(market["quantity_step"], 1)
        self.assertEqual(market["price_decimals"], 1)
        self.assertEqual(market["status"], "online")
        self.assertEqual(self.fake.calls("AssetPairs")[0]["params"], {"pair": "XBTUSD"})
        self.assertEqual(self.p_btc_x.kraken_asset, "XXBT", "the place keeps the asset")
        for status, expected in (
            ("limit_only", "online"),
            ("cancel_only", "offline"),
            ("post_only", "offline"),
            ("reduce_only", "offline"),
        ):
            with self.subTest(status=status):
                self.fake.pairs["XXBTZUSD"]["status"] = status
                self.assertEqual(
                    self.kraken._crypto_markets(["BTC"])["BTC"][0]["status"], expected
                )
        self.fake.pairs["XXBTZUSD"]["status"] = "online"
        self.fake.assets["XXBT"]["status"] = "deposit_only"
        self.assertEqual(
            self.kraken._crypto_markets(["BTC"])["BTC"][0]["status"], "offline"
        )

    def test_42_rule_blocked(self):
        """R72 (test 42): with the pair post_only, the rule shows "Kraken no
        ofrece BTC/USD para esta cuenta." and no order is sent."""
        self.company.crypto_live_conversions = True
        self.kraken.enabled = True
        self.fake.pairs["XXBTZUSD"]["status"] = "post_only"
        self.receipt_kraken()
        self.run_kraken()
        self.assertEqual(
            self.rule.status_message, "Kraken no ofrece BTC/USD para esta cuenta."
        )
        self.assertFalse(self.fake.calls("AddOrder"))
        self.assertFalse(self.conversion())

    def test_42_quantity_step(self):
        """R71: a coin with more decimals than the pair's lot_decimals steps
        by 10^(coin decimals - lot_decimals) atomic units (XMR: 12 and 8)."""
        self.fake.assets["XXMR"] = {
            "aclass": "currency",
            "altname": "XMR",
            "decimals": 10,
            "display_decimals": 5,
            "status": "enabled",
        }
        self.fake.pairs["XXMRZUSD"] = dict(
            self.fake.pairs["XXBTZUSD"],
            altname="XMRUSD",
            base="XXMR",
            ordermin="0.03",
            pair_decimals=2,
        )
        market = self.kraken._crypto_markets(["XMR"])["XMR"][0]
        self.assertEqual(market["market"], "XMRUSD")
        self.assertEqual(market["quantity_step"], 10**4)
        self.assertEqual(market["min_quantity"], 3 * 10**10)
        self.assertEqual(market["price_decimals"], 2)

    def test_r72_refresh_markets(self):
        """R72: "Actualizar mercados" shows, for each place, the Kraken
        asset, the market for each money journal's currency, the minimums
        and the status."""
        self.kraken.action_kraken_refresh_markets()
        line = self.kraken.kraken_market_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.place_id, self.p_btc_x)
        self.assertEqual(line.kraken_asset, "XXBT")
        self.assertEqual(line.target, "USD")
        self.assertEqual(line.market, "XBTUSD")
        self.assertEqual(line.min_quantity, "0.00005000 BTC")
        self.assertEqual(line.cost_min, "0.5 USD")
        self.assertEqual(line.status, "online")
        self.fake.pairs["XXBTZUSD"]["status"] = "cancel_only"
        self.kraken.action_kraken_refresh_markets()
        self.assertEqual(self.kraken.kraken_market_ids.status, "offline")
        self.assertEqual(len(self.kraken.kraken_market_ids), 1)

    # ------------------------------------------------------------------
    # test 43 and 44: dry run and live
    def test_43_dry_run(self):
        """R56, R71 (test 43): in dry run the order is validated only, with
        the exact body of R71, and the conversion is simulated."""
        self.company.crypto_live_conversions = True
        self.kraken.enabled = True
        self.receipt_kraken()
        self.run_kraken()
        conversion = self.conversion()
        self.assertEqual(conversion.state, "simulated")
        self.assertFalse(conversion.movement_id)
        self.assertEqual(conversion.quote_price, "50000")
        self.assertEqual(conversion.quote_gross, "100")
        self.assertEqual(conversion.quote_fee, "0.4")
        self.assertEqual(conversion.quote_fee_asset, "USD")
        self.assertFalse(conversion.quote_firm)
        calls = self.fake.calls("AddOrder")
        self.assertEqual(len(calls), 1)
        nonce = calls[0]["fields"]["nonce"]
        self.assertEqual(
            calls[0]["body"],
            f"nonce={nonce}&ordertype=limit&type=sell&volume=0.00200000&pair=XBTUSD"
            f"&price=49500.0&timeinforce=IOC&oflags=fciq"
            f"&cl_ord_id=oes{self.company.id}-{conversion.id}"
            f"&deadline=2027-01-15T14%3A00%3A30Z&validate=true",
        )
        self.assertEqual(conversion.client_ref, f"oes{self.company.id}-{conversion.id}")
        self.assertFalse(self.Movement.search([("kind", "=", "conversion_out")]))
        self.assertEqual(self.fake.calls("TradeVolume")[0]["fields"]["pair"], "XBTUSD")
        self.assertFalse(self.fake.calls("QueryOrders"))

    def test_44_live(self):
        """R71, R59, R61 (test 44): a live sale is sent once without
        validate, followed by QueryOrders and QueryTrades, and posted."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.run_kraken()
        conversion = self.conversion()
        calls = self.fake.calls("AddOrder")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("validate", calls[0]["fields"])
        self.assertEqual(calls[0]["fields"]["cl_ord_id"], conversion.client_ref)
        self.assertEqual(conversion.order_ref, ORDER)
        query = self.fake.calls("QueryOrders")[0]["fields"]
        self.assertEqual(query["txid"], ORDER)
        self.assertEqual(query["trades"], "true")
        self.assertEqual(self.fake.calls("QueryTrades")[0]["fields"]["txid"], TRADE)
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(conversion.filled_atomic, "200000")
        self.assertEqual(conversion.average_price, "50000")
        self.assertEqual(conversion.gross, "100")
        self.assertEqual(conversion.fee_total, "0.4")
        self.assertEqual(conversion.closed_time, datetime(2027, 1, 15, 14, 1))
        fill = conversion.fill_ids
        self.assertEqual(len(fill), 1)
        self.assertEqual(fill.ref, TRADE)
        self.assertEqual(fill.quantity_atomic, "200000")
        self.assertEqual(fill.price, "50000")
        self.assertEqual(fill.fee, "0.4")
        self.assertEqual(fill.fee_asset, "USD")
        self.assertEqual(fill.time, datetime(2027, 1, 15, 14, 1))
        movement = conversion.movement_id
        self.assertEqual(movement.place_id, self.p_btc_x)
        self.assertEqual(movement.quantity_atomic, "-200000")
        self.assertEqual(movement.allocation_ids.lot_id.cost, 6100.00)
        self.assertEntry(
            movement.move_id,
            [
                ("1106.01", 6075.60, 0.0, 99.60),
                ("6201.01", 24.40, 0.0, None),
                ("1105.02", 0.0, 6100.00, None),
            ],
        )
        self.assertEqual(self.queue(), 0)
        # the next runs never send it again
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)
        self.assertLedgerAgrees()

    def test_r71_limit_price_rounds_down(self):
        """R71: the limit price is the reference price less the maximum
        deviation, rounded down to pair_decimals; the volume has exactly
        lot_decimals decimals."""
        self.kraken.sudo().write({"max_deviation_pct": 1.5})
        result = self.kraken._crypto_sell(
            "BTC",
            123456,
            "USD",
            {
                "price": Decimal("50000.1"),
                "reference_price": Decimal("50000.1"),
                "max_deviation_pct": Decimal("1.5"),
            },
            "oes1-99",
            True,
        )
        fields = self.fake.calls("AddOrder")[0]["fields"]
        self.assertEqual(fields["price"], "49250.0")  # 49250.0985 rounded down
        self.assertEqual(fields["volume"], "0.00123456")
        self.assertIsNone(result["order_ref"])
        self.assertTrue(result["accepted"])
        self.assertEqual(result["detail"], "sell 0.00123456 XBTUSD @ limit 49250.0")

    def test_r71_cost_minimum(self):
        """R71: the gross is checked against costmin before sending."""
        self.fake.pairs["XXBTZUSD"]["costmin"] = "500"
        with self.assertRaises(CryptoConnectorError) as caught:
            self.kraken._crypto_sell(
                "BTC",
                200000,
                "USD",
                {"price": Decimal(50000), "reference_price": Decimal(50000)},
                "oes1-99",
                False,
            )
        self.assertEqual(caught.exception.code, "min_size")
        self.assertFalse(self.fake.calls("AddOrder"))

    def test_74_client_ref_length(self):
        """R74: a client reference longer than 18 characters is refused
        (invalid) and nothing is sent."""
        with self.assertRaises(CryptoConnectorError) as caught:
            self.kraken._crypto_sell(
                "BTC",
                200000,
                "USD",
                {"price": Decimal(50000), "reference_price": Decimal(50000)},
                "oes12345-1234567890",
                False,
            )
        self.assertEqual(caught.exception.code, "invalid")
        self.assertFalse(caught.exception.retryable)
        self.assertFalse(self.fake.calls("AddOrder"))
        self.kraken._crypto_sell(
            "BTC",
            200000,
            "USD",
            {"price": Decimal(50000), "reference_price": Decimal(50000)},
            "oes12345-123456789",
            True,
        )
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)

    def test_r71_fees_and_quote(self):
        """R71: fees from TradeVolume, cached for an hour; the quote is the
        bid, not firm, with the taker fee in the target."""
        fees = self.kraken._crypto_fees("BTC", "USD")
        self.assertEqual(fees["taker"], Decimal("0.4000"))
        self.assertEqual(fees["maker"], Decimal("0.2500"))
        self.assertEqual(fees["volume"], Decimal("0.0000"))
        self.assertEqual(fees["currency"], "ZUSD")
        self.kraken._crypto_fees("BTC", "USD")
        self.assertEqual(len(self.fake.calls("TradeVolume")), 1, "cached")
        quote = self.kraken._crypto_quote("BTC", 200000, "USD")
        self.assertEqual(quote["price"], Decimal("50000.0"))
        self.assertEqual(quote["gross"], Decimal("100"))
        self.assertEqual(quote["fee"], Decimal("0.4"))
        self.assertEqual(quote["fee_asset"], "USD")
        self.assertIsNone(quote["quote_ref"])
        self.assertIsNone(quote["expires_at"])
        self.assertFalse(quote["firm"])
        self.tick("2027-01-15 15:00:01")
        self.kraken._crypto_fees("BTC", "USD")
        self.assertEqual(len(self.fake.calls("TradeVolume")), 2, "an hour later")
        ticker = self.kraken._crypto_ticker("BTC", "USD")
        self.assertEqual(ticker["bid"], Decimal("50000.0"))
        self.assertEqual(ticker["ask"], Decimal("50010.0"))
        self.assertEqual(ticker["last"], Decimal("50005.0"))
        self.assertEqual(ticker["time"], datetime(2027, 1, 15, 15, 0, 1))
        self.assertEqual(self.fake.calls("Ticker")[-1]["params"], {"pair": "XBTUSD"})

    # ------------------------------------------------------------------
    # order status (R71, R59, R60)
    def status_of(self, answer, order_ref=ORDER):
        self.fake.answers["QueryOrders"] = {ORDER: answer}
        return self.kraken._crypto_status(order_ref, "oes1-7")

    def test_r71_status_mapping(self):
        """R71: Kraken's order states mapped to the interface's."""
        cases = [
            (order("pending", vol_exec="0.00000000"), "open", 0),
            (order("open", vol_exec="0.00000000"), "open", 0),
            (order("open", vol_exec="0.00050000"), "partially_filled", 50000),
            (order("closed"), "filled", 200000),
            # IOC closed the rest: final, with what was filled
            (order("closed", vol_exec="0.00120000"), "cancelled", 120000),
            (order("canceled", vol_exec="0.00000000"), "cancelled", 0),
            (order("expired", vol_exec="0.00050000"), "expired", 50000),
        ]
        for answer, state, filled in cases:
            with self.subTest(status=answer["status"], vol_exec=answer["vol_exec"]):
                status = self.status_of(answer)
                self.assertEqual(status["state"], state)
                self.assertEqual(status["filled"], filled)
        status = self.status_of(order("closed"))
        self.assertEqual(status["average_price"], Decimal("50000.0"))
        self.assertEqual(status["gross"], Decimal("100.00000"))
        self.assertEqual(status["fees"], [{"asset": "USD", "amount": Decimal("0.4")}])
        self.assertEqual(status["closed_time"], datetime(2027, 1, 15, 14, 1))
        self.assertEqual(status["order_ref"], ORDER)
        self.assertEqual(
            status["fills"],
            [
                {
                    "ref": TRADE,
                    "time": datetime(2027, 1, 15, 14, 1),
                    "quantity": 200000,
                    "price": Decimal("50000.0"),
                    "fee": Decimal("0.4"),
                    "fee_asset": "USD",
                }
            ],
        )
        # trades of another order are not this order's fills
        self.fake.answers["QueryTrades"] = trade(order_ref="OTHER-ORDER")
        self.assertEqual(self.status_of(order("closed"))["fills"], [])
        # an order Kraken does not return: unknown, asked again later
        self.fake.answers["QueryOrders"] = {}
        status = self.kraken._crypto_status(ORDER, "oes1-7")
        self.assertEqual(status["state"], "unknown")

    def test_r71_cancel(self):
        """R71: CancelOrder with the order's txid; count >= 1 is true."""
        self.assertTrue(self.kraken._crypto_cancel(ORDER))
        self.assertEqual(self.fake.calls("CancelOrder")[0]["fields"]["txid"], ORDER)
        self.fake.answers["CancelOrder"] = {"count": 0}
        self.assertFalse(self.kraken._crypto_cancel(ORDER))

    def test_r71_balances(self):
        """R71: Balance with assetVersion=1; XBT and BTC are both BTC."""
        self.fake.answers["Balance"] = {
            "XBT": "0.0020000000",
            "BTC": "0.0010000000",
            "USD": "99.6000",
            "USDT": "1.00000000",
        }
        balances = self.kraken._crypto_balances()
        self.assertEqual(balances["BTC"], Decimal("0.003"))
        self.assertEqual(balances["USD"], Decimal("99.6"))
        self.assertEqual(balances["USDT"], Decimal("1"))
        self.assertNotIn("XBT", balances)

    # ------------------------------------------------------------------
    # test 45: errors, and whether the order may exist
    def test_45_error_mapping(self):
        """R70 (test 45): each Kraken error string raises the R55 code of the
        table; warnings are ignored; HTTP errors, non-JSON bodies and
        timeouts are unknown and retryable."""
        for error, code, retryable in ERRORS:
            with self.subTest(error=error):
                self.kraken._crypto_kraken_clear_pause()
                self.fake.answers["Balance"] = Errors(f"{error}:detalle de ejemplo")
                with self.assertRaises(CryptoConnectorError) as caught:
                    self.kraken._crypto_balances()
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(caught.exception.retryable, retryable)
                self.assertIn(error, caught.exception.message)
        self.kraken._crypto_kraken_clear_pause()
        others = [
            FakeResponse({"error": [], "result": {}}, status_code=500),
            FakeResponse(text="<html>no es JSON</html>"),
            requests.Timeout,
        ]
        for answer in others:
            with self.subTest(answer=answer):
                self.fake.answers["Balance"] = answer
                with self.assertRaises(CryptoConnectorError) as caught:
                    self.kraken._crypto_balances()
                self.assertEqual(caught.exception.code, "unknown")
                self.assertTrue(caught.exception.retryable)
        # warnings are logged and ignored
        self.fake.answers["Balance"] = lambda request: FakeResponse(
            {"error": ["WGeneral:Aviso de ejemplo"], "result": {"XBT": "1.0"}}
        )
        self.assertEqual(self.kraken._crypto_balances()["BTC"], Decimal(1))
        self.assertTrue(
            self.Log.search([("summary", "ilike", "WGeneral:Aviso de ejemplo")])
        )

    def test_45_order_errors(self):
        """R70, R60 (test 45): an AddOrder error after which the order may
        exist leaves the conversion sent: it is never sent again, only
        looked up by client reference; only an error that proves Kraken
        refused the order ends it."""
        self.go_live_kraken()
        final_state = {"insufficient_funds": "waiting_funds"}
        start = datetime(2027, 1, 15, 14, 0)
        for index, (error, code, retryable) in enumerate(ERRORS):
            with (
                self.subTest(error=error),
                contextlib.closing(self.env.cr.savepoint()),
            ):
                self.env.invalidate_all()  # the previous case was rolled back
                self.tick(start + timedelta(minutes=20 * index))
                self.fake.requests.clear()
                self.fake.last_nonce = 0
                self.kraken._crypto_kraken_clear_pause()
                self.fake.answers["AddOrder"] = Errors(error)
                self.receipt_kraken()
                self.run_kraken()
                conversion = self.conversion()
                self.assertEqual(len(self.fake.calls("AddOrder")), 1)
                if retryable:
                    self.assertEqual(conversion.state, "submitted")
                    self.assertFalse(conversion.closed)
                else:
                    self.assertEqual(conversion.state, final_state.get(code, "failed"))
                    self.assertIn(error, conversion.error)
                self.tick(start + timedelta(minutes=20 * index + 6))
                self.fake.answers.pop("AddOrder")
                self.run_kraken()
                sent = [
                    call["fields"]["cl_ord_id"] for call in self.fake.calls("AddOrder")
                ]
                self.assertEqual(
                    sent.count(conversion.client_ref), 1, "never sent again"
                )
                looked_up = [
                    call["fields"].get("cl_ord_id")
                    for call in self.fake.calls("OpenOrders")
                    + self.fake.calls("ClosedOrders")
                ]
                if retryable:
                    self.assertEqual(len(sent), 1)
                    self.assertEqual(
                        looked_up, [conversion.client_ref, conversion.client_ref]
                    )
                    self.assertEqual(conversion.state, "submitted", "still unknown")
                else:
                    # refused: never looked up, and the next run sends
                    # nothing new (#292): a refused key or permission puts
                    # the account back in dry run, another refusal holds the
                    # queue, insufficient funds wait for funds
                    self.assertNotIn(conversion.client_ref, looked_up)
                    self.assertNotEqual(conversion.state, "submitted")
                    self.assertEqual(len(sent), 1, "nothing new is sent")
                    self.assertEqual(
                        self.kraken.dry_run, code in ("auth", "permission")
                    )

    def test_45_timeout_then_found(self):
        """R60 (test 45): AddOrder times out; no second AddOrder; the next
        run finds the order by cl_ord_id in ClosedOrders, closed and fully
        executed, and the conversion is filled once."""
        self.go_live_kraken()
        self.fake.answers["AddOrder"] = requests.Timeout
        self.receipt_kraken()
        self.run_kraken()
        conversion = self.conversion()
        self.assertEqual(conversion.state, "submitted")
        self.assertFalse(conversion.order_ref)
        self.fake.answers.pop("AddOrder")
        self.fake.answers["ClosedOrders"] = {
            "closed": {ORDER: order("closed", cl_ord_id=conversion.client_ref)},
            "count": 1,
        }
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)
        open_call = self.fake.calls("OpenOrders")[0]["fields"]
        self.assertEqual(open_call["cl_ord_id"], conversion.client_ref)
        closed_call = self.fake.calls("ClosedOrders")[0]["fields"]
        self.assertEqual(closed_call["cl_ord_id"], conversion.client_ref)
        created = int((conversion.create_date - datetime(1970, 1, 1)).total_seconds())
        self.assertEqual(closed_call["start"], str(created - 60))
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(conversion.order_ref, ORDER)
        document = f"{conversion._name},{conversion.id}"
        self.assertEqual(
            len(self.Movement.search([("document_ref", "=", document)])), 1
        )
        self.tick("2027-01-15 14:10:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)
        self.assertEqual(
            len(self.Movement.search([("kind", "=", "conversion_out")])), 1
        )

    def test_45_open_order_found(self):
        """R60, R71: found among the open orders, the order is followed by
        its txid from then on."""
        self.go_live_kraken()
        self.fake.answers["AddOrder"] = Errors("EService:Unavailable")
        self.receipt_kraken()
        self.run_kraken()
        conversion = self.conversion()
        self.fake.answers.pop("AddOrder")
        self.fake.answers["OpenOrders"] = {
            "open": {ORDER: order("open", vol_exec="0.00000000")}
        }
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(conversion.order_ref, ORDER)
        self.assertEqual(conversion.state, "submitted")
        self.assertFalse(self.fake.calls("ClosedOrders"))
        self.tick("2027-01-15 14:10:00")
        self.run_kraken()
        self.assertEqual(self.fake.calls("QueryOrders")[-1]["fields"]["txid"], ORDER)
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)

    def test_45_never_found(self):
        """R71: nothing found by cl_ord_id is unknown for ten minutes, then
        rejected (the order never reached the book); the queue returns."""
        self.go_live_kraken()
        self.fake.answers["AddOrder"] = Errors("EService:Deadline elapsed")
        self.receipt_kraken()
        self.run_kraken()
        conversion = self.conversion()
        self.fake.answers.pop("AddOrder")
        self.tick("2027-01-15 14:09:00")
        self.assertEqual(
            self.kraken._crypto_status(None, conversion.client_ref)["state"], "unknown"
        )
        self.tick("2027-01-15 14:10:01")
        status = self.kraken._crypto_status(None, conversion.client_ref)
        self.assertEqual(status["state"], "rejected")
        self.assertEqual(status["filled"], 0)
        self.run_kraken()
        self.assertEqual(conversion.state, "failed")
        self.assertEqual(conversion.filled_atomic, "0")
        # the queue went back: a new conversion, with its own reference
        self.assertEqual(len(self.fake.calls("AddOrder")), 2)
        self.assertNotEqual(
            self.fake.calls("AddOrder")[1]["fields"]["cl_ord_id"],
            conversion.client_ref,
        )
        self.assertEqual(self.conversion().state, "filled")

    def test_r60_lookup_is_strict(self):
        """R60, R71: an order is ours only if Kraken says so: an order with
        another client reference is not ours, and an answer that cannot
        tell several orders apart is unclear (looked up again), never taken
        as "found" nor as "not found"."""
        other = order("closed", cl_ord_id="oes1-otra")
        self.fake.answers["OpenOrders"] = {"open": {"OTHER-1": other}}
        self.tick("2027-01-15 14:20:00")
        status = self.kraken._crypto_status(None, "oes1-7")
        self.assertEqual(status["state"], "unknown")
        self.assertTrue(self.fake.calls("ClosedOrders"), "not ours: keep looking")
        anonymous = {key: value for key, value in order("closed").items()}
        self.fake.answers["OpenOrders"] = {
            "open": {"ANON-1": anonymous, "ANON-2": dict(anonymous)}
        }
        with self.assertRaises(CryptoConnectorError) as caught:
            self.kraken._crypto_status(None, "oes1-7")
        self.assertEqual(caught.exception.code, "unknown")
        self.assertTrue(caught.exception.retryable)
        # one order, the one Kraken filtered for us
        self.fake.answers["OpenOrders"] = {"open": {ORDER: dict(anonymous)}}
        self.assertEqual(self.kraken._crypto_status(None, "oes1-7")["order_ref"], ORDER)

    def test_70_rate_limit_pause(self):
        """R70: after rate_limit, no private call for that account for five
        minutes; public calls still go. During the pause nothing reaches
        Kraken, so the error is final: there is no order to look up."""
        self.fake.answers["Balance"] = Errors("EAPI:Rate limit exceeded")
        with self.assertRaises(CryptoConnectorError):
            self.kraken._crypto_balances()
        self.fake.answers.pop("Balance")
        self.assertEqual(len(self.fake.calls("Balance")), 1)
        self.tick("2027-01-15 14:04:59")
        with self.assertRaises(CryptoConnectorError) as caught:
            self.kraken._crypto_balances()
        self.assertEqual(caught.exception.code, "rate_limit")
        self.assertFalse(caught.exception.retryable)
        self.assertEqual(len(self.fake.calls("Balance")), 1, "nothing sent")
        self.kraken._crypto_markets(["BTC"])
        self.tick("2027-01-15 14:05:01")
        self.kraken._crypto_balances()
        self.assertEqual(len(self.fake.calls("Balance")), 2)

    # ------------------------------------------------------------------
    # test 46: the account's ledger
    def test_46_movements(self):
        """R71, R82 (test 46): Ledgers, paged by cursor, mapped to the
        interface's rows; the place's source rows are its coin's and the
        money rows."""
        pages = [
            {
                "ledger": {
                    "L4UESK-KG3EQ-UFO4T5": {
                        "refid": "FTQcuak-V6Za8qrWnhzTx67yYHz8Tg",
                        "time": 1800021000.0,
                        "type": "deposit",
                        "subtype": "",
                        "aclass": "currency",
                        "asset": "XXBT",
                        "amount": "0.0030000000",
                        "fee": "0.0000000000",
                        "balance": "0.0030000000",
                    },
                    "LTRADE-BTC-00001": {
                        "refid": TRADE,
                        "time": 1800021660.0,
                        "type": "trade",
                        "subtype": "",
                        "aclass": "currency",
                        "asset": "XXBT",
                        "amount": "-0.0020000000",
                        "fee": "0.0000000000",
                        "balance": "0.0010000000",
                    },
                },
                "count": 3,
                "cursor": {"next": "abc"},
            },
            {
                "ledger": {
                    "LTRADE-USD-00001": {
                        "refid": TRADE,
                        "time": 1800021660.0,
                        "type": "trade",
                        "subtype": "",
                        "aclass": "currency",
                        "asset": "ZUSD",
                        "amount": "99.6000",
                        "fee": "0.4000",
                        "balance": "99.6000",
                    },
                    "LSTAKE-00001": {
                        "refid": "RSTAKE-0001",
                        "time": 1800021700.0,
                        "type": "staking",
                        "subtype": "",
                        "aclass": "currency",
                        "asset": "ZUSD",
                        "amount": "0.0000",
                        "fee": "0.0000",
                        "balance": "99.6000",
                    },
                },
                "count": 3,
            },
        ]
        self.fake.answers["Ledgers"] = lambda request: pages[
            1 if request["fields"].get("cursor") == "abc" else 0
        ]
        since = datetime(2027, 1, 15, 0, 0)
        until = datetime(2027, 1, 16, 0, 0)
        rows = self.kraken._crypto_movements(since, until)
        calls = self.fake.calls("Ledgers")
        self.assertEqual(len(calls), 2)
        first = calls[0]["fields"]
        self.assertEqual(first["asset"], "all")
        self.assertEqual(first["start"], "1799971200")
        self.assertEqual(first["end"], "1800057600")
        self.assertEqual(first["with_cursor"], "true")
        self.assertNotIn("cursor", first)
        self.assertEqual(calls[1]["fields"]["cursor"], "abc")
        by_ref = {row["ref"]: row for row in rows}
        deposit = by_ref["L4UESK-KG3EQ-UFO4T5"]
        self.assertEqual(deposit["kind"], "deposit")
        self.assertEqual(deposit["asset"], "BTC")
        self.assertEqual(deposit["amount"], Decimal("0.003"))
        self.assertEqual(deposit["fee"], Decimal(0))
        self.assertEqual(deposit["balance"], Decimal("0.003"))
        self.assertEqual(deposit["order_ref"], "FTQcuak-V6Za8qrWnhzTx67yYHz8Tg")
        self.assertEqual(deposit["time"], datetime(2027, 1, 15, 13, 50))
        self.assertEqual(by_ref["LTRADE-BTC-00001"]["kind"], "trade")
        self.assertEqual(by_ref["LTRADE-BTC-00001"]["amount"], Decimal("-0.002"))
        self.assertEqual(by_ref["LTRADE-BTC-00001"]["order_ref"], TRADE)
        self.assertEqual(by_ref["LTRADE-USD-00001"]["asset"], "USD")
        self.assertEqual(by_ref["LTRADE-USD-00001"]["fee"], Decimal("0.4"))
        self.assertEqual(by_ref["LSTAKE-00001"]["kind"], "other")
        # the place's rows for reconciliation (R82)
        source = self.p_btc_x._crypto_source_rows(since, until)
        self.assertEqual(
            {row["ref"] for row in source},
            {
                "L4UESK-KG3EQ-UFO4T5",
                "LTRADE-BTC-00001",
                "LTRADE-USD-00001",
                "LSTAKE-00001",
            },
        )
        self.assertIsNone(self.p_btc_w._crypto_source_rows(since, until))

    def test_46_unknown_orders(self):
        """R60, R71: after test 44, the trade of the conversion is known by
        its fills; a trade nobody knows is shown on the account."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.run_kraken()
        self.assertEqual(self.conversion().state, "filled")
        ledger = {
            "LTRADE-BTC-00001": {
                "refid": TRADE,
                "time": 1800021660.0,
                "type": "trade",
                "asset": "XXBT",
                "amount": "-0.0020000000",
                "fee": "0",
                "balance": "0",
            },
            "LTRADE-BTC-00002": {
                "refid": "TOTHER-TRADE-000",
                "time": 1800021700.0,
                "type": "trade",
                "asset": "XXBT",
                "amount": "-0.0010000000",
                "fee": "0",
                "balance": "0",
            },
        }
        self.fake.answers["Ledgers"] = {"ledger": ledger, "count": 2}
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(
            [row["ref"] for row in self.kraken.unknown_orders], ["TOTHER-TRADE-000"]
        )

    # ------------------------------------------------------------------
    # test 47: no path out
    def test_47_allowed_paths(self):
        """R65, R71 (test 47): the allowed paths are exactly R71's list,
        none moves funds out, and a call to /0/private/Withdraw raises before
        the fake server is reached."""
        self.assertEqual(self.kraken._crypto_allowed_paths(), ALLOWED)
        self.assertFalse(self.kraken._crypto_allowed_paths() & FUNDS_OUT)
        for path in sorted(FUNDS_OUT):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(
                    CryptoConnectorError, f"Ruta no permitida por diseño: {path}"
                ) as caught,
            ):
                self.kraken._crypto_http_request("POST", path, data="nonce=1")
            self.assertEqual(caught.exception.code, "permission")
        with self.assertRaises(CryptoConnectorError):
            self.kraken._crypto_kraken_private("Withdraw", [("asset", "XBT")])
        self.assertFalse(self.fake.requests, "the fake was never reached")

    def test_47_every_call_allowed(self):
        """R65: every interface method, a full live sale and the
        reconciliation pull call only allowed paths."""
        account = self.kraken
        account._crypto_check_access()
        account._crypto_markets(["BTC"])
        account._crypto_ticker("BTC", "USD")
        account._crypto_quote("BTC", 200000, "USD")
        account._crypto_fees("BTC", "USD")
        account._crypto_balances()
        account._crypto_cancel(ORDER)
        account._crypto_status(ORDER, "oes1-1")
        account._crypto_status(None, "oes1-1")
        account._crypto_movements(datetime(2027, 1, 1), datetime(2027, 1, 2))
        self.go_live_kraken()
        self.receipt_kraken()
        self.run_kraken()
        self.assertEqual(self.conversion().state, "filled")
        self.assertTrue(self.fake.paths())
        self.assertLessEqual(self.fake.paths(), ALLOWED)
        self.assertFalse(self.fake.paths() & FUNDS_OUT)

    def test_r52_other_connectors_untouched(self):
        """F.2: the Kraken methods answer only for Kraken accounts; the
        simulator still never opens a connection."""
        self.assertEqual(self.account._crypto_allowed_paths(), set())
        self.account._crypto_markets(["BTC"])
        self.assertFalse(self.fake.requests)
        self.assertEqual(self.kraken._crypto_base_url(), "https://api.kraken.com")
        self.assertTrue(self.kraken._crypto_supports_validation())
        self.assertEqual(self.account._crypto_allowed_paths(), set())

    def test_r63_no_key(self):
        """R63, R70: without a saved key, a private call fails as auth and
        nothing is sent."""
        self.kraken.sudo().write({"api_key": False, "api_secret": False})
        with self.assertRaises(CryptoConnectorError) as caught:
            self.kraken._crypto_balances()
        self.assertEqual(caught.exception.code, "auth")
        self.assertFalse(self.fake.requests)

    def test_r69_nonce_survives_rollback(self):
        """R69: a call made in a step that is then rolled back has still
        reached Kraken; the next nonce is larger all the same."""
        with contextlib.suppress(RuntimeError), self.env.cr.savepoint():
            self.kraken._crypto_balances()
            raise RuntimeError("step rolled back")
        self.kraken._crypto_balances()
        nonces = [call["fields"]["nonce"] for call in self.fake.calls("Balance")]
        self.assertEqual(nonces, [str(NOW_MS), str(NOW_MS + 1)])
        self.assertEqual(len(self.fake.calls("Balance")), 2)

    def test_r69_stored_nonce_ahead(self):
        """R69: the nonce is taken under a row lock from the stored value,
        so a stored nonce ahead of the clock is never repeated."""
        self.kraken.sudo().kraken_last_nonce = str(NOW_MS + 10**6)
        self.kraken._crypto_balances()
        self.assertEqual(
            self.fake.calls("Balance")[0]["fields"]["nonce"], str(NOW_MS + 10**6 + 1)
        )

    def test_r67_market_lines_company(self):
        """R67: the market lines follow the company rules."""
        self.kraken.action_kraken_refresh_markets()
        other = self._create_company(name="Otra Empresa Ejemplo SRL")
        self.assertTrue(
            self.env["account.journal"].search(
                [("company_id", "=", other.id), ("type", "=", "bank")]
            ),
            "the second company has a bank journal",
        )
        user = self.carla
        lines = self.env["account.crypto.kraken.market"].with_user(user)
        self.assertEqual(len(lines.search([])), 1)
        user.write({"company_ids": [(6, 0, other.ids)], "company_id": other.id})
        self.assertFalse(lines.with_context(allowed_company_ids=other.ids).search([]))
