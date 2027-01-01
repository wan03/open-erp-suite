# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Invoices made by charges are valid e-CF: specs/payment_charge_request.md,
step 6, acceptance tests 80-82 (R57.1, R57.2, R62 with `l10n_do_ecf` R9 and
D3, R131-R132)."""

from odoo.tests import tagged

from odoo.addons.l10n_do_ecf.tools import xmltools

from .common import BRISA_RNC, ENTRY, ID_DOC, TOTALS, EcfChargeCommon

LOGGER = "odoo.addons.payment_charge_request.models.payment_charge_request"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestChargeEcfInvoices(EcfChargeCommon):
    def charge_invoice(self, charge):
        invoices = charge.sudo().charge_invoice_ids
        self.assertEqual(len(invoices), 1)
        return invoices

    # ------------------------------------------------------------------ 80

    def assert_test_80(self, charge, tx):
        """The invoice of test 80: a posted e-CF 31 of 5,900.00."""
        self.assertEqual(charge.state, "paid")
        invoice = self.charge_invoice(charge)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.partner_id, self.brisa)
        self.assertEqual(invoice.l10n_do_ecf_type_code, "31")
        self.assertRegex(invoice.l10n_do_ecf_encf, r"^E31\d{10}$")
        self.assertEqual(invoice.name, invoice.l10n_do_ecf_encf)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEqual(tx.payment_id.reconciled_invoice_ids, invoice)
        tree = self.xml_tree(invoice)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{ID_DOC}/eNCF": invoice.l10n_do_ecf_encf,
                "Encabezado/Emisor/RNCEmisor": "199000072",
                "Encabezado/Emisor/RazonSocialEmisor": "Muebles Coral SRL",
                "Encabezado/Comprador/RNCComprador": BRISA_RNC,
                "Encabezado/Comprador/RazonSocialComprador": "Hotel Brisa SRL",
                f"{TOTALS}/MontoGravadoTotal": "5000.00",
                f"{TOTALS}/MontoGravadoI1": "5000.00",
                f"{TOTALS}/ITBIS1": "18",
                f"{TOTALS}/TotalITBIS": "900.00",
                f"{TOTALS}/TotalITBIS1": "900.00",
                f"{TOTALS}/MontoTotal": "5900.00",
                "DescuentosORecargos": None,
            },
        )
        items = self.items(tree)
        self.assertEqual(len(items), 1)
        self.assertEqual(
            {
                name: items[0].findtext(name)
                for name in (
                    "NumeroLinea",
                    "IndicadorFacturacion",
                    "NombreItem",
                    "IndicadorBienoServicio",
                    "CantidadItem",
                    "MontoItem",
                )
            },
            {
                "NumeroLinea": "1",
                "IndicadorFacturacion": "1",
                "NombreItem": "Pago anticipado de cliente",
                "IndicadorBienoServicio": "2",
                "CantidadItem": "1.00",
                "MontoItem": "5000.00",
            },
        )
        description = items[0].findtext("DescripcionItem")
        self.assertIn(charge.name, description)
        self.assertIn("Juego de sillas (anticipo)", description)
        self.assertNoEmptyElements(tree)
        self.assertDgiiValid(tree, "31")

    def test_80_charge_without_order_is_ecf_31(self):
        """R57.1, `l10n_do_ecf` (test 80): policy `auto_post`; a charge
        without order for Hotel Brisa of 5,900.00, paid, gives a posted e-CF
        31 with one item "Pago anticipado de cliente", MontoGravadoTotal
        5,000.00, TotalITBIS 900.00, MontoTotal 5,900.00, valid for DGII's
        XSD."""
        self.set_policy("auto_post")
        charge = self.create_charge(partner=self.brisa)
        tx = self.pay(charge)
        self.assert_test_80(charge, tx)

    def test_80_paid_without_a_user_language(self):
        """R57.1, R49 (test 80): the payment is processed as Community's
        scheduled action and providers' notifications do it, by a user
        other than the salesperson and in no particular language. The e-CF
        is still written in the company's language: its item is "Pago
        anticipado de cliente"."""
        self.set_policy("auto_post")
        charge = self.create_charge(partner=self.brisa)
        tx = self.start_payment(charge, self.p_tarjeta)
        tx = tx.sudo().with_context(lang="en_US")
        tx._set_done()
        tx._post_process()
        self.assert_test_80(charge, tx)

    def test_80_salesperson_in_english(self):
        """R57.1, `l10n_do_ecf` (test 80, customer's language): Rosa works
        in English and a provider's notification with no language processes
        the payment. The e-CF reads as one made by hand for Hotel Brisa, in
        Spanish: its item is "Pago anticipado de cliente"."""
        self.rosa.lang = "en_US"
        self.set_policy("auto_post")
        charge = self.create_charge(partner=self.brisa)
        tx = self.pay_unattended(charge)
        self.assert_test_80(charge, tx)

    # ------------------------------------------------------------------ 81

    def test_81_order_down_payment_and_balance(self):
        """R57.2, `l10n_do_ecf` D3 (test 81): policy `auto_post`; S00010
        paid 11,800.00 through a charge. The down-payment invoice is an e-CF
        31 of 11,800.00; the order's later balance invoice deducts it with
        the discount entry of `l10n_do_ecf` R132 for 10,000.00, and its
        MontoTotal is 11,800.00."""
        self.set_policy("auto_post")
        order = self.create_order()
        charge = self.order_charge(order)
        self.assertEqual(charge.amount, 11800.0)
        tx = self.pay(charge)
        self.assertEqual(order.state, "sale")
        self.assertEqual(charge.state, "paid")
        deposit = self.charge_invoice(charge)
        self.assertEqual(self.order_invoices(order), deposit)
        self.assertEqual(deposit.state, "posted")
        self.assertEqual(deposit.l10n_do_ecf_type_code, "31")
        self.assertIn(deposit.payment_state, ("paid", "in_payment"))
        self.assertEqual(tx.payment_id.reconciled_invoice_ids, deposit)
        self.assertTrue(all(deposit.invoice_line_ids.mapped("is_downpayment")))
        tree = self.xml_tree(deposit)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{TOTALS}/MontoGravadoTotal": "10000.00",
                f"{TOTALS}/TotalITBIS": "1800.00",
                f"{TOTALS}/MontoTotal": "11800.00",
                "DescuentosORecargos": None,
            },
        )
        self.assertEqual(
            [item.findtext("MontoItem") for item in self.items(tree)], ["10000.00"]
        )
        self.assertDgiiValid(tree, "31")

        # The balance invoice, made later with Community's wizard.
        wizard = (
            self.env["sale.advance.payment.inv"]
            .sudo()
            .with_context(
                active_model="sale.order", active_ids=order.ids, active_id=order.id
            )
            .create({"advance_payment_method": "delivered"})
        )
        balance = wizard._create_invoices(order)
        self.assertTrue(self.deduction_lines(balance))
        balance.with_context(l10n_do_ecf_no_send=True).action_post()
        self.assertEqual(balance.state, "posted")
        self.assertEqual(balance.l10n_do_ecf_type_code, "31")
        self.assertAlmostEqual(balance.amount_total, 11800.0)
        tree = self.xml_tree(balance)
        self.assertEqual(
            [item.findtext("MontoItem") for item in self.items(tree)], ["20000.00"]
        )
        entries = self.entries(tree)
        self.assertEqual(len(entries), 1)
        self.assertEqual(
            {
                name: entries[0].findtext(name)
                for name in (
                    "NumeroLinea",
                    "TipoAjuste",
                    "DescripcionDescuentooRecargo",
                    "TipoValor",
                    "MontoDescuentooRecargo",
                    "IndicadorFacturacionDescuentooRecargo",
                )
            },
            {
                "NumeroLinea": "1",
                "TipoAjuste": "D",
                "DescripcionDescuentooRecargo": f"Anticipo {deposit.l10n_do_ecf_encf}",
                "TipoValor": "$",
                "MontoDescuentooRecargo": "10000.00",
                "IndicadorFacturacionDescuentooRecargo": "1",
            },
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoTotal": "10000.00",
                f"{TOTALS}/TotalITBIS": "1800.00",
                f"{TOTALS}/MontoTotal": "11800.00",
                f"{TOTALS}/MontoAvancePago": None,
            },
        )
        self.assertEqual(
            tree.findtext(f"{TOTALS}/MontoTotal"),
            xmltools.fmt_amount(balance.amount_total),
        )
        self.assertTrue(tree.findall(ENTRY))
        self.assertNoEmptyElements(tree)
        self.assertDgiiValid(tree, "31")

    def test_81_salesperson_in_english(self):
        """R57.2, `l10n_do_ecf` D3 (test 81, customer's language): Rosa works
        in English, "Mesa de comedor" has an English name, and providers'
        notifications with no language process both payments of S00010.
        The down-payment and final e-CF read in Hotel Brisa's Spanish."""
        self.rosa.lang = "en_US"
        self.mesa.with_context(lang="en_US").name = "Dining table"
        self.set_policy("auto_post")
        order = self.create_order()
        charge = self.order_charge(order)
        self.pay_unattended(charge)
        deposit = self.charge_invoice(charge)
        self.assertEqual(deposit.state, "posted")
        self.assertEqual(deposit.l10n_do_ecf_type_code, "31")
        tree = self.xml_tree(deposit)
        self.assertEqual(
            [item.findtext("NombreItem") for item in self.items(tree)], ["Anticipo"]
        )
        self.assertDgiiValid(tree, "31")

        rest = self.order_charge(order)
        self.assertEqual(rest.amount, 11800.0)
        self.pay_unattended(rest)
        final = self.charge_invoice(rest)
        self.assertEqual(final.state, "posted")
        self.assertEqual(final.l10n_do_ecf_type_code, "31")
        tree = self.xml_tree(final)
        self.assertEqual(
            [item.findtext("NombreItem") for item in self.items(tree)],
            ["Mesa de comedor"],
        )
        self.assertEqual(
            [
                entry.findtext("DescripcionDescuentooRecargo")
                for entry in self.entries(tree)
            ],
            [f"Anticipo {deposit.l10n_do_ecf_encf}"],
        )
        self.assertXmlValues(tree, {f"{TOTALS}/MontoTotal": "11800.00"})
        self.assertDgiiValid(tree, "31")

    # ------------------------------------------------------------------ 82

    def test_82_invoice_refused_by_ecf(self):
        """R62, `l10n_do_ecf` R9 (test 82): policy `auto_post`; a charge
        without order for Juan Pérez (no tax id) of 300,000.00, paid.
        `l10n_do_ecf` refuses a consumer invoice of 250,000.00 or more
        without the buyer's identification. The payment of 300,000.00 is
        posted, the invoice is a draft, the charge is `paid`, and the
        accounting contact's task starts with "No se pudo facturar el cobro
        COB/2027/" and carries `l10n_do_ecf`'s message, in Spanish."""
        self.set_policy("auto_post")
        self.set_settings(charge_accounting_user_id=self.carlos.id)
        charge = self.create_charge(partner=self.juan, amount=300000.0)
        with self.assertLogs(LOGGER, "WARNING") as logs:
            tx = self.pay(charge)
        self.assertIn("invoice not posted: No se puede emitir el e-CF", logs.output[0])
        self.assertEqual(charge.state, "paid")
        payment = tx.payment_id
        self.assertTrue(payment)
        self.assertEqual(payment.amount, 300000.0)
        self.assertEqual(payment.move_id.state, "posted")
        self.assertFalse(payment.reconciled_invoice_ids)
        invoice = self.charge_invoice(charge)
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.partner_id, self.juan)
        self.assertEqual(invoice.l10n_do_ecf_type_code, "32")
        self.assertAlmostEqual(invoice.amount_total, 300000.0)
        self.assertFalse(invoice.l10n_do_ecf_encf)
        self.assertFalse(invoice.l10n_do_ecf_document_ids)
        summaries = self.activity_summaries(charge, self.carlos)
        self.assertEqual(len(summaries), 1, summaries)
        summary = summaries[0]
        self.assertTrue(
            summary.startswith("No se pudo facturar el cobro COB/2027/"), summary
        )
        self.assertTrue(
            summary.startswith(f"No se pudo facturar el cobro {charge.name}: "), summary
        )
        message = self.post_ecf_error(invoice)
        self.assertIn("Faltan datos del comprador para el tipo 32", message)
        self.assertIn(message, summary)
        self.assertEqual(invoice.state, "draft")

    def test_82_fixed_buyer_then_posted(self):
        """R62, R58 (test 82): once the buyer's identification is added, the
        accounting contact posts the draft as an e-CF and it is reconciled
        with the payment of the charge."""
        self.set_policy("auto_post")
        charge = self.create_charge(partner=self.juan, amount=300000.0)
        with self.assertLogs(LOGGER, "WARNING"):
            tx = self.pay(charge)
        invoice = self.charge_invoice(charge)
        self.assertEqual(invoice.state, "draft")
        # A made-up RNC with a valid check digit.
        self.juan.with_context(no_vat_validation=True).vat = "199000099"
        invoice.with_context(l10n_do_ecf_no_send=True).action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEqual(tx.payment_id.reconciled_invoice_ids, invoice)
        tree = self.xml_tree(invoice)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Comprador/RNCComprador": "199000099",
                f"{TOTALS}/MontoTotal": "300000.00",
            },
        )
        self.assertDgiiValid(tree, invoice.l10n_do_ecf_type_code)
