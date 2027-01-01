# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Step S3: the own payment page with a QR code and an app link (R80, R81)."""

import json
import time
from urllib.parse import parse_qs, urlsplit

from lxml import html

from odoo.tests import HttpCase, tagged

from odoo.addons.payment import utils as payment_utils

from .common import CHECKOUT_URL, BinanceCommon

QR_CONTENT = "https://app.binance.com/qr/dplkficticio01"
UNIVERSAL_URL = "https://app.binance.com/payment/secpay?linkToken=FICTICIO"
DEEPLINK = "bnc://app.binance.com/payment/secpay?tempToken=FICTICIO"
QR_IMAGE = "https://public.bnbstatic.com/static/payment/ficticio01.jpg"
PAGE = "/payment/binance_merchant/pay/%s"
STATE = "/payment/binance_merchant/state/%s"


class OwnPageCommon(BinanceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.binance.binance_checkout_page = "own"

    def token(self, tx):
        return payment_utils.generate_access_token(tx.reference, env=self.env)

    def page_url(self, tx, token=None):
        return f"{PAGE % tx.binance_trade_no}?access_token={token or self.token(tx)}"


@tagged("post_install", "-at_install")
class TestOwnPageRedirect(OwnPageCommon):
    def test_32_redirect_to_own_page(self):
        """Test 32 (R80, R34): with "Página propia con código QR", the redirect
        form goes to our page with the transaction's access token."""
        tx = self.pay()
        self.assertEqual(tx.state, "pending")
        form = self._extract_values_from_html_form(
            tx._get_processing_values()["redirect_form_html"]
        )
        self.assertEqual(form["method"], "get")
        self.assertEqual(form["action"], PAGE % tx.binance_trade_no)
        self.assertEqual(
            form["inputs"],
            {"access_token": self.token(tx)},
        )

    def test_80_default_is_binance_page(self):
        """R80: "Página de Binance" is the default, and keeps R34's redirect."""
        provider = self.env["payment.provider"].new({"code": "binance_merchant"})
        self.assertEqual(provider.binance_checkout_page, "binance")
        self.binance.binance_checkout_page = "binance"
        tx = self.pay()
        form = self._extract_values_from_html_form(
            tx._get_processing_values()["redirect_form_html"]
        )
        self.assertEqual(form["action"], CHECKOUT_URL)

    def test_80_page_values(self):
        """R80: the page shows the document amount, the order amount, the QR code
        of qrContent from our barcode route, the app link and the web link."""
        tx = self.pay()
        values = tx._binance_pay_page_values()
        self.assertEqual(values["order_amount"], "19.18699187 USDT")
        src = urlsplit(values["qr_src"])
        self.assertEqual(src.path, "/report/barcode/")
        query = parse_qs(src.query)
        self.assertEqual(query["barcode_type"], ["QR"])
        self.assertEqual(query["value"], [QR_CONTENT])
        self.assertEqual(values["app_url"], UNIVERSAL_URL)
        self.assertEqual(values["web_url"], CHECKOUT_URL)
        self.assertGreater(values["expire_ms"], int(time.time() * 1000))

    def test_80_deeplink_when_no_universal_url(self):
        """R80: the app button falls back to the deeplink."""
        self.fake.set(
            "/binancepay/openapi/v3/order",
            self.create_order_answer(universalUrl=""),
        )
        tx = self.pay()
        self.assertEqual(tx._binance_pay_page_values()["app_url"], DEEPLINK)

    def test_80_page_access(self):
        """R80: the page and the state route need the transaction's token."""
        tx = self.pay()
        self.assertEqual(
            tx._binance_find_for_page(tx.binance_trade_no, None), tx.browse()
        )
        self.assertEqual(
            tx._binance_find_for_page(tx.binance_trade_no, "x" * 64), tx.browse()
        )
        self.assertEqual(
            tx._binance_find_for_page(tx.binance_trade_no, self.token(tx)), tx
        )
        other = self.pay("S00099")
        self.assertEqual(
            tx._binance_find_for_page(other.binance_trade_no, self.token(tx)),
            tx.browse(),
        )


@tagged("post_install", "-at_install")
class TestOwnPageRoutes(OwnPageCommon, HttpCase):
    def _page(self, tx, token=None):
        response = self.url_open(self.page_url(tx, token), allow_redirects=False)
        return response

    def test_32_page(self):
        """Test 32 (R80): the page shows "19.18699187 USDT", an <img> from our
        barcode route for the QR content, a link to the universal URL and one to
        the checkout URL; it loads nothing from Binance."""
        tx = self.pay()
        response = self._page(tx)
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.content)
        page = tree.xpath("//*[@data-binance-pay-page]")
        self.assertEqual(len(page), 1)
        self.assertIn("19.18699187 USDT", page[0].text_content())
        self.assertIn("1,180.00", page[0].text_content())
        images = tree.xpath("//img[@name='binance_qr']")
        self.assertEqual(len(images), 1)
        src = urlsplit(images[0].get("src"))
        self.assertEqual(src.path, "/report/barcode/")
        self.assertEqual(parse_qs(src.query)["value"], [QR_CONTENT])
        app = tree.xpath("//a[@name='binance_app']")
        self.assertEqual([a.get("href") for a in app], [UNIVERSAL_URL])
        web = tree.xpath("//a[@name='binance_web']")
        self.assertEqual([a.get("href") for a in web], [CHECKOUT_URL])
        countdown = tree.xpath("//*[@name='binance_countdown']")
        self.assertEqual(len(countdown), 1)
        self.assertNotIn(QR_IMAGE, response.text)
        self.assertNotIn("bnbstatic", response.text)
        # The barcode route draws the QR code on our server.
        barcode = self.url_open(images[0].get("src"))
        self.assertEqual(barcode.status_code, 200)
        self.assertEqual(barcode.headers["Content-Type"], "image/png")

    def test_32_wrong_token(self):
        """Test 32 (R80): a wrong or missing token gives 404, and the answer says
        nothing about the order."""
        tx = self.pay()
        for url in (
            self.page_url(tx, "0" * 64),
            PAGE % tx.binance_trade_no,
            self.page_url(tx, self.token(self.pay("S00099"))),
            f"{PAGE % 'OES1NOEXISTEZ1'}?access_token={self.token(tx)}",
        ):
            response = self.url_open(url, allow_redirects=False)
            self.assertEqual(response.status_code, 404, url)
            # With a website, its page repeats the address that was asked for,
            # which holds the order number the visitor already typed.
            answer = response.text.replace(tx.binance_trade_no, "")
            for secret in (
                tx.reference,
                QR_CONTENT,
                "19.18699187",
                "1,180.00",
                UNIVERSAL_URL,
                CHECKOUT_URL,
            ):
                self.assertNotIn(secret, answer)

    def test_80_state_route(self):
        """R80: the state route answers only {"state": ...}, and only with the
        token."""
        tx = self.pay()
        response = self.url_open(
            f"{STATE % tx.binance_trade_no}?access_token={self.token(tx)}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"state": "pending"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        for url in (
            f"{STATE % tx.binance_trade_no}?access_token={'0' * 64}",
            STATE % tx.binance_trade_no,
        ):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("pending", response.text)
        tx._binance_handle_notification(self.webhook_payload(tx))
        response = self.url_open(
            f"{STATE % tx.binance_trade_no}?access_token={self.token(tx)}"
        )
        self.assertEqual(json.loads(response.text), {"state": "done"})

    def test_80_final_state_goes_to_status(self):
        """R80: once the state is final, the page goes to /payment/status."""
        tx = self.pay()
        tx._binance_handle_notification(self.webhook_payload(tx))
        response = self._page(tx)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith("/payment/status"))

    def test_81_phone_order_in_css(self):
        """R81: the app button comes first on a phone and the QR code first on a
        wider screen, by CSS classes on screen width; the page does not read
        the user agent."""
        tx = self.pay()
        phone = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)"}
        desktop = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}
        pages = []
        for headers in (phone, desktop):
            response = self.url_open(
                self.page_url(tx), headers=headers, allow_redirects=False
            )
            tree = html.fromstring(response.content)
            pages.append(html.tostring(tree.xpath("//*[@data-binance-pay-page]")[0]))
            qr_block = tree.xpath("//*[@name='binance_qr_block']")[0]
            app_block = tree.xpath("//*[@name='binance_app_block']")[0]
            self.assertIn("order-2", qr_block.get("class").split())
            self.assertIn("order-md-1", qr_block.get("class").split())
            self.assertIn("order-1", app_block.get("class").split())
            self.assertIn("order-md-2", app_block.get("class").split())
        self.assertEqual(pages[0], pages[1])

    def test_120_page_in_spanish(self):
        """R80, R120: the page in es_DO: amounts with a decimal point, and every
        text in Spanish (M20 included)."""
        self.load_spanish()
        tx = self.pay()
        self.opener.cookies.set("frontend_lang", "es_DO")
        response = self.url_open(self.page_url(tx))
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.content)
        text = " ".join(
            tree.xpath("//*[@data-binance-pay-page]")[0].text_content().split()
        )
        self.assertIn("RD$ 1,180.00 — 19.18699187 USDT", text.replace("\xa0", " "))
        for spanish in (
            "Abrir la app de Binance",
            "Pagar en la web de Binance",
            "Escanee el código con la app de Binance",
            "Tiempo restante para pagar",
            "Se acabó el tiempo para pagar este pedido. Vuelva al documento para "
            "intentarlo de nuevo.",
            "Volver al documento",
        ):
            self.assertIn(spanish, text)
        image = tree.xpath("//img[@name='binance_qr']")[0]
        self.assertEqual(image.get("alt"), "Código QR para pagar con Binance")

    def test_120_field_in_spanish(self):
        """R80, R120: the field and its values in Spanish."""
        self.load_spanish()
        field = (
            self.env["payment.provider"]
            .with_context(lang="es_DO")
            .fields_get(["binance_checkout_page"], ["string", "selection"])
        )["binance_checkout_page"]
        self.assertEqual(field["string"], "Pantalla de pago")
        self.assertEqual(
            field["selection"],
            [("binance", "Página de Binance"), ("own", "Página propia con código QR")],
        )
