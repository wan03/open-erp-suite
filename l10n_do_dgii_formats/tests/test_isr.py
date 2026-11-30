from odoo import Command
from odoo.tests import tagged

from .common import DgiiCommon

CHECK_DIGIT = "identification 00100000004 fails the DGII check digit"
R100_ERROR = (
    "DGII requires ISR on services paid to an individual: this row has services "
    "(field 8) and a payment date (field 7) but no ISR withholding type (field 17)"
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIsr(DgiiCommon):
    """Section O of the spec (R96-R101): ISR withholding checks on 606 rows, and
    the payment date that ITBIS withheld requires (R39). Acceptance tests 22-30."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_serv = cls.taxes("tax_18_purch_serv")
        cls.t_goods = cls.taxes("tax_18_purch")
        cls.isr_15_fees = cls.taxes("ret_15_income_person")
        cls.isr_10_fees = cls.isr_tax(10, "02", "ISR 10 % fees")
        cls.isr_5_state = cls.isr_tax(5, "07", "ISR 5 % State")
        cls.isr_6_state = cls.isr_tax(6, "07", "ISR 6 % State")
        cls.isr_1_cattle = cls.isr_tax(1, "09", "ISR 1 % cattle")

    @classmethod
    def isr_tax(cls, rate, isr_type, name=None):
        """A purchase ISR withholding of `rate` percent with the given type."""
        return cls.tax_ref("ret_15_income_person").copy(
            {
                "name": name or f"ISR {rate:g} % type {isr_type} (test)",
                "amount": -rate,
                "l10n_do_dgii_category": "isr_withholding",
                "l10n_do_dgii_isr_type": isr_type,
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def paid(self, partner, ncf, when, lines, paid_on=None, journal=None, **kwargs):
        move = self.bill(partner, ncf, when, lines, **kwargs)
        self.pay(move, move.amount_total, paid_on or when, journal or self.cash)
        return move

    @staticmethod
    def errors(report, move):
        """(field, message) of the move's errors."""
        return [
            (f.field_name, f.message)
            for f in report.finding_ids.filtered(
                lambda f: f.line_id.move_id == move and f.severity == "error"
            )
        ]

    def assert_no_finding(self, report, move):
        """No error and no warning, except R58's check-digit warning that the
        fictional cédula 00100000004 of Pedro Abogado always gets."""
        self.assertFalse(self.messages(report, move, "error"))
        warnings = set(self.messages(report, move, "warning")) - {CHECK_DIGIT}
        self.assertFalse(warnings)

    def assert_blocked(self, report, move, field, message):
        self.assertIn((field, message), self.errors(report, move))
        self.assertFalse(report.attachment_id)

    @staticmethod
    def limit_message(isr, limit, code, period, rate, number, base):
        names = {
            8: "Monto Facturado en Servicios",
            9: "Monto Facturado en Bienes",
            10: "Total Monto Facturado",
        }
        return (
            f"ISR withheld {isr} is above the limit {limit} for ISR type {code} in "
            f"period {period}: {rate} of field {number} {names[number]} ({base})"
        )

    # ------------------------------------------------------------------
    # AT-22 (R96): the report's period decides the rate
    # ------------------------------------------------------------------

    def at22_bill(self, isr, ncf="B0100000070", when="2026-06-10", paid_on=None):
        taxes = self.taxes("tax_18_purch_serv", "ret_100_tax_person") | isr
        move = self.bill(self.pedro, ncf, when, [(self.consulting, 20000.0, taxes)])
        self.pay(move, move.amount_total, paid_on or "2026-06-20", self.bank)
        return move

    def test_at22a_15_percent_before_202607(self):
        """AT-22 (a) (R96; issue #29, item 3): 15 % ISR under type 02 in a 202606
        report is above the 10 % limit of that period."""
        move = self.at22_bill(self.isr_15_fees)
        self.assertAlmostEqual(move.amount_total, 17000.0)
        report = self.report("606", "202606")
        self.assert_blocked(
            report,
            move,
            "f606_18",
            self.limit_message(
                "3,000.00", "2,000.00", "02", "202606", "10 %", 8, "20,000.00"
            ),
        )

    def test_at22b_10_percent_before_202607(self):
        """AT-22 (b) (R96): 10 % under type 02 in 202606 is accepted."""
        move = self.at22_bill(self.isr_10_fees)
        self.assertAlmostEqual(move.amount_total, 18000.0)
        report = self.report("606", "202606")
        self.assertEqual(
            self.rows(report, move),
            [
                "00100000004|2|02|B0100000070||20260610|20260620|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|2000.00|||||02"
            ],
        )
        self.assert_no_finding(report, move)
        self.assert_dgii_file(report, "at22b")

    def test_at22c_june_document_in_july_report(self):
        """AT-22 (c) (R38, R96; issue #29, item 3): a June bill paid in July with
        15 % ISR passes in its July withholding row."""
        move = self.at22_bill(
            self.isr_15_fees, "B0100000076", "2026-06-25", paid_on="2026-07-03"
        )
        june = self.report("606", "202606")
        self.assertEqual(
            self.rows(june, move),
            [
                "00100000004|2|02|B0100000076||20260625||20000.00||20000.00|"
                "3600.00||||3600.00||||||||04"
            ],
        )
        self.assert_no_finding(june, move)
        self.assert_dgii_file(june, "at22c_202606")
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "00100000004|2|02|B0100000076||20260625|20260703|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertEqual(july.line_ids.kind, "withholding")
        self.assert_no_finding(july, move)
        self.assert_dgii_file(july, "at22c_202607")

    # ------------------------------------------------------------------
    # AT-23 (R27, R96): the limit is on services only
    # ------------------------------------------------------------------

    def test_issue29_mixed_bill_limit_on_field_8(self):
        """R96 (issue #29, item 1): 10,000.00 services + 10,000.00 goods with ISR
        2,000.00 under type 02 in 202603. The limit is 10 % of field 8 (1,000.00),
        not of field 10 (2,000.00)."""
        move = self.paid(
            self.pedro,
            "B0100000078",
            "2026-03-10",
            [
                (self.consulting, 10000.0, self.isr_10_fees),
                (self.paper, 10000.0, self.isr_10_fees),
            ],
        )
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.f606_18, "2000.00")
        self.assert_blocked(
            report,
            move,
            "f606_18",
            self.limit_message(
                "2,000.00", "1,000.00", "02", "202603", "10 %", 8, "10,000.00"
            ),
        )

    def test_at23a_mixed_above_limit(self):
        """AT-23 (a) (R27, R96): 15 % on goods and services is above 15 % of the
        services alone."""
        move = self.paid(
            self.pedro,
            "B0100000071",
            "2026-07-08",
            [
                (self.consulting, 10000.0, self.isr_15_fees),
                (self.paper, 5000.0, self.isr_15_fees),
            ],
            paid_on="2026-07-20",
        )
        self.assertAlmostEqual(move.amount_total, 12750.0)
        report = self.report("606", "202607")
        self.assert_blocked(
            report,
            move,
            "f606_18",
            self.limit_message(
                "2,250.00", "1,500.00", "02", "202607", "15 %", 8, "10,000.00"
            ),
        )

    def test_at23b_mixed_within_limit(self):
        """AT-23 (b) (R27, R96): ISR on the services line only is accepted."""
        move = self.paid(
            self.pedro,
            "B0100000071",
            "2026-07-08",
            [
                (self.consulting, 10000.0, self.isr_15_fees),
                (self.paper, 5000.0, False),
            ],
            paid_on="2026-07-20",
        )
        self.assertAlmostEqual(move.amount_total, 13500.0)
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, move),
            [
                "00100000004|2|02|B0100000071||20260708|20260720|10000.00|5000.00|"
                "15000.00|0.00||||0.00||02|1500.00|||||01"
            ],
        )
        self.assert_no_finding(report, move)
        self.assert_dgii_file(report, "at23b")

    # ------------------------------------------------------------------
    # AT-24 (R98)
    # ------------------------------------------------------------------

    def test_at24_isr_on_goods_only(self):
        """AT-24 (R98): ISR type 02 on a goods-only row is refused, with a message
        about the classification rather than the amount."""
        move = self.paid(
            self.pedro,
            "B0100000072",
            "2026-07-09",
            [(self.paper, 5000.0, self.isr_15_fees)],
        )
        self.assertAlmostEqual(move.amount_total, 4250.0)
        report = self.report("606", "202607")
        self.assertEqual(
            self.errors(report, move),
            [
                (
                    "f606_18",
                    "ISR of type 02 may only be withheld on services, and field 8 "
                    "Monto Facturado en Servicios is zero",
                )
            ],
        )
        self.assertFalse(report.attachment_id)

    # ------------------------------------------------------------------
    # AT-25 (R100)
    # ------------------------------------------------------------------

    def test_at25a_services_from_individual_without_isr(self):
        """AT-25 (a) (R100; issue #29, item 2): services paid to an individual with
        no ISR and no ITBIS withheld are refused."""
        move = self.paid(
            self.pedro,
            "B0100000073",
            "2026-07-10",
            [(self.consulting, 1000.0, False)],
            paid_on="2026-07-15",
        )
        report = self.report("606", "202607")
        self.assertEqual(self.errors(report, move), [("f606_17", R100_ERROR)])
        self.assertFalse(report.attachment_id)

    def test_at25b_unpaid_services_from_individual(self):
        """AT-25 (b) (R100, Q18): the same bill unpaid has no field 7 and passes."""
        move = self.bill(
            self.pedro, "B0100000073", "2026-07-10", [(self.consulting, 1000.0, False)]
        )
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, move),
            [
                "00100000004|2|02|B0100000073||20260710||1000.00||1000.00|0.00||||"
                "0.00||||||||04"
            ],
        )
        self.assert_no_finding(report, move)
        self.assert_dgii_file(report, "at25b")

    def test_at25c_itbis_withheld_without_isr(self):
        """AT-25 (c) (R100): services from an individual with ITBIS withheld and no
        ISR are refused the same way."""
        move = self.paid(
            self.pedro,
            "B0100000077",
            "2026-07-10",
            [
                (
                    self.consulting,
                    1000.0,
                    self.taxes("tax_18_purch_serv", "ret_100_tax_person"),
                )
            ],
            paid_on="2026-07-15",
        )
        self.assertAlmostEqual(move.amount_total, 1000.0)
        report = self.report("606", "202607")
        self.assertEqual(report.line_ids.f606_12, "180.00")
        self.assertEqual(self.errors(report, move), [("f606_17", R100_ERROR)])
        self.assertFalse(report.attachment_id)

    def test_at25d_goods_from_individual(self):
        """AT-25 (d) (R100): goods from an individual with ITBIS withheld and no
        ISR are accepted."""
        move = self.paid(
            self.pedro,
            "B0100000074",
            "2026-07-10",
            [(self.paper, 1000.0, self.taxes("tax_18_purch", "ret_100_tax_person"))],
            paid_on="2026-07-15",
        )
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, move),
            [
                "00100000004|2|09|B0100000074||20260710|20260715||1000.00|1000.00|"
                "180.00|180.00|||180.00||||||||01"
            ],
        )
        self.assert_no_finding(report, move)
        self.assert_dgii_file(report, "at25d")

    def test_r100_company_services_not_checked(self):
        """R100: services from a company (identification type 1) paid without ISR
        are not checked."""
        move = self.paid(
            self.suplidor,
            "B0100000079",
            "2026-07-10",
            [(self.consulting, 1000.0, False)],
        )
        report = self.report("606", "202607")
        self.assertFalse(self.messages(report, move))

    def test_r100_own_cedula_rows_warn(self):
        """R100 (Q19): a type-13 row of a company identified by a cédula carries
        the company's own number with identification type 2; it gets a warning,
        not an error."""
        self.company.with_context(no_vat_validation=True).vat = "00100000005"
        move = self.paid(
            self.pedro,
            "B1300000002",
            "2026-07-10",
            [(self.consulting, 100.0, False)],
        )
        report = self.report("606", "202607")
        line = report.line_ids.filtered(lambda r: r.move_id == move)
        self.assertEqual((line.f606_01, line.f606_02), ("00100000005", "2"))
        self.assertFalse(self.messages(report, move, "error"))
        self.assertIn(
            "this row carries the company's own cédula, so no ISR is required; "
            "DGII may still ask for ISR on services paid to an individual",
            self.messages(report, move, "warning"),
        )

    # ------------------------------------------------------------------
    # AT-26 (R97)
    # ------------------------------------------------------------------

    def test_at26a_limit_rounding(self):
        """AT-26 (a) (R97; issue #29, item 4): the limit is base x rate in double
        arithmetic, rounded half-even at cents with round(p * 100) / 100."""
        from ..models.report_builder import isr_limit_amount

        cases = [
            ("12345.65", 10.0, 1234.56),
            ("12345.45", 10.0, 1234.54),
            ("12345.85", 10.0, 1234.58),
            ("12345.75", 10.0, 1234.58),
            ("12345.10", 15.0, 1851.76),
            ("12345.30", 15.0, 1851.79),
        ]
        for base, rate, expected in cases:
            with self.subTest(base=base, rate=rate):
                self.assertEqual(isr_limit_amount(base, rate), expected)

    def at26_bill(self, price, ncf="B0100000075", isr_amount=None):
        move = self.bill(
            self.pedro,
            ncf,
            "2026-05-12",
            [(self.consulting, price, self.isr_10_fees)],
            post=False,
        )
        if isr_amount is not None:
            # Edit the ISR tax line in draft, and the payable line with it, as a
            # user does by changing a tax amount on the bill.
            isr_line = move.line_ids.filtered("tax_line_id")
            payable = move.line_ids.filtered(lambda line: line.date_maturity)
            difference = isr_line.amount_currency + isr_amount
            move.write(
                {
                    "line_ids": [
                        Command.update(isr_line.id, {"amount_currency": -isr_amount}),
                        Command.update(
                            payable.id,
                            {"amount_currency": payable.amount_currency + difference},
                        ),
                    ]
                }
            )
        move.action_post()
        self.pay(move, move.amount_total, "2026-05-20", self.cash)
        return move

    def test_at26b_one_cent_above_the_limit(self):
        """AT-26 (b) (R97; issue #29, item 4): Odoo rounds 1,234.565 up to
        1,234.57; DGII's limit is 1,234.56, so the row is refused."""
        move = self.at26_bill(12345.65)
        self.assertAlmostEqual(move.amount_total, 11111.08)
        report = self.report("606", "202605")
        self.assertEqual(report.line_ids.f606_18, "1234.57")
        self.assert_blocked(
            report,
            move,
            "f606_18",
            self.limit_message(
                "1,234.57", "1,234.56", "02", "202605", "10 %", 8, "12,345.65"
            ),
        )

    def test_at26c_at_the_limit(self):
        """AT-26 (c) (R97): ISR equal to the limit passes."""
        move = self.at26_bill(12345.65, isr_amount=1234.56)
        self.assertAlmostEqual(move.amount_total, 11111.09)
        report = self.report("606", "202605")
        self.assertEqual(report.line_ids.f606_18, "1234.56")
        self.assertFalse(
            [m for field, m in self.errors(report, move) if field == "f606_18"]
        )
        self.assert_no_finding(report, move)

    def test_issue29_half_even_below(self):
        """R97 (issue #29, item 4): on 12,345.45 at 10 % Odoo rounds the ISR to
        1,234.55; DGII's limit is 1,234.54 (.545 goes to even)."""
        move = self.at26_bill(12345.45, ncf="B0100000085")
        report = self.report("606", "202605")
        self.assertEqual(report.line_ids.f606_18, "1234.55")
        self.assert_blocked(
            report,
            move,
            "f606_18",
            self.limit_message(
                "1,234.55", "1,234.54", "02", "202605", "10 %", 8, "12,345.45"
            ),
        )

    # ------------------------------------------------------------------
    # AT-27 (R96, R98): type 07
    # ------------------------------------------------------------------

    def test_at27_type_07_on_the_total(self):
        """AT-27 (R96, R98): type 07 is limited to 5 % of field 10, and may be
        withheld on goods."""
        within = self.paid(
            self.suplidor,
            "B0100000080",
            "2026-07-14",
            [
                (self.consulting, 6000.0, self.isr_5_state),
                (self.paper, 4000.0, self.isr_5_state),
            ],
            paid_on="2026-07-20",
            journal=self.bank,
        )
        self.assertAlmostEqual(within.amount_total, 9500.0)
        goods = self.paid(
            self.suplidor,
            "B0100000081",
            "2026-07-14",
            [(self.paper, 10000.0, self.isr_5_state)],
            paid_on="2026-07-20",
            journal=self.bank,
        )
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, within),
            [
                "131000002|1|02|B0100000080||20260714|20260720|6000.00|4000.00|"
                "10000.00|0.00||||0.00||07|500.00|||||02"
            ],
        )
        self.assertFalse(self.messages(report, within))
        self.assertFalse(self.messages(report, goods))
        self.assert_dgii_file(report, "at27a")
        above = self.paid(
            self.suplidor,
            "B0100000082",
            "2026-07-14",
            [
                (self.consulting, 6000.0, self.isr_6_state),
                (self.paper, 4000.0, self.isr_6_state),
            ],
            paid_on="2026-07-20",
            journal=self.bank,
        )
        report.action_generate()
        self.assert_blocked(
            report,
            above,
            "f606_18",
            self.limit_message(
                "600.00", "500.00", "07", "202607", "5 %", 10, "10,000.00"
            ),
        )

    # ------------------------------------------------------------------
    # AT-28 (R96, R99): type 09
    # ------------------------------------------------------------------

    def at28_bill(self, ncf, partner=None, product=None, isr=None, expense="02"):
        move = self.bill(
            partner or self.pedro,
            ncf,
            "2026-07-16",
            [(product or self.paper, 50000.0, isr or self.isr_1_cattle)],
            post=False,
        )
        move.l10n_do_dgii_expense_type = expense
        move.action_post()
        self.pay(move, move.amount_total, "2026-07-16", self.cash)
        return move

    def test_at28_type_09(self):
        """AT-28 (R96, R99; issue #29, item 5): type 09 is blocking. It needs
        expense type 02, a B11 or E41 NCF, a cédula, goods, and at most 1 % of
        field 9."""
        valid = self.at28_bill("B1100000090")
        self.assertAlmostEqual(valid.amount_total, 49500.0)
        expense = self.at28_bill("B1100000093", expense="09")
        ncf = self.at28_bill("B0100000091")
        company = self.at28_bill("B1100000092", partner=self.suplidor)
        above = self.at28_bill(
            "B1100000094", isr=self.isr_tax(1.2, "09", "ISR 1.2 % cattle")
        )
        services = self.at28_bill("B1100000095", product=self.consulting)
        e41 = self.at28_bill("E410000000096")
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, valid),
            [
                "00100000004|2|02|B1100000090||20260716|20260716||50000.00|"
                "50000.00|0.00||||0.00||09|500.00|||||01"
            ],
        )
        self.assert_no_finding(report, valid)
        self.assert_no_finding(report, e41)
        expected = {
            expense: ("f606_03", "ISR type 09 requires expense type 02"),
            ncf: (
                "f606_04",
                "ISR type 09 requires an NCF of type 11 in series B (B11) or of "
                "type 41 in series E (E41)",
            ),
            company: (
                "f606_02",
                "ISR type 09 requires a supplier identified by cédula "
                "(identification type 2)",
            ),
            above: (
                "f606_18",
                self.limit_message(
                    "600.00", "500.00", "09", "202607", "1 %", 9, "50,000.00"
                ),
            ),
            services: (
                "f606_18",
                "ISR of type 09 may only be withheld on goods, and field 9 "
                "Monto Facturado en Bienes is zero",
            ),
        }
        for move, error in expected.items():
            with self.subTest(ncf=move.l10n_do_dgii_fiscal_number):
                self.assertEqual(self.errors(report, move), [error])
        # R12's warning on the company supplier with a type-11 NCF.
        self.assertTrue(
            any(
                "expect the supplier's cédula" in m
                for m in self.messages(report, company, "warning")
            )
        )
        self.assertFalse(report.attachment_id)

    def test_r99_legacy_ncf_refused(self):
        """R99 (Q22): a 19-character NCF of type 11 does not meet type 09's NCF
        condition."""
        move = self.at28_bill("A010010011100000001")
        report = self.report("606", "202607")
        self.assertIn(
            (
                "f606_04",
                "ISR type 09 requires an NCF of type 11 in series B (B11) or of "
                "type 41 in series E (E41)",
            ),
            self.errors(report, move),
        )

    # ------------------------------------------------------------------
    # Type 05 (R96; issue #29, item 5)
    # ------------------------------------------------------------------

    def test_type_05_blocking(self):
        """R96 (issue #29, item 5): type 05 is limited to 1 % of field 8, and a row
        above it blocks the file (no longer a warning)."""
        within = self.paid(
            self.suplidor,
            "B0100000086",
            "2026-07-10",
            [(self.consulting, 1000.0, self.isr_tax(1, "05"))],
        )
        above = self.paid(
            self.suplidor,
            "B0100000087",
            "2026-07-10",
            [(self.consulting, 1000.0, self.isr_tax(2, "05"))],
        )
        report = self.report("606", "202607")
        self.assertFalse(self.messages(report, within))
        self.assert_blocked(
            report,
            above,
            "f606_18",
            self.limit_message("20.00", "10.00", "05", "202607", "1 %", 8, "1,000.00"),
        )

    # ------------------------------------------------------------------
    # AT-29 (R100, R101)
    # ------------------------------------------------------------------

    def test_at29a_government_ecf_from_202607(self):
        """AT-29 (a) (R101): an E45 bill paid without ISR from 202607 is written
        with field 17 07 and an empty field 18, for identification types 2 and 1
        (both measured)."""
        move = self.paid(
            self.pedro,
            "E450000000001",
            "2026-07-10",
            [(self.consulting, 1000.0, False)],
            paid_on="2026-07-15",
        )
        company = self.paid(
            self.suplidor,
            "E450000000003",
            "2026-07-10",
            [(self.consulting, 1000.0, False)],
            paid_on="2026-07-15",
        )
        report = self.report("606", "202607")
        self.assertEqual(
            self.rows(report, move),
            [
                "00100000004|2|02|E450000000001||20260710|20260715|1000.00||1000.00|"
                "0.00||||0.00||07||||||01"
            ],
        )
        self.assert_no_finding(report, move)
        line = report.line_ids.filtered(lambda r: r.move_id == company)
        self.assertEqual((line.f606_17, line.f606_18), ("07", False))
        self.assertFalse(self.messages(report, company))

    def test_at29b_government_ecf_before_202607(self):
        """AT-29 (b) (R100, R101): before 202607 the E45 row is checked by R100 as
        written, and field 17 stays empty."""
        move = self.paid(
            self.pedro,
            "E450000000002",
            "2026-06-10",
            [(self.consulting, 1000.0, False)],
            paid_on="2026-06-15",
        )
        report = self.report("606", "202606")
        self.assertFalse(report.line_ids.f606_17)
        self.assertEqual(self.errors(report, move), [("f606_17", R100_ERROR)])
        self.assertFalse(report.attachment_id)

    # ------------------------------------------------------------------
    # AT-30 (R96): the limit table
    # ------------------------------------------------------------------

    def test_at30_limit_table(self):
        """AT-30 (R96, Q17; issue #29): the limit of each ISR type by period, on
        field 8 10,000.00, field 9 20,000.00 and field 10 30,000.00."""
        from ..models.report_builder import isr_limit

        texts = {"f606_08": "10000.00", "f606_09": "20000.00", "f606_10": "30000.00"}
        expected = {
            "01": (1000.0, 1500.0),
            "02": (1000.0, 1500.0),
            "03": (1000.0, 1500.0),
            "04": (200.0, 300.0),
            "05": (100.0, 100.0),
            "06": (1000.0, 1000.0),
            "07": (1500.0, 1500.0),
            "08": (500.0, 500.0),
            "09": (200.0, 200.0),
        }
        periods = (("201805", 0), ("202601", 0), ("202606", 0), ("202607", 1))
        periods += (("202612", 1), ("202701", 1))
        for isr_type, limits in expected.items():
            for period, column in periods:
                with self.subTest(isr_type=isr_type, period=period):
                    self.assertEqual(
                        isr_limit(isr_type, period, texts)["limit"], limits[column]
                    )

    # ------------------------------------------------------------------
    # R39: ITBIS withheld needs field 7 (issue #29, update of 2026-11-30)
    # ------------------------------------------------------------------

    def test_r39_itbis_withheld_needs_payment_date(self):
        """R39 (issue #29, measured with DGII's pre-validator): a row with ITBIS
        withheld and an empty field 7 is refused. R38 always fills field 7 on
        such rows, so the check is run on a row whose field 7 was emptied."""
        from ..models.report_builder import ReportBuilder

        move = self.paid(
            self.suplidor,
            "B0100000088",
            "2026-07-10",
            [
                (
                    self.consulting,
                    1000.0,
                    self.taxes("tax_18_purch_serv", "ret_30_tax_moral"),
                )
            ],
        )
        report = self.report("606", "202607", generate=False)
        builder = ReportBuilder(report)
        doc = builder.document(move)
        [(kind, withholdings)] = builder.rows_of(doc)
        row = builder.row_606(doc, kind, withholdings)
        self.assertEqual(row["texts"]["f606_12"], "54.00")
        self.assertEqual(row["texts"]["f606_07"], "20260710")
        self.assertFalse([f for f in row["findings"] if f["severity"] == "error"])
        row["texts"]["f606_07"] = ""
        row["findings"] = []
        builder.check_dates(row, "f606_06")
        self.assertEqual(
            [(f["field_name"], f["message"]) for f in row["findings"]],
            [
                (
                    "f606_07",
                    "ITBIS withheld (field 12) is reported without a payment date "
                    "(field 7); DGII rejects such a row",
                )
            ],
        )
