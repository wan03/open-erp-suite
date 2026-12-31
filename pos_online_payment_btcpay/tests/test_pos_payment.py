# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Point of sale online payments with BTCPay coins: acceptance tests 80-82 and
84 of the spec (section 15.10; R110-R115, R117, R119)."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import PosBTCPayCommon

WAITING = "Pago recibido. Esperando la confirmación de la red…"
REFRESH = '<meta http-equiv="refresh" content="5"'
TILL_PENDING = "El cliente pagó en Bitcoin Lightning; esperando confirmación de la red."
TILL_EXPIRED = "El pago en cripto venció sin recibir dinero."
CANCELLED = (
    "El tiempo para pagar terminó y no recibimos ningún pago. Puede intentarlo de "
    "nuevo."
)
CONFIRMED = "Pago confirmado. ¡Gracias!"
ORPHAN = "Pago sin pedido abierto en el punto de venta"
LN_PAID = "0.00010000"  # DOP 590.00 at BTC_DOP 5,900,000.00

_LOGGERS = (
    "odoo.addons.payment.models.payment_transaction",
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPosPayment(PosBTCPayCommon):
    # === Test 80: places, coins and texts of the pay page === #

    def test_80_pos_page_offers_counter_coins(self):
        """Test 80 (R110, R117): `/pos/pay/<PO1>` offers Bitcoin Lightning and
        USDT (Tron), not Bitcoin and not Monero, each with its line of R10."""
        response = self.open_phone(self.pay_url(self.po1))
        context = self._get_payment_context(response)
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertEqual(offered, self.coin_ln | self.coin_tron)
        self.assertIn(
            "Pago instantáneo con una billetera Lightning. El tipo de cambio se "
            "mantiene 15 minutos.",
            response.text,
        )
        self.assertIn("USDT en la red Tron. Envíe solo desde esa red.", response.text)
        self.assertNotIn("Se confirma en la red de Bitcoin", response.text)

    def test_80_place_of_the_transaction(self):
        """Test 80 (R110, R16): the transaction of a POS order is placed
        `pos`, and the BTCPay invoice offers only the chosen coin."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.assertEqual(tx.pos_order_id, self.po1)
        self.assertEqual(tx.btcpay_place_id.code, "pos")
        body = self.fake.calls_to("POST", "/invoices")[0]["json"]
        self.assertEqual(body["checkout"]["paymentMethods"], ["BTC-LN"])
        self.assertEqual(body["amount"], "590.00")
        self.assertEqual(body["currency"], "DOP")

    def test_80_place_follows_the_coin_places(self):
        """R110, R11: a coin that gets place `pos` is offered at the counter;
        one that loses it is not."""
        self.availability(self.coin_xmr).place_ids += self.place["pos"]
        self.remove_place(self.coin_tron, "pos")
        context = self.pos_payment_context(self.po1)
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertEqual(offered, self.coin_ln | self.coin_xmr)

    def test_80_no_slow_coin_transaction(self):
        """R110, R17: a Bitcoin transaction cannot be created for a POS order
        while Bitcoin is not offered at the counter."""
        with mute_logger("odoo.http", *_LOGGERS):
            answer = self._jsonrpc_raw(
                self._build_url(f"/pos/pay/transaction/{self.po1.id}"),
                {
                    "amount": 590.0,
                    "access_token": self.po1.access_token,
                    "landing_route": "/",
                    "provider_id": self.b1.id,
                    "payment_method_id": self.coin_btc.id,
                    "token_id": None,
                    "flow": "redirect",
                    "tokenization_requested": False,
                },
            )
        self.assertIn("error", answer)
        self.assertFalse(
            self.env["payment.transaction"].search(
                [("pos_order_id", "=", self.po1.id)]
            )
        )

    def test_80_other_provider_unchanged(self):
        """Test 80 (R119, R20): a second provider of code `none` linked to the
        POS method is offered as before, whatever the coin places are."""
        card = self.env.ref("payment.payment_method_card")
        other = self.env["payment.provider"].create(
            {
                "name": "Otro",
                "code": "none",
                "state": "test",
                "is_published": True,
                "company_id": self.c1.id,
                "journal_id": self.banco.id,
                "payment_method_ids": [Command.set(card.ids)],
            }
        )
        card.active = True
        self.online_method.online_payment_provider_ids = [Command.link(other.id)]
        for coin in self.coin_btc | self.coin_ln | self.coin_tron | self.coin_xmr:
            self.remove_place(coin, "pos")
        response = self.open_phone(self.pay_url(self.po1))
        self.assertIn(f'data-provider-id="{other.id}"', response.text)
        self.assertNotIn(f'data-provider-id="{self.b1.id}"', response.text)
        context = self._get_payment_context(response)
        self.assertIn(card.id, context["payment_method_ids"])

    # === Test 81: the customer's phone === #

    def test_81_phone_waits_while_the_network_confirms(self):
        """Test 81 (R111): with PO1's transaction pending, the confirmation page
        says that the payment was received and reloads every 5 seconds; once
        done, it is Community's success page and PO1 is paid."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "pending")
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertIn(WAITING, page)
        self.assertIn(REFRESH, page)
        self.assertNotIn("Try again", page)
        self.assertFalse(self.po1.payment_ids)

        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "done")
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertNotIn(WAITING, page)
        self.assertNotIn(REFRESH, page)
        self.assertIn(CONFIRMED, page)
        self.env.invalidate_all()
        self.assertEqual(self.po1.state, "paid")
        self.assertEqual(self.po1.payment_ids.payment_method_id, self.online_method)

    def test_81_phone_after_the_window_ends(self):
        """Test 81 (R114, R41): when the BTCPay invoice expires unpaid, the
        phone shows the cancel text of R41, without reloading."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.expire(tx)
        self.assertEqual(tx.state, "cancel")
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertIn(CANCELLED, page)
        self.assertNotIn(REFRESH, page)

    def test_81_phone_when_not_confirmed(self):
        """R111, R41: a payment that BTCPay marks invalid ends the waiting page
        with the error text of R41."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.processing(tx, method="BTC-LN", paid=LN_PAID)
        self.fake.set_invoice(tx.btcpay_invoiceId, status="Invalid")
        self.W("InvoiceInvalid", tx.btcpay_invoiceId)
        self.assertEqual(tx.state, "error")
        page = self.open_phone(self.confirmation_url(self.po1, tx)).text
        self.assertIn(
            "El pago no se pudo confirmar. Si envió dinero, le contactaremos.", page
        )
        self.assertNotIn(REFRESH, page)

    def test_81_till_after_the_window_ends(self):
        """Test 81 (R114): the till is notified and its popup reads that the
        crypto payment expired without money."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        with self.capture_bus() as sent:
            self.expire(tx)
        messages = self.bus_messages(sent, self.caja1, "ONLINE_PAYMENTS_NOTIFICATION")
        self.assertEqual(messages, [{"id": self.po1.id, "btcpay_state": "cancel"}])
        self.assertEqual(self.till_data(self.po1)["btcpay_notice"], TILL_EXPIRED)

    def test_81_till_after_an_incomplete_payment(self):
        """R114, R34 (our design for the till): an incomplete payment that
        expired shows the transaction's message, not the 'no money' text, so
        the cashier does not hand over the goods."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.expire(
            tx, additional="PaidPartial", paid="295.00", crypto="0.00005000"
        )
        self.assertEqual(tx.state, "cancel")
        notice = self.till_data(self.po1)["btcpay_notice"]
        self.assertNotEqual(notice, TILL_EXPIRED)
        self.assertIn("Pago incompleto", notice)

    # === Test 82: the till while the payment confirms === #

    def test_82_till_is_told_the_payment_is_pending(self):
        """Test 82 (R112): when the transaction becomes pending, Caja 1 gets
        `ONLINE_PAYMENTS_NOTIFICATION` with the pending flag, and the till's
        data carry the text of its waiting popup."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.assertFalse(self.till_data(self.po1).get("btcpay_notice"))
        with self.capture_bus() as sent:
            self.processing(tx, method="BTC-LN", paid=LN_PAID)
        messages = self.bus_messages(sent, self.caja1, "ONLINE_PAYMENTS_NOTIFICATION")
        self.assertEqual(messages, [{"id": self.po1.id, "btcpay_state": "pending"}])
        data = self.till_data(self.po1)
        self.assertEqual(data["btcpay_notice"], TILL_PENDING)
        self.assertNotIn("paid_order", data)

    def test_82_no_notice_for_another_provider(self):
        """R119: an order without BTCPay transaction gets no notice."""
        self.assertNotIn("btcpay_notice", self.till_data(self.po1))

    # === Test 84: payments without an open order === #

    def test_84_normal_payment_is_added(self):
        """R115: with the session open and the order unpaid, Community adds
        the payment to the order and no review is created."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.post_process(tx)
        self.assertEqual(self.po1.state, "paid")
        self.assertEqual(self.po1.payment_ids.amount, 590.0)
        self.assertFalse(self.reviews(tx))

    def test_84_session_closed(self):
        """Test 84 (R115): the session of PO1 is closed, then the transaction
        settles: no payment is added to PO1 and an `orphan` review exists."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.pos_session.sudo().state = "closed"
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "done")
        self.post_process(tx)
        self.assertFalse(self.po1.payment_ids)
        review = self.reviews(tx)
        self.assertEqual(review.kind, "orphan")
        self.assertIn(ORPHAN, "\n".join(review.message_ids.mapped("body")))
        # The money is booked as Community books it (R58): a customer credit.
        self.assertTrue(tx.payment_id)
        self.assertFalse(tx.payment_id.pos_order_id)
        # The phone's confirmation page adds nothing either, nor a second review.
        self.open_phone(self.confirmation_url(self.po1, tx))
        self.assertFalse(self.po1.payment_ids)
        self.assertEqual(len(self.reviews(tx)), 1)

    def test_84_order_deleted(self):
        """Test 84 (R115, R16): PO1 was deleted, then the transaction settles:
        the transaction keeps its place and gets an `orphan` review."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.po1.sudo().unlink()
        self.assertFalse(tx.pos_order_id)
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.assertEqual(tx.state, "done")
        self.post_process(tx)
        self.assertEqual(tx.btcpay_place_id.code, "pos")
        self.assertEqual(self.reviews(tx).kind, "orphan")

    def test_84_order_cancelled(self):
        """R115: PO1 was cancelled at the till, then the transaction settles."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.po1.action_pos_order_cancel()
        self.assertEqual(self.po1.state, "cancel")
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.post_process(tx)
        self.assertFalse(self.po1.payment_ids)
        self.assertEqual(self.reviews(tx).kind, "orphan")

    def test_84_order_paid_in_cash(self):
        """R115: the customer paid PO1 in cash while the crypto payment was
        confirming; when it settles, it is not added to the order."""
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
        self.assertEqual(self.po1.state, "paid")
        self.settle(tx, method="BTC-LN", paid=LN_PAID)
        self.post_process(tx)
        self.assertEqual(self.po1.payment_ids.payment_method_id, self.cash_method)
        self.assertEqual(self.reviews(tx).kind, "orphan")

    def test_84_credited_review_without_open_order(self):
        """R115, R52: an incomplete payment credited after the session closed
        is not added to the order; the credited transaction gets an `orphan`
        review."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.expire(
            tx, additional="PaidPartial", paid="295.00", crypto="0.00005000"
        )
        underpaid = self.reviews(tx)
        self.assertEqual(underpaid.kind, "underpaid")
        self.pos_session.sudo().state = "closed"
        credited = underpaid._btcpay_credit()
        self.assertEqual(credited.pos_order_id, self.po1)
        self.assertEqual(credited.btcpay_place_id.code, "pos")
        self.post_process(credited)
        self.assertFalse(self.po1.payment_ids)
        self.assertEqual(self.reviews(credited).kind, "orphan")

    def test_84_credited_review_with_open_order(self):
        """R52, R115: with the session still open, what was received is added
        to the order and the rest stays to be paid."""
        tx = self.pos_pay(self.po1, self.coin_ln)
        self.expire(
            tx, additional="PaidPartial", paid="295.00", crypto="0.00005000"
        )
        credited = self.reviews(tx)._btcpay_credit()
        self.post_process(credited)
        self.assertEqual(self.po1.payment_ids.amount, 295.0)
        self.assertEqual(self.po1.state, "draft")
        self.assertFalse(self.reviews(credited))
