# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #254: a partial, late or hand-marked payment never confirms a sale
order by itself (specs/payment_btcpay_coins.md R34, R35, R37, R50; the
invoice side is acceptance tests 25, 27, 29 and 32 of `payment_btcpay_coins`).
The order's page belongs to M4; here the transaction is created for the
order directly and paid through the checkout and the webhook."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW, BTCPayCoinsHttpCommon

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestOrders(BTCPayCoinsHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The test user sells; confirming an order also needs manufacturing
        # rights when a module with bills of materials is installed.
        groups = cls.env.ref("sales_team.group_sale_manager")
        if "mrp.bom" in cls.env:
            groups |= cls.env.ref("mrp.group_mrp_user")
        cls.env.user.group_ids |= groups
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.p1.id,
                "company_id": cls.c1.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 1,
                            "price_unit": 2000.0,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )

    def setUp(self):
        super().setUp()
        self.assertEqual(self.order.amount_total, 2000.0)
        self.tx = self.env["payment.transaction"].create(
            {
                "provider_id": self.b1.id,
                "payment_method_id": self.coin_btc.id,
                "amount": self.order.amount_total,
                "currency_id": self.dop.id,
                "partner_id": self.p1.id,
                "reference": self.order.name,
                "operation": "online_redirect",
                "sale_order_ids": [Command.set(self.order.ids)],
            }
        )
        self.assertEqual(self.tx.btcpay_place_id.code, "quotation")
        self.authenticate(None, None)
        response = self.checkout(self.tx._get_processing_values())
        self.assertEqual(response.status_code, 303, response.text[:500])
        self.env.invalidate_all()
        self.assertEqual(self.tx.btcpay_invoiceId, "INV1")

    def post_process(self):
        self.tx.filtered(lambda t: not t.is_post_processed)._post_process()
        self.env.invalidate_all()

    def assertOrderNotConfirmed(self):
        self.post_process()
        self.assertIn(self.order.state, ("draft", "sent"))
        self.assertFalse(self.order.invoice_ids)
        self.assertNotEqual(self.tx.state, "done")

    @mute_logger(*_LOGGERS)
    def test_order_partial(self):
        """R34: an incomplete payment leaves the order unconfirmed and opens
        a review."""
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0002"}
        self.fake.set_invoice(
            "INV1",
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount="1180.00",
        )
        self.W("InvoiceExpired", "INV1")
        self.assertEqual(self.tx.state, "cancel")
        self.assertEqual(self.reviews(self.tx).kind, "underpaid")
        self.assertOrderNotConfirmed()

    @mute_logger(*_LOGGERS)
    def test_order_partial_settled(self):
        """R50: BTCPay settles with less than the order's amount; the order
        is not confirmed."""
        self.settle(self.tx, paidAmount="1900.00")
        self.assertEqual(self.reviews(self.tx).kind, "underpaid")
        self.assertOrderNotConfirmed()

    @mute_logger(*_LOGGERS)
    def test_order_late(self):
        """R35: a late payment leaves the order unconfirmed and opens a
        review."""
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.00033899"}
        self.fake.set_invoice(
            "INV1", status="Expired", additionalStatus="PaidLate", paidAmount="2000.00"
        )
        self.W("InvoicePaymentSettled", "INV1")
        self.assertEqual(self.tx.state, "cancel")
        self.assertEqual(self.reviews(self.tx).kind, "late")
        self.assertOrderNotConfirmed()

    @mute_logger(*_LOGGERS)
    def test_order_marked(self):
        """R37: a settlement marked by hand in BTCPay leaves the order
        unconfirmed until it is accepted."""
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="Marked", paidAmount="0.00"
        )
        self.W("InvoiceSettled", "INV1")
        self.assertEqual(self.tx.state, "pending")
        review = self.reviews(self.tx)
        self.assertEqual(review.kind, "marked")
        self.assertOrderNotConfirmed()
        review.with_user(self.acc).action_accept()
        self.assertEqual(self.tx.state, "done")
        self.post_process()
        self.assertEqual(self.order.state, "sale")
