# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R39: a customer's payment never fails nor changes because the crypto side
could not be recorded. Each failure leaves Community's payment posted and
reconciled with the invoice, flags the transaction "Cobro en criptoactivos
pendiente" with the reason, gives the treasury managers an activity, and is
retried by the button and the hourly job (acceptance test 20 and the issue's
failure cases)."""

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CryptoReceiptCommon

TX_DONE = "2027-01-15 14:00:00"
REF = "BTCPAY-INV-0001"
NO_POLICY = (
    "Antes de registrar movimientos de criptoactivos, la empresa debe elegir su "
    "política contable y fiscal (Contabilidad ‣ Configuración ‣ Criptoactivos ‣ "
    "Política)."
)


@tagged("post_install", "-at_install")
class TestFailures(CryptoReceiptCommon):
    def btc_line(self, quantity="0.00200000", payment="aaaa01-0", when=None, **kw):
        return self.line(
            "BTC",
            "bitcoin",
            quantity,
            "50000.00",
            when or self.epoch(1800021600),
            refs={"invoice": REF, "payment": payment},
            **kw,
        )

    def activities(self, tx, user=None):
        domain = [
            ("res_model", "=", "payment.transaction"),
            ("res_id", "=", tx.id),
            (
                "activity_type_id",
                "=",
                self.env.ref(
                    "payment_crypto_receipt.mail_activity_type_crypto_receipt"
                ).id,
            ),
        ]
        if user:
            domain.append(("user_id", "=", user.id))
        return self.env["mail.activity"].search(domain)

    def assertPaymentUntouched(self, tx, invoice, amount=100.00, company=6100.00):
        """Community's payment is posted, booked as Community books it and
        reconciled with the invoice; its outstanding line is still open; no
        crypto entry exists for it."""
        payment = tx.payment_id
        self.assertTrue(payment)
        self.assertIn(payment.state, ("in_process", "paid"))
        self.assertEntry(
            payment.move_id,
            [
                ("1109.01", company, 0.0, amount),
                ("1102.01", 0.0, company, -amount),
            ],
        )
        self.assertEqual(invoice.payment_state, "paid")
        self.assertIn(payment, invoice._get_reconciled_payments())
        outstanding = self.outstanding_line(payment)
        self.assertFalse(outstanding.reconciled)
        self.assertEqual(outstanding.amount_residual_currency, amount)
        self.assertFalse(tx.crypto_movement_ids)

    def assertPending(self, tx, message):
        self.assertTrue(tx.crypto_pending)
        self.assertEqual(tx.crypto_error, message)
        self.assertEqual(len(self.activities(tx, self.carla)), 1)
        self.assertEqual(self.activities(tx, self.carla).note.striptags().strip(), message)

    def assertRecorded(self, tx):
        self.assertFalse(tx.crypto_pending)
        self.assertFalse(tx.crypto_error)
        self.assertFalse(self.activities(tx))
        self.assertEqual(len(tx.crypto_movement_ids), 1)
        self.assertTrue(self.outstanding_line(tx.payment_id).reconciled)
        self.assertLedgerAgrees()

    def lock_message(self, date):
        """What Community says when an entry is posted on a locked date."""
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            self.env["account.move"].create(
                {
                    "move_type": "entry",
                    "date": date,
                    "journal_id": self.company._crypto_default_journal().id,
                    "line_ids": [
                        Command.create(
                            {"account_id": self.acc_btc_wallet.id, "debit": 1}
                        ),
                        Command.create({"account_id": self.acc_gain.id, "credit": 1}),
                    ],
                }
            )._post(soft=False)
        return caught.exception.args[0]

    # ------------------------------------------------------------------
    def test_20_no_place(self):
        """Test 20 (R39, R41): with no place for BTC:bitcoin the payment is
        posted and reconciled, no crypto entry exists, the transaction shows the
        R41 message and Carla Gestora has an activity. After adding the place,
        "Reintentar" creates the receipt; a second "Reintentar" creates
        nothing."""
        self.make_policy()
        self.btcpay.crypto_place_ids.filtered(
            lambda row: row.place_key == "BTC:bitcoin"
        ).unlink()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [self.btc_line()]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertFalse(self.crypto_moves())
        self.assertPending(
            tx,
            "Asigne una ubicación para BTC en la red bitcoin en el proveedor "
            "BTCPay Ejemplo.",
        )
        log = self.env["account.crypto.log"].search(
            [("kind", "=", "error"), ("res_model", "=", "payment.transaction")]
        )
        self.assertEqual(log.res_id, tx.id)
        # a second failure does not add a second activity
        with self.frozen("2027-01-15 15:00:00"):
            tx.with_user(self.carla).action_crypto_retry()
        self.assertEqual(len(self.activities(tx, self.carla)), 1)
        self.map_place(self.btcpay, self.btc, "bitcoin", self.p_btc_w)
        with self.frozen("2027-01-15 16:00:00"):
            tx.with_user(self.carla).action_crypto_retry()
        self.assertRecorded(tx)
        movement = tx.crypto_movement_ids
        self.assertEntry(
            movement.move_id,
            [("1105.01", 6100.00, 0.0, None), ("1109.01", 0.0, 6100.00, -100.00)],
        )
        moves = self.crypto_moves()
        with self.frozen("2027-01-15 17:00:00"):
            tx.with_user(self.carla).action_crypto_retry()
        self.assertEqual(tx.crypto_movement_ids, movement)
        self.assertEqual(self.crypto_moves(), moves)

    def test_no_policy(self):
        """R39, R12: with no confirmed policy the receipt stays pending with
        the R12 message; the hourly job records it once a policy exists."""
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [self.btc_line()]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(tx, NO_POLICY)
        self.make_policy()
        with self.frozen("2027-01-15 15:00:00"):
            self.env["payment.transaction"]._cron_crypto_retry_pending()
        self.assertRecorded(tx)

    def test_value_does_not_cover(self):
        """R43: a value received below the payment by more than the rounding
        tolerance stays pending with "no cubre el pago registrado"."""
        self.make_policy()
        invoice = self.w1_invoice()
        # 0.00150000 BTC × 50,000.00 = USD 75.00 for a payment of USD 100.00
        self.fake_lines[REF] = [self.btc_line("0.00150000")]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(
            tx, "El valor recibido en BTC no cubre el pago registrado."
        )
        # USD 0.02 short with one coin payment: beyond one unit, still pending
        self.fake_lines[REF] = [self.btc_line("0.00199960")]
        with self.frozen("2027-01-15 15:00:00"):
            tx.action_crypto_retry()
        self.assertPaymentUntouched(tx, invoice)
        self.assertTrue(tx.crypto_pending)
        # the processor settles the rest: the retry records both payments
        self.fake_lines[REF] = [
            self.btc_line("0.00150000"),
            self.btc_line("0.00050000", payment="aaaa02-0"),
        ]
        with self.frozen("2027-01-15 16:00:00"):
            tx.action_crypto_retry()
        self.assertFalse(tx.crypto_pending)
        self.assertEqual(len(tx.crypto_movement_ids), 2)
        self.assertTrue(self.outstanding_line(tx.payment_id).reconciled)
        self.assertFalse(self.activities(tx))
        self.assertLedgerAgrees()

    def test_not_final_is_not_received(self):
        """R40: a payment the processor does not report as final is not a
        receipt; the transaction stays pending until it is."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [self.btc_line(final=False)]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(
            tx, "El valor recibido en BTC no cubre el pago registrado."
        )
        self.fake_lines[REF] = [self.btc_line()]
        with self.frozen("2027-01-15 15:00:00"):
            tx.action_crypto_retry()
        self.assertRecorded(tx)

    def test_locked_period(self):
        """R39, R23: a receipt dated in a locked period stays pending with
        Community's lock date message; the payment is not touched. Once the
        period is open again, the retry records it."""
        self.make_policy()
        invoice = self.invoice("out_invoice", self.customer, 100.00, "2027-01-15")
        # received on 14 January (local time), confirmed on the 15th
        self.fake_lines[REF] = [self.btc_line(when=self.utc("2027-01-14 16:00:00"))]
        self.company.fiscalyear_lock_date = "2027-01-14"
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(tx, self.lock_message("2027-01-14"))
        self.company.fiscalyear_lock_date = False
        with self.frozen("2027-01-15 15:00:00"):
            tx.with_user(self.carla).action_crypto_retry()
        self.assertRecorded(tx)
        self.assertEqual(
            tx.crypto_movement_ids.move_id.date, self.date("2027-01-14")
        )

    def test_glue_error(self):
        """R39: an error of the provider's glue (the processor cannot be
        reached) leaves the transaction pending with the error text."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = ConnectionError("tiempo de espera agotado")
        tx = self.transaction(self.btcpay, invoice, REF)
        with mute_logger("odoo.addons.payment_crypto_receipt.models.payment_transaction"):
            self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(
            tx,
            "No se pudo registrar el cobro en criptoactivos: tiempo de espera "
            "agotado",
        )
        self.fake_lines[REF] = [self.btc_line()]
        with self.frozen("2027-01-15 15:00:00"):
            self.env["payment.transaction"]._cron_crypto_retry_pending()
        self.assertRecorded(tx)

    def test_unknown_coin_and_bad_quantity(self):
        """R40: a coin that is not registered, or a quantity with more
        decimals than the coin has, leaves the receipt pending."""
        self.make_policy()
        invoice = self.w1_invoice()
        line = self.btc_line()
        line.update(coin="DOGE", place_key="DOGE:bitcoin")
        self.fake_lines[REF] = [line]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertPaymentUntouched(tx, invoice)
        self.assertPending(tx, "El criptoactivo DOGE no está registrado.")
        self.fake_lines[REF] = [self.btc_line("0.002000001")]
        with self.frozen("2027-01-15 15:00:00"):
            tx.action_crypto_retry()
        self.assertTrue(tx.crypto_pending)
        self.assertIn("0.002000001", tx.crypto_error)
        self.assertPaymentUntouched(tx, invoice)

    def test_same_payment_on_two_transactions(self):
        """R39: a provider payment is recorded once. A second transaction that
        reports the same payment stays pending, its own payment untouched."""
        self.make_policy()
        invoice_a = self.w1_invoice()
        invoice_b = self.w1_invoice()
        self.fake_lines["INV-A"] = [self.btc_line(payment="ffff01-0")]
        self.fake_lines["INV-B"] = [self.btc_line(payment="ffff01-0")]
        tx_a = self.settle(self.transaction(self.btcpay, invoice_a, "INV-A"), TX_DONE)
        tx_b = self.settle(self.transaction(self.btcpay, invoice_b, "INV-B"), TX_DONE)
        self.assertEqual(len(tx_a.crypto_movement_ids), 1)
        self.assertPaymentUntouched(tx_b, invoice_b)
        self.assertPending(
            tx_b,
            "El pago ffff01-0 del proveedor BTCPay Ejemplo ya está registrado en "
            "otro cobro.",
        )

    def test_same_payment_twice_at_once(self):
        """R39 (unique key provider + payment reference): when two runs record
        the same provider payment at once, neither sees the other's receipt
        before writing; the database refuses the second. Simulated by hiding
        the first receipt from the second run's check: the second run leaves
        no receipt, no entry, and the customer's payment as it was."""
        self.make_policy()
        invoice_a = self.w1_invoice()
        invoice_b = self.w1_invoice()
        self.fake_lines["INV-A"] = [self.btc_line(payment="ffff01-0")]
        self.fake_lines["INV-B"] = [self.btc_line(payment="ffff01-0")]
        tx_a = self.settle(self.transaction(self.btcpay, invoice_a, "INV-A"), TX_DONE)
        Transaction = type(self.env["payment.transaction"])
        real_lookup = Transaction._crypto_recorded_movements
        hidden = []

        def lookup(tx, refs):
            if not hidden:
                hidden.append(refs)
                return self.env["account.crypto.movement"]
            return real_lookup(tx, refs)

        self.patch(Transaction, "_crypto_recorded_movements", lookup)
        tx_b = self.transaction(self.btcpay, invoice_b, "INV-B")
        with mute_logger("odoo.sql_db"):
            self.settle(tx_b, TX_DONE)
        self.assertTrue(hidden)
        self.assertPaymentUntouched(tx_b, invoice_b)
        self.assertTrue(tx_b.crypto_pending)
        self.assertEqual(
            self.env["account.crypto.movement"].search(
                [("crypto_payment_ref", "=", "ffff01-0")]
            ),
            tx_a.crypto_movement_ids,
        )
        # the same transaction processed twice at once: the second run finds,
        # after the refusal, that the receipt is its own; nothing is flagged
        hidden.clear()
        moves = self.crypto_moves()
        with mute_logger("odoo.sql_db"), self.frozen("2027-01-15 15:00:00"):
            tx_a._post_process()
        self.assertTrue(hidden)
        self.assertFalse(tx_a.crypto_pending)
        self.assertEqual(len(tx_a.crypto_movement_ids), 1)
        self.assertEqual(self.crypto_moves(), moves)
        self.assertLedgerAgrees()

    def test_retry_needs_treasury_manager(self):
        """R39: only a treasury manager may press "Reintentar"."""
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [self.btc_line(quantity="0.00100000")]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertTrue(tx.crypto_pending)
        with self.assertRaises(AccessError):
            tx.with_user(self.dario).action_crypto_retry()

    def test_cron(self):
        """R39: the job "Criptoactivos: reintentar cobros pendientes" runs
        every hour and retries only pending transactions."""
        cron = self.env.ref("payment_crypto_receipt.ir_cron_crypto_retry_receipts")
        self.assertEqual(
            cron.with_context(lang="es_DO").name,
            "Criptoactivos: reintentar cobros pendientes",
        )
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "hours"))
        self.assertTrue(cron.active)
        self.make_policy()
        invoice = self.w1_invoice()
        self.fake_lines[REF] = [self.btc_line()]
        tx = self.transaction(self.btcpay, invoice, REF)
        self.settle(tx, TX_DONE)
        self.assertFalse(tx.crypto_pending)
        calls = len(self.glue_calls)
        with self.frozen("2027-01-15 15:00:00"):
            self.env["payment.transaction"]._cron_crypto_retry_pending()
        self.assertEqual(len(self.glue_calls), calls)
