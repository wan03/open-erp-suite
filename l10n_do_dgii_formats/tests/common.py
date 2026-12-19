import os

from odoo import Command
from odoo.tools.misc import file_open, file_path

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

FILES_DIR = "l10n_do_dgii_formats/tests/files"
# Set this variable to rewrite tests/files/ from the module's output instead of
# comparing with it (after a deliberate change of the expected rows).
WRITE_FILES_ENV = "L10N_DO_DGII_WRITE_FILES"


class DgiiCommon(AccountTestInvoicingCommon):
    """Common setup of the spec's acceptance tests: company "Ficticia SRL", RNC
    131000001, l10n_do chart, e-CF issuing off. Every value is fictional."""

    def own_findings(self, report):
        """Findings of this module only. Other modules may add their own report
        findings (e.g. l10n_do_rnc_registry_dgii_formats warns that DGII's taxpayer
        list was never imported); tests here check this module's rules."""
        return report.finding_ids.filtered(
            lambda f: not (f.message or "").startswith("supplier status")
        )

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.with_context(no_vat_validation=True).write(
            {"name": "Ficticia SRL", "vat": "131000001"}
        )
        cls.do = cls.env.ref("base.do")
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.tax_ref = ref
        cls.cash = cls.company_data["default_journal_cash"]
        cls.bank = cls.company_data["default_journal_bank"]
        cls.book_payments_on_outstanding_accounts(cls.cash | cls.bank)
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.suplidor = Partner.create(
            {
                "name": "Suplidor Uno SRL",
                "vat": "131000002",
                "country_id": cls.do.id,
                "is_company": True,
            }
        )
        cls.pedro = Partner.create(
            {"name": "Pedro Abogado", "vat": "00100000004", "country_id": cls.do.id}
        )
        cls.foreign = Partner.create(
            {
                "name": "Foreign Cloud Inc.",
                "vat": "US987654321",
                "country_id": cls.env.ref("base.us").id,
                "is_company": True,
            }
        )
        cls.cliente = Partner.create(
            {
                "name": "Cliente Dos SRL",
                "vat": "131000003",
                "country_id": cls.do.id,
                "is_company": True,
            }
        )
        cls.consumidor = Partner.create(
            {"name": "Consumidor Grande", "vat": "00100000003", "country_id": cls.do.id}
        )
        cls.sin_documento = Partner.create({"name": "Sin Documento"})
        cls.office = cls.env["product.category"].create(
            {"name": "Office", "l10n_do_dgii_expense_type": "09"}
        )
        cls.consulting = cls.env["product.product"].create(
            {"name": "Consulting", "type": "service", "l10n_do_dgii_expense_type": "02"}
        )
        cls.paper = cls.env["product.product"].create(
            {"name": "Paper", "type": "consu", "categ_id": cls.office.id}
        )
        cls.cloud = cls.env["product.product"].create(
            {
                "name": "Cloud licence",
                "type": "service",
                "l10n_do_dgii_expense_type": "02",
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def taxes(cls, *xmlids):
        return cls.env["account.tax"].union(*(cls.tax_ref(x) for x in xmlids))

    @classmethod
    def outstanding_account(cls, payment_type):
        """The account Community books a payment on when its method line names
        none (account.payment._get_outstanding_account)."""
        return cls.tax_ref(
            "account_journal_payment_debit_account_id"
            if payment_type == "inbound"
            else "account_journal_payment_credit_account_id"
        )

    @classmethod
    def book_payments_on_outstanding_accounts(cls, journals):
        """The tests' payments stand for payments booked when they are made: R36
        settles a document through its reconciliations. Community books every
        payment, on the outstanding account above when the method line names
        none. Once a module makes `account.move._get_invoice_in_payment_state()`
        return "in_payment" (OCA's account_payment_batch_oca does), Community
        books a payment only when its method line names an outstanding account,
        and a payment without a journal entry reconciles nothing (issue #156).
        Naming the same accounts on the method lines gives the same entries in
        both setups."""
        lines = (
            journals.inbound_payment_method_line_ids
            | journals.outbound_payment_method_line_ids
        )
        for line in lines.filtered(lambda line: not line.payment_account_id):
            line.payment_account_id = cls.outstanding_account(line.payment_type)

    def make_move(
        self,
        partner,
        ncf,
        when,
        lines,
        move_type="in_invoice",
        post=True,
        accounting_date=None,
        **values,
    ):
        """lines: (product or False, price, taxes) tuples."""
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": when,
                "date": accounting_date or when,
                "l10n_do_dgii_fiscal_number": ncf,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": product.id if product else False,
                            "name": product.name if product else "Line",
                            "quantity": 1,
                            "price_unit": price,
                            "tax_ids": [Command.set(taxes.ids if taxes else [])],
                        }
                    )
                    for product, price, taxes in lines
                ],
                **values,
            }
        )
        if post:
            move.action_post()
        return move

    def bill(self, partner, ncf, when, lines, **kwargs):
        return self.make_move(partner, ncf, when, lines, "in_invoice", **kwargs)

    def invoice(self, partner, ncf, when, lines, **kwargs):
        return self.make_move(partner, ncf, when, lines, "out_invoice", **kwargs)

    def pay(self, moves, amount, when, journal):
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=moves.ids)
            .create(
                {
                    "payment_date": when,
                    "journal_id": journal.id,
                    "amount": amount,
                    "group_payment": True,
                }
            )
        )
        payments = wizard._create_payments()
        # See book_payments_on_outstanding_accounts(): without a journal entry
        # the payment would leave the document open.
        self.assertTrue(
            all(payments.mapped("move_id")), "the test payment has no journal entry"
        )
        return payments

    def reverse(self, move, when, **values):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create({"date": when, "journal_id": move.journal_id.id})
        )
        action = wizard.refund_moves()
        note = self.env["account.move"].browse(action["res_id"])
        if values:
            note.write(values)
        return note

    def set_lines(self, move, lines):
        move.invoice_line_ids = [Command.clear()] + [
            Command.create(
                {
                    "product_id": product.id if product else False,
                    "name": product.name if product else "Line",
                    "quantity": 1,
                    "price_unit": price,
                    "tax_ids": [Command.set(taxes.ids if taxes else [])],
                }
            )
            for product, price, taxes in lines
        ]

    @staticmethod
    def reconcile(*moves):
        lines = moves[0].line_ids.browse()
        for move in moves:
            lines |= move.line_ids.filtered(
                lambda line: line.account_id.account_type
                in ("asset_receivable", "liability_payable")
                and not line.reconciled
            )
        lines.reconcile()

    def report(self, fmt, period, generate=True):
        report = self.env["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": fmt, "period": period}
        )
        if generate:
            report.action_generate()
        return report

    @staticmethod
    def rows(report, move=None):
        lines = report.line_ids
        if move:
            lines = lines.filtered(lambda line: line.move_id == move)
        return lines.mapped("line_text")

    @staticmethod
    def messages(report, move=None, severity=None):
        findings = report.finding_ids
        if move:
            findings = findings.filtered(lambda f: f.line_id.move_id in move)
        if severity:
            findings = findings.filtered(lambda f: f.severity == severity)
        return findings.mapped("message")

    def assert_dgii_file(self, report, test_id):
        """The report built a file, byte for byte the one kept in
        tests/files/<test_id>/ under DGII's file name, so that the maintainer can
        feed the committed files to DGII's pre-validator (issue #19)."""
        self.assertTrue(report.attachment_id, f"{test_id}: no file was built")
        self.assertEqual(report.attachment_id.name, report.file_name)
        relative = f"{FILES_DIR}/{test_id}/{report.file_name}"
        if os.environ.get(WRITE_FILES_ENV):
            folder = os.path.join(file_path(FILES_DIR), test_id)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, report.file_name), "wb") as stream:
                stream.write(report.attachment_id.raw)
        with file_open(relative, "rb") as stream:
            self.assertEqual(report.attachment_id.raw, stream.read(), relative)
