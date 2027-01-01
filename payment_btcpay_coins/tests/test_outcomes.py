# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""From BTCPay status to transaction state, reviews, credits and emails (spec
sections 5.3, 5.4 and 6; acceptance tests 22-38). Each test pays F1 with
Bitcoin (INV1) unless it says otherwise."""

import html

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import NOW, BTCPayCoinsHttpCommon

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpayserver.models.payment_transaction",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
)


def plain(text):
    return html.unescape(str(text or "")).replace("\xa0", " ")


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestOutcomes(BTCPayCoinsHttpCommon):
    def setUp(self):
        super().setUp()
        self.tx = self.pay(self.f1, self.coin_btc)
        self.assertEqual(self.tx.btcpay_invoiceId, "INV1")

    def mails_to(self, partner, subject):
        return (
            self.env["mail.mail"].search(
                [("recipient_ids", "in", partner.ids), ("subject", "ilike", subject)]
            )
            | self.env["mail.message"]
            .search([("partner_ids", "in", partner.ids), ("subject", "ilike", subject)])
            .mail_ids
        )

    def post_process(self, tx=None):
        txs = tx or self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.f1.ids)]
        )
        txs.filtered(lambda t: not t.is_post_processed)._post_process()
        self.env.invalidate_all()

    @mute_logger(*_LOGGERS)
    def test_22_pending(self):
        """Test 22 (R32, R41): Processing sets the transaction pending; the
        customer reads that the network is confirming it."""
        self.processing(self.tx)
        self.assertEqual(self.tx.state, "pending")
        self.assertEqual(
            self.tx.state_message,
            "Pago recibido en Bitcoin. Esperando confirmaciones de la red.",
        )
        message = self.tx.with_context(lang="es_DO")._btcpay_customer_message()
        self.assertIn(
            "Recibimos su pago en Bitcoin. La red lo está confirmando; esto puede "
            "tardar hasta una hora.",
            message,
        )
        html = (
            self.env["ir.qweb"]
            .with_context(lang="es_DO")
            ._render(
                "payment.state_header", {"tx": self.tx.sudo(), "is_processing": False}
            )
        )
        self.assertIn("Recibimos su pago en Bitcoin.", str(html))

    @mute_logger(*_LOGGERS)
    def test_23_done(self):
        """Test 23 (R33, R42, R45, R43): Settled confirms; post-processing is
        triggered at once; the invoice is paid with a payment on Banco; the
        transaction keeps the BTCPay facts; the customer gets «Pago
        confirmado» after a pending step."""
        self.processing(self.tx)
        cron = self.env.ref("payment.cron_post_process_payment_tx")
        triggers = self.env["ir.cron.trigger"].search([("cron_id", "=", cron.id)])
        self.settle(self.tx)
        self.assertEqual(self.tx.state, "done")
        new_triggers = (
            self.env["ir.cron.trigger"].search([("cron_id", "=", cron.id)]) - triggers
        )
        self.assertTrue(new_triggers)
        self.assertEqual(
            str(new_triggers[:1].call_at), NOW, "post-processing is due at once"
        )
        self.post_process(self.tx)
        payment = self.tx.payment_id
        self.assertEqual(payment.amount, 2360.0)
        self.assertEqual(payment.journal_id, self.banco)
        self.assertIn(payment.state, ("in_process", "paid"))
        self.assertIn(self.f1.payment_state, ("paid", "in_payment"))
        self.assertEqual(self.tx.btcpay_method_code, "BTC-CHAIN")
        self.assertEqual(self.tx.btcpay_crypto_code, "BTC")
        self.assertEqual(self.tx.btcpay_rate, 5900000.0)
        self.assertAlmostEqual(self.tx.btcpay_crypto_due, 0.0004)
        self.assertAlmostEqual(self.tx.btcpay_crypto_paid, 0.0004)
        self.assertEqual(self.tx.btcpay_network_fee, 0.0)
        self.assertEqual(self.tx.btcpay_paid_amount, 2360.0)
        self.assertEqual(self.tx.btcpay_place_id.code, "invoice")
        self.assertEqual(len(self.tx.btcpay_payments), 1)
        mails = self.mails_to(self.p1, "Pago confirmado")
        self.assertEqual(len(mails), 1)
        self.assertIn("INV/2026/00001", mails.body_html)

    @mute_logger(*_LOGGERS)
    def test_23b_network_fee(self):
        """Test 23, second run (R49): the network fee is shown, not booked."""
        self.fake.fees["INV1"] = {"BTC-CHAIN": "0.00001000"}
        self.settle(self.tx)
        self.post_process(self.tx)
        self.assertAlmostEqual(self.tx.btcpay_network_fee, 0.00001)
        self.assertEqual(self.tx.payment_id.amount, 2360.0)

    @mute_logger(*_LOGGERS)
    def test_24_no_mail_without_pending(self):
        """Test 24 (R43): straight from New to Settled, no email."""
        self.settle(self.tx)
        self.assertEqual(self.tx.state, "done")
        self.assertFalse(self.mails_to(self.p1, "Pago confirmado"))

    def underpay(self):
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.00025"}
        self.fake.set_invoice(
            "INV1",
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount="1475.00",
        )
        self.W("InvoiceExpired", "INV1")

    @mute_logger(*_LOGGERS)
    def test_25_underpaid(self):
        """Test 25 (R34, R48, R51, R57): an incomplete payment cancels the
        transaction, opens a review, tells staff and the customer, and leaves
        the invoice unpaid."""
        self.underpay()
        self.assertEqual(self.tx.state, "cancel")
        self.assertEqual(
            plain(self.tx.state_message),
            "Pago incompleto: se recibió RD$ 1,475.00 de RD$ 2,360.00.",
        )
        review = self.reviews(self.tx)
        self.assertEqual(len(review), 1)
        self.assertEqual((review.kind, review.state), ("underpaid", "open"))
        self.assertEqual(review.amount_expected, 2360.0)
        self.assertEqual(review.amount_received, 1475.0)
        self.assertEqual(review.amount_difference, 885.0)
        self.assertTrue(review.name.startswith("CRV/2026/"))
        self.assertEqual(review.invoice_ids, self.f1)
        activity = review.activity_ids
        self.assertEqual(activity.user_id, self.acc)
        self.assertEqual(activity.summary, "Revisar pago en cripto")
        self.assertTrue(self.mails_to(self.p1, "Estamos revisando su pago"))
        self.post_process()
        self.assertEqual(self.f1.amount_residual, 2360.0)
        self.assertIn(
            "No se confirmó su pedido.",
            plain(self.tx.with_context(lang="es_DO")._btcpay_customer_message()),
        )

    @mute_logger(*_LOGGERS)
    def test_26_credit(self):
        """Test 26 (R52, R60, R69): crediting books what was received, once,
        and only billing administrators may do it."""
        self.underpay()
        review = self.reviews(self.tx)
        with self.assertRaises(AccessError):
            review.with_user(self.billing).action_credit()
        review.with_user(self.acc).action_credit()
        credited = self.env["payment.transaction"].search(
            [("reference", "=", f"{self.tx.reference}-C1")]
        )
        self.assertEqual(credited.amount, 1475.0)
        self.assertEqual(credited.state, "done")
        self.assertEqual(credited.invoice_ids, self.f1)
        self.assertEqual(credited.btcpay_credited_review_id, review)
        self.assertFalse(credited.btcpay_invoiceId)
        self.assertFalse(credited.provider_reference)
        self.assertEqual(review.state, "credited")
        self.assertEqual(review.decided_by_id, self.acc)
        self.post_process(credited)
        self.assertEqual(self.f1.amount_residual, 885.0)
        with self.assertRaises(UserError):
            review.with_user(self.acc).action_credit()

    @mute_logger(*_LOGGERS)
    def test_27_late(self):
        """Test 27 (R35, R24): a late full payment opens a review and pays
        nothing, unless the provider credits late payments."""
        self.fake.set_invoice("INV1", status="Expired", additionalStatus="None")
        self.W("InvoiceExpired", "INV1")
        self.assertEqual(self.tx.state, "cancel")
        self.assertFalse(self.reviews(self.tx))
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0004"}
        self.fake.set_invoice(
            "INV1", status="Expired", additionalStatus="PaidLate", paidAmount="2360.00"
        )
        self.W("InvoicePaymentSettled", "INV1", delivery="D2")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "late")
        self.assertEqual(self.tx.state, "cancel")
        self.post_process()
        self.assertEqual(self.f1.payment_state, "not_paid")

    @mute_logger(*_LOGGERS)
    def test_27b_late_credit(self):
        """Test 27, second part (R35): late payments credited automatically."""
        self.b1.btcpay_late_payment = "credit"
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0004"}
        self.fake.set_invoice(
            "INV1", status="Expired", additionalStatus="PaidLate", paidAmount="2360.00"
        )
        self.W("InvoicePaymentSettled", "INV1")
        review = self.reviews(self.tx)
        self.assertEqual(review.state, "credited")
        self.assertIn(
            "Acreditado automáticamente según la configuración del proveedor.",
            " ".join(str(b) for b in review.message_ids.mapped("body")),
        )
        credited = review.credited_transaction_id
        self.assertEqual(credited.reference, f"{self.tx.reference}-C1")
        self.assertEqual(credited.amount, 2360.0)
        self.assertEqual(credited.state, "done")
        self.post_process()
        self.assertIn(self.f1.payment_state, ("paid", "in_payment"))

    @mute_logger(*_LOGGERS)
    def test_28_overpaid(self):
        """Test 28 (R36, R41): an overpayment confirms the amount due and opens
        a review for the excess."""
        self.settle(
            self.tx, paid="0.0005", additionalStatus="PaidOver", paidAmount="2655.00"
        )
        self.assertEqual(self.tx.state, "done")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "overpaid")
        self.assertEqual(review.amount_difference, 295.0)
        self.assertIn(
            "Recibimos RD$ 295.00 más de lo debido",
            plain(self.tx.with_context(lang="es_DO")._btcpay_customer_message()),
        )

    @mute_logger(*_LOGGERS)
    def test_29_marked(self):
        """Test 29 (R37, R53): a settlement marked by hand in BTCPay confirms
        nothing until a billing administrator accepts it."""
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="Marked", paidAmount="0.00"
        )
        self.W("InvoiceSettled", "INV1")
        self.assertEqual(self.tx.state, "pending")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "marked")
        self.post_process()
        self.assertEqual(self.f1.payment_state, "not_paid")
        with self.assertRaises(AccessError):
            review.with_user(self.billing).action_accept()
        review.with_user(self.acc).action_accept()
        self.assertEqual(self.tx.state, "done")
        self.assertEqual(review.state, "credited")
        self.post_process()
        self.assertIn(self.f1.payment_state, ("paid", "in_payment"))

    @mute_logger(*_LOGGERS)
    def test_29b_marked_rejected(self):
        """Test 29, second run (R53, R54): «Rechazar» cancels; «Cerrar sin
        acción» needs a note."""
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="Marked", paidAmount="0.00"
        )
        self.W("InvoiceSettled", "INV1")
        review = self.reviews(self.tx)
        review.with_user(self.acc).action_reject()
        self.assertEqual(self.tx.state, "cancel")
        self.assertEqual(review.state, "closed")
        other = (
            self.env["payment.btcpay.review"]
            .sudo()
            .create({"transaction_id": self.tx.id, "kind": "unconfirmed"})
        )
        with self.assertRaisesRegex(UserError, "nota"):
            other.with_user(self.acc).with_context(lang="es_DO").action_close()
        other.with_user(self.acc).note = "Cliente pagó en efectivo"
        other.with_user(self.acc).action_close()
        self.assertEqual(other.state, "closed")

    @mute_logger(*_LOGGERS)
    def test_30_invalid(self):
        """Test 30 (R38): Invalid sets the transaction in error, with a review
        when BTCPay recorded a payment."""
        self.processing(self.tx)
        self.fake.set_invoice(
            "INV1", status="Invalid", additionalStatus="None", paidAmount="2360.00"
        )
        self.W("InvoiceInvalid", "INV1")
        self.assertEqual(self.tx.state, "error")
        self.assertEqual(self.tx.state_message, "El pago no se confirmó en la red.")
        self.assertEqual(self.reviews(self.tx).kind, "unconfirmed")

    @mute_logger(*_LOGGERS)
    def test_30b_invalid_unpaid(self):
        """Test 30, second case (R38): nothing paid, no review."""
        self.processing(self.tx)
        self.fake.set_invoice(
            "INV1", status="Invalid", additionalStatus="None", paidAmount="0.00"
        )
        self.W("InvoiceInvalid", "INV1")
        self.assertEqual(self.tx.state, "error")
        self.assertFalse(self.reviews(self.tx))

    @mute_logger(*_LOGGERS)
    def test_31_reversed(self):
        """Test 31 (R39): a change after done leaves the transaction done and
        opens a review."""
        self.settle(self.tx)
        self.fake.set_invoice("INV1", status="Invalid", additionalStatus="Marked")
        self.W("InvoiceInvalid", "INV1")
        self.assertEqual(self.tx.state, "done")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "reversed")
        self.assertIn(
            "BTCPay cambió esta factura a Inválida después de confirmarse el pago.",
            " ".join(str(b) for b in review.message_ids.mapped("body")),
        )

    @mute_logger(*_LOGGERS)
    def test_32_checks_before_done(self):
        """Test 32 (R50, R65): short paid amount, or money on a method that was
        not offered, never confirms."""
        self.settle(self.tx, paidAmount="2300.00")
        self.assertNotEqual(self.tx.state, "done")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "underpaid")
        self.assertIn(
            "RD$ 2,300.00",
            plain(" ".join(str(b) for b in review.message_ids.mapped("body"))),
        )

    @mute_logger(*_LOGGERS)
    def test_32b_wrong_method(self):
        """Test 32, second case (R50): a method that was not sent."""
        self.fake.invoices["INV1"]["checkout"]["paymentMethods"] = [
            "BTC-CHAIN",
            "XMR-CHAIN",
        ]
        self.fake.paid["INV1"] = {"XMR-CHAIN": "0.2"}
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="None", paidAmount="2360.00"
        )
        self.W("InvoiceSettled", "INV1")
        self.assertNotEqual(self.tx.state, "done")
        self.assertEqual(self.reviews(self.tx).kind, "marked")

    @mute_logger(*_LOGGERS)
    def test_33_stuck_pending(self):
        """Test 33 (R55): a payment pending one day after the monitoring window
        ends gets a review and is set in error, so the invoice can be paid
        again."""
        self.processing(self.tx)
        self.assertFalse(self.f1._has_to_be_paid())
        Tx = self.env["payment.transaction"]
        with freeze_time("2026-12-03 11:59:00"):
            Tx._cron_btcpay_stuck_pending()
        self.assertEqual(self.tx.state, "pending")
        with freeze_time("2026-12-03 12:00:01"):
            Tx._cron_btcpay_stuck_pending()
        self.assertEqual(self.tx.state, "error")
        self.assertEqual(self.reviews(self.tx).kind, "unconfirmed")
        self.assertTrue(self.f1._has_to_be_paid())

    @mute_logger(*_LOGGERS)
    def test_34_one_review(self):
        """Test 34 (R56): repeated notifications update one open review."""
        self.underpay()
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0003"}
        self.fake.set_invoice("INV1", paidAmount="1770.00")
        self.W("InvoiceExpired", "INV1", delivery="D9")
        review = self.reviews(self.tx)
        self.assertEqual(len(review), 1)
        self.assertEqual(review.amount_received, 1770.0)

    @mute_logger(*_LOGGERS)
    def test_35_document_closed(self):
        """Test 35 (R58): a payment for an invoice that was already paid is
        booked as a customer credit and opens a review."""
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=self.f1.ids
        ).create({"journal_id": self.banco.id})._create_payments()
        self.assertIn(self.f1.payment_state, ("paid", "in_payment"))
        self.settle(self.tx)
        self.assertEqual(self.tx.state, "done")
        self.post_process(self.tx)
        self.assertEqual(self.tx.payment_id.amount, 2360.0)
        self.assertEqual(self.reviews(self.tx).kind, "document_closed")

    @mute_logger(*_LOGGERS)
    def test_36_unknown_status(self):
        """Test 36 (R31): an unknown status sets the transaction in error."""
        self.fake.set_invoice("INV1", status="Weird")
        self.W("InvoiceSettled", "INV1")
        self.assertEqual(self.tx.state, "error")
        self.assertEqual(self.tx.state_message, "Estado de BTCPay desconocido: Weird.")

    @mute_logger(*_LOGGERS)
    def test_37_staff_view(self):
        """Test 37 (R44, R46): the statuses are shown in Spanish with a link to
        the invoice in BTCPay."""
        self.underpay()
        tx = self.tx.with_context(lang="es_DO")
        status = dict(
            tx._fields["btcpay_invoice_status"]._description_selection(tx.env)
        )
        additional = dict(
            tx._fields["btcpay_additional_status"]._description_selection(tx.env)
        )
        self.assertEqual(status[tx.btcpay_invoice_status], "Vencida")
        self.assertEqual(additional[tx.btcpay_additional_status], "Pago incompleto")
        self.assertEqual(
            tx.btcpay_invoice_url, "https://btcpay.ejemplo.test/invoices/INV1"
        )
        arch = self.env.ref("payment_btcpay_coins.payment_transaction_form").arch
        self.assertIn("btcpay_invoice_url", arch)

    @mute_logger(*_LOGGERS)
    def test_38_unregistered_money(self):
        """Test 38 (R59): the filter lists money received but not booked."""
        self.underpay()
        credited = self.reviews(self.tx)
        credited.with_user(self.acc).action_credit()
        tx2 = self.pay(self.f4, self.coin_btc)
        self.fake.paid[tx2.btcpay_invoiceId] = {"BTC-CHAIN": "0.0001"}
        self.fake.set_invoice(
            tx2.btcpay_invoiceId,
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount="590.00",
        )
        self.W("InvoiceExpired", tx2.btcpay_invoiceId)
        open_underpaid = self.reviews(tx2)
        tx3 = self.pay(self.f3, self.coin_btc)
        self.settle(tx3, additionalStatus="PaidOver", paidAmount="600.00")
        overpaid = self.reviews(tx3)
        Review = self.env["payment.btcpay.review"]
        found = Review.search([("is_unregistered_money", "=", True)])
        self.assertEqual(found, open_underpaid | overpaid)
        self.assertNotIn(credited, found)
        arch = self.env.ref("payment_btcpay_coins.payment_btcpay_review_search").arch
        self.assertIn('name="unregistered_money"', arch)
