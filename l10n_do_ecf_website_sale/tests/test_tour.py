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
        # Community's wire transfer stands in for the demo provider of acceptance
        # test 10: payment_demo is not a dependency of this module.
        cls._create_test_provider()

    def test_tour_tax_credit_checkout(self):
        """R15-R17, R19 case 2, R21, R27, R32 through the UI."""
        self.start_tour(
            f"/{self.lang_es_do.url_code}{self.product_chair.website_url}",
            "l10n_do_ecf_website_sale_tour",
            login=None,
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
        # R27: OCA website_sale_require_legal recorded the acceptance.
        self.assertTrue(
            any(
                "Website legal terms acceptance metadata" in (message.body or "")
                for message in order.message_ids
            )
        )
        self.assertTrue(order.transaction_ids)
        # R23: its invoice is an E31 for the new company.
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertEqual(invoice.l10n_latam_document_type_id.doc_code_prefix, "E31")
        self.assertEqual(invoice.commercial_partner_id.vat, "130000001")
