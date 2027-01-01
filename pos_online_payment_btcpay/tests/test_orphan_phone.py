# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""The customer's phone when a payment arrives for an order that cannot take
it (R115, as decided on issue #290): the order is gone, cancelled, already
paid or in a closed session. The phone says that the payment arrived and to
speak to the staff; it must not look like a finished purchase, because the
cashier has no paid order."""

from urllib.parse import urlencode

from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import PAGE_TIMEOUT, PosBTCPayCommon

LN_PAID = "0.00010000"  # DOP 590.00 at BTC_DOP 5,900,000.00
ORPHAN_TITLE = "Pago recibido: hable con el personal"
ORPHAN_TEXT = (
    "Recibimos su pago, pero este pedido ya no puede recibirlo. Hable con el "
    "personal: aplicarán el pago a su compra o le devolverán el dinero."
)
CONFIRMED = "Pago confirmado. ¡Gracias!"
WAITING = "Pago recibido. Esperando la confirmación de la red…"
REFRESH = '<meta http-equiv="refresh" content="5"'

_LOGGERS = (
    "odoo.addons.payment.models.payment_transaction",
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.http",
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestOrphanPhone(PosBTCPayCommon):
    def assert_orphan_page(self, page):
        self.assertIn(ORPHAN_TITLE, page)
        self.assertIn(ORPHAN_TEXT, page)
        self.assertIn("o_btcpay_pos_orphan", page)
        # Nothing of a finished purchase, nor of a payment still waiting.
        self.assertNotIn(CONFIRMED, page)
        self.assertNotIn("o_payment_status_alert", page)
        self.assertNotIn(WAITING, page)
        self.assertNotIn(REFRESH, page)

    def confirmation_url_for(self, order_id, token, tx, exit_route=None):
        params = {"access_token": token, "tx_id": tx.id}
        if exit_route:
            params["exit_route"] = exit_route
        return f"/pos/pay/confirmation/{order_id}?{urlencode(params)}"

    @mute_logger(*_LOGGERS)
    def test_session_closed(self):
        """The session of PO1 closed, then the payment settled: the phone
        says to speak to the staff; no payment is added to PO1 and one
        `orphan` review exists, however often the page is opened."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.pos_session.sudo().state = "closed"
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "done")
        url = self.confirmation_url(self.po1, tx)
        self.assert_orphan_page(self.open_phone(url).text)
        self.assert_orphan_page(self.open_phone(url).text)
        self.env.invalidate_all()
        self.assertFalse(self.po1.payment_ids)
        self.assertEqual(self.reviews(tx).kind, "orphan")

    @mute_logger(*_LOGGERS)
    def test_session_closed_with_exit_route(self):
        """With an exit route (the self-order app), the phone is not sent
        back as after a finished purchase: it shows the page, with a way
        back."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.pos_session.sudo().state = "closed"
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        url = self.confirmation_url(self.po1, tx, exit_route="/pos-self/salida")
        response = self.open_phone(url)
        # The phone stays on the confirmation page (with a website, in its
        # language's path), instead of being sent to the exit route.
        self.assertIn("/pos/pay/confirmation/", response.url)
        self.assertNotIn("/pos-self/salida", response.url.split("?")[0])
        self.assert_orphan_page(response.text)
        # The way back (with a website, links carry the page's language).
        self.assertRegex(response.text, r'href="(/[A-Za-z_@-]+)?/pos-self/salida"')

    @mute_logger(*_LOGGERS)
    def test_order_cancelled(self):
        """PO1 was cancelled at the till, then the payment settled."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.po1.action_pos_order_cancel()
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assert_orphan_page(
            self.open_phone(self.confirmation_url(self.po1, tx)).text
        )
        self.assertEqual(self.reviews(tx).kind, "orphan")

    @mute_logger(*_LOGGERS)
    def test_order_deleted(self):
        """PO1 was deleted, then the payment settled: the phone's link still
        opens the page (the transaction kept the link it was given), and a
        wrong token does not."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        order_id, token = self.po1.id, self.po1.access_token
        self.po1.sudo().unlink()
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        page = self.open_phone(self.confirmation_url_for(order_id, token, tx)).text
        self.assert_orphan_page(page)
        self.assertEqual(self.reviews(tx).kind, "orphan")
        wrong = self.url_open(
            self.confirmation_url_for(order_id, "x" + token[1:], tx),
            timeout=PAGE_TIMEOUT,
        )
        self.assertNotIn(ORPHAN_TITLE, wrong.text)
        self.assertNotIn(tx.reference, wrong.text)

    @mute_logger(*_LOGGERS)
    def test_order_paid_in_cash_while_confirming(self):
        """PO1 was paid in cash while the network confirmed the crypto
        payment: the phone says to speak to the staff, before and after the
        payment is confirmed."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.po1.add_payment(
            {
                "amount": 590.0,
                "payment_method_id": self.cash_method.id,
                "pos_order_id": self.po1.id,
            }
        )
        self.po1._process_saved_order(False)
        url = self.confirmation_url(self.po1, tx)
        self.assert_orphan_page(self.open_phone(url).text)
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assert_orphan_page(self.open_phone(url).text)
        self.env.invalidate_all()
        self.assertEqual(self.po1.payment_ids.payment_method_id, self.cash_method)
        self.assertEqual(self.reviews(tx).kind, "orphan")

    @mute_logger(*_LOGGERS)
    def test_open_order_is_a_finished_purchase(self):
        """With the session open and the order unpaid, the phone shows
        Community's success page, as before."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertIn(CONFIRMED, page)
        self.assertNotIn(ORPHAN_TITLE, page)
        self.env.invalidate_all()
        self.assertEqual(self.po1.state, "paid")
        # Opened again once the order is paid: still the success page.
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertIn(CONFIRMED, page)
        self.assertNotIn(ORPHAN_TITLE, page)

    @mute_logger(*_LOGGERS)
    def test_other_states_unchanged(self):
        """A payment that never arrived (the invoice expired unpaid) on a
        closed session keeps Community's answer: no page about speaking to
        the staff."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.pos_session.sudo().state = "closed"
        self.expire(tx)
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertNotIn(ORPHAN_TITLE, page)
