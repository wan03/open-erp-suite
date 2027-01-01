# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 33 (R100): Binance Pay is offered and completes at every place
that takes online payments, on real orders and invoices."""

import base64
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.l10n_do_ecf.tests.certificates import PASSWORD, make_certificate
from odoo.addons.payment import utils as payment_utils

from .common import PORTAL_LOGIN, PlacesCommon


def path_of(url):
    """The path, query and anchor of a link made for another host."""
    parts = urlsplit(url)
    # account_payment's link puts a double slash before the portal path.
    return (
        "/"
        + parts.path.lstrip("/")
        + (f"?{parts.query}" if parts.query else "")
        + (f"#{parts.fragment}" if parts.fragment else "")
    )


@tagged("post_install", "-at_install")
class TestPlacesWebsite(PlacesCommon):
    def test_33_shop(self):
        """Test 33, web shop (R100): the shop checkout offers Binance Pay; once
        Binance confirms, the sale order is confirmed."""
        tx = self.pay_in_browser(
            self.product.website_url,
            "binance_places_shop",
            login=PORTAL_LOGIN,
        )
        order = tx.sale_order_ids
        self.assertEqual(len(order), 1)
        self.assertEqual(order.website_id, self.website)
        self.assertIn(order.state, ("draft", "sent"))
        self.assertEqual(tx.amount, 1180.0)
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")

    def test_33_event_ticket(self):
        """Test 33, event tickets (R100): a ticket bought through the shop checkout;
        once Binance confirms, the event's sale order is confirmed."""
        event = self.env["event.event"].create(
            {
                "name": "Taller de panadería ficticio",
                "company_id": self.company.id,
                "website_id": self.website.id,
                "website_published": True,
                "date_begin": fields.Datetime.now() + timedelta(days=10),
                "date_end": fields.Datetime.now() + timedelta(days=10, hours=3),
                "event_ticket_ids": [
                    Command.create(
                        {
                            "name": "Entrada general",
                            "product_id": self.env.ref(
                                "event_product.product_product_event"
                            ).id,
                            "price": 1000.0,
                        }
                    )
                ],
            }
        )
        self.env.ref("event_product.product_product_event").write(
            {"taxes_id": [Command.set(self.tax_itbis.ids)]}
        )
        tx = self.pay_in_browser(
            event.website_url, "binance_places_event", login=PORTAL_LOGIN
        )
        order = tx.sale_order_ids
        self.assertEqual(order.order_line.event_id, event)
        self.assertEqual(tx.amount, 1180.0)
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")
        self.assertEqual(len(event.registration_ids), 1)

    def test_33_quotation_full(self):
        """Test 33, quotation paid in full in the portal (R100): confirmed."""
        order = self.make_quotation()
        tx = self.pay_in_browser(order.get_portal_url(), "binance_places_quotation")
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(tx.amount, 1180.0)
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")
        self.assertEqual(order.amount_paid, 1180.0)

    def test_33_quotation_down_payment(self):
        """Test 33, quotation with a down payment in the portal (R100): the down
        payment confirms it."""
        order = self.make_quotation(prepayment_percent=0.5)
        tx = self.pay_in_browser(
            order.get_portal_url(), "binance_places_quotation_down_payment"
        )
        self.assertEqual(tx.amount, 590.0)
        self.assertEqual(tx.binance_order_amount, 9.59349593)
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")
        self.assertEqual(order.amount_paid, 590.0)

    def test_33_invoice(self):
        """Test 33, invoice paid in the portal (R100): one posted payment of
        1,180.00 DOP on the provider's journal."""
        invoice = self.make_invoice()
        tx = self.pay_in_browser(invoice.get_portal_url(), "binance_places_invoice")
        self.assertEqual(tx.invoice_ids, invoice)
        self.post_webhook(tx)
        self.assert_invoice_paid(invoice, tx)

    def test_33_overdue_invoices(self):
        """Test 33, overdue invoices in the portal (R100): /my/invoices/overdue
        pays the overdue invoice."""
        invoice = self.make_invoice(
            invoice_date=fields.Date.today() - timedelta(days=40),
            invoice_date_due=fields.Date.today() - timedelta(days=10),
        )
        tx = self.pay_in_browser(
            "/my/invoices/overdue", "binance_places_overdue", login=PORTAL_LOGIN
        )
        self.assertEqual(tx.invoice_ids, invoice)
        self.post_webhook(tx)
        self.assert_invoice_paid(invoice, tx)

    def test_33_invoice_payment_link(self):
        """Test 33, payment link for an invoice (R100): the link from the payment
        link wizard opens the invoice's portal page and pays it."""
        invoice = self.make_invoice()
        wizard = (
            self.env["payment.link.wizard"]
            .with_context(active_model="account.move", active_id=invoice.id)
            .create({})
        )
        tx = self.pay_in_browser(path_of(wizard.link), "binance_places_invoice_link")
        self.assertEqual(tx.invoice_ids, invoice)
        self.post_webhook(tx)
        self.assert_invoice_paid(invoice, tx)

    def test_33_sale_order_payment_link(self):
        """Test 33, payment link for a sale order (R100): the link opens the
        order's portal page; paying confirms the quotation."""
        order = self.make_quotation()
        wizard = (
            self.env["payment.link.wizard"]
            .with_context(active_model="sale.order", active_id=order.id)
            .create({})
        )
        tx = self.pay_in_browser(path_of(wizard.link), "binance_places_order_link")
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(tx.amount, 1180.0)
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")

    def test_33_free_amount_link(self):
        """Test 33, free-amount payment link (R100): /payment/pay makes a done
        transaction of the amount shown."""
        amount = 500.0
        params = {
            "amount": amount,
            "currency_id": self.dop.id,
            "partner_id": self.customer.id,
            "company_id": self.company.id,
            "reference": "LIBRE-500",
            "access_token": payment_utils.generate_access_token(
                self.customer.id, amount, self.dop.id, env=self.env
            ),
        }
        tx = self.pay_in_browser(
            f"/payment/pay?{urlencode(params)}", "binance_places_free_amount"
        )
        self.assertEqual(tx.amount, 500.0)
        self.assertEqual(tx.currency_id, self.dop)
        self.post_webhook(tx)
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.payment_id.amount, 500.0)

    def test_33_donation(self):
        """Test 33, donation (R100): /donation/pay makes a done transaction of the
        amount shown."""
        tx = self.pay_in_browser(
            f"/donation/pay?amount=750&currency_id={self.dop.id}",
            "binance_places_donation",
            login=PORTAL_LOGIN,
        )
        self.assertEqual(tx.amount, 750.0)
        self.assertEqual(tx.currency_id, self.dop)
        self.post_webhook(tx)
        self.assertEqual(tx.state, "done")

    def test_33_fiscal_receipt_before_payment(self):
        """Test 33, Dominican checkout (R100): with e-CF on, the fiscal receipt
        step of l10n_do_ecf_website_sale comes before the payment step; Binance Pay
        then works as in the shop."""
        data, _key, _cert = make_certificate()
        certificate = self.env["certificate.certificate"].create(
            {
                "name": "Certificado ficticio",
                "content": base64.b64encode(data),
                "pkcs12_password": PASSWORD,
                "company_id": self.company.id,
            }
        )
        self.company.with_context(no_vat_validation=True).write(
            {
                "vat": "199009001",  # fictional (scripts/check-fixture-ids)
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        self.company.l10n_do_ecf_enabled = True
        self.assertTrue(self.website._l10n_do_ecf_ws_is_ecf())
        tx = self.pay_in_browser(
            self.product.website_url,
            "binance_places_shop_fiscal_receipt",
            login=PORTAL_LOGIN,
        )
        order = tx.sale_order_ids
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "32")
        self.post_webhook(tx)
        self.assertEqual(order.state, "sale")
