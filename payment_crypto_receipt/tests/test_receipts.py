# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 17 to 22 of specs/payment_crypto_treasury.md (M2), with a
test glue in place of M6 and M7: the glue answers the lines of R40 that the
fake BTCPay or Binance Pay server would give."""

from odoo.tests import tagged

from .common import CryptoReceiptCommon

TX_DONE = "2027-01-15 14:00:00"


@tagged("post_install", "-at_install")
class TestReceipts(CryptoReceiptCommon):
    def w1_lines(self, quantity="0.00200000", surcharge="0", network="bitcoin"):
        """Test 17's BTCPay answer as R40 lines (R49): one settled on-chain
        payment, rate 50,000.00, received at 1800021600."""
        return [
            self.line(
                "BTC",
                network,
                quantity,
                "50000.00",
                self.epoch(1800021600),
                surcharge=surcharge,
                refs={
                    "invoice": "BTCPAY-INV-0001",
                    "payment": "aaaa0000000000000000000000000001-0",
                    "txid": "aaaa0000000000000000000000000001",
                },
            )
        ]

    def test_17_receipt_to_hold(self):
        """Test 17 (R39, R40, R41, R42, R43, R44, W1): a done BTCPay transaction
        gives Community's payment as in W1, M2's receipt entry as in W1,
        reconciled with the payment's 1109.01 line, and lot L1 at P-BTC-W.
        Post-processing again creates nothing new."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines()
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
        payment = tx.payment_id
        self.assertEqual(payment.state, "paid")
        self.assertEntry(
            payment.move_id,
            [
                ("1109.01", 6100.00, 0.0, 100.00),
                ("1102.01", 0.0, 6100.00, -100.00),
            ],
        )
        self.assertEqual(invoice.payment_state, "paid")
        movement = tx.crypto_movement_ids
        self.assertEqual(len(movement), 1)
        self.assertEqual(
            (movement.kind, movement.state, movement.place_id),
            ("receipt", "posted", self.p_btc_w),
        )
        self.assertEqual(movement.quantity_atomic, "200000")
        self.assertEqual(movement.time, self.utc(TX_DONE))
        self.assertEqual(movement.cost, 6100.00)
        self.assertEqual(movement.partner_id, self.customer)
        self.assertEqual(movement.document_ref, tx)
        self.assertEqual(
            movement.external_refs["txid"], self.w1_lines()[0]["refs"]["txid"]
        )
        self.assertEqual(movement.move_id.journal_id.code, "CRIP")
        self.assertEntry(
            movement.move_id,
            [
                ("1105.01", 6100.00, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )
        # R14: the processor's price is recorded and used
        price = movement.price_id
        self.assertEqual(
            (price.source, price.price_text, price.quote_currency_id, price.coin_id),
            ("processor", "50000.00", self.usd, self.btc),
        )
        outstanding = self.outstanding_line(payment)
        self.assertTrue(outstanding.reconciled)
        self.assertIn(
            movement.move_id,
            outstanding.matched_credit_ids.credit_move_id.move_id,
        )
        lot = movement.created_lot_ids
        self.assertEqual(
            (lot.place_id, lot.remaining_display, lot.cost, lot.tax_basis),
            (self.p_btc_w, "0.00200000", 6100.00, 6100.00),
        )
        self.assertEqual(lot.acquired_at, self.utc(TX_DONE))
        self.assertFalse(tx.crypto_pending)
        self.assertLedgerAgrees()
        # running post-processing again creates nothing new
        moves = self.crypto_moves()
        with self.frozen("2027-01-15 15:00:00"):
            tx._post_process()
            tx._post_process()
        self.assertEqual(tx.crypto_movement_ids, movement)
        self.assertEqual(self.crypto_moves(), moves)
        self.assertEqual(tx.payment_id, payment)
        self.assertFalse(tx.crypto_pending)

    def test_17b_bank_reconciliation_booking(self):
        """R43, test 17 with the booking of a database where a module turns
        on bank reconciliation (Community's "in payment", issue #199): the
        receipt entry is what matches the payment, so the invoice ends paid."""
        self.patch(
            self.registry["account.move"],
            "_get_invoice_in_payment_state",
            lambda move: "in_payment",
        )
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines()
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
        self.assertEntry(
            tx.crypto_movement_ids.move_id,
            [("1105.01", 6100.00, 0.0, None), ("1109.01", 0.0, 6100.00, -100.00)],
        )
        self.assertTrue(self.outstanding_line(tx.payment_id).reconciled)
        self.assertEqual(tx.payment_id.state, "paid")
        self.assertEqual(invoice.payment_state, "paid")
        self.assertLedgerAgrees()

    def test_18_processor_fee(self):
        """Test 18 (R42, W2): a Binance Pay order of 250.00 USDT with a
        commission of 2.50 USDT: the lot holds 247.500000 USDT at 15,097.50 and
        the commission is an expense of 152.50; nothing of it is held."""
        self.make_policy()
        invoice = self.invoice("out_invoice", self.customer, 250.00, "2027-01-15")
        self.fake_lines["383729303729303"] = [
            self.line(
                "USDT",
                "internal",
                "250.00",
                "1.000000",
                self.epoch(1800021600000 / 1000),
                fee="2.50",
                price_time=self.utc("2027-01-15 13:58:00"),
                refs={
                    "order": "383729303729303",
                    "payment": "23729202729220282",
                    "invoice": "FAC-2027-00002-EJ",
                },
            )
        ]
        tx = self.transaction(self.binance, invoice, "383729303729303")
        self.settle(tx, TX_DONE)
        self.assertEntry(
            tx.payment_id.move_id,
            [
                ("1109.01", 15250.00, 0.0, 250.00),
                ("1102.01", 0.0, 15250.00, -250.00),
            ],
        )
        movement = tx.crypto_movement_ids
        self.assertEqual(movement.place_id, self.p_usdt_b)
        self.assertEqual(movement.quantity_atomic, str(247_500_000))
        self.assertEqual(
            (movement.fee_quantity_atomic, movement.fee_asset, movement.fee_value),
            ("2500000", "USDT", 152.50),
        )
        self.assertEntry(
            movement.move_id,
            [
                ("1105.03", 15097.50, 0.0, None),
                ("6201.02", 152.50, 0.0, None),
                ("1109.01", 0.0, 15250.00, -250.00),
            ],
        )
        lot = movement.created_lot_ids
        self.assertEqual((lot.remaining_display, lot.cost), ("247.500000", 15097.50))
        self.assertLedgerAgrees()

    def test_19_surcharge_and_overpayment(self):
        """Test 19 (R43): a payment of 0.00210200 BTC with a network-cost
        surcharge of 0.00000200 BTC for an invoice of USD 100.00: the surcharge
        is income (4201.03) and the rest an outstanding credit of the customer
        (1102.01, USD 5.00)."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines(
            quantity="0.00210200", surcharge="0.00000200"
        )
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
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
        credit = movement.move_id.line_ids.filtered(
            lambda line: line.account_id == self.acc_receivable
        )
        self.assertEqual(credit.partner_id, self.customer)
        self.assertEqual(credit.amount_residual_currency, -5.00)
        self.assertEqual(movement.created_lot_ids.cost, 6411.10)
        # Community shows it as an outstanding credit on the customer's next
        # invoice
        next_invoice = self.invoice("out_invoice", self.customer, 20.00, "2027-01-16")
        widget = next_invoice.invoice_outstanding_credits_debits_widget
        self.assertEqual([item["amount"] for item in widget["content"]], [5.00])
        self.assertLedgerAgrees()

    def test_20_rounding_within_one_unit(self):
        """R43: a value received short of the payment by at most one unit of
        the transaction currency per coin payment is a rounding loss."""
        self.make_policy()
        invoice = self.w1_invoice()
        # 0.00199980 BTC × 50,000.00 = USD 99.99
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines(quantity="0.00199980")
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
        self.assertFalse(tx.crypto_pending)
        self.assertEntry(
            tx.crypto_movement_ids.move_id,
            [
                ("1105.01", 6099.39, 0.0, None),
                ("6201.01", 0.61, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )
        self.assertLedgerAgrees()

    def test_21_two_payments(self):
        """Test 21 (R44): an invoice paid with an on-chain and a Lightning
        payment gives two receipt movements, one per place, and one entry that
        clears the USD 100.00 outstanding line."""
        self.make_policy()
        invoice = self.w1_invoice()
        when = self.epoch(1800021600)
        self.fake_lines["BTCPAY-INV-0002"] = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00100000",
                "50000.00",
                when,
                refs={"invoice": "BTCPAY-INV-0002", "payment": "bbbb01-0"},
            ),
            self.line(
                "BTC",
                "lightning",
                "0.00100000",
                "50000.00",
                when,
                refs={"invoice": "BTCPAY-INV-0002", "payment": "bbbb02"},
            ),
        ]
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0002")
        self.settle(tx, TX_DONE)
        movements = tx.crypto_movement_ids.sorted("id")
        self.assertEqual(len(movements), 2)
        self.assertEqual(movements.place_id, self.p_btc_w | self.p_btc_ln)
        self.assertEqual(movements.mapped("cost"), [3050.00, 3050.00])
        self.assertEqual(len(movements.move_id), 1)
        self.assertEqual(len(movements.created_lot_ids), 2)
        self.assertEntry(
            movements.move_id,
            [
                ("1105.01", 3050.00, 0.0, None),
                ("1105.01", 3050.00, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )
        self.assertTrue(self.outstanding_line(tx.payment_id).reconciled)
        self.assertLedgerAgrees()

    def test_21b_two_coins(self):
        """R44: a transaction paid in two coins gives two movements, each at
        the place mapped for its coin."""
        self.make_policy()
        invoice = self.w1_invoice()
        when = self.epoch(1800021600)
        self.fake_lines["BTCPAY-INV-0003"] = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00100000",
                "50000.00",
                when,
                refs={"payment": "cccc01-0"},
            ),
            self.line(
                "XMR",
                "monero",
                "0.250000000000",
                "200.00",
                when,
                refs={"payment": "cccc02-0"},
            ),
        ]
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0003")
        self.settle(tx, TX_DONE)
        movements = tx.crypto_movement_ids
        self.assertEqual(movements.place_id, self.p_btc_w | self.p_xmr_w)
        self.assertEntry(
            movements.move_id,
            [
                ("1105.01", 3050.00, 0.0, None),
                ("1105.04", 3050.00, 0.0, None),
                ("1109.01", 0.0, 6100.00, -100.00),
            ],
        )
        self.assertLedgerAgrees()

    def test_21c_only_final_lines(self):
        """R40: only lines the processor reports as final become receipts; a
        later line arriving after the payment was cleared is an outstanding
        credit of the customer (R43)."""
        self.make_policy()
        invoice = self.w1_invoice()
        when = self.epoch(1800021600)
        lines = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00200000",
                "50000.00",
                when,
                refs={"payment": "dddd01-0"},
            ),
            self.line(
                "BTC",
                "bitcoin",
                "0.00010000",
                "50000.00",
                when,
                refs={"payment": "dddd02-0"},
                final=False,
            ),
        ]
        self.fake_lines["BTCPAY-INV-0004"] = lines
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0004")
        self.settle(tx, TX_DONE)
        self.assertEqual(len(tx.crypto_movement_ids), 1)
        lines[1]["final"] = True
        with self.frozen("2027-01-15 16:00:00"):
            tx.action_crypto_retry()
        late = tx.crypto_movement_ids.filtered(
            lambda movement: movement.crypto_payment_ref == "dddd02-0"
        )
        self.assertEntry(
            late.move_id,
            [("1105.01", 305.00, 0.0, None), ("1102.01", 0.0, 305.00, -5.00)],
        )
        self.assertLedgerAgrees()

    def test_22_provider_refund(self):
        """Test 22 (R46, W6 a): a provider's refund transaction whose glue
        reports 0.00125000 BTC sent at 40,000.00 posts a refund movement that
        clears the refund payment's outstanding line, with W6 (a)'s amounts
        (without the fee lines)."""
        self.make_policy()
        self.receipt(
            self.p_btc_w, "0.00300000", 9150.00, "2027-01-15 14:00:00", self.customer
        )
        credit_note = self.invoice("out_refund", self.customer, 50.00, "2027-02-05")
        self.fake_lines["BTCPAY-REFUND-0001"] = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00125000",
                "40000.00",
                self.utc("2027-02-05 15:00:00"),
                refs={"payment": "refund-eeee01"},
            )
        ]
        tx = self.transaction(
            self.btcpay, credit_note, "BTCPAY-REFUND-0001", operation="refund"
        )
        self.settle(tx, "2027-02-05 15:00:00")
        payment = tx.payment_id
        self.assertEqual((payment.payment_type, payment.amount), ("outbound", 50.00))
        self.assertEqual(credit_note.payment_state, "paid")
        movement = tx.crypto_movement_ids
        self.assertEqual(
            (movement.kind, movement.quantity_atomic), ("refund", "-125000")
        )
        self.assertEqual(movement.fair_value, 3100.00)
        self.assertEqual(movement.cost_released, 3812.50)
        self.assertEqual(movement.book_gain, -712.50)
        # W6 (a) books the refund payment on 2109.01 (the R37 wizard's journal);
        # Community books a provider's refund on the outstanding account of the
        # provider's method line, 1109.01 here (question 2 on issue #272).
        account = payment.outstanding_account_id.code
        self.assertEntry(
            movement.move_id,
            [
                (account, 3100.00, 0.0, 50.00),
                ("6201.01", 712.50, 0.0, None),
                ("1105.01", 0.0, 3812.50, None),
            ],
        )
        self.assertTrue(self.outstanding_line(payment).reconciled)
        self.assertLedgerAgrees()

    def test_22b_provider_refund_with_fee(self):
        """R46, R27: coins the processor keeps on a refund are a processor fee
        taken from the same place, a disposal with its own gain or loss
        (W6 a's fee figures)."""
        self.make_policy()
        self.receipt(
            self.p_btc_w, "0.00300000", 9150.00, "2027-01-15 14:00:00", self.customer
        )
        credit_note = self.invoice("out_refund", self.customer, 50.00, "2027-02-05")
        self.fake_lines["BTCPAY-REFUND-0002"] = [
            self.line(
                "BTC",
                "bitcoin",
                "0.00125000",
                "40000.00",
                self.utc("2027-02-05 15:00:00"),
                fee="0.00000500",
                refs={"payment": "refund-eeee02"},
            )
        ]
        tx = self.transaction(
            self.btcpay, credit_note, "BTCPAY-REFUND-0002", operation="refund"
        )
        self.settle(tx, "2027-02-05 15:00:00")
        refund = tx.crypto_movement_ids.filtered(lambda m: m.kind == "refund")
        fee = tx.crypto_movement_ids - refund
        self.assertEqual((fee.kind, fee.quantity_atomic), ("processor_fee", "-500"))
        self.assertEqual((fee.fair_value, fee.cost_released), (12.40, 15.25))
        self.assertEqual(fee.paired_movement_id, refund)
        account = tx.payment_id.outstanding_account_id.code
        self.assertEntry(
            refund.move_id,
            [
                (account, 3100.00, 0.0, 50.00),
                ("6201.01", 712.50, 0.0, None),
                ("1105.01", 0.0, 3812.50, None),
                ("6201.02", 12.40, 0.0, None),
                ("6201.01", 2.85, 0.0, None),
                ("1105.01", 0.0, 15.25, None),
            ],
        )
        self.assertLedgerAgrees()

    def test_23_hold_is_never_sold(self):
        """R45: with the coin set to "Mantener" (the default), a receipt is
        held: its lot stays open and nothing is taken from it."""
        self.make_policy()
        setting = self.env["account.crypto.coin.setting"].create(
            {"coin_id": self.btc.id}
        )
        self.assertEqual(setting.on_receipt, "hold")
        invoice = self.w1_invoice()
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines()
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
        lot = tx.crypto_movement_ids.created_lot_ids
        self.assertEqual((lot.state, lot.remaining_display), ("open", "0.00200000"))
        self.assertFalse(lot.allocation_ids)

    def test_no_crypto_data(self):
        """R39, R40: a provider whose glue reports nothing (a card payment,
        or no glue at all) is left to Community: no movement, no flag."""
        self.make_policy()
        invoice = self.w1_invoice()
        tx = self.transaction(self.btcpay, invoice, "CARD-0001")
        self.settle(tx, TX_DONE)
        self.assertEqual(
            invoice.payment_state,
            self.env["account.move"]._get_invoice_in_payment_state(),
        )
        self.assertFalse(tx.crypto_movement_ids)
        self.assertFalse(tx.crypto_pending)
        self.assertFalse(self.crypto_moves())

    def test_default_glue_returns_nothing(self):
        """R40: without a glue module, ``_crypto_receipt_lines`` returns an
        empty list."""
        tx = self.transaction(self.btcpay, self.w1_invoice(), "X-1")
        self.assertEqual(self.default_receipt_lines(tx), [])

    def test_payment_smart_button(self):
        """R48: the Community payment opens the crypto movements of its
        transaction."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines["BTCPAY-INV-0001"] = self.w1_lines()
        tx = self.transaction(self.btcpay, invoice, "BTCPAY-INV-0001")
        self.settle(tx, TX_DONE)
        payment = tx.payment_id
        self.assertEqual(payment.crypto_movement_count, 1)
        action = payment.action_view_crypto_movements()
        self.assertEqual(
            self.env["account.crypto.movement"].search(action["domain"]),
            tx.crypto_movement_ids,
        )
