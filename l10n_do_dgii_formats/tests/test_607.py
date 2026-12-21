from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class Test607(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_sale = cls.taxes("tax_18_sale")
        cls.t_gov = cls.taxes("tax_18_sale", "ret_5_income_gov")

    def invoice_at11(self):
        move = self.invoice(
            self.cliente,
            "B0100000001",
            "2026-03-05",
            [(self.consulting, 50000.0, self.t_gov)],
        )
        self.assertAlmostEqual(move.amount_total, 56500.0)
        self.pay(move, 56500.0, "2026-03-28", self.bank)
        return move

    def test_at11_basic_607(self):
        """AT-11 (R5, R13, R25, R37.1, R43): ISR withheld by a government customer,
        exact file."""
        self.invoice_at11()
        report = self.report("607", "202603")
        self.assertEqual(report.file_name, "DGII_F_607_199009001_202603.txt")
        self.assertEqual(
            report.attachment_id.raw,
            b"607|199009001|202603|1\r\n"
            b"199009003|1|B0100000001||1|20260305|20260328|50000.00|9000.00|||"
            b"2500.00||||||59000.00|||||",
        )
        self.assert_dgii_file(report, "at11")

    def test_at12_ecf_sales_left_out(self):
        """AT-12 (R5, R50): e-CF sales are listed apart, not written in 607."""
        move = self.invoice(
            self.cliente, False, "2026-03-07", [(self.consulting, 10000.0, self.t_sale)]
        )
        move.l10n_do_ecf_encf = "E310000000001"
        report = self.report("607", "202603")
        self.assertFalse(report.line_ids)
        self.assertEqual(len(report.ecf_ids), 1)
        self.assertEqual(report.ecf_ids.ecf_type, "31")
        self.assertEqual(report.ecf_ids.document_count, 1)
        self.assertAlmostEqual(report.ecf_ids.amount_invoiced, 10000.0)
        self.assertAlmostEqual(report.ecf_ids.amount_itbis, 1800.0)

    def consumer_invoices(self):
        moves = []
        for partner, ncf, when, amount in (
            (self.sin_documento, "B0200000010", "2026-03-17", 240000.0),
            (self.consumidor, "B0200000011", "2026-03-18", 250000.0),
            (self.sin_documento, "B0200000012", "2026-03-19", 260000.0),
        ):
            move = self.invoice(
                partner, ncf, when, [(self.consulting, amount, self.t_sale)]
            )
            self.pay(move, move.amount_total, when, self.cash)
            moves.append(move)
        return moves

    def test_at13_consumer_threshold(self):
        """AT-13 (R6, R13, R49, R57): consumer invoices below the threshold go to the
        summary; above it they need the buyer's identification."""
        below, at, above = self.consumer_invoices()
        report = self.report("607", "202603")
        self.assertFalse(self.rows(report, below))
        self.assertEqual(
            self.rows(report, at),
            [
                "99920000003|2|B0200000011||1|20260318||250000.00|45000.00||||||||"
                "295000.00||||||"
            ],
        )
        self.assertIn("identification missing", self.messages(report, above, "error"))
        self.assertEqual(report.consumer_below_count, 1)
        self.assertAlmostEqual(report.consumer_below_invoiced, 240000.0)
        self.assertAlmostEqual(report.consumer_below_itbis, 43200.0)
        self.assertAlmostEqual(report.consumer_below_total, 283200.0)
        self.assertEqual(report.consumer_all_count, 3)
        self.assertAlmostEqual(report.consumer_all_invoiced, 750000.0)

    def test_r89_threshold_setting(self):
        """R89: the consumer threshold is a company setting."""
        below, at, _above = self.consumer_invoices()
        self.company.l10n_do_dgii_consumer_threshold = 200000.0
        report = self.report("607", "202603")
        self.assertTrue(self.rows(report, below))
        self.assertEqual(report.consumer_below_count, 0)

    def test_at14_credit_notes(self):
        """AT-14 (R6, R18, R43): a 607 credit note, and a note on a small consumer
        invoice without the buyer's identification."""
        origin = self.invoice_at11()
        note = self.reverse(origin, "2026-03-30")
        self.assertEqual(note.l10n_do_dgii_modified_fiscal_number, "B0100000001")
        self.set_lines(note, [(self.consulting, 5000.0, self.t_sale)])
        note.write(
            {"invoice_date": "2026-03-30", "l10n_do_dgii_fiscal_number": "B0400000002"}
        )
        note.action_post()
        small = self.make_move(
            self.sin_documento,
            "B0400000003",
            "2026-03-30",
            [(self.consulting, 1000.0, False)],
            move_type="out_refund",
            l10n_do_dgii_modified_fiscal_number="B0200000010",
        )
        report = self.report("607", "202603")
        self.assertEqual(
            self.rows(report, note),
            [
                "199009003|1|B0400000002|B0100000001|1|20260330||5000.00|900.00||||||||||||||"
            ],
        )
        self.assertEqual(
            self.rows(report, small),
            ["||B0400000003|B0200000010|1|20260330||1000.00|0.00||||||||||||||"],
        )
        self.assertFalse(self.messages(report, small, "error"))
        self.assert_dgii_file(report, "at14")

    def test_at15_payment_methods_607(self):
        """AT-15 (R41, R43): part paid in cash, the rest on credit."""
        move = self.invoice(
            self.cliente,
            "B0100000020",
            "2026-03-06",
            [(self.consulting, 10000.0, self.t_sale)],
        )
        self.pay(move, 5000.0, "2026-03-20", self.cash)
        report = self.report("607", "202603")
        line = report.line_ids
        self.assertEqual(line.f607_17, "5000.00")
        self.assertEqual(line.f607_20, "6800.00")
        self.assertFalse(line.f607_18)
        self.assert_dgii_file(report, "at15_607")

    def test_r13_foreign_customer(self):
        """R13, R66: a foreign customer is type 3; a long tax ID is a warning."""
        partner = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create(
                {
                    "name": "Foreign Buyer",
                    "vat": "DE 123 456 789 012",
                    "country_id": self.env.ref("base.de").id,
                }
            )
        )
        move = self.invoice(
            partner, "B0100000030", "2026-03-06", [(self.consulting, 100.0, False)]
        )
        report = self.report("607", "202603")
        line = report.line_ids
        self.assertEqual((line.f607_01, line.f607_02), ("DE123456789012", "3"))
        self.assertIn(
            "foreign identification DE123456789012 is longer than 11 characters",
            self.messages(report, move, "warning"),
        )
        self.assertFalse(self.messages(report, move, "error"))

    def test_r59_duplicate_607(self):
        """R17, R59: the same pre-electronic NCF twice."""
        first = self.invoice(
            self.cliente, "B0100000040", "2026-03-06", [(self.consulting, 100.0, False)]
        )
        with self.assertRaises(UserError):
            self.invoice(
                self.consumidor,
                "B0100000040",
                "2026-03-07",
                [(self.consulting, 1.0, False)],
            )
        second = self.invoice(
            self.consumidor,
            "B0100000041",
            "2026-03-07",
            [(self.consulting, 1.0, False)],
        )
        self.env.cr.execute(
            "UPDATE account_move SET l10n_do_dgii_fiscal_number = %s WHERE id = %s",
            ("B0100000040", second.id),
        )
        second.invalidate_recordset()
        report = self.report("607", "202603")
        for move in (first, second):
            self.assertTrue(
                any(m.startswith("NCF repeated") for m in self.messages(report, move))
            )

    def test_r19_note_type_on_invoice(self):
        """R19: an invoice that is not a note cannot carry a credit-note NCF."""
        move = self.invoice(
            self.cliente,
            "B0400000050",
            "2026-03-06",
            [(self.consulting, 100.0, False)],
            l10n_do_dgii_modified_fiscal_number="B0100000001",
        )
        report = self.report("607", "202603")
        self.assertTrue(
            any("is a note type" in m for m in self.messages(report, move, "error"))
        )

    def test_r62_invoiced_below_itbis(self):
        """R62: 607 invoiced amount smaller than ITBIS invoiced."""
        tax = self.env["account.tax"].create(
            {
                "name": "Odd ITBIS",
                "amount": 200.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": self.company.id,
                "country_id": self.do.id,
                "l10n_do_dgii_category": "itbis",
            }
        )
        move = self.invoice(
            self.cliente, "B0100000060", "2026-03-06", [(self.consulting, 100.0, tax)]
        )
        report = self.report("607", "202603")
        self.assertIn(
            "invoiced amount is smaller than ITBIS invoiced",
            self.messages(report, move, "error"),
        )

    def test_r38_607_withholding_row(self):
        """R38: a customer that withholds when paying next month gives a
        withholding row in that month."""
        move = self.invoice(
            self.cliente,
            "B0100000070",
            "2026-03-05",
            [(self.consulting, 50000.0, self.t_gov)],
        )
        march = self.report("607", "202603")
        self.assertEqual(march.line_ids.f607_12, False)
        self.assertEqual(march.line_ids.f607_20, "59000.00")
        self.pay(move, 56500.0, "2026-04-03", self.bank)
        april = self.report("607", "202604")
        self.assertEqual(april.line_ids.kind, "withholding")
        self.assertEqual(april.line_ids.f607_07, "20260403")
        self.assertEqual(april.line_ids.f607_12, "2500.00")
        self.assertEqual(april.line_ids.f607_06, "20260305")
