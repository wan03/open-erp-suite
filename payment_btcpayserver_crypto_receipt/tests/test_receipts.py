# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Receipts from BTCPay Server (M6): R49, R50 and acceptance tests 17, 19, 20
and 21 of specs/payment_crypto_treasury.md, with the fake BTCPay Server of
section K (R89) answering the Greenfield API calls."""

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import config

from .common import (
    INVOICE_17,
    INVOICE_21,
    PAYMENT_17,
    PAYMENT_21_CHAIN,
    PAYMENT_21_LN,
    PROVIDER_KEY,
    READ_KEY,
    RECEIVED,
    STORE,
    TX_DONE,
    TXID_17,
    TXID_21,
    BTCPayReceiptCommon,
)


@tagged("post_install", "-at_install")
class TestBTCPayReceipts(BTCPayReceiptCommon):
    def test_17_receipt_from_btcpay(self):
        """Test 17 (R39-R44, R49, W1): BTCPay reports one settled on-chain
        payment of 0.00200000 BTC at 50,000.00; the payment is as in W1, M2's
        entry as in W1 reconciled with the 1109.01 line, lot L1 at P-BTC-W;
        the request carried ``Authorization: token <key>`` and
        ``onlyAccountedPayments=true``. Post-processing again creates
        nothing new."""
        self.invoice_17()
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        payment = tx.payment_id
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEntry(
            payment.move_id,
            [("1109.01", 6100.00, 0.0, 100.00), ("1102.01", 0.0, 6100.00, -100.00)],
        )
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        movement = tx.crypto_movement_ids
        self.assertEqual(len(movement), 1)
        self.assertEqual(
            (movement.kind, movement.state, movement.place_id),
            ("receipt", "posted", self.p_btc_w),
        )
        self.assertEqual(movement.quantity_atomic, "200000")
        self.assertEqual(movement.time, self.utc(TX_DONE))
        self.assertEqual(movement.cost, 6100.00)
        self.assertEqual(movement.crypto_payment_ref, PAYMENT_17)
        self.assertEqual(
            movement.external_refs,
            {"invoice": INVOICE_17, "payment": PAYMENT_17, "txid": TXID_17},
        )
        self.assertEntry(
            movement.move_id,
            [("1105.01", 6100.00, 0.0, None), ("1109.01", 0.0, 6100.00, -100.00)],
        )
        self.assertTrue(self.outstanding_line(payment).reconciled)
        price = movement.price_id
        self.assertEqual(
            (price.source, price.price_text, price.quote_currency_id, price.coin_id),
            ("processor", "50000.00", self.usd, self.btc),
        )
        self.assertEqual(price.time, self.utc(TX_DONE))
        self.assertEqual(price.reference, INVOICE_17)
        lot = movement.created_lot_ids
        self.assertEqual(
            (lot.place_id, lot.remaining_display, lot.cost, lot.tax_basis),
            (self.p_btc_w, "0.00200000", 6100.00, 6100.00),
        )
        self.assertLedgerAgrees()
        # the calls: the invoice, then its payment methods, on the store's
        # server, with the provider's key
        calls = self.server.requests
        self.assertEqual(
            [(call["method"], call["path"]) for call in calls],
            [
                ("GET", f"/api/v1/stores/{STORE}/invoices/{INVOICE_17}"),
                (
                    "GET",
                    f"/api/v1/stores/{STORE}/invoices/{INVOICE_17}/payment-methods",
                ),
            ],
        )
        for call in calls:
            self.assertEqual(call["host"], "https://btcpay.tienda-ejemplo.test")
            self.assertEqual(call["headers"]["Authorization"], f"token {PROVIDER_KEY}")
        self.assertEqual(calls[1]["params"], {"onlyAccountedPayments": "true"})
        # running post-processing again creates nothing new
        moves = self.crypto_moves()
        with self.frozen("2027-01-15 15:00:00"):
            tx._post_process()
        self.assertEqual(tx.crypto_movement_ids, movement)
        self.assertEqual(self.crypto_moves(), moves)

    def test_17_read_only_key(self):
        """R49: when the provider has a read-only key, the calls of the
        crypto receipts use it instead of the provider's key."""
        self.btcpay.sudo().btcpay_crypto_api_key = READ_KEY
        self.invoice_17()
        tx = self.pay(INVOICE_17)
        self.assertTrue(tx.crypto_movement_ids)
        self.assertEqual(
            {call["headers"]["Authorization"] for call in self.server.requests},
            {f"token {READ_KEY}"},
        )

    def test_17_lines_of_the_contract(self):
        """R49: the R40 lines M6 gives for test 17's invoice."""
        self.invoice_17()
        invoice = self.w1_invoice()
        tx = self.transaction(self.btcpay, invoice, INVOICE_17)
        self.assertEqual(
            tx._crypto_receipt_lines(),
            [
                {
                    "coin": "BTC",
                    "network": "bitcoin",
                    "quantity": "0.00200000",
                    "price": "50000.00",
                    "price_time": RECEIVED,
                    "received_time": RECEIVED,
                    "processor_fee_quantity": "0",
                    "surcharge_quantity": "0.00000000",
                    "place_key": "BTC:bitcoin",
                    "refs": {
                        "invoice": INVOICE_17,
                        "payment": PAYMENT_17,
                        "txid": TXID_17,
                    },
                    "final": True,
                    "btcpay_fee": "0.00000000",
                }
            ],
        )

    def test_50_payment_fee_for_information(self):
        """R50: the payment's ``fee`` is not used in values; it is kept on
        the movement for information."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [server.payment(PAYMENT_17, "0.00200000", fee="0.00000350")],
                )
            ],
        )
        tx = self.pay(INVOICE_17)
        movement = tx.crypto_movement_ids
        self.assertEqual(movement.btcpay_payment_fee, "0.00000350")
        self.assertEqual(movement.quantity_atomic, "200000")
        self.assertEqual(movement.cost, 6100.00)
        self.assertFalse(movement.fee_quantity_atomic)

    def test_50_only_settled_payments(self):
        """R40, R49, R50: an ``Invalid`` payment gives no line; one still
        ``Processing`` gives a line that is not final, so a transaction with
        nothing settled yet waits (R39, R43) and is recorded once BTCPay
        settles it."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [
                        server.payment("dddd01-0", "0.00200000", status="Processing"),
                        server.payment("dddd02-0", "0.00200000", status="Invalid"),
                    ],
                )
            ],
        )
        invoice = self.w1_invoice()
        tx = self.transaction(self.btcpay, invoice, INVOICE_17)
        lines = tx._crypto_receipt_lines()
        self.assertEqual(
            [(line["refs"]["payment"], line["final"]) for line in lines],
            [("dddd01-0", False)],
        )
        self.settle(tx, TX_DONE)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertFalse(tx.crypto_movement_ids)
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error, "El valor recibido en BTC no cubre el pago registrado."
        )
        server.methods[INVOICE_17][0]["payments"][0]["status"] = "Settled"
        tx.with_user(self.carla).action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(tx.crypto_movement_ids.crypto_payment_ref, "dddd01-0")

    def test_19_surcharge_and_overpayment(self):
        """Test 19 (R43, R49): ``paymentMethodFee`` 0.00000200 is the
        surcharge of the first settled payment; 0.00210200 BTC received for
        USD 100.00: 1105.01 Dr 6,411.10 / 1109.01 Cr 6,100.00 / 4201.03 Cr
        6.10 / 1102.01 Cr 305.00; the customer has USD 5.00 of credit."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [server.payment(PAYMENT_17, "0.00210200")],
                    fee="0.00000200",
                    amount="0.00200200",
                )
            ],
            status="Settled",
        )
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        movement = tx.crypto_movement_ids
        self.assertEntry(
            movement.move_id,
            [
                ("1105.01", 6411.10, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
                ("4201.03", 0.0, 6.10, None),
                ("1102.01", 0.0, 305.00, -5.00),
            ],
        )
        self.assertEqual(movement.created_lot_ids.cost, 6411.10)
        credit = movement.move_id.line_ids.filtered(
            lambda line: line.account_id.code == "1102.01"
        )
        self.assertEqual(credit.partner_id, self.customer)
        self.assertEqual(credit.amount_residual_currency, -5.00)

    def test_49_surcharge_on_first_settled_payment_only(self):
        """R49: with two settled payments of one method, the method's fee is
        the surcharge of the first one only."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "50000.00",
                    [
                        server.payment("eeee01-0", "0.00100000", status="Invalid"),
                        server.payment("eeee02-0", "0.00100200"),
                        server.payment("eeee03-1", "0.00100000", RECEIVED + 60),
                    ],
                    fee="0.00000200",
                )
            ],
        )
        tx = self.transaction(self.btcpay, self.w1_invoice(), INVOICE_17)
        lines = tx._crypto_receipt_lines()
        self.assertEqual(
            [(line["refs"]["payment"], line["surcharge_quantity"]) for line in lines],
            [("eeee02-0", "0.00000200"), ("eeee03-1", "0")],
        )
        self.assertEqual([line["refs"]["txid"] for line in lines], ["eeee02", "eeee03"])

    def test_21_two_payments_two_networks(self):
        """Test 21 (R44, R49): 0.00100000 BTC on-chain and 0.00100000 BTC
        through Lightning give two receipts, at P-BTC-W and "BTCPay –
        Lightning", 3,050.00 each, in one entry clearing USD 100.00."""
        self.invoice_21(received=RECEIVED)
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_21, invoice)
        self.assertFalse(tx.crypto_pending, tx.crypto_error)
        movements = tx.crypto_movement_ids.sorted("crypto_payment_ref")
        self.assertEqual(len(movements), 2)
        self.assertEqual(movements.place_id, self.p_btc_w | self.p_btc_ln)
        chain = movements.filtered(lambda m: m.place_id == self.p_btc_w)
        lightning = movements - chain
        self.assertEqual(chain.crypto_payment_ref, PAYMENT_21_CHAIN)
        self.assertEqual(chain.external_refs["txid"], TXID_21)
        self.assertEqual(lightning.crypto_payment_ref, PAYMENT_21_LN)
        self.assertNotIn("txid", lightning.external_refs)
        self.assertEqual(movements.mapped("cost"), [3050.00, 3050.00])
        self.assertEqual(len(movements.move_id), 1)
        self.assertEntry(
            movements.move_id,
            [
                ("1105.01", 3050.00, 0.0, None),
                ("1105.01", 3050.00, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))

    def test_20_no_place_then_retry(self):
        """Test 20 (R39, R41) with BTCPay's answer: no place for
        ``BTC:bitcoin``: the payment is posted, the transaction waits with
        the R41 message; after the place is added, "Reintentar" records the
        receipt, and a second "Reintentar" nothing more."""
        self.btcpay.crypto_place_ids.filtered(
            lambda row: row.place_key == "BTC:bitcoin"
        ).unlink()
        self.invoice_17()
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "Asigne una ubicación para BTC en la red bitcoin en el proveedor "
            "BTCPay Ejemplo.",
        )
        self.map_place(self.btcpay, self.btc, "bitcoin", self.p_btc_w)
        tx.with_user(self.carla).action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(len(tx.crypto_movement_ids), 1)
        tx.with_user(self.carla).action_crypto_retry()
        self.assertEqual(len(tx.crypto_movement_ids), 1)

    def test_49_invoice_currency_differs(self):
        """R49: a BTCPay invoice in another currency than the payment's keeps
        the receipt pending with the spec's message."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "6100.00",
            [
                server.method(
                    "BTC-CHAIN",
                    "BTC",
                    "3050000.00",
                    [server.payment(PAYMENT_17, "0.00200000")],
                )
            ],
            currency="DOP",
        )
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertFalse(tx.crypto_movement_ids)
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "La moneda de la factura de BTCPay (DOP) no coincide con la del pago "
            "(USD).",
        )

    def test_provider_not_answering(self):
        """The issue: a BTCPay Server that does not answer never stops the
        customer's payment: the payment is posted and the invoice paid; the
        receipt waits with the reason, the managers get an activity, and
        "Reintentar" records it once the server answers (R39)."""
        self.invoice_17()
        self.server.down = True
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        self.assertEqual(tx.state, "done")
        self.assertIn(tx.payment_id.state, ("paid", "in_process"))
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertFalse(tx.crypto_movement_ids)
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "BTCPay Server no respondió (timeout).",
        )
        self.assertIn(
            self.carla, tx.activity_ids.filtered(lambda act: act.user_id).user_id
        )
        self.server.down = False
        tx.with_user(self.carla).action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(tx.crypto_movement_ids.place_id, self.p_btc_w)

    def test_provider_error_answer(self):
        """R49: an error answer of BTCPay (here: the invoice is not found)
        keeps the receipt pending with BTCPay's status, never the payment."""
        invoice = self.w1_invoice()
        tx = self.pay("InvDesconocida00000001", invoice)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "BTCPay Server respondió con el estado 404 a la consulta "
            "/stores/TiendaEjemploStore0001/invoices/InvDesconocida00000001.",
        )

    def test_unknown_payment_method(self):
        """R49: a settled payment of a payment method whose network is not
        known keeps the receipt pending; nothing is guessed."""
        server = self.server
        server.add_invoice(
            INVOICE_17,
            "100.00",
            [
                server.method(
                    "DOGE-CHAIN",
                    "DOGE",
                    "0.25",
                    [server.payment("ffff01-0", "400.00000000")],
                )
            ],
        )
        tx = self.pay(INVOICE_17)
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error,
            "No se reconoce la red del medio de pago DOGE-CHAIN de BTCPay.",
        )

    def test_refunds_and_validations_ask_nothing(self):
        """R46, R49: M6 reads payments only; a refund or a validation
        transaction gives no line and no call."""
        invoice = self.w1_invoice()
        for operation in ("refund", "validation"):
            tx = self.transaction(
                self.btcpay,
                invoice,
                f"InvEjemplo-{operation}",
                operation=operation,
            )
            self.assertEqual(tx._crypto_receipt_lines(), [])
        self.assertFalse(self.server.requests)

    def test_other_providers_untouched(self):
        """R40: transactions of other providers are left to their glue."""
        self.fake_lines["OTRO-0001"] = []
        tx = self.transaction(self.binance, self.w1_invoice(), "OTRO-0001")
        self.assertEqual(tx._crypto_receipt_lines(), [])
        self.assertFalse(self.server.requests)

    def test_65_only_read_calls(self):
        """R49 (read-only key): M6 refuses, before any connection, a call
        that is not one of its read-only GET paths."""
        provider = self.btcpay
        for method, path in (
            ("POST", f"/stores/{STORE}/invoices"),
            ("GET", f"/stores/{STORE}/payouts"),
            ("DELETE", f"/stores/{STORE}/invoices/{INVOICE_17}"),
            ("GET", f"/stores/{STORE}/invoices/../payouts"),
        ):
            with self.assertRaises(UserError) as caught:
                provider._crypto_btcpay_call(path, method=method)
            self.assertTrue(
                caught.exception.args[0].startswith("Ruta no permitida por diseño: ")
            )
        self.assertFalse(self.server.requests)


@tagged("post_install", "-at_install")
class TestNoNetwork(BTCPayReceiptCommon):
    use_fake_server = False

    def test_89_no_network_in_tests(self):
        """R5, R89: without a fake server, the one method that opens a
        connection refuses while tests run; the receipt then waits, and the
        customer's payment is done all the same."""
        self.assertTrue(config["test_enable"])
        with self.assertRaises(UserError) as caught:
            self.btcpay._crypto_http_request(
                "GET", "https://btcpay.tienda-ejemplo.test/api/v1/stores/x/invoices"
            )
        self.assertEqual(
            caught.exception.args[0], "Llamada de red bloqueada durante las pruebas"
        )
        invoice = self.w1_invoice()
        tx = self.pay(INVOICE_17, invoice)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(
            tx.crypto_error, "Llamada de red bloqueada durante las pruebas"
        )
