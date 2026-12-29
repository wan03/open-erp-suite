# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from urllib.parse import urlsplit

from odoo.tests import HttpCase, tagged

from .common import ShopContractCommon

LINES_EN = (
    "per month",
    "Renews automatically every 1 month",
    "Later invoices are charged to the payment method you save at checkout.",
)
LINES_ES = (
    "por mes",
    "Se renueva automáticamente cada 1 mes",
    "Las facturas siguientes se cobran al método de pago que guarde al pagar.",
)


@tagged("post_install", "-at_install")
class TestRecurrenceText(ShopContractCommon):
    """R39: the recurrence lines of a contract product."""

    def lines(self, product, lang="en_US"):
        return (
            product.product_tmpl_id.with_company(self.company)
            .with_context(lang=lang)
            ._website_contract_recurrence_lines()
        )

    def test_r39_plan_basico_mensual(self):
        """R39: interval 1, auto-renew on, template charging automatically."""
        self.assertEqual(self.lines(self.plan_mensual), list(LINES_EN))
        self.assertEqual(self.lines(self.plan_mensual, "es_ES"), list(LINES_ES))

    def test_r39_every_n_and_runs_for(self):
        """R39: "every N <units>" when the interval is not 1, and "Runs for N
        <units>" from the term when auto-renew is off. The template does not
        charge automatically, so the payment method sentence is not shown."""
        product = self._contract_product(
            "Soporte bimestral",
            self.template_no_charge,
            recurring_interval=2,
            is_auto_renew=False,
            recurrence_number=12,
        )
        self.assertEqual(self.lines(product), ["every 2 months", "Runs for 12 months"])
        self.assertEqual(self.lines(product, "es_ES"), ["cada 2 meses", "Dura 12 meses"])

    def test_r39_units(self):
        """R39: each invoicing rule; "month last day" reads as month."""
        cases = [
            ("daily", 1, "per day"),
            ("weekly", 1, "per week"),
            ("monthlylastday", 1, "per month"),
            ("quarterly", 1, "per quarter"),
            ("semesterly", 1, "per semester"),
            ("yearly", 1, "per year"),
            ("daily", 3, "every 3 days"),
            ("weekly", 2, "every 2 weeks"),
            ("monthlylastday", 6, "every 6 months"),
            ("quarterly", 2, "every 2 quarters"),
            ("semesterly", 2, "every 2 semesters"),
            ("yearly", 3, "every 3 years"),
        ]
        product = self.plan_flexible
        for rule, interval, expected in cases:
            with self.subTest(rule=rule, interval=interval):
                product.write(
                    {"recurring_rule_type": rule, "recurring_interval": interval}
                )
                self.assertEqual(self.lines(product)[0], expected)

    def test_r39_renewal_and_term_units(self):
        """R39: the renewal line from auto_renew_interval and auto_renew_rule_type,
        the term line from recurrence_number and recurrence_interval."""
        product = self.plan_flexible
        product.write({"auto_renew_interval": 2, "auto_renew_rule_type": "yearly"})
        self.assertEqual(
            self.lines(product)[1], "Renews automatically every 2 years"
        )
        product.write({"auto_renew_interval": 1, "auto_renew_rule_type": "weekly"})
        self.assertEqual(self.lines(product)[1], "Renews automatically every 1 week")
        product.write(
            {
                "is_auto_renew": False,
                "recurrence_number": 1,
                "recurrence_interval": "yearly",
            }
        )
        self.assertEqual(self.lines(product)[1], "Runs for 1 year")
        product.write({"recurrence_number": 2, "recurrence_interval": "semesterly"})
        self.assertEqual(self.lines(product)[1], "Runs for 2 semesters")

    def test_r39_ordinary_product(self):
        """R39: a product that is not a contract product has no lines."""
        self.assertEqual(self.lines(self.router), [])


@tagged("post_install", "-at_install")
class TestProductPage(ShopContractCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self._use_website()

    def test_30_product_page(self):
        """R39 (acceptance test 30): the product page in English and in Spanish.
        The Router WiFi page shows none of the lines."""
        url = self.plan_mensual.product_tmpl_id.website_url
        page = self.url_open(url).text
        for text in LINES_EN:
            self.assertIn(text, page)
        page = self.url_open(f"/{self.lang_es.url_code}{url}").text
        for text in LINES_ES:
            self.assertIn(text, page)
        page = self.url_open(self.router.product_tmpl_id.website_url).text
        self.assertIn("Router WiFi", page)
        for text in LINES_EN:
            self.assertNotIn(text, page)

    def test_r39_cart_and_checkout_summary(self):
        """R39: the same recurrence text under the product name in the cart and
        on the checkout summary."""
        order = self._website_order([(self.plan_mensual, 1)])
        self._open_session(order, self.alfa_portal)
        page = self.url_open("/shop/cart").text
        for text in LINES_EN:
            self.assertIn(text, page)
        response = self.url_open("/shop/payment")
        self.assertEqual(urlsplit(response.url).path, "/shop/payment")
        summary = response.text.split('name="website_sale_cart_summary_product_name"')
        self.assertGreater(len(summary), 1, "no checkout summary on the page")
        for text in LINES_EN:
            self.assertIn(text, summary[1])

