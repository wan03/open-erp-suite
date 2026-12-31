# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Customer flows paid with BTCPay Server, through Community's routes: the shop,
an online quotation, an invoice in the portal and a payment link (issue #222,
point 5). BTCPay is the fake server of ``payment_btcpayserver``'s tests; no
test reaches the network. Names and amounts are fictional."""

import json
from urllib.parse import urlsplit

from odoo import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.account_payment.tests.common import AccountPaymentCommon
from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.payment_btcpayserver.tests.common import BTCPayCommon, sign

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpayserver.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
)


@tagged("post_install", "-at_install")
class TestBTCPayFlows(BTCPayCommon, AccountPaymentCommon, PaymentHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.btcpay
        # The back-office user of the accounting tests also sells.
        cls.env.user.group_ids += cls.env.ref("sales_team.group_sale_manager")
        # The administrator chose the bank journal of the provider.
        cls.btcpay.journal_id = cls.company_data["default_journal_bank"]
        cls.btcpay.write({"is_published": True})
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Cliente de Prueba",
                "email": "cliente@example.com",
                "country_id": cls.env.ref("base.do").id,
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
            }
        )
        cls.service = cls.env["product.product"].create(
            {
                "name": "Servicio de prueba",
                "type": "service",
                "list_price": 150.0,
                "taxes_id": [Command.clear()],
                "website_published": True,
            }
        )
        cls.website = cls.env.company.website_id or cls.env["website"].create(
            {"name": "Tienda", "company_id": cls.env.company.id}
        )

    # === helpers === #

    def _order(self, **values):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create(
                        {"product_id": self.service.id, "product_uom_qty": 2}
                    )
                ],
                **values,
            }
        )

    def _context_of(self, url):
        """The payment form of a portal page, as the customer's browser sees
        it."""
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        context = self._get_payment_context(response)
        self.assertIn(self.payment_method_id, context["payment_method_ids"])
        return context

    def _pay(self, transaction_route, amount, access_token, landing_route):
        """Pay with BTCPay as the browser does: create the transaction, submit
        the redirect form to the checkout, let BTCPay settle the invoice and
        notify, then come back to the status page, which post-processes."""
        processing_values = self.make_jsonrpc_request(
            self._build_url(transaction_route),
            {
                "provider_id": self.btcpay.id,
                "payment_method_id": self.payment_method_id,
                "token_id": None,
                "amount": amount,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": landing_route,
                "access_token": access_token,
            },
        )
        form = self._extract_values_from_html_form(
            processing_values["redirect_form_html"]
        )
        response = self.url_open(
            form["action"], data=form["inputs"], method="POST", allow_redirects=False
        )
        self.assertEqual(response.status_code, 303)
        tx = self._get_tx(processing_values["reference"])
        invoice = self.fake.invoices[tx.btcpay_invoiceId]
        self.assertEqual(response.headers["Location"], invoice["checkoutLink"])
        # The customer pays on BTCPay; BTCPay notifies.
        self.fake.set_invoice(invoice["id"], status="Settled")
        body = self._webhook_body(invoice["id"])
        response = self.url_open(
            "/payment/btcpay/webhook",
            data=body,
            headers={"BTCPay-Sig": sign(body, self.btcpay.btcpay_webhook_secret)},
            method="POST",
        )
        self.assertEqual(response.status_code, 200)
        # BTCPay sends the customer back; the status page post-processes.
        response = self.url_open("/payment/btcpay/return")
        self.assertEqual(response.status_code, 200)
        result = self.make_jsonrpc_request(self._build_url("/payment/status/poll"), {})
        self.assertEqual(result["state"], "done")
        self.env.invalidate_all()
        self.assertEqual(tx.state, "done")
        self.assertTrue(tx.is_post_processed)
        return tx

    # === flows === #

    @mute_logger(*_LOGGERS)
    def test_shop(self):
        """#222 (5): a web shop order paid with BTCPay is confirmed, and its
        payment method defaults to the provider's."""
        order = self._order(website_id=self.website.id)
        tx = self._pay(
            f"/shop/payment/transaction/{order.id}",
            order.amount_total,
            order._portal_ensure_token(),
            "/shop/payment/validate",
        )
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(order.state, "sale")
        self.assertEqual(float(self.fake.invoices[tx.btcpay_invoiceId]["amount"]), 300)
        self.assertEqual(
            order.preferred_payment_method_line_id.payment_provider_id, self.btcpay
        )

    @mute_logger(*_LOGGERS)
    def test_online_quotation(self):
        """#222 (5): a quotation paid online from the portal is confirmed."""
        order = self._order(
            require_signature=False, require_payment=True, prepayment_percent=1.0
        )
        order.action_quotation_sent()
        context = self._context_of(order.get_portal_url())
        tx = self._pay(
            context["transaction_route"],
            context["amount"],
            context["access_token"],
            context["landing_route"],
        )
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(order.state, "sale")

    def _posted_invoice(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.service.id,
                            "price_unit": 80.0,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    @mute_logger(*_LOGGERS)
    def test_portal_invoice(self):
        """#222 (5): an invoice paid from the portal is paid, with a payment
        on the provider's journal."""
        invoice = self._posted_invoice()
        context = self._context_of(invoice.get_portal_url())
        tx = self._pay(
            context["transaction_route"],
            context["amount"],
            context["access_token"],
            context["landing_route"],
        )
        self.assertEqual(tx.invoice_ids, invoice)
        self.assertTrue(tx.payment_id)
        self.assertEqual(tx.payment_id.journal_id, self.btcpay.journal_id)
        self.assertIn(invoice.payment_state, ("in_payment", "paid"))

    @mute_logger(*_LOGGERS)
    def test_payment_link(self):
        """#222 (5): a payment link for part of an invoice is paid with
        BTCPay for that amount."""
        invoice = self._posted_invoice()
        wizard = (
            self.env["payment.link.wizard"]
            .with_context(active_model="account.move", active_id=invoice.id)
            .create({"amount": 30.0})
        )
        link = urlsplit(wizard.link)
        self.assertIn("amount=30.0", link.query)
        # The page of the link offers BTCPay (a tampered amount would be sent
        # to /my instead, without payment form).
        context = self._context_of(f"{link.path}?{link.query}")
        tx = self._pay(
            context["transaction_route"],
            30.0,
            context["access_token"],
            context["landing_route"],
        )
        self.assertEqual(tx.amount, 30.0)
        self.assertEqual(tx.invoice_ids, invoice)
        self.assertEqual(invoice.amount_residual, 50.0)

    @mute_logger(*_LOGGERS)
    def test_refund_of_a_portal_payment(self):
        """#222 (5): the payment of an invoice is refunded in part from the
        back office; the refund waits for the customer's claim and is booked
        when BTCPay completes the payout."""
        invoice = self._posted_invoice()
        context = self._context_of(invoice.get_portal_url())
        tx = self._pay(
            context["transaction_route"],
            context["amount"],
            context["access_token"],
            context["landing_route"],
        )
        wizard = (
            self.env["payment.refund.wizard"]
            .with_context(active_model="account.payment", active_id=tx.payment_id.id)
            .create({"amount_to_refund": 20.0})
        )
        wizard.action_refund()
        refund = tx.child_transaction_ids
        self.assertEqual(refund.state, "pending")
        self.assertEqual(refund.amount, -20.0)
        self.assertTrue(refund.btcpay_refund_link)
        body = json.dumps(
            {
                "type": "PayoutUpdated",
                "storeId": self.btcpay.btcpay_store_id,
                "pullPaymentId": refund.provider_reference,
                "payoutState": "Completed",
            }
        ).encode()
        self.url_open(
            "/payment/btcpay/webhook",
            data=body,
            headers={"BTCPay-Sig": sign(body, self.btcpay.btcpay_webhook_secret)},
            method="POST",
        )
        self.env.invalidate_all()
        self.assertEqual(refund.state, "done")
        refund._post_process()
        self.assertEqual(refund.payment_id.amount, 20.0)
        self.assertEqual(refund.payment_id.payment_type, "outbound")
