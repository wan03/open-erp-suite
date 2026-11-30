from odoo.tests import tagged

from .common import WebsiteSaleDoCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestCheckoutTour(WebsiteSaleDoCommon):
    """Acceptance test 24: acceptance test 10 through the browser, in es_DO."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_website_sale"], ["es_DO"], overwrite=True
        )
        cls.website.default_lang_id = cls.lang_es_do

    def test_tour_tax_credit_checkout(self):
        """R15-R17, R19 case 2, R21, R27, R32 through the UI."""
        self.start_tour(
            self.product_chair.website_url, "l10n_do_ecf_website_sale_tour", login=None
        )
        order = self.env["sale.order"].search(
            [
                ("website_id", "=", self.website.id),
                ("partner_id.name", "=", "Ana Prueba"),
            ]
        )
        self.assertEqual(len(order), 1)
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "31")
        self.assertEqual(order.l10n_do_ecf_receipt_vat, "130000001")
        company = order.partner_invoice_id
        self.assertEqual(company.name, "Ferretería Ejemplo SRL")
        self.assertEqual(company.vat, "130000001")
        self.assertEqual(company.l10n_do_ecf_fiscal_category, "taxpayer")
        self.assertEqual(order.partner_id.parent_id, company)
