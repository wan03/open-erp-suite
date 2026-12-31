# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance tests 74 to 78 of specs/payment_btcpay_coins.md (section 15.9,
module M4): online quotations and down payments paid with BTCPay coins, on
real sale orders, through the portal routes, the checkout and the signed
webhook of the fake BTCPay."""

from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import (
    CONFIRMING_NOTICE,
    CONFIRMING_REFUSAL,
    LOGGERS,
    SaleBTCPayCommon,
)

# A 1x1 PNG, the smallest signature the portal accepts.
SIGNATURE = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQ"
    "AAAABJRU5ErkJggg=="
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestQuotation(SaleBTCPayCommon):
    def orders_txs(self, order):
        return self.env["payment.transaction"].search(
            [("sale_order_ids", "in", order.ids)]
        )

    @mute_logger(*LOGGERS)
    def test_74_quotation_place(self):
        """Test 74 (R101, R14): S1's portal form offers the coins of place
        `quotation`, for the amount the form asks for (R6); a transaction
        for S1 is placed `quotation`."""
        self.remove_place(self.coin_xmr, "quotation")
        self.assertEqual(
            self.order_coins(self.s1), self.coin_btc | self.coin_ln | self.coin_tron
        )
        # Monero is still offered on invoices: the place is the order's.
        self.assertIn(self.coin_xmr, self.offered_coins(self.f1))
        # R6: S1 asks DOP 5,900.00.
        self.availability(self.coin_btc).minimum_amount = 6000.0
        self.assertNotIn(self.coin_btc, self.order_coins(self.s1))
        self.availability(self.coin_btc).minimum_amount = 5900.0
        self.assertIn(self.coin_btc, self.order_coins(self.s1))
        tx = self.tx_of(self.create_order_tx(self.s1, self.coin_ln))
        self.assertEqual(tx.sale_order_ids, self.s1)
        self.assertEqual(tx.btcpay_place_id.code, "quotation")

    @mute_logger(*LOGGERS)
    def test_75_no_second_payment_while_confirming(self):
        """Test 75 (R102): a draft crypto payment does not block; a pending
        one hides the pay button, says why, and the order's transaction route
        refuses a new payment."""
        tx = self.pay_order(self.s1, self.coin_btc)
        self.assertEqual(tx.state, "draft")
        self.assertTrue(self.s1._has_to_be_paid())
        page = self.order_page(self.s1).text
        self.assertNotIn(CONFIRMING_NOTICE, page)
        self.assertIn('id="o_sale_portal_paynow"', page)
        self.assertIn('id="o_payment_form"', page)
        # The customer may still change the way of paying.
        other = self.tx_of(self.create_order_tx(self.s1, self.coin_ln))
        self.assertEqual(other.state, "draft")

        self.processing(tx)
        self.assertEqual(tx.state, "pending")
        self.assertFalse(self.s1._has_to_be_paid())
        page = self.order_page(self.s1).text
        self.assertIn(CONFIRMING_NOTICE, page)
        self.assertNotIn('id="o_sale_portal_paynow"', page)
        self.assertNotIn('id="o_payment_form"', page)
        # Nor does a payment link's amount bring the form back.
        page = self.order_page(self.s1, payment_amount="5900.0").text
        self.assertNotIn('id="o_payment_form"', page)
        self.assertIn(CONFIRMING_NOTICE, page)

        before = self.orders_txs(self.s1)
        answer = self.create_order_tx(self.s1, self.coin_ln, raw=True)
        self.assertIn(CONFIRMING_REFUSAL, answer["error"]["data"]["message"])
        self.assertEqual(self.orders_txs(self.s1), before)
        # Another provider is refused too: the order is not paid twice.
        self.assertEqual(len(before), 2)

    @mute_logger(*LOGGERS)
    def test_75_signing_does_not_confirm(self):
        """R102, R48: signing a quotation while its crypto payment confirms
        does not confirm it, although the order is not "to be paid" then."""
        self.s1.require_signature = True
        tx = self.pay_order(self.s1, self.coin_btc)
        self.processing(tx)
        self.assertEqual(tx.state, "pending")
        self.authenticate("u1", "u1u1u1u1")
        answer = self.make_jsonrpc_request(
            self._build_url(f"/my/orders/{self.s1.id}/accept"),
            {
                "access_token": self.s1._portal_ensure_token(),
                "name": "Ana Pérez",
                "signature": SIGNATURE,
            },
        )
        self.assertTrue(answer.get("force_refresh"), answer)
        self.env.invalidate_all()
        self.assertTrue(self.s1.signature)
        self.assertEqual(self.s1.state, "sent")

    @mute_logger(*LOGGERS)
    def test_76_cancelled_while_confirming(self):
        """Test 76 (R103, R58): cancelling S1 while its payment confirms
        leaves a note in its chatter; when BTCPay then settles, the payment is
        done and booked, and a review «Documento cerrado o ya pagado» tells
        the staff."""
        tx = self.pay_order(self.s1, self.coin_btc)
        self.processing(tx, paid="0.00100000")
        self.assertEqual(tx.state, "pending")
        self.s1.action_cancel()
        self.assertEqual(self.s1.state, "cancel")
        expected = (
            f"Este pedido tiene un pago en cripto en confirmación ({tx.reference}). "
            "Si se confirma, se creará una revisión para devolverlo o aplicarlo."
        )
        notes = self.s1.message_ids.filtered(lambda m: expected in str(m.body))
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes.subtype_id, self.env.ref("mail.mt_note"))

        self.settle(tx, paid="0.00100000")
        self.assertEqual(tx.state, "done")
        self.assertEqual(self.reviews(tx).mapped("kind"), ["document_closed"])
        self.post_process(tx)
        self.assertEqual(self.s1.state, "cancel")
        self.assertTrue(tx.payment_id)
        self.assertEqual(tx.payment_id.amount, 5900.0)
        # Booked: posted, and paid or waiting for the bank statement.
        self.assertIn(tx.payment_id.state, ("in_process", "paid"))

    def test_76_cancel_without_crypto_payment(self):
        """R103: no note when no crypto payment is being confirmed."""
        order = self._create_order()
        order.action_cancel()
        self.assertFalse(
            order.message_ids.filtered(lambda m: "cripto" in str(m.body)),
        )

    @mute_logger(*LOGGERS)
    def test_77_down_payment(self):
        """Test 77 (R104): with a down payment of 30 %, the portal asks DOP
        1,770.00 and offers the coins allowed for that amount (R6); that
        payment settles and confirms S1, without any review."""
        self.s1.prepayment_percent = 0.3
        self.assertEqual(self.order_form_amount(self.s1), 1770.0)
        self.availability(self.coin_btc).maximum_amount = 2000.0
        self.assertIn(self.coin_btc, self.order_coins(self.s1))
        self.assertNotIn(
            self.coin_btc, self.order_coins(self.s1, amount_selection="full_amount")
        )
        tx = self.pay_order(self.s1, self.coin_btc, amount=1770.0)
        self.assertEqual(self.fake.invoices[tx.btcpay_invoiceId]["amount"], "1770.00")
        self.settle(tx, paid="0.00030000")
        self.assertEqual(tx.state, "done")
        self.post_process(tx)
        self.assertEqual(self.s1.state, "sale")
        self.assertFalse(self.reviews(tx))

    @mute_logger(*LOGGERS)
    def test_78_incomplete_payment_credited(self):
        """Test 78 (R34, R48, R52): an incomplete payment of S1 does not
        confirm it; crediting what was received books DOP 2,950.00 and the
        portal asks for the rest."""
        tx = self.pay_order(self.s1, self.coin_btc)
        self.expire_partly_paid(tx, "2950.00", "0.00050000")
        self.assertEqual(tx.state, "cancel")
        self.assertEqual(self.s1.state, "sent")
        review = self.reviews(tx)
        self.assertEqual(review.kind, "underpaid")
        review.with_user(self.acc).action_credit()
        credited = review.credited_transaction_id
        self.assertEqual(credited.reference, f"{tx.reference}-C1")
        self.assertEqual(credited.amount, 2950.0)
        self.assertEqual(credited.state, "done")
        self.assertEqual(credited.sale_order_ids, self.s1)
        self.post_process(credited)
        self.assertEqual(self.s1.state, "sent")
        self.assertEqual(self.s1.amount_paid, 2950.0)
        self.assertTrue(self.s1._has_to_be_paid())
        self.assertEqual(self.order_form_amount(self.s1), 2950.0)

    @mute_logger(*LOGGERS)
    def test_order_changed_while_confirming(self):
        """R48, R104: the salesperson adds a line to S1 while its payment
        confirms; the settled payment no longer reaches the new total, so
        S1 is not confirmed and the portal asks for the difference."""
        tx = self.pay_order(self.s1, self.coin_btc)
        self.processing(tx, paid="0.00100000")
        self.s1.order_line = [
            Command.create(
                {
                    "product_id": self.product.id,
                    "product_uom_qty": 1,
                    "price_unit": 1000.0,
                    "tax_ids": [Command.set(self.itbis.ids)],
                }
            )
        ]
        self.assertEqual(self.s1.amount_total, 7080.0)
        self.settle(tx, paid="0.00100000")
        self.assertEqual(tx.state, "done")
        self.post_process(tx)
        self.assertEqual(self.s1.state, "sent")
        self.assertEqual(self.s1.amount_paid, 5900.0)
        self.assertFalse(self.reviews(tx))
        self.assertTrue(self.s1._has_to_be_paid())
        self.assertEqual(self.order_form_amount(self.s1), 1180.0)

    @mute_logger(*LOGGERS)
    def test_order_cannot_be_confirmed(self):
        """R58: the payment settles but the order refuses to be confirmed (as
        an event with no seat left does): the payment is still booked, the
        order stays a quotation, and a review «Documento cerrado o ya pagado»
        gives the reason."""
        tx = self.pay_order(self.s1, self.coin_btc)
        self.processing(tx, paid="0.00100000")
        self.settle(tx, paid="0.00100000")
        self.assertEqual(tx.state, "done")
        self.assertFalse(self.reviews(tx))
        spanish = self.env["sale.order"].with_context(lang="es_DO").env
        refusal = UserError(spanish._("No seat is left for this event."))

        def refuse(orders, *args, **kwargs):
            # Other modules call it on empty recordsets, where nothing happens.
            if orders:
                raise refusal

        with patch.object(
            type(self.env["sale.order"]),
            "_action_confirm",
            side_effect=refuse,
            autospec=True,
        ):
            self.post_process(tx)
        self.assertTrue(tx.is_post_processed)
        self.assertEqual(self.s1.state, "sent")
        self.assertEqual(tx.payment_id.amount, 5900.0)
        review = self.reviews(tx)
        self.assertEqual(review.kind, "document_closed")
        self.assertIn(
            "No se pudo confirmar el pedido: No queda ninguna plaza para este evento.",
            str(review.message_ids.mapped("body")),
        )
