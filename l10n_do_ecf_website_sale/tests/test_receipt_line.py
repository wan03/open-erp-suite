from lxml import html

from odoo.http import root
from odoo.tests import tagged

from ..hooks import post_init_hook
from .common import WebsiteSaleDoCommon, css

LINE_31 = (
    "Fiscal receipt: tax credit invoice (e-CF 31) for RNC 199007001, "
    "Ferretería Ejemplo SRL"
)
LINE_32_ID = (
    "Fiscal receipt: consumer invoice (e-CF 32), for cédula 99949999991, Luis Prueba"
)
LINE_31_ES = (
    "Comprobante fiscal: factura de crédito fiscal (e-CF 31) para RNC 199007001, "
    "Ferretería Ejemplo SRL"
)
LINE_32_ID_ES = (
    "Comprobante fiscal: factura de consumo (e-CF 32), para cédula 99949999991, "
    "Luis Prueba"
)
TERMS_VIEW = "website_sale.accept_terms_and_conditions"


def _text(markup):
    return " ".join(html.fromstring(f"<div>{markup}</div>").text_content().split())


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReceiptLine(WebsiteSaleDoCommon):
    """Spec B.1: R25 (the receipt line) and R27 (terms checkbox)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = cls._create_customer("Ana Prueba", "ana@cliente.test")
        cls.luis = cls._create_customer("Luis Prueba", "luis@cliente.test")

    def _tax_credit_order(self):
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        return order

    def _consumer_order(self):
        order = self._create_cart(self.luis, [(self.product_table, 1)])
        self._open_session(order)
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="32",
                consumer_vat="99949999991",
                consumer_name="Luis Prueba",
            ),
            "/shop/payment",
        )
        return order

    def _pages(self, order):
        """Text of the confirmation page and of the portal order page."""
        session = self._open_session(order)
        session["sale_last_order_id"] = order.id
        root.session_store.save(session)
        confirmation = self._get("/shop/confirmation")
        self.assertEqual(confirmation.status_code, 200)
        portal = self._get(
            f"/my/orders/{order.id}?access_token={order._portal_ensure_token()}"
        )
        self.assertEqual(portal.status_code, 200)
        return _text(confirmation.text), _text(portal.text)

    def _confirmation_mail_text(self, order):
        messages_before = order.message_ids
        order._send_order_confirmation_mail()
        new = order.message_ids - messages_before
        self.assertTrue(new)
        return " ".join(_text(message.body) for message in new)

    def test_r25_tax_credit_line(self):
        """R25, acceptance test 20: the confirmation page, the portal page and the
        confirmation email carry the tax credit line."""
        order = self._tax_credit_order()
        order.action_confirm()
        confirmation, portal = self._pages(order)
        self.assertIn(LINE_31, confirmation)
        self.assertIn(LINE_31, portal)
        self.assertIn(LINE_31, self._confirmation_mail_text(order))

    def test_r25_consumer_lines(self):
        """R25, acceptance test 20: the consumer line, with the cédula when one was
        confirmed and without it otherwise."""
        order = self._consumer_order()
        order.action_confirm()
        confirmation, portal = self._pages(order)
        self.assertIn(LINE_32_ID, confirmation)
        self.assertIn(LINE_32_ID, portal)
        self.assertIn(LINE_32_ID, self._confirmation_mail_text(order))

        small = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(small)
        self._submit(receipt_kind="32")
        small.action_confirm()
        confirmation, _portal = self._pages(small)
        self.assertIn("Fiscal receipt: consumer invoice (e-CF 32)", confirmation)
        self.assertNotIn("consumer invoice (e-CF 32), for", confirmation)
        self.assertEqual(
            small._l10n_do_ecf_ws_receipt_line(),
            "Fiscal receipt: consumer invoice (e-CF 32)",
        )

    def test_r25_rnc_or_cedula_label(self):
        """R25: "RNC" for 9 digits, "cédula" for 11, also on tax credit."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "99949999991", "Ana Prueba")
        self.assertEqual(
            order._l10n_do_ecf_ws_receipt_line(),
            "Fiscal receipt: tax credit invoice (e-CF 31) for cédula 99949999991, "
            "Ana Prueba",
        )

    def test_r25_no_line_without_kind(self):
        """R25, R26: an order without kind has no receipt line."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        order.action_confirm()
        self.assertEqual(order._l10n_do_ecf_ws_receipt_line(), "")
        confirmation, portal = self._pages(order)
        self.assertNotIn("Fiscal receipt:", confirmation)
        self.assertNotIn("Fiscal receipt:", portal)
        self.assertNotIn("Fiscal receipt:", self._confirmation_mail_text(order))

    def test_r25_spanish(self):
        """R2, R25, R32: es_DO visitors and buyers get the Spanish line."""
        self.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_website_sale"], ["es_DO"], overwrite=True
        )
        self.ana.lang = "es_DO"
        self.luis.lang = "es_DO"
        order = self._tax_credit_order()
        order.action_confirm()
        self.assertIn(LINE_31_ES, self._confirmation_mail_text(order))
        session = self._open_session(order)
        session["sale_last_order_id"] = order.id
        root.session_store.save(session)
        page = _text(self._get(f"/{self.lang_es_do.url_code}/shop/confirmation").text)
        self.assertIn(LINE_31_ES, page)
        consumer = self._consumer_order()
        consumer.action_confirm()
        self.assertIn(LINE_32_ID_ES, self._confirmation_mail_text(consumer))

    # ------------------------------------------------------------------
    # R27
    # ------------------------------------------------------------------

    def _terms_view(self, website):
        return website.with_context(website_id=website.id).viewref(TERMS_VIEW)

    def test_r27_terms_checkbox_on_do_websites(self):
        """R27, acceptance test 22: DO websites get the payment-step terms checkbox;
        paying records the acceptance in the order's chatter (OCA module)."""
        self.assertTrue(self._terms_view(self.website).active)
        self.assertTrue(self._terms_view(self.website).website_id)
        self.assertFalse(self._terms_view(self.website_us).active)
        provider = self._create_test_provider()
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        tree = html.fromstring(self._get("/shop/payment").text)
        self.assertTrue(css(tree, "#website_sale_tc_checkbox"))
        self._transaction_route(order, provider)
        self.assertTrue(order.transaction_ids)
        self.assertTrue(
            any(
                "Website legal terms acceptance metadata" in (message.body or "")
                for message in order.message_ids
            )
        )

    def test_r27_not_turned_back_on(self):
        """R27: the user may turn the checkbox off; only the install turns it on."""
        view = self._terms_view(self.website)
        view.with_context(website_id=self.website.id).active = False
        self.website.name = "Tienda Ejemplo 2"
        self.website.company_id = self.company
        self.assertFalse(self._terms_view(self.website).active)
        post_init_hook(self.env)
        self.assertTrue(self._terms_view(self.website).active)
        # A new DO website gets it on creation.
        website_3 = self.env["website"].create(
            {"name": "Tienda Tres", "company_id": self.company.id}
        )
        self.assertTrue(self._terms_view(website_3).active)
        # Generic view untouched: other websites are not affected.
        self.assertFalse(self.env.ref(TERMS_VIEW).active)
