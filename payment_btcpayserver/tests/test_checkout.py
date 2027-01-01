# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Checkout: the redirect form, invoice creation and reuse, and two checkouts
at once. The docstrings cite the points of issue #222."""

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon

from .common import FAKE_HOST, BTCPayCommon, sign

_CONTROLLER = "odoo.addons.payment_btcpayserver.controllers.main"
_TX_MODEL = "odoo.addons.payment_btcpayserver.models.payment_transaction"
_PAYMENT_TX = "odoo.addons.payment.models.payment_transaction"
_ALL_LOGGERS = (_CONTROLLER, _TX_MODEL, _PAYMENT_TX, "odoo.http")


class BTCPayCheckoutCase(BTCPayCommon, PaymentHttpCommon):
    def _redirect_form(self, tx):
        processing_values = tx._get_processing_values()
        return self._extract_values_from_html_form(
            processing_values["redirect_form_html"]
        )

    def _checkout(self, tx, access_token=None):
        form = self._redirect_form(tx)
        data = dict(form["inputs"])
        if access_token is not None:
            data["access_token"] = access_token
        response = self.url_open(
            form["action"], data=data, method="POST", allow_redirects=False
        )
        self.env.invalidate_all()
        return response


@tagged("post_install", "-at_install")
class TestBTCPayCheckout(BTCPayCheckoutCase):
    def test_redirect_form_carries_no_amount(self):
        """#222 (3): the redirect form posts only the reference and an access
        token to the checkout route; the amount never travels through the
        browser."""
        tx = self._create_transaction("redirect")
        form = self._redirect_form(tx)
        self.assertEqual(form["action"], "/btcpay/checkout")
        self.assertEqual(form["method"], "post")
        self.assertEqual(set(form["inputs"]), {"reference", "access_token"})
        self.assertEqual(form["inputs"]["reference"], tx.reference)

    @mute_logger(*_ALL_LOGGERS)
    def test_checkout_needs_the_access_token(self):
        """#222 (6): the public checkout route refuses a reference without its
        access token, or with the token of another transaction, so that nobody
        can create invoices (and read amounts) for other people's
        transactions. Bug found in the port: the reference alone was
        enough."""
        tx = self._create_transaction("redirect")
        other = self._create_transaction("redirect", reference="Other-1")
        for token in ("", "forged", other._btcpay_checkout_access_token()):
            response = self._checkout(tx, access_token=token)
            self.assertEqual(response.status_code, 422, token)
        self.assertFalse(self.fake.calls_to("POST", "/invoices"))
        self.assertFalse(tx.btcpay_invoiceId)

    @mute_logger(*_ALL_LOGGERS)
    def test_double_submission_reuses_the_invoice(self):
        """#222 (5): submitting the checkout twice for one transaction sends
        the buyer to the same invoice; no second payable invoice is
        created."""
        tx = self._create_transaction("redirect")
        first = self._checkout(tx)
        second = self._checkout(tx)
        self.assertEqual(first.headers["Location"], second.headers["Location"])
        self.assertEqual(len(self.fake.calls_to("POST", "/invoices")), 1)
        self.assertEqual(len(self.fake.invoices), 1)

    @mute_logger(*_ALL_LOGGERS)
    def test_expired_invoice_is_replaced(self):
        """#222 (5): when the stored invoice expired (or became invalid), the
        checkout creates a new one, and the old invoice's notifications no
        longer reach the transaction."""
        tx = self._create_transaction("redirect")
        self._checkout(tx)
        old_id = tx.btcpay_invoiceId
        for dead_status in ("Expired", "Invalid"):
            self.fake.set_invoice(tx.btcpay_invoiceId, status=dead_status)
            self._checkout(tx)
            self.assertNotEqual(tx.btcpay_invoiceId, old_id)
            old_id = tx.btcpay_invoiceId
        self.assertEqual(len(self.fake.invoices), 3)

    @mute_logger(*_ALL_LOGGERS)
    def test_invoice_id_bound_to_another_transaction(self):
        """#222 (6): an invoice id that BTCPay returns for a second transaction
        while it is bound to a first one is refused."""
        tx_1 = self._create_transaction("redirect", reference="S0002-1")
        tx_2 = self._create_transaction("redirect", reference="S0002-2")
        self._checkout(tx_1)
        tx_2.write({"btcpay_invoiceId": tx_1.btcpay_invoiceId})
        self.fake.set_invoice(tx_1.btcpay_invoiceId, metadata={"orderId": "S0002-2"})
        response = self._checkout(tx_2)
        self.assertEqual(response.status_code, 422)

    @mute_logger(*_ALL_LOGGERS)
    def test_changed_amount_is_not_reused(self):
        """#222 (5): a stored invoice whose amount no longer matches the
        transaction is not shown to the buyer."""
        tx = self._create_transaction("redirect")
        self._checkout(tx)
        self.fake.set_invoice(tx.btcpay_invoiceId, amount="1.00")
        self.assertEqual(self._checkout(tx).status_code, 422)

    @mute_logger(*_ALL_LOGGERS)
    def test_checkout_of_a_processed_transaction(self):
        """#222 (5): a transaction that is no longer draft is sent to the
        payment status page."""
        tx = self._create_transaction("redirect")
        tx._set_pending()
        response = self._checkout(tx)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))
        self.assertFalse(self.fake.calls_to("POST", "/invoices"))

    @mute_logger(*_ALL_LOGGERS)
    def test_btcpay_unreachable_at_checkout(self):
        """#222 (6): when BTCPay cannot be reached the buyer gets a short
        message; the server address stays in the log."""
        tx = self._create_transaction("redirect")
        self.fake.unreachable = True
        response = self._checkout(tx)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(FAKE_HOST.split("//")[1], response.text)
        self.assertFalse(tx.btcpay_invoiceId)

    def test_return_route(self):
        """#222 (3): the buyer returning from BTCPay lands on the payment status
        page."""
        response = self.url_open("/payment/btcpay/return", allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))


@tagged("at_install", "-post_install")
class TestBTCPayCheckoutOwnInvoice(BTCPayCheckoutCase):
    """The invoice this module asks BTCPay for, and its outcome, which a
    module built on it may replace on purpose (payment_btcpay_coins adds
    ``itemDesc`` and the invoice options, its spec's R27 and R29, offers only
    the chosen coin, R8, and confirms a payment from the facts it reads from
    BTCPay, R31, R45 and R50). These tests run at install, which Odoo does
    right after loading this module and before any module that depends on
    it: they check this module's behaviour whatever else is installed
    (#295)."""

    @mute_logger(*_ALL_LOGGERS)
    def test_checkout_creates_the_invoice(self):
        """#222 (3, 5): the checkout creates a BTCPay invoice for the
        transaction's amount and currency, tagged with its reference, binds it
        to the transaction and sends the buyer to its checkout page."""
        tx = self._create_transaction("redirect")
        response = self._checkout(tx)
        self.assertEqual(response.status_code, 303)
        invoice = self.fake.invoices[tx.btcpay_invoiceId]
        self.assertEqual(response.headers["Location"], invoice["checkoutLink"])
        self.assertEqual(float(invoice["amount"]), tx.amount)
        self.assertEqual(invoice["currency"], "EUR")
        self.assertEqual(invoice["metadata"], {"orderId": tx.reference})
        self.assertTrue(
            invoice["checkout"]["redirectURL"].endswith("/payment/btcpay/return")
        )
        self.assertEqual(tx.provider_reference, invoice["id"])
        self.assertEqual(tx.state, "draft")

    @mute_logger(*_ALL_LOGGERS)
    def test_checkout_does_not_choose_the_coin(self):
        """#222 (4): the invoice does not restrict the payment methods: the
        BTCPay store offers the coins it has enabled."""
        tx = self._create_transaction("redirect")
        self._checkout(tx)
        (call,) = self.fake.calls_to("POST", "/invoices")
        self.assertNotIn("paymentMethods", call[2].get("checkout", {}))

    @mute_logger(*_ALL_LOGGERS)
    def test_two_checkouts_at_once(self):
        """#222 (5): two transactions for the same amount started at once (two
        tabs) get one invoice each, and settling one confirms only that
        one."""
        tx_1 = self._create_transaction("redirect", reference="S0001-1")
        tx_2 = self._create_transaction("redirect", reference="S0001-2")
        self._checkout(tx_1)
        self._checkout(tx_2)
        self.assertTrue(tx_1.btcpay_invoiceId)
        self.assertTrue(tx_2.btcpay_invoiceId)
        self.assertNotEqual(tx_1.btcpay_invoiceId, tx_2.btcpay_invoiceId)
        self.fake.set_invoice(tx_2.btcpay_invoiceId, status="Settled")
        body = self._webhook_body(tx_2.btcpay_invoiceId)
        self.url_open(
            "/payment/btcpay/webhook",
            data=body,
            headers={"BTCPay-Sig": sign(body, self.btcpay.btcpay_webhook_secret)},
            method="POST",
        )
        self.env.invalidate_all()
        self.assertEqual(tx_2.state, "done")
        self.assertEqual(tx_1.state, "draft")
