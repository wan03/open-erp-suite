# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Binance Pay rows for the reconciliation (M7): R82, R83 and R88 of
specs/payment_crypto_treasury.md, with the fake Binance Pay."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.payment_binance_merchant import const

from .common import PREPAY_18, TRANSACT_18, TX_DONE, BinanceReceiptCommon

JAN_FROM = "2027-01-01 00:00:00"
JAN_TO = "2027-01-31 23:59:59"
PREPAY_FEB = "700000000000000201"
PREPAY_MONEY = "700000000000000202"


@tagged("post_install", "-at_install")
class TestSourceRows(BinanceReceiptCommon):
    def paid_18(self):
        self.order_18()
        tx = self.binance_tx(self.w2_invoice(), PREPAY_18, "250.00")
        self.settle(tx, TX_DONE)
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        return tx

    def binance_statement(self):
        return self.Statement.create(
            {
                "place_id": self.p_usdt_b.id,
                "source": "binance_pay",
                "date_from": self.utc(JAN_FROM),
                "date_to": self.utc(JAN_TO),
            }
        )

    def test_88_binance_statement(self):
        """R82, R83, R88: a Binance Pay statement of P-USDT-B for January
        gets, for test 18's transaction, one line: reference ``prepayId``,
        kind receipt, time ``transactTime``, quantity ``orderAmount`` −
        ``commission`` (247.500000 USDT), fee ``commission``; it is matched
        with the receipt. A February payment and a money order give no
        line."""
        tx = self.paid_18()
        # a payment of February, and an order paid in money
        self.server.add_order(
            PREPAY_FEB, "10.00", transact_time=TRANSACT_18 + 30 * 86400000
        )
        feb = self.binance_tx(
            self.invoice("out_invoice", self.customer, 10.00, "2027-02-14"),
            PREPAY_FEB,
            "10.00",
        )
        self.settle(feb, "2027-02-14 14:00:00")
        self.server.add_order(PREPAY_MONEY, "100.00", currency="USD")
        money = self.binance_tx(
            self.w1_invoice(), PREPAY_MONEY, "100.00", order_currency="USD"
        )
        self.settle(money, "2027-01-16 10:00:00")
        self.server.requests.clear()
        statement = self.binance_statement()
        statement.with_user(self.carla).action_fetch()
        line = statement.line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(
            (line.reference, line.kind, line.quantity_atomic, line.fee_text),
            (PREPAY_18, "receipt", "247500000", "2.5"),
        )
        self.assertEqual(line.time, self.utc(TX_DONE))
        self.assertEqual(
            (line.match_state, line.movement_id),
            ("matched", tx.crypto_movement_ids),
        )
        self.assertFalse(statement.gap_ids)
        # R88: balances come by file import
        self.assertFalse(statement.reported_balance_text)
        self.assertEqual(
            [r["body"] for r in self.server.requests], [{"prepayId": PREPAY_18}]
        )
        self.assertEqual(
            {r["url"] for r in self.server.requests}, {const.ENDPOINT_QUERY_ORDER}
        )
        # fetching again adds nothing
        statement.with_user(self.carla).action_fetch()
        self.assertEqual(len(statement.line_ids), 1)

    def test_88_rows_of_the_hook(self):
        """R82, R88: the hook's rows in M5's format."""
        self.paid_18()
        rows = self.p_usdt_b._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        if isinstance(rows, dict):
            self.assertIsNone(rows.get("balance"))
            rows = rows["rows"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            {
                key: row[key]
                for key in ("reference", "kind", "asset", "quantity", "fee")
            },
            {
                "reference": PREPAY_18,
                "kind": "receipt",
                "asset": "USDT",
                "quantity": "247.50",
                "fee": "2.50",
            },
        )
        self.assertEqual(row["time"], self.utc(TX_DONE))
        self.assertEqual(row["raw"]["prepayId"], PREPAY_18)

    def test_88_payment_missing_in_the_books(self):
        """R83, R88: a paid order whose receipt is not in the books (it waits
        for a place) is "Falta en libros"."""
        self.order_18()
        self.binance.crypto_place_ids.unlink()
        tx = self.binance_tx(self.w2_invoice(), PREPAY_18, "250.00")
        self.settle(tx, TX_DONE)
        self.assertTrue(tx.crypto_pending)
        self.map_place(self.binance, self.usdt, "internal", self.p_usdt_b)
        statement = self.binance_statement()
        statement.with_user(self.carla).action_fetch()
        self.assertEqual(statement.line_ids.match_state, "missing_in_books")

    def test_88_place_without_binance(self):
        """R82: a place no Binance Pay provider uses has no Binance Pay
        source: the hook answers as without M7, nothing is called."""
        self.paid_18()
        self.server.requests.clear()
        self.assertIsNone(
            self.p_btc_x._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        )
        self.assertFalse(self.server.requests)

    def test_88_source_not_answering(self):
        """R82: when Binance Pay does not answer, fetching stops with the
        reason and adds no line."""
        self.paid_18()
        self.server.down = True
        statement = self.binance_statement()
        with self.assertRaises(UserError) as caught:
            statement.with_user(self.carla).action_fetch()
        self.assertEqual(
            caught.exception.args[0],
            "No se pudo contactar con Binance. Inténtelo de nuevo en unos minutos.",
        )
        self.assertFalse(statement.line_ids)
