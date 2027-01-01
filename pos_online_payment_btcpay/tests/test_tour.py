# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Browser tours of the screens this module changes: the customer's phone
(R110, R111, R117), the till's waiting popup (R112, R114) and the coins tab of
the provider (R116)."""

import threading
import time
from unittest.mock import patch

import requests

from odoo.tests import tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME

from odoo.addons.payment_btcpay_coins.tests.common import sign

from ..controllers.main import PosOnlinePaymentBTCPay
from .common import LANG_COOKIE, PosBTCPayCommon

LN_PAID = "0.00010000"


class PosBTCPayTourCommon(PosBTCPayCommon):
    def _post_webhook_from_btcpay(self, event, invoice_id, delivery):
        """BTCPay's side: a signed webhook, sent like the browser's requests,
        with the test cursor cookie (the test lock belongs to the test's
        thread)."""
        body = self.webhook_body(event, invoice_id, delivery)
        requests.post(
            f"{self.base_url()}/payment/btcpay/webhook",
            data=body,
            headers={"Content-Type": "application/json", "BTCPay-Sig": sign(body)},
            cookies={TEST_CURSOR_COOKIE_NAME: self.http_request_key},
            timeout=30,
        )


@tagged("post_install", "-at_install")
class TestPhoneTour(PosBTCPayTourCommon):
    """The customer's phone, on a phone-sized screen."""

    browser_size = "375x667"
    touch_enabled = True

    def _btcpay_side(self, stop, waiting_shown):
        """Once the BTCPay invoice exists, the customer pays it with Lightning
        and BTCPay says it is processing; once the phone shows the waiting
        page, BTCPay settles it."""
        while not stop.is_set():
            invoice = self.fake.invoices.get("INV1")
            if invoice:
                break
            time.sleep(0.5)
        else:
            return
        self.fake.paid["INV1"] = {"BTC-LN": LN_PAID}
        invoice.update(
            status="Processing", additionalStatus="None", paidAmount=invoice["amount"]
        )
        self._post_webhook_from_btcpay("InvoiceProcessing", "INV1", "D1")
        while not stop.is_set():
            if waiting_shown.wait(0.5):
                break
        else:
            return
        invoice.update(status="Settled")
        self._post_webhook_from_btcpay("InvoiceSettled", "INV1", "D2")

    def test_phone_pays_with_lightning(self):
        """R110, R117: the phone offers the counter coins with their lines.
        R111: while the network confirms, it shows the waiting page, which
        reloads itself until the payment is confirmed; then Community's
        success page."""
        self.fake.checkout_link_base = f"{self.base_url()}/payment/btcpay/return?i="
        self._set_snapshot(["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"], None)
        waiting_shown = threading.Event()
        render = PosOnlinePaymentBTCPay._render_btcpay_waiting

        def _render_btcpay_waiting(controller, *args, **kwargs):
            waiting_shown.set()
            return render(controller, *args, **kwargs)

        stop = threading.Event()
        btcpay = threading.Thread(target=self._btcpay_side, args=(stop, waiting_shown))
        btcpay.start()
        try:
            with patch.object(
                PosOnlinePaymentBTCPay, "_render_btcpay_waiting", _render_btcpay_waiting
            ):
                self.start_tour(
                    self.pay_url(self.po1),
                    "pos_online_payment_btcpay_phone",
                    login=None,
                    cookies=LANG_COOKIE,
                    timeout=180,
                )
        finally:
            stop.set()
            btcpay.join(timeout=60)
        self.env.invalidate_all()
        tx = self.env["payment.transaction"].search(
            [("pos_order_id", "=", self.po1.id)]
        )
        self.assertEqual(tx.payment_method_id, self.coin_ln)
        self.assertEqual(tx.state, "done")
        self.assertEqual(self.po1.state, "paid")

    def test_phone_payment_without_an_open_order(self):
        """R115, as decided on issue #290: the session of PO1 closed before the
        payment settled. The phone says that the payment arrived and to speak
        to the staff, and shows nothing of a finished purchase."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.pos_session.sudo().state = "closed"
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "done")
        self.start_tour(
            self.confirmation_url(self.po1, tx),
            "pos_online_payment_btcpay_phone_orphan",
            login=None,
            cookies=LANG_COOKIE,
            timeout=180,
        )
        self.env.invalidate_all()
        self.assertFalse(self.po1.payment_ids)
        self.assertEqual(self.reviews(tx).kind, "orphan")


@tagged("post_install", "-at_install")
class TestTillTour(PosBTCPayTourCommon):
    """The cashier's register."""

    def _till_tour(self, tour):
        self.start_tour(f"/pos/ui/{self.caja1.id}", tour, login="cajero", timeout=180)

    def test_till_while_the_network_confirms(self):
        """R112: the customer paid PO1 with Lightning and the network is
        confirming: the till's popup says so, and goes on waiting."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "pending")
        self._till_tour("pos_online_payment_btcpay_till_pending")
        self.assertEqual(self.po1.state, "draft")

    def test_till_after_the_window_ends(self):
        """R114: the BTCPay invoice of PO1 expired unpaid: the till's popup
        says that the crypto payment expired without money."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.expire(tx)
        self.assertEqual(tx.state, "cancel")
        self._till_tour("pos_online_payment_btcpay_till_expired")
        self.assertEqual(self.po1.state, "draft")


@tagged("post_install", "-at_install")
class TestCoinsTabTour(PosBTCPayTourCommon):
    def test_coins_tab_warns(self):
        """R116: Monero at the counter; the coins tab of the provider form
        warns that it is not fit for the counter."""
        self.availability(self.coin_xmr).place_ids += self.place["pos"]
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.b1.id}",
            "pos_online_payment_btcpay_coins_tab",
            login=self.admin.login,
        )
