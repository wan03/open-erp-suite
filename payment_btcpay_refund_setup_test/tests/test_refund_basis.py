# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""With payment_btcpay_setup installed, the refund basis chosen among the legal
and tax choices (R73) and the refunds of payment_btcpay_refund (R80, R84, R85)
agree, as answered on issue #288 (question 4)."""

from types import SimpleNamespace
from unittest.mock import patch

import requests
from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW
from odoo.addons.payment_btcpay_refund.tests.common import (
    LOGGERS,
    BTCPayRefundCommon,
    RefundFakeBTCPay,
)
from odoo.addons.payment_btcpay_setup.tests.common import SetupFake, SetupMixin


class SetupRefundFake(SetupFake, RefundFakeBTCPay):
    """The fake BTCPay of both modules: the connection test's answers and
    the refunds."""


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestRefundBasis(SetupMixin, BTCPayRefundCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = SetupRefundFake()
        cls.startClassPatcher(
            patch(
                "odoo.addons.payment_btcpayserver.models.libs.greenfield_client"
                ".requests",
                SimpleNamespace(
                    request=cls.fake.request, exceptions=requests.exceptions
                ),
            )
        )

    def assert_agree(self, basis, variant):
        self.assertEqual(self.b1.btcpay_refund_basis, basis)
        self.assertEqual(self.b1.btcpay_refund_variant, variant)

    @mute_logger(*LOGGERS)
    def test_document_amount(self):
        """R73, R80, R84: basis «El monto del documento…»: BTCPay is asked for
        the Fiat variant, and a refund by hand has the same basis, its
        suggested amount at the day's rate (R85)."""
        self.with_choices(refund="document_amount")
        self.assert_agree("document_amount", "Fiat")
        tx1 = self.t1()
        self.fake.calls = []
        self.refund(tx1)
        (call,) = self.fake.refund_calls()
        self.assertEqual(call["json"]["refundVariant"], "Fiat")
        tx2 = self.t2()
        self.refund(tx2)
        task = self.tasks(tx2)
        self.assertEqual(task.basis, "document_amount")
        self.assertEqual(task.basis, self.b1.btcpay_refund_basis)
        self.assertAlmostEqual(task.suggested_crypto_amount, 0.1, places=12)

    @mute_logger(*LOGGERS)
    def test_crypto_amount(self):
        """R73, R80, R84: basis «La misma cantidad de cripto…»: BTCPay is asked
        for the RateThen variant, and a refund by hand has the same basis, its
        suggested amount the share of the crypto paid (R85)."""
        self.with_choices(refund="crypto_amount")
        self.assert_agree("crypto_amount", "RateThen")
        tx1 = self.t1()
        self.fake.calls = []
        self.refund(tx1)
        (call,) = self.fake.refund_calls()
        self.assertEqual(call["json"]["refundVariant"], "RateThen")
        tx2 = self.t2()
        self.refund(tx2, amount=590.0)
        task = self.tasks(tx2)
        self.assertEqual(task.basis, "crypto_amount")
        self.assertEqual(task.basis, self.b1.btcpay_refund_basis)
        self.assertAlmostEqual(task.suggested_crypto_amount, 0.05, places=12)

    @mute_logger(*LOGGERS)
    def test_new_choice(self):
        """R73, R76: a new choice changes the basis of the refunds that follow;
        a task already created keeps the basis it was made with."""
        self.with_choices(refund="document_amount")
        tx2 = self.t2()
        self.refund(tx2, amount=590.0)
        first = self.tasks(tx2)
        self.choose("refund_basis", "crypto_amount")
        self.b1.invalidate_recordset()
        self.assert_agree("crypto_amount", "RateThen")
        first.with_user(self.acc).note = "Nueva decisión"
        first.with_user(self.acc).action_cancel()
        self.refund(tx2, amount=590.0)
        second = self.tasks(tx2) - first
        self.assertEqual(first.basis, "document_amount")
        self.assertEqual(second.basis, "crypto_amount")
