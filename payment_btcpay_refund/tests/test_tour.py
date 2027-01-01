# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance test 103 (R82): the customer gives the refund address in a real
browser, on a desktop and on a phone-sized screen."""

from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import LOGGERS, MONERO_ADDRESS, BTCPayRefundCommon


@tagged("post_install", "-at_install")
class TestTour(BTCPayRefundCommon):
    def _run(self, login):
        tx2 = self.t2()
        self.refund(tx2)
        task = self.tasks(tx2)
        self.start_tour(
            task.get_portal_url(), "payment_btcpay_refund_address", login=login
        )
        self.env.invalidate_all()
        self.assertEqual(task.state, "ready")
        self.assertEqual(task.address, MONERO_ADDRESS)

    @mute_logger(*LOGGERS)
    def test_103_address_tour(self):
        """Test 103 (R82): as P1, with the link of test 54."""
        self._run("u1")

    @mute_logger(*LOGGERS)
    def test_103_address_tour_phone(self):
        """Test 103 (R82) on a phone-sized screen, as a visitor with the link."""
        self.browser_size = "375x667"
        self.touch_enabled = True
        self._run(None)

    @mute_logger(*LOGGERS)
    def test_close_refund_by_hand_tour(self):
        """Issue #288 (question 3): a billing administrator closes by hand a
        review whose claim link nobody used: writes a note, clicks «Cerrar a
        mano», reads the warning that the link may still pay, and confirms."""
        # BTCPay's webhooks come in as the public user, who created the
        # review's activity and messages; in a database of one company it
        # belongs to that company, as staff do. (The tests' C1 is a company of
        # its own.)
        self.env.ref("base.public_user").sudo().company_ids += self.c1
        _tx, review = self.underpaid()
        review.with_user(self.acc).action_btcpay_refund()
        self.assertEqual(review.state, "refunding")
        self.start_tour(
            f"/odoo/action-payment_btcpay_coins.action_payment_btcpay_review/{review.id}",
            "payment_btcpay_refund_close_by_hand",
            login=self.acc.login,
        )
        self.env.invalidate_all()
        self.assertEqual(review.state, "closed")
        self.assertEqual(review.decided_by_id, self.acc)
        self.assertEqual(review.note, "El cliente no reclamó el enlace")
