"""Bank and cash payments are booked when they are made (issue #163).

R36 dates a payment through its reconciliation with the document. Community books
every payment while `account.move._get_invoice_in_payment_state()` returns "paid".
OCA's account_payment_batch_oca makes it return "in_payment"; from then on Community
books a payment only when its method line names an outstanding account. The module
names one on the bank and cash method lines of Dominican companies.

Where account_payment_batch_oca is installed these tests run against it. Elsewhere
they switch Community to the same "in_payment" mode by patching that one method, so
they check the same thing in every database. account_payment_batch_oca is AGPL-3 and
stays out of the manifest (standards/licences.md).
"""

import importlib.util

from odoo.tests import tagged
from odoo.tools.misc import file_path

from .. import _post_init_hook
from ..models.account_payment_method_line import OUTSTANDING_ACCOUNT_XMLIDS
from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestOutstandingAccounts(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.batch_installed = "account.payment.order" in cls.env
        # As in AT-2/AT-3: ITBIS 18 % withheld in full and 15 % ISR (type 02).
        cls.t_withheld = cls.taxes(
            "tax_18_purch_serv", "ret_100_tax_person", "ret_15_income_person"
        )
        cls.t_serv = cls.taxes("tax_18_purch_serv")
        # Community's AccountTestInvoicingCommon names the outstanding accounts on
        # the first method lines of the test bank journal, which the DO chart does
        # not do. Bank payments here go through a journal created the way a user
        # creates one, and the chart's own journals are checked on a second company.
        cls.bank = cls.env["account.journal"].create(
            {"name": "Banco de prueba", "type": "bank", "code": "BNKT"}
        )
        other = cls.setup_other_company(name="Ficticia Dos SRL")
        cls.other_company = other["company"]
        cls.other_journals = (
            other["default_journal_bank"] | other["default_journal_cash"]
        )

    def setUp(self):
        super().setUp()
        if not self.batch_installed:
            # What account_payment_batch_oca changes in Community's booking.
            self.patch(
                self.registry["account.move"],
                "_get_invoice_in_payment_state",
                lambda self: "in_payment",
            )
        self.assertEqual(
            self.env["account.move"]._get_invoice_in_payment_state(), "in_payment"
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def outstanding(self, payment_type, company=None):
        chart = self.env["account.chart.template"].with_company(company or self.company)
        return chart.ref(OUTSTANDING_ACCOUNT_XMLIDS[payment_type])

    @staticmethod
    def method_lines(journals):
        return (
            journals.inbound_payment_method_line_ids
            | journals.outbound_payment_method_line_ids
        )

    def assert_outstanding_accounts(self, journals):
        lines = self.method_lines(journals)
        self.assertTrue(lines)
        for line in lines:
            self.assertEqual(
                line.payment_account_id,
                self.outstanding(line.payment_type, line.company_id),
                f"{line.display_name} ({line.payment_type})",
            )

    def make_withheld_bill(self, ncf, when):
        """AT-2's bill: 20,000.00 of fees from an individual, 17,000.00 to pay."""
        bill = self.bill(
            self.pedro, ncf, when, [(self.consulting, 20000.0, self.t_withheld)]
        )
        self.assertAlmostEqual(bill.amount_total, 17000.0)
        return bill

    def assert_booked(self, payments):
        for payment in payments:
            self.assertTrue(payment.move_id, "the payment has no journal entry")
            self.assertEqual(payment.move_id.state, "posted")
            self.assertTrue(payment.is_reconciled)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def test_chart_journals(self):
        """Issue #163: the bank and cash journals of a newly loaded DO chart book
        their payments on the outstanding accounts."""
        company = self.other_company
        self.assertEqual(company.chart_template, "do", "test setup")
        self.assertEqual(
            self.outstanding("inbound", company).name,
            "Outstanding Receipts",
            "test setup",
        )
        self.assertEqual(
            self.outstanding("outbound", company).name,
            "Outstanding Payments",
            "test setup",
        )
        self.assertEqual(len(self.other_journals), 2, "test setup")
        self.assert_outstanding_accounts(self.other_journals)
        self.assert_outstanding_accounts(self.bank | self.cash)

    def test_new_journals_and_lines(self):
        """Issue #163: journals created later get the accounts, and so do method
        lines added to a journal later; a line keeps an account it is given."""
        Journal = self.env["account.journal"]
        bank = Journal.create({"name": "Banco Dos", "type": "bank", "code": "BNK2"})
        cash = Journal.create({"name": "Caja Chica", "type": "cash", "code": "CSH2"})
        self.assert_outstanding_accounts(bank | cash)

        manual_out = self.env.ref("account.account_payment_method_manual_out")
        added = self.env["account.payment.method.line"].create(
            {
                "name": "Transferencia",
                "journal_id": bank.id,
                "payment_method_id": manual_out.id,
            }
        )
        self.assertEqual(added.payment_account_id, self.outstanding("outbound"))

        other = self.env["account.account"].create(
            {
                "name": "Pagos en tránsito",
                "code": "101099",
                "account_type": "asset_current",
                "reconcile": True,
            }
        )
        chosen = self.env["account.payment.method.line"].create(
            {
                "name": "Transferencia propia",
                "journal_id": bank.id,
                "payment_method_id": manual_out.id,
                "payment_account_id": other.id,
            }
        )
        self.assertEqual(chosen.payment_account_id, other)

        # A company may clear the account; it stays cleared.
        added.payment_account_id = False
        bank.name = "Banco Dos SRL"
        self.assertFalse(added.payment_account_id)

    def test_new_journal_in_form(self):
        """Issue #163: a journal created in a form shows the accounts before it
        is saved."""
        form = self.env["account.journal"].new({"name": "Banco Tres", "type": "bank"})
        self.assertTrue(form.outbound_payment_method_line_ids)
        for line in self.method_lines(form):
            self.assertEqual(
                line.payment_account_id, self.outstanding(line.payment_type)
            )

    def test_existing_companies_on_install_and_upgrade(self):
        """Issue #163: installing the module, or upgrading it to 19.0.1.1.0,
        names the accounts on the lines of existing Dominican companies that have
        none."""
        journals = self.bank | self.cash | self.other_journals
        lines = self.method_lines(journals)
        lines.payment_account_id = False
        _post_init_hook(self.env)
        self.assert_outstanding_accounts(journals)

        lines.payment_account_id = False
        path = file_path("l10n_do_dgii_formats/migrations/19.0.1.1.0/post-migration.py")
        spec = importlib.util.spec_from_file_location("l10n_do_dgii_163", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, "19.0.1.0.0")
        self.env.invalidate_all()
        self.assert_outstanding_accounts(journals)

    # ------------------------------------------------------------------
    # 606 rows (R36-R39, R42), as measured in the issue
    # ------------------------------------------------------------------

    def test_bank_payment_with_withholdings(self):
        """Issue #163, R37.1, R38, R39, R42: a bill paid by bank in its month
        reports field 7, its ITBIS and ISR withholdings and method 02."""
        bill = self.make_withheld_bill("B0100000701", "2026-07-10")
        payment = self.pay(bill, 17000.0, "2026-07-25", self.bank)
        self.assert_booked(payment)
        self.assertEqual(
            payment.move_id.line_ids.account_id & self.outstanding("outbound"),
            self.outstanding("outbound"),
        )
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, bill),
            [
                "00100000004|2|02|B0100000701||20260710|20260725|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertFalse(self.messages(july, bill, "error"))

    def test_cash_payment(self):
        """Issue #163, R36, R38, R42: a bill paid in cash reports field 7 and
        method 01."""
        bill = self.bill(
            self.suplidor,
            "B0100000702",
            "2026-03-05",
            [(self.consulting, 1000.0, self.t_serv)],
        )
        payment = self.pay(bill, 1180.0, "2026-03-20", self.cash)
        self.assert_booked(payment)
        report = self.report("606", "202603")
        self.assertEqual(
            self.rows(report, bill),
            [
                "131000002|1|02|B0100000702||20260305|20260320|1000.00||1000.00|"
                "180.00||||180.00||||||||01"
            ],
        )

    def test_partial_payments(self):
        """Issue #163, R36, R38: a bill paid in two parts is settled on the date
        of the second; after the first it is not settled yet."""
        bill = self.make_withheld_bill("B0100000703", "2026-07-10")
        first = self.pay(bill, 10000.0, "2026-07-15", self.bank)
        self.assert_booked(first)
        self.assertEqual(bill.payment_state, "partial")
        july = self.report("606", "202607")
        self.assertFalse(july.line_ids.filtered(lambda r: r.move_id == bill).f606_07)
        second = self.pay(bill, 7000.0, "2026-07-25", self.bank)
        self.assert_booked(second)
        self.assertIn(bill.payment_state, ("in_payment", "paid"))
        july.action_generate()
        self.assertEqual(
            self.rows(july, bill),
            [
                "00100000004|2|02|B0100000703||20260710|20260725|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertFalse(self.messages(july, bill, "error"))

    def test_paid_in_next_month(self):
        """Issue #163, R37.1, R38, R42: an October bill paid partly in October
        (October: no field 7, no withholdings, bank and credit give 07) and in full
        in November has its withholdings in a November withholding row that keeps
        the October document date."""
        bill = self.make_withheld_bill("B0100000704", "2026-10-10")
        self.assert_booked(self.pay(bill, 10000.0, "2026-10-20", self.bank))
        october = self.report("606", "202610")
        self.assertEqual(
            self.rows(october, bill),
            [
                "00100000004|2|02|B0100000704||20261010||20000.00||20000.00|"
                "3600.00||||3600.00||||||||07"
            ],
        )
        self.assert_booked(self.pay(bill, 7000.0, "2026-11-05", self.bank))
        november = self.report("606", "202611")
        self.assertEqual(
            self.rows(november, bill),
            [
                "00100000004|2|02|B0100000704||20261010|20261105|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertEqual(
            november.line_ids.filtered(lambda r: r.move_id == bill).kind, "withholding"
        )
        self.assertFalse(self.messages(november, bill, "error"))
