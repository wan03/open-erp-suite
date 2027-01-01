# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R117 with R72: the point of sale pay page on the customer's phone shows the
notice about crypto currencies, as issue #290 asked, and hides it when the
business chose so."""

from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.payment_btcpay_coins.tests.common import NOW
from odoo.addons.payment_btcpay_setup.tests.common import SetupMixin
from odoo.addons.pos_online_payment_btcpay.tests.common import (
    LANG_COOKIE,
    PosBTCPayCommon,
)

DEFAULT_NOTICE = (
    "Las criptomonedas no son moneda de curso legal en la República Dominicana y "
    "no están respaldadas por el Banco Central. Su valor puede cambiar. Al pagar "
    "con ellas acepta ese riesgo."
)


class PosSetupCommon(SetupMixin, PosBTCPayCommon):
    def pay_page(self, order):
        return (
            self.open_phone(self.pay_url(order))
            .text.replace("\xa0", " ")
            .replace("&nbsp;", " ")
        )


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPosNotice(PosSetupCommon):
    def test_117_notice_on_the_pos_page(self):
        """R117, R72: with the notice `show`, PO1's pay page shows it under the
        coins; with the provider's own text, that text; with `hide`, no
        notice."""
        self.with_choices(notice="show")
        page = self.pay_page(self.po1)
        self.assertIn("o_btcpay_notice", page)
        self.assertIn(DEFAULT_NOTICE, page)
        self.b1.with_context(lang="es_DO").btcpay_notice_text = "Aviso propio de caja."
        page = self.pay_page(self.po1)
        self.assertIn("Aviso propio de caja.", page)
        self.assertNotIn(DEFAULT_NOTICE, page)
        self.choose("crypto_notice", "hide")
        page = self.pay_page(self.po1)
        self.assertNotIn("o_btcpay_notice", page)
        self.assertNotIn("Aviso propio de caja.", page)

    def test_117_notice_without_choices(self):
        """R78, R117: in test mode and before any choice, the notice is shown
        on PO1's pay page, with the test-mode banner."""
        page = self.pay_page(self.po1)
        self.assertIn(DEFAULT_NOTICE, page)
        self.assertIn("Modo de prueba: faltan decisiones de configuración", page)


@tagged("post_install", "-at_install")
class TestPosNoticeTour(PosSetupCommon):
    """The customer's phone, on a phone-sized screen."""

    browser_size = "375x667"
    touch_enabled = True

    def test_117_notice_tour_phone(self):
        """R117, R72: the phone shows the notice under the coins of PO1."""
        self.with_choices(notice="show")
        self.start_tour(
            self.pay_url(self.po1),
            "pos_online_payment_btcpay_setup_notice",
            login=None,
            cookies=LANG_COOKIE,
            timeout=180,
        )
