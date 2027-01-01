# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""T28 (d) and (e): deposits and e-CF (R121 to R124)."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools.misc import formatLang

from .common import ENTRY, ID_DOC, ITEM, REFERENCE, TOTALS, EcfRentalCommon, local


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEcfDepositGuarantee(EcfRentalCommon):
    def test_t28_d_guarantee_no_ecf(self):
        """T28 (d), R121: under L1 "guarantee", receiving, applying and
        refunding a deposit make no customer invoice or credit note: the
        only fiscal document is the charge invoice, and the receipt says it
        is not a fiscal document."""
        order, _rental = self._ra_do()
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.tax_treatment, "guarantee")
        self.assertFalse(self._fiscal_moves())
        self.assertTrue(deposit.payment_ids.rental_deposit_receipt_attachment_id)
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "rental_deposit.action_report_rental_deposit_receipt",
                deposit.payment_ids.ids,
            )[0]
            .decode()
        )
        self.assertIn("This receipt is not a fiscal document.", html)
        charges = self._return(order, "2027-03-04 10:00")
        invoice = self._invoice_charges(charges, "2027-03-04 11:00")
        self._settle(deposit, at="2027-03-05 10:00", journal=self.bank)
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 1888.0)
        self.assertEqual(deposit.amount_refunded, 8112.0)
        self.assertEqual(self._fiscal_moves(), invoice)
        self.assertEqual(
            self.env["l10n_do_ecf.document"].search(
                [("company_id", "=", self.company.id)]
            ),
            invoice.l10n_do_ecf_document_ids,
        )
        if "l10n_do_dgii.report" in self.env:
            # T28 (d): with l10n_do_dgii_formats, the 607 of March 2027 has
            # the charge invoice only (e-CF sales are summed by type there).
            report = self.env["l10n_do_dgii.report"].create(
                {"company_id": self.company.id, "format": "607", "period": "202703"}
            )
            report.action_generate()
            self.assertFalse(report.line_ids.move_id - invoice)
            self.assertEqual(sum(report.ecf_ids.mapped("document_count")), 1)
            self.assertEqual(sum(report.ecf_ids.mapped("amount_invoiced")), 1600.0)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEcfDepositFiscalDocument(EcfRentalCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # T28 (e): L1 "fiscal document", the deposit product with ITBIS 18 %
        cls._choose_legal_settings(cls.company, deposit="fiscal_document")
        cls.company._rental_deposit_setup()
        cls.company.rental_deposit_product_id.taxes_id = [Command.set(cls.tax_18.ids)]
        cls.env["res.lang"]._activate_lang("es_419")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_rental"], ["es_419"], overwrite=True
        )

    def _so_a_fiscal(self):
        """SO-A for the customer with an RNC, confirmed on 2027-02-25: its
        deposit invoice, paid in "Banco" on 2027-02-28; delivered on
        2027-03-01 09:00."""
        order = self._so_a(partner=self.constructora)
        deposit = order.rental_deposit_id
        invoice = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "invoice"
        )
        self._register(deposit, journal=self.bank)
        self._deliver(order, "2027-03-01 09:00")
        return order, deposit, invoice

    def _credit_note(self, deposit):
        return deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "settlement"
        )

    def test_t28_e_deposit_invoice(self):
        """T28 (e), R120, R122: the deposit invoice is an e-CF 31 of
        10,000.00, ITBIS included, whose line is no down payment and is
        linked to no order line."""
        _order, deposit, invoice = self._so_a_fiscal()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.l10n_do_ecf_type_code, "31")
        self.assertEqual(invoice.invoice_date.isoformat(), "2027-02-25")
        self.assertEqual(invoice.amount_untaxed, 8474.58)
        self.assertEqual(invoice.amount_tax, 1525.42)
        line = invoice.invoice_line_ids
        self.assertFalse(line.is_downpayment)
        self.assertFalse(line.sale_line_ids)
        self.assertEqual(line.account_id, self.deposit_account)
        self.assertEqual(deposit.state, "paid")
        tree = self._ecf(invoice)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/IndicadorFacturacion": "1",
                f"{TOTALS}/MontoGravadoI1": "8474.58",
                f"{TOTALS}/TotalITBIS1": "1525.42",
                f"{TOTALS}/MontoTotal": "10000.00",
            },
        )

    def test_t28_e_order_invoice_no_advance(self):
        """T28 (e), R122: SO-A's own invoice deducts nothing for the
        deposit: no "Anticipo" entry and no MontoAvancePago."""
        order, _deposit, _invoice = self._so_a_fiscal()
        self._return_all(order)
        with freeze_time(local("2027-03-04 09:00")):
            order_invoice = order._create_invoices()
            self._post(order_invoice)
        self.assertFalse(order_invoice.invoice_line_ids.filtered("is_downpayment"))
        self.assertEqual(order_invoice.amount_total, 10620.0)
        tree = self._ecf(order_invoice)
        self.assertFalse(tree.findall(ENTRY))
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "9000.00",
                f"{TOTALS}/TotalITBIS1": "1620.00",
                f"{TOTALS}/MontoTotal": "10620.00",
                f"{TOTALS}/MontoAvancePago": None,
                f"{TOTALS}/ValorPagar": None,
            },
        )

    def test_t28_e_settle_after_20_days(self):
        """T28 (e), R123: settled 20 days after the deposit invoice: an e-CF
        34 referencing it, IndicadorNotaCredito 0, ITBIS returned; no
        message of R124 and no difference."""
        order, deposit, invoice = self._so_a_fiscal()
        self._return_all(order)
        wizard = self._settle_wizard(deposit, at="2027-03-17 10:00")
        wizard.date = "2027-03-17"
        self.assertFalse(wizard.l10n_do_ecf_late_message)
        self.assertFalse(wizard.difference_message)
        self.assertEqual(wizard.amount_refund, 10000.0)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-03-17 10:00")):
            wizard.action_confirm()
        credit_note = self._credit_note(deposit)
        self.assertEqual(credit_note.reversed_entry_id, invoice)
        self.assertEqual(credit_note.l10n_do_ecf_type_code, "34")
        self.assertEqual(credit_note.amount_total, 10000.0)
        self.assertEqual(credit_note.amount_tax, 1525.42)
        self.assertEqual(deposit.amount_difference, 0.0)
        self.assertFalse(
            deposit.move_ids.filtered(lambda m: m.rental_deposit_role == "difference")
        )
        tree = self._ecf(credit_note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "34",
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{REFERENCE}/NCFModificado": invoice.l10n_do_ecf_encf,
                f"{REFERENCE}/FechaNCFModificado": "25-02-2027",
                f"{TOTALS}/MontoGravadoI1": "8474.58",
                f"{TOTALS}/TotalITBIS1": "1525.42",
                f"{TOTALS}/MontoTotal": "10000.00",
            },
        )
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 10000.0)
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(credit_note.amount_residual, 0.0)
        self.assertIn(credit_note.payment_state, ("paid", "in_payment"))

    def test_t28_e_settle_after_45_days(self):
        """T28 (e), R123, R124, R103.4: settled 45 days after the deposit
        invoice, with a 1,888.00 charge invoice: the wizard warns that the
        ITBIS (1,525.42) is not returned; the credit note has no ITBIS
        (8,474.58), IndicadorNotaCredito 1; the company bears the difference
        (Dr 61099000 / Cr receivable); the customer gets back all that is
        not applied."""
        order, deposit, invoice = self._so_a_fiscal()
        charges = self._return(order, "2027-03-04 10:00")
        charge_invoice = self._invoice_charges(charges, "2027-03-04 11:00")
        self.assertEqual(charge_invoice.amount_total, 1888.0)
        wizard = self._settle_wizard(deposit, at="2027-04-11 10:00")
        wizard.date = "2027-04-11"
        itbis = formatLang(self.env, 1525.42, currency_obj=deposit.currency_id)
        self.assertEqual(
            wizard.l10n_do_ecf_late_message,
            f"The deposit invoice {invoice.l10n_do_ecf_encf} is more than 30 days "
            f"old: the credit note does not return the ITBIS ({itbis}). The "
            "difference is borne by the company (Reglamento 293-11, arts. 8 "
            "and 28).",
        )
        self.assertIn(itbis, wizard.difference_message)
        # T27 (R6): the same message in Spanish, as the spec words it
        es = deposit.with_context(lang="es_419")
        itbis_es = formatLang(es.env, 1525.42, currency_obj=deposit.currency_id)
        self.assertEqual(
            es._l10n_do_ecf_rental_late_message(wizard.date),
            f"La factura del depósito {invoice.l10n_do_ecf_encf} tiene más de 30 "
            f"días: la nota de crédito no devuelve el ITBIS ({itbis_es}). La "
            "diferencia queda a cargo de la empresa (Reglamento 293-11, arts. 8 "
            "y 28).",
        )
        self.assertEqual(wizard.line_ids.move_id, charge_invoice)
        self.assertEqual(wizard.line_ids.amount_apply, 1888.0)
        self.assertEqual(wizard.amount_refund, 8112.0)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-04-11 10:00")):
            wizard.action_confirm()
        credit_note = self._credit_note(deposit)
        self.assertEqual(credit_note.reversed_entry_id, invoice)
        self.assertFalse(credit_note.invoice_line_ids.tax_ids)
        self.assertEqual(credit_note.amount_total, 8474.58)
        self.assertEqual(credit_note.invoice_line_ids.account_id, self.deposit_account)
        tree = self._ecf(credit_note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "34",
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{REFERENCE}/NCFModificado": invoice.l10n_do_ecf_encf,
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{TOTALS}/MontoExento": "8474.58",
                f"{TOTALS}/TotalITBIS1": None,
                f"{TOTALS}/MontoTotal": "8474.58",
            },
        )
        entry = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "difference"
        )
        receivable = self.constructora.with_company(
            self.company
        ).property_account_receivable_id
        self.assertEqual(
            self._lines_by_account(entry),
            {
                ("61099000", self.env["res.partner"]): (1525.42, 0.0),
                (receivable.code, self.constructora): (0.0, 1525.42),
            },
        )
        self.assertEqual(deposit.amount_difference, 1525.42)
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 8112.0)
        # R103.2: the charge invoice is settled by the credit note (Community
        # calls an invoice matched by a credit note "reversed").
        self.assertEqual(charge_invoice.amount_residual, 0.0)
        self.assertIn(
            credit_note,
            charge_invoice.line_ids.matched_credit_ids.credit_move_id.move_id,
        )
        self.assertEqual(credit_note.amount_residual, 0.0)
        self.assertEqual(deposit.amount_applied, 1888.0)
        self.assertEqual(deposit.amount_refunded, 8112.0)
        self.assertEqual(deposit.state, "settled")

    def test_r97_decrease_is_ecf_34(self):
        """R97, R120, R123: a lower required deposit under "fiscal document"
        makes a credit note: an e-CF 34 that references the deposit invoice,
        within 30 days, with its ITBIS."""
        order = self._so_a(partner=self.constructora)
        deposit = order.rental_deposit_id
        invoice = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "invoice"
        )
        with freeze_time(local("2027-02-27 10:00")):
            order.with_user(self.user_mgr).write(
                {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 9000.0}
            )
        decrease = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "decrease"
        )
        self.assertEqual(decrease.state, "posted")
        self.assertEqual(decrease.l10n_do_ecf_type_code, "34")
        self.assertEqual(decrease.amount_total, 1000.0)
        self.assertEqual(invoice.amount_residual, 9000.0)
        tree = self._ecf(decrease)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "34",
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{REFERENCE}/NCFModificado": invoice.l10n_do_ecf_encf,
                f"{REFERENCE}/FechaNCFModificado": "25-02-2027",
                f"{TOTALS}/TotalITBIS1": "152.54",
                f"{TOTALS}/MontoTotal": "1000.00",
            },
        )
        self.assertEqual(deposit.amount_required, 9000.0)

    def test_r97_decrease_after_30_days_refused(self):
        """R97, l10n_do_ecf R123: a lower required deposit more than 30 days
        after a deposit invoice with ITBIS would need a credit note without
        ITBIS; the spec does not say who bears that ITBIS, so the change is
        refused with l10n_do_ecf's message and nothing is posted."""
        # TODO(.fleet/questions.md, question 1): refuse, or credit without
        # ITBIS and post the difference as R103.4 does?
        order = self._so_a(partner=self.constructora)
        deposit = order.rental_deposit_id
        with (
            freeze_time(local("2027-04-01 10:00")),
            self.assertRaisesRegex(UserError, "more than 30 days"),
            self.env.cr.savepoint(),
        ):
            order.with_user(self.user_mgr).write(
                {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 9000.0}
            )
        self.env.invalidate_all()
        self.assertFalse(
            deposit.move_ids.filtered(lambda m: m.rental_deposit_role == "decrease")
        )
        self.assertEqual(deposit.amount_required, 10000.0)

    def test_r124_no_message_without_ecf(self):
        """R124: no message when the deposit invoice carries no ITBIS."""
        self.company.rental_deposit_product_id.taxes_id = False
        order, deposit, invoice = self._so_a_fiscal()
        self.assertFalse(invoice.amount_tax)
        self._return_all(order)
        wizard = self._settle_wizard(deposit, at="2027-04-11 10:00")
        wizard.date = "2027-04-11"
        self.assertFalse(wizard.l10n_do_ecf_late_message)
        self.assertFalse(wizard.difference_message)
