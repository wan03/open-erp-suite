# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""BTCPay rows for the reconciliation (M6): R82, R83, R84, R87 and acceptance
test 37 of specs/payment_crypto_treasury.md, with the fake BTCPay Server."""

from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import (
    INVOICE_17,
    INVOICE_21,
    PAYMENT_17,
    PAYMENT_21_CHAIN,
    PAYMENT_21_LN,
    RECEIVED,
    TXID_21,
    BTCPayReceiptCommon,
)

UNKNOWN_HASH = "9999000000000000000000000000000000000000000000000000000000000099"
JAN_FROM = "2027-01-01 00:00:00"
JAN_TO = "2027-01-31 23:59:59"


def unix(text):
    return int((datetime.fromisoformat(text) - datetime(1970, 1, 1)).total_seconds())


@tagged("post_install", "-at_install")
class TestSourceRows(BTCPayReceiptCommon):
    def paid_17_and_21(self):
        """Tests 17 and 21 done: two BTCPay invoices, three receipts."""
        self.invoice_17()
        self.invoice_21()
        tx17 = self.pay(INVOICE_17, self.w1_invoice())
        tx21 = self.pay(INVOICE_21, self.w1_invoice(), when="2027-01-15 15:00:00")
        self.assertFalse((tx17 | tx21).filtered("crypto_pending"))
        return tx17, tx21

    def wallet_of_test_37(self):
        server = self.server
        server.wallet_transactions = [
            {
                "transactionHash": TXID_21,
                "comment": "",
                "amount": "0.00100000",
                "blockHash": "b" * 64,
                "blockHeight": 900001,
                "confirmations": 6,
                "timestamp": RECEIVED + 3700,
                "status": "Confirmed",
                "labels": {},
            },
            {
                "transactionHash": UNKNOWN_HASH,
                "comment": "",
                "amount": "-0.00050000",
                "blockHash": "c" * 64,
                "blockHeight": 900200,
                "confirmations": 3,
                "timestamp": unix("2027-01-20 14:00:00"),
                "status": "Confirmed",
                "labels": {},
            },
            {
                "transactionHash": "a" * 64,
                "comment": "",
                "amount": "0.01000000",
                "blockHash": None,
                "blockHeight": None,
                "confirmations": 0,
                "timestamp": unix("2027-01-21 10:00:00"),
                "status": "Unconfirmed",
                "labels": {},
            },
        ]
        server.confirmed_balance = "0.00050000"

    def btcpay_statement(self, place=None):
        return self.Statement.create(
            {
                "place_id": (place or self.p_btc_w).id,
                "source": "btcpay",
                "date_from": self.utc(JAN_FROM),
                "date_to": self.utc(JAN_TO),
            }
        )

    @staticmethod
    def statement_line(statement, reference):
        return statement.line_ids.filtered(lambda line: line.reference == reference)

    def test_37_btcpay_statement(self):
        """Test 37 (R82, R83, R86, R87): after tests 17 and 21, a BTCPay
        statement of P-BTC-W for January: the receipt lines are matched; the
        wallet line whose hash is the on-chain payment's txid is matched to
        the same movement; the unknown wallet line is missing in the books;
        the balance difference is shown; "Crear movimiento" on the unknown
        line opens "Registrar traslado" with 0.00050000 BTC out of P-BTC-W."""
        tx17, tx21 = self.paid_17_and_21()
        self.wallet_of_test_37()
        self.server.requests.clear()
        statement = self.btcpay_statement()
        statement.with_user(self.carla).action_fetch()
        self.assertEqual(
            sorted(statement.line_ids.mapped("reference")),
            sorted([PAYMENT_17, PAYMENT_21_CHAIN, TXID_21, UNKNOWN_HASH]),
        )
        movement_17 = tx17.crypto_movement_ids
        chain = tx21.crypto_movement_ids.filtered(lambda m: m.place_id == self.p_btc_w)
        line_17 = self.statement_line(statement, PAYMENT_17)
        self.assertEqual(
            (line_17.kind, line_17.match_state, line_17.movement_id),
            ("receipt", "matched", movement_17),
        )
        self.assertEqual(line_17.quantity_atomic, "200000")
        self.assertEqual(line_17.time, self.utc("2027-01-15 14:00:00"))
        line_21 = self.statement_line(statement, PAYMENT_21_CHAIN)
        self.assertEqual(
            (line_21.kind, line_21.match_state, line_21.movement_id),
            ("receipt", "matched", chain),
        )
        wallet = self.statement_line(statement, TXID_21)
        self.assertEqual(
            (wallet.kind, wallet.match_state, wallet.movement_id),
            ("deposit", "matched", chain),
        )
        unknown = self.statement_line(statement, UNKNOWN_HASH)
        self.assertEqual(
            (unknown.kind, unknown.match_state, unknown.quantity_atomic),
            ("withdrawal", "missing_in_books", "-50000"),
        )
        self.assertFalse(statement.gap_ids)
        # R84: the source's balance and the difference with the books
        self.assertEqual(statement.reported_balance_text, "0.00050000")
        self.assertEqual(statement.reported_balance_display, "0.00050000 BTC")
        self.assertEqual(statement.books_balance_display, "0.00300000 BTC")
        self.assertEqual(statement.balance_difference_display, "0.00250000 BTC")
        self.assertTrue(statement.balance_differs)
        # R85: "Crear movimiento" opens "Registrar traslado" prefilled
        action = unknown.with_user(self.carla).action_create_movement()
        self.assertEqual(action["res_model"], "account.crypto.transfer.wizard")
        self.assertEqual(action["name"], "Registrar traslado")
        self.assertEqual(action["context"]["default_place_id"], self.p_btc_w.id)
        self.assertEqual(action["context"]["default_quantity_text"], "0.00050000")
        # R87: the calls
        invoices = self.server.calls("invoices")
        self.assertEqual(len(invoices), 1)
        self.assertEqual(
            invoices[0]["params"],
            {
                "startDate": str(unix("2026-12-25 00:00:00")),
                "endDate": str(unix(JAN_TO)),
                "status": "Settled",
                "skip": "0",
                "take": "100",
            },
        )
        self.assertEqual(
            sorted(
                call["path"].rsplit("/", 2)[-2] for call in self.server.calls("methods")
            ),
            sorted([INVOICE_17, INVOICE_21]),
        )
        for call in self.server.calls("methods"):
            self.assertEqual(call["params"], {"onlyAccountedPayments": "true"})
        wallet_calls = self.server.calls("wallet_txs")
        self.assertEqual(len(wallet_calls), 1)
        self.assertEqual(wallet_calls[0]["params"], {"statusFilter": "Confirmed"})
        self.assertEqual(len(self.server.calls("wallet")), 1)
        # fetching again adds nothing
        statement.with_user(self.carla).action_fetch()
        self.assertEqual(len(statement.line_ids), 4)

    def test_87_rows_of_the_hook(self):
        """R82, R87: the hook gives, in M5's format, one receipt row per
        settled payment of the place (the Lightning payment belongs to
        another place), the confirmed wallet rows signed, and the wallet's
        confirmed balance."""
        self.paid_17_and_21()
        self.wallet_of_test_37()
        result = self.p_btc_w._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        self.assertEqual(result["balance"], "0.00050000")
        self.assertEqual(result.get("money_balances") or {}, {})
        rows = {row["reference"]: row for row in result["rows"]}
        self.assertEqual(
            set(rows), {PAYMENT_17, PAYMENT_21_CHAIN, TXID_21, UNKNOWN_HASH}
        )
        self.assertEqual(
            {
                key: rows[PAYMENT_17][key]
                for key in ("kind", "asset", "quantity", "time", "order_ref")
            },
            {
                "kind": "receipt",
                "asset": "BTC",
                "quantity": "0.00200000",
                "time": RECEIVED,
                "order_ref": INVOICE_17,
            },
        )
        self.assertEqual(rows[UNKNOWN_HASH]["quantity"], "-0.00050000")
        self.assertEqual(rows[UNKNOWN_HASH]["kind"], "withdrawal")
        self.assertEqual(rows[TXID_21]["kind"], "deposit")
        self.assertEqual(rows[PAYMENT_17]["raw"]["invoice"]["id"], INVOICE_17)

    def test_87_lightning_place(self):
        """R87: the Lightning place gets only its invoice rows: no on-chain
        wallet call, no balance."""
        self.paid_17_and_21()
        self.wallet_of_test_37()
        self.server.requests.clear()
        result = self.p_btc_ln._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        self.assertEqual([row["reference"] for row in result["rows"]], [PAYMENT_21_LN])
        self.assertIsNone(result.get("balance"))
        self.assertFalse(self.server.calls("wallet_txs"))
        self.assertFalse(self.server.calls("wallet"))

    def test_87_monero_place(self):
        """R87: for XMR only invoice rows are fetched."""
        server = self.server
        server.add_invoice(
            "InvEjemploXMR0000000001",
            "100.00",
            [
                server.method(
                    "XMR-CHAIN",
                    "XMR",
                    "125.00",
                    [server.payment("abcd" * 16, "0.800000000000")],
                )
            ],
        )
        self.wallet_of_test_37()
        statement = self.btcpay_statement(self.p_xmr_w)
        statement.with_user(self.carla).action_fetch()
        line = statement.line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(
            (line.reference, line.kind, line.quantity_atomic, line.match_state),
            ("abcd" * 16, "receipt", "800000000000", "missing_in_books"),
        )
        self.assertFalse(statement.reported_balance_text)
        self.assertFalse(self.server.calls("wallet_txs"))

    def test_87_pages_of_invoices(self):
        """R87: invoices are read in pages of 100 (``skip``, ``take``) until a
        page is not full."""
        server = self.server
        for index in range(101):
            server.add_invoice(
                f"InvPagina{index:05d}",
                "1.00",
                [
                    server.method(
                        "BTC-CHAIN",
                        "BTC",
                        "50000.00",
                        [server.payment(f"{index:064x}-0", "0.00002000")],
                    )
                ],
                created=RECEIVED + index,
            )
        result = self.p_btc_w._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        self.assertEqual(
            len([r for r in result["rows"] if r["kind"] == "receipt"]), 101
        )
        pages = self.server.calls("invoices")
        self.assertEqual(
            [(call["params"]["skip"], call["params"]["take"]) for call in pages],
            [("0", "100"), ("100", "100")],
        )

    def test_87_rows_outside_the_period(self):
        """R82, R87: payments and wallet lines outside the period are left
        out of the rows (an invoice of the end of December paid in January
        is still read)."""
        server = self.server
        server.add_invoice(
            "InvDiciembre0000000001",
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [
                        server.payment(
                            "dic1" * 16 + "-0",
                            "0.00200000",
                            unix("2027-01-01 00:10:00"),
                        )
                    ],
                )
            ],
            created=unix("2026-12-31 23:55:00"),
        )
        server.add_invoice(
            "InvFebrero00000000001",
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [
                        server.payment(
                            "feb1" * 16 + "-0",
                            "0.00200000",
                            unix("2027-02-01 00:10:00"),
                        )
                    ],
                )
            ],
            created=unix("2027-01-31 23:55:00"),
        )
        result = self.p_btc_w._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        self.assertEqual(
            [row["reference"] for row in result["rows"]], ["dic1" * 16 + "-0"]
        )

    def test_87_place_without_btcpay(self):
        """R82: a place no BTCPay provider uses has no BTCPay source: the
        hook answers as without M6 and nothing is called."""
        self.assertIsNone(
            self.p_btc_x._crypto_source_rows(self.utc(JAN_FROM), self.utc(JAN_TO))
        )
        self.assertFalse(self.server.requests)

    def test_87_source_not_answering(self):
        """R82: when BTCPay does not answer, fetching stops with the reason
        and adds no line."""
        self.server.down = True
        statement = self.btcpay_statement()
        with self.assertRaises(UserError) as caught:
            statement.with_user(self.carla).action_fetch()
        self.assertEqual(
            caught.exception.args[0],
            "BTCPay Server no respondió (timeout).",
        )
        self.assertFalse(statement.line_ids)
