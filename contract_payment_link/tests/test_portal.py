# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 92 (R123) and 97 (R128, R129) of
specs/payment_btcpay_coins.md, section 15.12: the pages, with requests and with
browser tours."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import LANG, ContractLinkCommon

SECTION = "Forma de pago: enlace con cada factura"


@tagged("post_install", "-at_install")
class TestContractLinkPortal(ContractLinkCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.laura.lang = LANG
        # When the `website` module is installed (it is not a dependency),
        # portal pages are shown in the website's languages only.
        if "website" in cls.env:
            lang = cls.env["res.lang"]._lang_get(LANG)
            cls.env["website"].search([]).write(
                {
                    "language_ids": [Command.link(lang.id)],
                    "default_lang_id": lang.id,
                }
            )

    def test_92_link_opens_invoice_pay_form(self):
        """R123 (test 92): as U1, the emailed URL opens the invoice's portal
        page with the payment form, where the company's providers are
        offered."""
        invoice, __ = self.k1_link_sent()
        link = self.attempts(self.k1).payment_link
        self.authenticate("ana.portal", "ana.portal")
        page = self.url_open(link)
        self.assertEqual(page.status_code, 200)
        self.assertIn(f"/my/invoices/{invoice.id}", page.url)
        self.assertIn("o_payment_form", page.text)
        self.assertIn(f'data-provider-id="{self.provider.id}"', page.text)

    def test_97_portal_section(self):
        """R129 (test 97): K1's portal page says how it is paid and lists the
        open invoice with «Pagar» and its payment link."""
        invoice, __ = self.k1_link_sent()
        self.authenticate("ana.portal", "ana.portal")
        page = self.url_open(f"/my/contracts/{self.k1.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(SECTION, page.text)
        self.assertIn('id="contract_payment_link"', page.text)
        self.assertIn(invoice.name, page.text)
        self.assertIn(">Pagar<", page.text.replace("\n", "").replace("  ", ""))
        self.assertIn(f"/my/invoices/{invoice.id}", page.text)

    def test_97b_portal_section_paid_and_token(self):
        """R129: a paid invoice is not listed; a contract charged to its saved
        method shows no link section."""
        invoice, __ = self.k1_link_sent()
        self._register_payment(invoice)
        self.authenticate("ana.portal", "ana.portal")
        page = self.url_open(f"/my/contracts/{self.k1.id}")
        self.assertIn(SECTION, page.text)
        self.assertNotIn(f"/my/invoices/{invoice.id}", page.text)
        self.k1.write({"charge_by_link": False})
        page = self.url_open(f"/my/contracts/{self.k1.id}")
        self.assertNotIn(SECTION, page.text)

    def test_97c_portal_tour(self):
        """R129, R123 (tests 97 and 92) in the browser: U1 opens K1, reads how
        it is paid, clicks «Pagar» on the open invoice and reaches its payment
        form."""
        self.k1_link_sent()
        self.start_tour(
            f"/my/contracts/{self.k1.id}",
            "contract_payment_link_portal",
            login="ana.portal",
        )

    def test_97d_backend_tour(self):
        """R120, R128 (test 97) in the browser: a billing user sees the option
        on K1 and clicks «Enviar enlace de pago»; a manual attempt is
        queued."""
        invoice, __ = self.k1_link_sent()
        self.start_tour(
            f"/odoo/action-contract.action_customer_contract/{self.k1.id}",
            "contract_payment_link_backend",
            login="laura.cobros",
        )
        manual = self.attempts(self.k1).filtered(lambda a: a.origin == "manual")
        self.assertEqual(len(manual), 1)
        self.assertEqual(manual.charge_mode, "link")
        self.assertEqual(manual.invoice_id, invoice)
