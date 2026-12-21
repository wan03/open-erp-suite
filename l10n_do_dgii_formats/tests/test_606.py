from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class Test606(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_serv = cls.taxes("tax_18_purch_serv")
        cls.t_goods = cls.taxes("tax_18_purch")
        # AT-2, AT-3: Community's ISR on fees (15 %, type 02), which R96 allows from
        # period 202607.
        cls.t_withheld = cls.taxes(
            "tax_18_purch_serv", "ret_100_tax_person", "ret_15_income_person"
        )

    def bill_at1(self):
        return self.bill(
            self.suplidor,
            "B0100000123",
            "2026-03-10",
            [
                (self.consulting, 10000.0, self.t_serv),
                (self.paper, 5000.0, self.t_goods),
            ],
        )

    def test_at01_basic_row(self):
        """AT-1 (R4, R8, R11, R22-R23, R26-R28, R34-R35, R42, R71-R75): basic 606
        row, exact file bytes."""
        move = self.bill_at1()
        self.assertEqual(move.l10n_do_dgii_expense_type, "02")
        report = self.report("606", "202603")
        self.assertEqual(report.state, "generated")
        self.assertFalse(self.own_findings(report).mapped("message"))
        self.assertEqual(report.file_name, "DGII_F_606_199009001_202603.TXT")
        self.assertEqual(report.attachment_id.name, "DGII_F_606_199009001_202603.TXT")
        self.assertEqual(
            report.attachment_id.raw,
            b"606|199009001|202603|1\r\n"
            b"199009002|1|02|B0100000123||20260310||10000.00|5000.00|15000.00|"
            b"2700.00||||2700.00||||||||04",
        )
        self.assert_dgii_file(report, "at01")

    def make_at2(self, ncf="B0100000050", when="2026-07-20"):
        return self.bill(
            self.pedro, ncf, when, [(self.consulting, 20000.0, self.t_withheld)]
        )

    def test_at02_paid_next_month_with_withholdings(self):
        """AT-2 (R37.1, R38, R39, R96, R100): withholdings appear in the month of
        payment, in a withholding row that keeps the original document date. 15 %
        ISR under type 02 is exactly the limit from 202607."""
        move = self.make_at2()
        self.assertAlmostEqual(move.amount_total, 17000.0)
        self.pay(move, 17000.0, "2026-08-05", self.bank)
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "99920000004|2|02|B0100000050||20260720||20000.00||20000.00|"
                "3600.00||||3600.00||||||||04"
            ],
        )
        # R100 (Q18): unpaid, so no ISR is required yet.
        self.assertFalse(self.messages(july, move, "error"))
        self.assert_dgii_file(july, "at02_202607")
        august = self.report("606", "202608")
        self.assertEqual(
            self.rows(august, move),
            [
                "99920000004|2|02|B0100000050||20260720|20260805|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertEqual(august.line_ids.kind, "withholding")
        self.assertFalse(self.messages(august, move, "error"))
        self.assert_dgii_file(august, "at02_202608")
        september = self.report("606", "202609")
        self.assertFalse(self.rows(september, move))

    def test_at03_paid_same_month(self):
        """AT-3 (R38, R42, R96): paid in cash in the same month, 15 % ISR in a
        202607 report."""
        move = self.make_at2("B0100000051", "2026-07-10")
        self.pay(move, 17000.0, "2026-07-25", self.cash)
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "99920000004|2|02|B0100000051||20260710|20260725|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||01"
            ],
        )
        self.assertFalse(self.messages(july, move, "error"))
        self.assert_dgii_file(july, "at03")
        august = self.report("606", "202608")
        self.assertFalse(self.rows(august, move))

    def test_at04_supplier_credit_note(self):
        """AT-4 (R18, R19, R42, R48, R64): a credit note created by reversal, its
        modified NCF pre-filled, both rows, totals with the note subtracted."""
        bill = self.bill(
            self.suplidor,
            "B0100000200",
            "2026-03-02",
            [(self.paper, 10000.0, self.t_goods)],
        )
        self.assertAlmostEqual(bill.amount_total, 11800.0)
        note = self.reverse(bill, "2026-03-25")
        self.assertEqual(note.move_type, "in_refund")
        self.assertEqual(note.l10n_do_dgii_modified_fiscal_number, "B0100000200")
        self.set_lines(note, [(self.paper, 1000.0, self.t_goods)])
        note.write(
            {"invoice_date": "2026-03-25", "l10n_do_dgii_fiscal_number": "B0400000007"}
        )
        note.action_post()
        self.reconcile(bill, note)
        report = self.report("606", "202603")
        self.assertEqual(
            report.line_ids.mapped("line_text"),
            [
                "199009002|1|09|B0100000200||20260302|||10000.00|10000.00|1800.00||||"
                "1800.00||||||||07",
                "199009002|1|09|B0400000007|B0100000200|20260325|||1000.00|1000.00|"
                "180.00||||180.00||||||||06",
            ],
        )
        total = report.total_ids.filtered(lambda t: t.field_name == "f606_10")
        self.assertAlmostEqual(total.amount, 9000.0)
        self.assert_dgii_file(report, "at04")
        # R64: the modified NCF was never reported.
        note.l10n_do_dgii_modified_fiscal_number = "B0100000999"
        report.action_generate()
        self.assertIn(
            "the modified NCF B0100000999 has not been reported in 606",
            self.messages(report, note, "warning"),
        )
        self.assertTrue(report.attachment_id)

    def test_at05_classification_precedence(self):
        """AT-5 (R9, R23, R24, R30): account before partner, manual value kept after
        posting, tie to the lowest code, ITBIS carried to cost."""
        expense_account = self.company_data["default_account_expense"].copy(
            {"l10n_do_dgii_expense_type": "07"}
        )
        partner = self.suplidor.copy({"l10n_do_dgii_expense_type": "05"})
        with Form(
            self.env["account.move"].with_context(default_move_type="in_invoice")
        ) as form:
            form.partner_id = partner
            form.invoice_date = "2026-03-05"
            with form.invoice_line_ids.new() as line:
                line.name = "Bank fee"
                line.account_id = expense_account
                line.price_unit = 100.0
                line.tax_ids.clear()
        move = form.record
        self.assertEqual(move.l10n_do_dgii_expense_type, "07")
        expense_account.l10n_do_dgii_expense_type = False
        move.invoice_line_ids.price_unit = 110.0
        self.assertEqual(move.l10n_do_dgii_expense_type, "05")
        move.l10n_do_dgii_expense_type = "03"
        move.l10n_do_dgii_fiscal_number = "B0100000401"
        move.action_post()
        copy = move.copy()
        copy.invoice_line_ids.product_id = self.consulting
        self.assertEqual(copy.l10n_do_dgii_expense_type, "02")
        self.assertEqual(move.l10n_do_dgii_expense_type, "03")
        # R24: still editable after posting.
        move.l10n_do_dgii_expense_type = "04"
        self.assertEqual(move.l10n_do_dgii_expense_type, "04")

        tie = self.bill(
            self.suplidor,
            "B0100000402",
            "2026-03-06",
            [
                (self.consulting, 1000.0, self.t_serv),
                (self.paper, 1000.0, self.t_goods),
            ],
            post=False,
        )
        self.assertEqual(tie.l10n_do_dgii_expense_type, "02")

        cost = self.bill(
            self.suplidor,
            "E310000000077",
            "2026-03-11",
            [(self.paper, 8000.0, self.taxes("tax_18_property_cost"))],
        )
        report = self.report("606", "202603")
        self.assertEqual(
            self.rows(report, cost),
            [
                "199009002|1|09|E310000000077||20260311|||8000.00|8000.00|1440.00|||"
                "1440.00|0.00||||||||04"
            ],
        )
        self.assert_dgii_file(report, "at05")
        # R9: the draft bill is not reported.
        self.assertEqual(tie.state, "draft")
        self.assertFalse(self.rows(report, tie))

    def test_at06_missing_rnc_and_classification(self):
        """AT-6 (R57, R60, R61): errors block the file until fixed."""
        Partner = self.env["res.partner"].with_context(no_vat_validation=True)
        nobody = Partner.create({"name": "Suplidor Sin RNC"})
        first = self.bill(
            nobody, "B0100000999", "2026-03-12", [(self.paper, 100.0, False)]
        )
        product = self.env["product.product"].create({"name": "Thing", "type": "consu"})
        second = self.bill(
            self.suplidor, "B0100000998", "2026-03-12", [(product, 100.0, False)]
        )
        self.assertFalse(second.l10n_do_dgii_expense_type)
        report = self.report("606", "202603")
        self.assertIn("identification missing", self.messages(report, first, "error"))
        self.assertIn("expense type missing", self.messages(report, second, "error"))
        missing_id = report.finding_ids.filtered(
            lambda f: f.message == "identification missing"
        )
        self.assertEqual(missing_id.record_ref, nobody)
        missing_type = report.finding_ids.filtered(
            lambda f: f.message == "expense type missing"
        )
        self.assertEqual(missing_type.record_ref, second)
        self.assertFalse(report.attachment_id)
        nobody.with_context(no_vat_validation=True).vat = "199009004"
        second.l10n_do_dgii_expense_type = "09"
        report.action_generate()
        self.assertFalse(report.finding_ids.filtered(lambda f: f.severity == "error"))
        self.assert_dgii_file(report, "at06")

    def test_at07_fiscal_number_format(self):
        """AT-7 (R15, R59): normalisation, refused shapes, type not accepted."""
        move = self.bill(
            self.suplidor, False, "2026-03-10", [(self.paper, 100.0, False)], post=False
        )
        move.l10n_do_dgii_fiscal_number = "b01-0000-0123"
        self.assertEqual(move.l10n_do_dgii_fiscal_number, "B0100000123")
        with self.assertRaises(ValidationError):
            move.l10n_do_dgii_fiscal_number = "B01123"
        with self.assertRaises(ValidationError):
            move.l10n_do_dgii_fiscal_number = "E3100000001"
        move.l10n_do_dgii_fiscal_number = "E460000000001"
        move.action_post()
        report = self.report("606", "202603")
        self.assertIn("NCF type 46 not accepted by 606", self.messages(report, move))

    def test_at08_duplicate_ncf(self):
        """AT-8 (R17, R59): duplicates are refused on posting, allowed for another
        supplier, and caught in the file when written behind the constraint."""
        first = self.bill_at1()
        with self.assertRaisesRegex(UserError, first.name):
            self.bill(
                self.suplidor, "B0100000123", "2026-03-11", [(self.paper, 10.0, False)]
            )
        other = self.bill(
            self.pedro, "B0100000123", "2026-03-11", [(self.consulting, 10.0, False)]
        )
        report = self.report("606", "202603")
        self.assertFalse(report.finding_ids.filtered(lambda f: f.severity == "error"))
        self.assert_dgii_file(report, "at08")
        third = self.bill(
            self.suplidor, "B0100000124", "2026-03-12", [(self.paper, 10.0, False)]
        )
        self.env.cr.execute(
            "UPDATE account_move SET l10n_do_dgii_fiscal_number = %s WHERE id = %s",
            ("B0100000123", third.id),
        )
        third.invalidate_recordset()
        report.action_generate()
        for move in (first, third):
            self.assertTrue(
                any(m.startswith("NCF repeated") for m in self.messages(report, move))
            )
        self.assertFalse(
            any(m.startswith("NCF repeated") for m in self.messages(report, other))
        )

    def payment_entry(self, partner, when, payable_amount, isr_amount, base):
        """A payment journal entry that withholds ISR at payment time (R37.2), as
        Community's l10n_account_withholding_tax writes it."""
        tax = self.tax_ref("ret_15_income_person")
        repartition = tax.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        payable = partner.with_company(self.company).property_account_payable_id
        return self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.bank.id,
                "date": when,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": payable.id,
                            "partner_id": partner.id,
                            "debit": payable_amount,
                            "name": "Payment",
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.bank.default_account_id.id,
                            "credit": payable_amount - isr_amount,
                            "name": "Payment",
                        }
                    ),
                    Command.create(
                        {
                            "account_id": repartition.account_id.id
                            or self.company_data["default_account_tax_purchase"].id,
                            "credit": isr_amount,
                            "name": tax.name,
                            "tax_repartition_line_id": repartition.id,
                            "tax_base_amount": base,
                        }
                    ),
                ],
            }
        )

    def test_at09_withholding_at_payment_time(self):
        """AT-9 (R37.2, R96): ISR withheld on the payment entry, shared among the
        bills it pays in proportion to the reconciled amounts; each share is within
        its row's limit (15 % of field 8 from 202607)."""
        bill = self.bill(
            self.pedro,
            "B0100000060",
            "2026-07-15",
            [(self.consulting, 10000.0, self.t_serv)],
        )
        entry = self.payment_entry(self.pedro, "2026-08-02", 11800.0, 1500.0, 10000.0)
        entry.action_post()
        self.reconcile(bill, entry)
        august = self.report("606", "202608")
        line = august.line_ids.filtered(lambda r: r.move_id == bill)
        self.assertEqual(line.kind, "withholding")
        self.assertEqual(line.f606_07, "20260802")
        self.assertEqual(line.f606_17, "02")
        self.assertEqual(line.f606_18, "1500.00")
        self.assertFalse(self.messages(august, bill, "error"))

        first = self.bill(
            self.pedro,
            "B0100000062",
            "2026-07-16",
            [(self.consulting, 10000.0, self.t_serv)],
        )
        second = self.bill(
            self.pedro,
            "B0100000063",
            "2026-07-16",
            [(self.consulting, 5000.0, self.t_serv)],
        )
        entry = self.payment_entry(self.pedro, "2026-08-03", 17700.0, 2250.0, 15000.0)
        entry.action_post()
        self.reconcile(first, second, entry)
        august.action_generate()
        by_move = {line.move_id: line for line in august.line_ids}
        self.assertEqual(by_move[first].f606_18, "1500.00")
        self.assertEqual(by_move[second].f606_18, "750.00")
        self.assertEqual(by_move[first].kind, "withholding")
        self.assertFalse(self.messages(august, first | second, "error"))

    def test_at10_mismatched_totals_and_unclassified_tax(self):
        """AT-10 (R29, R33, R62)."""
        tax = self.env["account.tax"].create(
            {
                "name": "Test fee 3 %",
                "amount": 3.0,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "company_id": self.company.id,
                "country_id": self.do.id,
            }
        )
        self.assertFalse(tax.l10n_do_dgii_category)
        move = self.bill(
            self.suplidor, "B0100000700", "2026-03-10", [(self.consulting, 1000.0, tax)]
        )
        report = self.report("606", "202603")
        messages = self.messages(report, move, "error")
        self.assertIn("tax Test fee 3 % has no DGII category", messages)
        self.assertIn(
            "amounts by kind do not add up to the document total: 1,030.00 expected, "
            "1,000.00 found",
            messages,
        )
        self.assertFalse(report.attachment_id)
        tax.l10n_do_dgii_category = "other"
        report.action_generate()
        self.assertFalse(self.messages(report, move, "error"))
        self.assertEqual(report.line_ids.f606_21, "30.00")
        self.assert_dgii_file(report, "at10")
