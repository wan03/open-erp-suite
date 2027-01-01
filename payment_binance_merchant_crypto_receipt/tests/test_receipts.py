# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Receipts from Binance Pay (M7): R51 and acceptance test 18 of
specs/payment_crypto_treasury.md, with the fake Binance Pay order query of
section K (R89)."""

from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import config

from odoo.addons.payment_binance_merchant import const

from .common import (
    CREATE_18,
    PREPAY_18,
    TRADE_NO_18,
    TRANSACTION_18,
    TX_DONE,
    BinanceReceiptCommon,
)


@tagged("post_install", "-at_install")
class TestBinanceReceipts(BinanceReceiptCommon):
    def test_18_receipt_with_processor_fee(self):
        """Test 18 (R42, R51, W2): Binance Pay reports 250.00 USDT paid, with
        a commission of 2.50 USDT, at 1.000000 USD per USDT: Community's
        payment 1109.01 Dr 15,250.00; M2's entry 1105.03 Dr 15,097.50 /
        6201.02 Dr 152.50 / 1109.01 Cr 15,250.00 (USD -250.00); lot L2 of
        247.500000 USDT costing 15,097.50."""
        self.order_18()
        invoice = self.w2_invoice()
        tx = self.binance_tx(invoice, PREPAY_18, "250.00", trade_no=TRADE_NO_18)
        self.settle(tx, TX_DONE)
        payment = tx.payment_id
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEntry(
            payment.move_id,
            [
                ("1109.01", 15250.00, 0.0, 250.00),
                ("1102.01", 0.0, 15250.00, -250.00),
            ],
        )
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        movement = tx.crypto_movement_ids
        self.assertEqual(len(movement), 1)
        self.assertEqual(
            (movement.kind, movement.place_id, movement.coin_id),
            ("receipt", self.p_usdt_b, self.usdt),
        )
        self.assertEqual(movement.quantity_atomic, "247500000")
        self.assertEqual(movement.fee_quantity_atomic, "2500000")
        self.assertEqual(movement.fee_value, 152.50)
        self.assertEqual(movement.cost, 15097.50)
        self.assertEqual(movement.time, self.utc(TX_DONE))
        self.assertEqual(movement.crypto_payment_ref, TRANSACTION_18)
        self.assertEqual(
            movement.external_refs,
            {"order": PREPAY_18, "payment": TRANSACTION_18, "invoice": TRADE_NO_18},
        )
        self.assertEntry(
            movement.move_id,
            [
                ("1105.03", 15097.50, 0.0, None),
                ("6201.02", 152.50, 0.0, None),
                ("1109.01", 0.0, 15250.00, -250.00),
            ],
        )
        self.assertTrue(self.outstanding_line(payment).reconciled)
        lot = movement.created_lot_ids
        self.assertEqual(
            (lot.place_id, lot.remaining_display, lot.cost),
            (self.p_usdt_b, "247.500000", 15097.50),
        )
        price = movement.price_id
        self.assertEqual(
            (price.source, price.quote_currency_id, price.coin_id),
            ("processor", self.usd, self.usdt),
        )
        # Q9: 1.000000 USD per USDT, kept exact (the float mirror is not used)
        self.assertEqual(price.price_text, "1")
        self.assertEqual(price.time, datetime(2027, 1, 15, 13, 58))
        self.assertLedgerAgrees()
        # the call: the order query v2 with the transaction's prepay id
        self.assertEqual(
            [(r["method"], r["url"], r["body"]) for r in self.server.requests],
            [("POST", const.ENDPOINT_QUERY_ORDER, {"prepayId": PREPAY_18})],
        )
        self.assertEqual(self.server.requests[0]["provider"], self.binance)
        # post-processing again creates nothing new
        moves = self.crypto_moves()
        with self.frozen("2027-01-15 15:00:00"):
            tx._post_process()
        self.assertEqual(tx.crypto_movement_ids, movement)
        self.assertEqual(self.crypto_moves(), moves)

    def test_51_lines_of_the_contract(self):
        """R51: the R40 line M7 gives for test 18's order."""
        self.order_18()
        tx = self.binance_tx(self.w2_invoice(), PREPAY_18, "250.00")
        self.assertEqual(
            tx._crypto_receipt_lines(),
            [
                {
                    "coin": "USDT",
                    "network": "internal",
                    "quantity": "250.00",
                    "price": "1",
                    "price_time": datetime.utcfromtimestamp(CREATE_18 / 1000),
                    "received_time": self.utc(TX_DONE),
                    "processor_fee_quantity": "2.50",
                    "surcharge_quantity": "0",
                    "place_key": "USDT:internal",
                    "refs": {
                        "order": PREPAY_18,
                        "payment": TRANSACTION_18,
                        "invoice": TRADE_NO_18,
                    },
                    "final": True,
                }
            ],
        )

    def test_51_price_used_by_the_provider(self):
        """R51, Q9: for a document in DOP turned into a USDT order (the
        provider's own rate, or Binance's fiat price), the price is what the
        provider used: the document amount over the order amount. 15,250.00
        DOP for 250.00 USDT is 61 DOP per USDT, and the receipt is worth the
        document to the cent."""
        invoice = self.invoice(
            "out_invoice", self.customer, 15250.00, "2027-01-15", self.dop
        )
        self.server.add_order("700000000000000001", "250.00", commission="0")
        tx = self.binance_tx(invoice, "700000000000000001", "250.00", fiat=True)
        self.settle(tx, TX_DONE)
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        movement = tx.crypto_movement_ids
        self.assertEqual(movement.price_id.price_text, "61")
        self.assertEqual(movement.price_id.quote_currency_id, self.dop)
        self.assertEqual(movement.cost, 15250.00)
        self.assertEntry(
            movement.move_id,
            [("1105.03", 15250.00, 0.0, None), ("1109.01", 0.0, 15250.00, None)],
        )

    def test_51_price_with_many_decimals(self):
        """R51, R42: an implied price that does not end gives a value equal
        to the document amount after rounding (USD 100.00 for 99.123456
        USDT)."""
        invoice = self.w1_invoice()
        self.server.add_order("700000000000000002", "99.123456", commission="0.099123")
        tx = self.binance_tx(invoice, "700000000000000002", "99.123456", fiat=True)
        self.settle(tx, "2027-01-15 14:00:00")
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        movement = tx.crypto_movement_ids
        self.assertEqual(movement.quantity_atomic, str(99123456 - 99123))
        self.assertEntry(
            movement.move_id,
            [
                ("1105.03", 6093.90, 0.0, None),
                ("6201.02", 6.10, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )

    def test_51_money_order(self):
        """R51: an order in a currency of the books (a money order) gives no
        line: the business received money, not crypto assets. Nothing
        waits."""
        invoice = self.w1_invoice()
        self.server.add_order("700000000000000003", "100.00", currency="USD")
        tx = self.binance_tx(
            invoice, "700000000000000003", "100.00", order_currency="USD"
        )
        self.assertEqual(tx._crypto_receipt_lines(), [])
        self.settle(tx, TX_DONE)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertFalse(tx.crypto_movement_ids)
        self.assertFalse(tx.crypto_pending)

    def test_51_not_paid_yet(self):
        """R40, R51: an order Binance Pay does not report paid gives a line
        that is not final; the receipt waits (R43)."""
        invoice = self.w2_invoice()
        self.server.add_order(PREPAY_18, "250.00", status="PENDING")
        tx = self.binance_tx(invoice, PREPAY_18, "250.00")
        lines = tx._crypto_receipt_lines()
        self.assertEqual([line["final"] for line in lines], [False])
        self.settle(tx, TX_DONE)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error, "El valor recibido en USDT no cubre el pago registrado."
        )

    def test_51_refunded_after_payment(self):
        """R51: an order refunded since it was paid was paid: its receipt is
        recorded (the refund is a transaction of its own, R46)."""
        self.order_18()["status"] = "REFUNDED"
        tx = self.binance_tx(self.w2_invoice(), PREPAY_18, "250.00")
        self.assertEqual([line["final"] for line in tx._crypto_receipt_lines()], [True])

    def test_provider_not_answering(self):
        """The issue: a Binance Pay that does not answer never stops the
        customer's payment: the payment is posted and the invoice paid; the
        receipt waits with the reason, and "Reintentar" records it once
        Binance Pay answers (R39)."""
        self.order_18()
        self.server.down = True
        invoice = self.w2_invoice()
        tx = self.binance_tx(invoice, PREPAY_18, "250.00")
        self.settle(tx, TX_DONE)
        self.assertEqual(tx.state, "done")
        self.assertIn(tx.payment_id.state, ("paid", "in_process"))
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "No se pudo contactar con Binance. Inténtelo de nuevo en unos minutos.",
        )
        self.assertIn(self.carla, tx.activity_ids.user_id)
        self.server.down = False
        tx.with_user(self.carla).action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(tx.crypto_movement_ids.place_id, self.p_usdt_b)

    def test_provider_error_answer(self):
        """R51: an error answer of Binance Pay keeps the receipt pending with
        Binance's reason."""
        invoice = self.w2_invoice()
        tx = self.binance_tx(invoice, "799999999999999999", "250.00")
        self.settle(tx, TX_DONE)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        # the provider module's text for Binance's code 400202
        self.assertEqual(tx.crypto_error, "Binance no encuentra el pedido.")

    def test_refunds_ask_nothing(self):
        """R46, R51: M7 reads paid orders only; a refund transaction gives no
        line and no call."""
        tx = self.transaction(
            self.binance, self.w2_invoice(), "REEMBOLSO-0001", operation="refund"
        )
        self.assertEqual(tx._crypto_receipt_lines(), [])
        self.assertFalse(self.server.requests)


@tagged("post_install", "-at_install")
class TestNoNetwork(BinanceReceiptCommon):
    use_fake_server = False

    def test_89_no_network_in_tests(self):
        """R5, R89: without a fake server, the one method that opens a
        connection refuses while tests run; the receipt then waits, and the
        customer's payment is done all the same."""
        self.assertTrue(config["test_enable"])
        with self.assertRaises(UserError) as caught:
            self.binance._crypto_http_request(
                "POST", const.ENDPOINT_QUERY_ORDER, body={"prepayId": PREPAY_18}
            )
        self.assertEqual(
            caught.exception.args[0], "Llamada de red bloqueada durante las pruebas"
        )
        invoice = self.w2_invoice()
        tx = self.binance_tx(invoice, PREPAY_18, "250.00")
        self.settle(tx, TX_DONE)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error, "Llamada de red bloqueada durante las pruebas"
        )
