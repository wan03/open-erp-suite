# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Refunds sent by hand from the business's wallet (spec section 9, R80,
R84-R87, R90, R91; acceptance tests 54, 57-60 and 63)."""

import base64

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import LOGGERS, MONERO_ADDRESS, TRON_ADDRESS, BTCPayRefundCommon

TXID = "1f" * 32
KEY = "2e" * 32


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestRefundManual(BTCPayRefundCommon):
    def manual_refund(self, amount=None):
        self.tx2 = self.t2()
        self.fake.calls = []
        self.refund(self.tx2, amount=amount)
        self.refund_tx = self.refunds(self.tx2)
        self.task = self.tasks(self.tx2)
        return self.task

    def ready_task(self):
        task = self.manual_refund()
        task.with_user(self.acc).address = MONERO_ADDRESS
        self.assertEqual(task.state, "ready")
        return task

    def record(self, task, user=None, txid=TXID, key=KEY, amount=0.1, proof=None):
        wizard = (
            self.env["payment.btcpay.refund.send"]
            .with_user(user or self.acc)
            .create(
                {
                    "task_id": task.id,
                    "crypto_amount_sent": amount,
                    "network_txid": txid,
                    "monero_tx_key": key,
                    "proof": proof,
                    "proof_filename": "envio.txt" if proof else False,
                }
            )
        )
        wizard.action_record()
        self.env.invalidate_all()

    @mute_logger(*LOGGERS)
    def test_54_manual_refund(self):
        """Test 54 (R80, R84): a Monero refund makes no BTCPay call, creates a
        task waiting for the address, sets the refund pending and asks the
        customer for the address with the task's portal link."""
        task = self.manual_refund()
        self.assertFalse(self.fake.calls)
        self.assertEqual(len(task), 1)
        self.assertEqual(task.state, "waiting_address")
        self.assertEqual(task.payment_method_id, self.coin_xmr)
        self.assertEqual(task.network, "Monero")
        self.assertEqual(task.amount, 1180.0)
        self.assertEqual(task.currency_id, self.dop)
        self.assertEqual(task.partner_id, self.p1)
        self.assertEqual(task.refund_transaction_id, self.refund_tx)
        self.assertTrue(task.name.startswith("CRF/2026/"))
        self.assertEqual(self.refund_tx.state, "pending")
        self.assertEqual(
            self.refund_tx.state_message,
            "Reembolso manual: esperando la dirección del cliente.",
        )
        bodies = self.mail_bodies(self.p1, "Indíquenos dónde devolverle su dinero")
        self.assertEqual(len(bodies), 1)
        self.assertIn(
            f"/my/crypto-refund/{task.id}?access_token={task.access_token}", bodies[0]
        )
        self.assertIn(self.refund_tx, self.tx2.child_transaction_ids)
        self.assertIn(task, self.refund_tx.btcpay_refund_task_ids)

    @mute_logger(*LOGGERS)
    def test_57_suggested_amount(self):
        """Test 57 (R85): with basis document_amount the suggestion is the
        amount at BTCPay's current rate (and its time); with basis
        crypto_amount it is the share of the crypto paid; rounded down to 12
        decimals for Monero."""
        task = self.manual_refund()
        self.assertEqual(task.basis, "document_amount")
        self.assertAlmostEqual(task.suggested_crypto_amount, 0.1, places=12)
        self.assertEqual(task.suggested_rate, 11800.0)
        self.assertEqual(str(task.suggested_rate_time), NOW)
        task.note = "Otra base"
        task.with_user(self.acc).action_cancel()
        self.b1.btcpay_refund_variant = "RateThen"
        self.refund(self.tx2, amount=590.0)
        task = self.tasks(self.tx2)[-1]
        self.assertEqual(task.basis, "crypto_amount")
        self.assertEqual(task.amount, 590.0)
        self.assertAlmostEqual(task.suggested_crypto_amount, 0.05, places=12)
        # Rounded down: a third of 0.1 XMR.
        self.assertEqual(
            task._btcpay_round_down(0.1 / 3), float("0.033333333333"), "12 decimals"
        )
        btc_task = self.new_task(self.coin_btc)
        self.assertEqual(btc_task._btcpay_round_down(1 / 3), float("0.33333333"))

    @mute_logger(*LOGGERS)
    def test_58_record_send(self):
        """Test 58 (R86, R89, R91): billing cannot record the transfer; the
        Monero task explains where to send from; a billing administrator
        records it, the refund is done and booked, and the customer is told
        with the transaction id and key."""
        task = self.ready_task()
        with self.assertRaises(AccessError):
            self.record(task, user=self.billing)
        with self.assertRaises(AccessError):
            task.with_user(self.billing)._btcpay_record_send(0.1, TXID, KEY)
        arch = (
            self.env["payment.btcpay.refund.task"]
            .with_context(lang="es_DO")
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn(
            "BTCPay solo tiene una billetera de solo lectura. Envíe el reembolso desde "
            "su billetera Monero, la que tiene la clave de gasto.",
            arch,
        )
        self.assertEqual(
            task.with_context(lang="es_DO")._fields["monero_tx_key"]._description_help(
                task.with_context(lang="es_DO").env
            ),
            "Si su billetera la muestra, la clave de la transacción permite al "
            "cliente comprobar el envío.",
        )
        self.record(task, proof=base64.b64encode(b"comprobante"))
        self.assertEqual(task.state, "done")
        self.assertEqual(task.crypto_amount_sent, 0.1)
        self.assertEqual(task.network_txid, TXID)
        self.assertEqual(task.monero_tx_key, KEY)
        self.assertEqual(task.sent_by_id, self.acc)
        self.assertEqual(str(task.sent_date), NOW)
        self.assertTrue(task.proof)
        self.assertEqual(self.refund_tx.state, "done")
        self.refund_tx._post_process()
        self.env.invalidate_all()
        payment = self.refund_tx.payment_id
        self.assertTrue(payment)
        self.assertEqual(payment.payment_type, "outbound")
        self.assertEqual(payment.amount, 1180.0)
        self.assertIn(payment.state, ("in_process", "paid"))
        bodies = self.mail_bodies(self.p1, "Le enviamos su reembolso")
        self.assertEqual(len(bodies), 1)
        self.assertIn(TXID, bodies[0])
        self.assertIn(KEY, bodies[0])
        self.assertIn("4AdUnd…684Rge", bodies[0])
        self.assertIn("Monero", bodies[0])
        self.assertIn("RD$ 1,180.00", bodies[0])
        self.assertIn("billetera de Monero", bodies[0])

    @mute_logger(*LOGGERS)
    def test_58b_record_checks(self):
        """R86: the amount sent must be positive and the transaction id and
        key of the coin's form; a task without an address cannot be sent."""
        task = self.manual_refund()
        with self.assertRaisesRegex(UserError, "no está listo"):
            self.record(task)
        task.with_user(self.acc).address = MONERO_ADDRESS
        with self.assertRaisesRegex(UserError, "mayor que cero"):
            self.record(task, amount=0.0)
        with self.assertRaisesRegex(UserError, "identificador de transacción"):
            self.record(task, txid="0x" + TXID)
        with self.assertRaisesRegex(UserError, "clave de la transacción"):
            self.record(task, key="zz")
        self.record(task, key=False)
        self.assertEqual(task.state, "done")
        self.assertFalse(task.monero_tx_key)

    @mute_logger(*LOGGERS)
    def test_59_no_double_refund(self):
        """Test 59 (R87): a transfer is recorded once; a network transaction id
        serves one task per coin; a new refund of the payment is refused while
        its task is open."""
        task = self.ready_task()
        with self.assertRaisesRegex(UserError, "Ya hay un reembolso en curso"):
            self.refund(self.tx2)
        self.assertEqual(len(self.refunds(self.tx2)), 1)
        self.record(task)
        with self.assertRaisesRegex(
            UserError, "Este reembolso ya se registró como enviado."
        ):
            self.record(task)
        with self.assertRaisesRegex(
            UserError, "Este reembolso ya se registró como enviado."
        ):
            task.with_user(self.acc)._btcpay_record_send(0.1, "3a" * 32)
        other = self.new_task(self.coin_xmr, address=MONERO_ADDRESS)
        self.assertEqual(other.state, "ready")
        with self.assertRaises(UserError) as caught:
            self.record(other, txid=TXID.upper())
        self.assertEqual(
            str(caught.exception),
            f"Esa transacción ya se registró en el reembolso {task.name}.",
        )
        tron = self.new_task(self.coin_tron, address=TRON_ADDRESS)
        self.record(tron, key=False, amount=20.0)
        self.assertEqual(tron.state, "done")

    @mute_logger(*LOGGERS)
    def test_59b_database_guards(self):
        """R87 (2, 4): the database itself refuses a second open task for the
        same payment or review, a second task for a refund transaction, and a
        transaction id used twice for a coin, even when two people pass the
        checks at the same moment."""
        task = self.manual_refund()
        Task = self.env["payment.btcpay.refund.task"].sudo()
        values = {
            "company_id": self.c1.id,
            "payment_method_id": self.coin_xmr.id,
            "source_transaction_id": self.tx2.id,
            "currency_id": self.dop.id,
            "amount": 1.0,
        }
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                Task.create(dict(values))
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                Task.create(
                    dict(
                        values,
                        source_transaction_id=self.bare_tx(self.coin_xmr).id,
                        refund_transaction_id=self.refund_tx.id,
                    )
                )
        done = self.new_task(self.coin_xmr, address=MONERO_ADDRESS)
        self.record(done)
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.new_task(self.coin_xmr).sudo().network_txid = TXID
                self.env.flush_all()
        self.assertEqual(task.state, "waiting_address")

    @mute_logger(*LOGGERS)
    def test_60_cancel(self):
        """Test 60 (R87 6): cancelling a task needs a note and cancels its
        refund transaction, which frees the amount for a new refund."""
        task = self.ready_task()
        with self.assertRaisesRegex(UserError, "nota"):
            task.with_user(self.acc).action_cancel()
        with self.assertRaises(AccessError):
            task.with_user(self.billing).write({"note": "No"})
        task.with_user(self.acc).note = "Cliente pidió nota de crédito"
        task.with_user(self.acc).action_cancel()
        self.assertEqual(task.state, "cancelled")
        self.assertEqual(self.refund_tx.state, "cancel")
        self.assertEqual(self.tx2.payment_id.amount_available_for_refund, 1180.0)
        with self.assertRaisesRegex(UserError, "Este reembolso fue cancelado."):
            self.record(task)
        self.refund(self.tx2)
        self.assertEqual(len(self.tasks(self.tx2)), 2)
        self.assertEqual(self.tasks(self.tx2)[-1].state, "waiting_address")

    @mute_logger(*LOGGERS)
    def test_63_reminders(self):
        """Test 63 (R90): reminders after 3 and 10 days, then an activity for
        the review responsible after 30 days; each once."""
        task = self.manual_refund()
        subject = "Recordatorio: indíquenos dónde devolverle su dinero"
        Task = self.env["payment.btcpay.refund.task"]
        with freeze_time("2026-12-03 12:00:00"):
            Task._cron_btcpay_reminders()
        self.assertEqual(len(self.mails_to(self.p1, subject)), 0)
        with freeze_time("2026-12-04 12:00:00"):
            Task._cron_btcpay_reminders()
            Task._cron_btcpay_reminders()
        self.assertEqual(len(self.mails_to(self.p1, subject)), 1)
        with freeze_time("2026-12-11 12:00:00"):
            Task._cron_btcpay_reminders()
            Task._cron_btcpay_reminders()
        self.assertEqual(len(self.mails_to(self.p1, subject)), 2)
        summary = "El cliente no ha indicado dónde devolverle el dinero"
        with freeze_time("2026-12-30 12:00:00"):
            Task._cron_btcpay_reminders()
        self.assertFalse(task.activity_ids)
        with freeze_time("2026-12-31 12:00:00"):
            Task._cron_btcpay_reminders()
            Task._cron_btcpay_reminders()
        self.assertEqual(task.activity_ids.summary, summary)
        self.assertEqual(task.activity_ids.user_id, self.acc)
        self.assertEqual(len(self.mails_to(self.p1, subject)), 2)
        # A task with its address gets nothing.
        task.with_user(self.acc).address = MONERO_ADDRESS
        with freeze_time("2027-01-05 12:00:00"):
            Task._cron_btcpay_reminders()
        self.assertEqual(len(self.mails_to(self.p1, subject)), 2)

    @mute_logger(*LOGGERS)
    def test_task_fields_protected(self):
        """R84, R89: staff change only the address and the note; the amounts,
        the state and the transfer are set by the actions."""
        task = self.ready_task()
        for values in (
            {"state": "done"},
            {"amount": 1.0},
            {"network_txid": TXID},
            {"crypto_amount_fixed": 1.0},
        ):
            with self.assertRaises(UserError):
                task.with_user(self.acc).write(values)
        with self.assertRaises(ValidationError):
            task.with_user(self.acc).address = TRON_ADDRESS
