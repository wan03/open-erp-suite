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
