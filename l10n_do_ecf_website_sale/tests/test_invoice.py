from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import WebsiteSaleDoCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestInvoiceType(WebsiteSaleDoCommon):
    """Spec B.1: R23 (document type of the invoices), R24 (backend) and R26."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = cls._create_customer("Ana Prueba", "ana@cliente.test")

    def _tax_credit_order(self):
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        order.action_confirm()
        return order

    def _post(self, moves):
        moves.with_context(l10n_do_ecf_no_send=True).action_post()
        self.assertTrue(all(move.state == "posted" for move in moves))

    def _down_payment(self, order, percentage):
        wizard = (
            self.env["sale.advance.payment.inv"]
            .with_context(active_model="sale.order", active_ids=order.ids)
            .create({"advance_payment_method": "percentage", "amount": percentage})
        )
        wizard.create_invoices()
        return order.invoice_ids.sorted("id")[-1]

    def test_r23_tax_credit_invoice_is_e31(self):
        """R19 case 2, R23, acceptance test 10: the invoice of a tax credit order is
        an E31 whose commercial partner has the RNC."""
        order = self._tax_credit_order()
        invoice = order._create_invoices()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.l10n_latam_document_type_id.doc_code_prefix, "E31")
        self.assertEqual(invoice.commercial_partner_id.vat, "199007001")
        self.assertEqual(invoice.commercial_partner_id.name, "Ferretería Ejemplo SRL")

    def test_r23_consumer_invoice_is_e32(self):
        """R18, R20, R23, acceptance test 13: a consumer order above the threshold
        gives an E32, although its buyer now has an ID."""
        luis = self._create_customer("Luis Prueba", "luis@cliente.test")
        order = self._create_cart(luis, [(self.product_table, 1)])
        self._open_session(order)
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="32",
                consumer_vat="99949999991",
                consumer_name="Luis Prueba",
            ),
            "/shop/payment",
        )
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertEqual(invoice.l10n_latam_document_type_id.doc_code_prefix, "E32")
        self.assertEqual(invoice.commercial_partner_id.vat, "99949999991")

    def test_r23_kind_overrides_partner_category(self):
        """R23: the kind wins over l10n_do_ecf R7's default from the category."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        order.l10n_do_ecf_receipt_kind = "32"
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertEqual(
            invoice.commercial_partner_id.l10n_do_ecf_fiscal_category, "taxpayer"
        )
        self.assertEqual(invoice.l10n_latam_document_type_id.code, "32")

    def test_r23_down_payment(self):
        """R23, acceptance test 18: a 10 % down payment is an E31, and so is the
        final invoice."""
        order = self._tax_credit_order()
        down_payment = self._down_payment(order, 10)
        self.assertEqual(down_payment.l10n_latam_document_type_id.code, "31")
        self._post(down_payment)
        final = order._create_invoices(final=True)
        self.assertEqual(final.l10n_latam_document_type_id.code, "31")

    def test_r23_credit_note(self):
        """R23, acceptance test 18: reversing an invoice of the order gives a type
        34 credit note (l10n_do_ecf R8)."""
        order = self._tax_credit_order()
        invoice = order._create_invoices()
        self._post(invoice)
        reversal = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"reason": "Devolución", "journal_id": invoice.journal_id.id})
        )
        action = reversal.refund_moves()
        credit_note = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(credit_note.move_type, "out_refund")
        self.assertEqual(credit_note.l10n_latam_document_type_id.code, "34")

    def test_r23_user_may_change_type(self):
        """R23: the type stays editable on the draft invoice."""
        order = self._tax_credit_order()
        invoice = order._create_invoices()
        invoice.l10n_latam_document_type_id = self.doc_types["32"]
        self.assertEqual(invoice.l10n_latam_document_type_id.code, "32")

    def test_r24_backend_field(self):
        """R24, acceptance test 19: the order form shows the kind and the confirmed
        buyer; a salesperson may change the kind until an invoice is posted."""
        order = self._tax_credit_order()
        self.assertEqual(
            dict(order._fields["l10n_do_ecf_receipt_kind"].selection)["31"],
            "Tax credit invoice (31)",
        )
        self.assertEqual(
            dict(order._fields["l10n_do_ecf_receipt_kind"].selection)["32"],
            "Consumer invoice (32)",
        )
        view = self.env.ref("l10n_do_ecf_website_sale.view_order_form")
        arch = view.arch
        self.assertIn('name="l10n_do_ecf_receipt_kind"', arch)
        self.assertIn('name="l10n_do_ecf_receipt_vat"', arch)
        self.assertIn('name="l10n_do_ecf_receipt_name"', arch)
        salesman = self.env["res.users"].create(
            {
                "name": "Vendedor Prueba",
                "login": "vendedor.prueba",
                "group_ids": [
                    (6, 0, [self.env.ref("sales_team.group_sale_salesman").id])
                ],
                "company_id": self.company.id,
                "company_ids": [(6, 0, self.company.ids)],
            }
        )
        with Form(order.with_user(salesman)) as form:
            self.assertEqual(form.l10n_do_ecf_receipt_vat, "199007001")
            self.assertEqual(form.l10n_do_ecf_receipt_name, "Ferretería Ejemplo SRL")
            form.l10n_do_ecf_receipt_kind = "32"
        invoice = order._create_invoices()
        self.assertEqual(invoice.l10n_latam_document_type_id.code, "32")
        self._post(invoice)
        self.assertTrue(order.l10n_do_ecf_receipt_locked)
        with Form(order.with_user(salesman)) as form:
            with self.assertRaises(AssertionError):
                form.l10n_do_ecf_receipt_kind = "31"
        with self.assertRaises(UserError):
            order.with_user(salesman).l10n_do_ecf_receipt_kind = "31"

    def test_r26_backend_quotation_unchanged(self):
        """R26, acceptance test 21: a quotation made in the backend has no kind and
        its invoice keeps l10n_do_ecf R7's type."""
        client = self.env["res.partner"].create(
            {
                "name": "Cliente Fijo SRL",
                "is_company": True,
                "vat": "199007001",
                "country_id": self.env.ref("base.do").id,
            }
        )
        order = self.env["sale.order"].create(
            {
                "partner_id": client.id,
                "order_line": [(0, 0, {"product_id": self.product_chair.id})],
            }
        )
        self.assertFalse(order.l10n_do_ecf_receipt_kind)
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertEqual(invoice.l10n_latam_document_type_id.code, "31")
        consumer = self._create_customer("Ana Backend", "anab@cliente.test")
        order = self.env["sale.order"].create(
            {
                "partner_id": consumer.id,
                "order_line": [(0, 0, {"product_id": self.product_chair.id})],
            }
        )
        order.action_confirm()
        self.assertEqual(
            order._create_invoices().l10n_latam_document_type_id.code, "32"
        )
