# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R134: what the product page and the cart say about a link-paid contract
product."""

from urllib.parse import urlsplit

from odoo.tests import HttpCase, tagged

from .common import (
    LANG_ES,
    LINK_TEXT_EN,
    LINK_TEXT_ES,
    TOKEN_TEXT_EN,
    ShopContractLinkCommon,
)


@tagged("post_install", "-at_install")
class TestLinkText(ShopContractLinkCommon):
    def lines(self, product, lang="en_US"):
        return (
            product.product_tmpl_id.with_company(self.company)
            .with_context(lang=lang)
            ._website_contract_recurrence_lines()
        )

    def test_100_link_product_lines(self):
        """R134 (acceptance test 100): the lines of a product of CT1 end with
        the link sentence, in English and in Spanish."""
        self.assertEqual(
            self.lines(self.plan_enlace),
            ["per month", "Renews automatically every 1 month", LINK_TEXT_EN],
        )
        self.assertEqual(
            self.lines(self.plan_enlace, LANG_ES),
            ["por mes", "Se renueva automáticamente cada 1 mes", LINK_TEXT_ES],
        )

    def test_r134_other_products_unchanged(self):
        """R134: products of templates not paid by link keep their lines."""
        self.assertEqual(
            self.lines(self.plan_mensual),
            ["per month", "Renews automatically every 1 month", TOKEN_TEXT_EN],
        )
        self.assertEqual(
            self.lines(self.plan_flexible),
            ["per month", "Renews automatically every 1 month"],
        )
        self.assertEqual(self.lines(self.router), [])

    def test_r134_template_of_the_company(self):
        """R134: the sentence follows the template of the product in the
        company of the cart."""
        order = self._website_order([(self.plan_enlace, 1), (self.plan_mensual, 1)])
        enlace, mensual = order.order_line.sorted(
            lambda line: line.product_id != self.plan_enlace
        )
        self.assertIn(LINK_TEXT_EN, enlace._website_contract_recurrence_lines())
        self.assertNotIn(LINK_TEXT_EN, mensual._website_contract_recurrence_lines())
        self.ct1.write({"charge_by_link": False})
        self.env.invalidate_all()
        self.assertNotIn(LINK_TEXT_EN, enlace._website_contract_recurrence_lines())


@tagged("post_install", "-at_install")
class TestLinkPages(ShopContractLinkCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self._use_website()

    def test_100_product_page(self):
        """R134 (acceptance test 100): the product page of CT1's product shows
        the sentence, in English and in Spanish; the page of a product charged
        to a saved payment method does not."""
        url = self.plan_enlace.product_tmpl_id.website_url
        page = self.url_open(url).text
        self.assertIn(LINK_TEXT_EN, page)
        self.assertNotIn(TOKEN_TEXT_EN, page)
        page = self.url_open(self.plan_mensual.product_tmpl_id.website_url).text
        self.assertIn(TOKEN_TEXT_EN, page)
        self.assertNotIn(LINK_TEXT_EN, page)
        # Last: the page in Spanish sets the visitor's language.
        lang_es = self.env["res.lang"]._lang_get(LANG_ES)
        page = self.url_open(f"/{lang_es.url_code}{url}").text
        self.assertIn(LINK_TEXT_ES, page)

    def test_100_cart_line(self):
        """R134 (acceptance test 100): the cart line, and the checkout summary
        that repeats it, show the sentence for CT1's product only."""
        order = self._website_order([(self.plan_enlace, 1), (self.router, 1)])
        self._open_session(order, self.alfa_portal)
        page = self.url_open("/shop/cart").text
        self.assertEqual(page.count(LINK_TEXT_EN), 1)
        response = self.url_open("/shop/payment")
        self.assertEqual(urlsplit(response.url).path, "/shop/payment")
        summary = response.text.split('name="website_sale_cart_summary_product_name"')
        self.assertGreater(len(summary), 1, "no checkout summary on the page")
        self.assertIn(LINK_TEXT_EN, "".join(summary[1:]))
