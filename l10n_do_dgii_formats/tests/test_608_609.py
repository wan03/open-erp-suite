from odoo.tests import tagged

from ..models.report_builder import numeric_country_code
from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class Test608(DgiiCommon):
    def test_at17_voided_numbers(self):
        """AT-17 (R81-R83): a cancelled invoice and a manual entry, exact file; an
        e-NCF in a manual entry is an error."""
        move = self.invoice(
            self.cliente, "B0100000005", "2026-03-10", [(self.consulting, 100.0, False)]
        )
        move.button_cancel()
        self.assertEqual(move.state, "cancel")
        self.assertTrue(move.l10n_do_dgii_void_date)
        move.write(
            {"l10n_do_dgii_void_date": "2026-03-15", "l10n_do_dgii_void_reason": "04"}
        )
        report = self.report("608", "202603", generate=False)
        report.write(
            {
                "manual_line_ids": [
                    (
                        0,
                        0,
                        {
                            "manual_ncf": "B0100000006",
                            "manual_date": "2026-03-20",
                            "manual_reason": "01",
                        },
                    )
                ]
            }
        )
        report.action_generate()
        self.assertEqual(report.file_name, "DGII_F_608_199009001_202603.txt")
        self.assertEqual(
            report.attachment_id.raw,
            b"608|199009001|202603|2\r\nB0100000005|20260315|04\r\nB0100000006|20260320|01",
        )
        self.assert_dgii_file(report, "at17")
        self.assertEqual(report.line_ids.mapped("kind"), ["first", "manual"])
        report.write(
            {
                "manual_line_ids": [
                    (
                        0,
                        0,
                        {
                            "manual_ncf": "E310000000009",
                            "manual_date": "2026-03-21",
                            "manual_reason": "01",
                        },
                    )
                ]
            }
        )
        report.action_generate()
        ecf = report.line_ids.filtered(lambda line: line.ncf == "E310000000009")
        self.assertEqual(ecf.severity, "error")
        self.assertFalse(report.attachment_id)

    def test_r83_608_checks(self):
        """R83: void date outside the period, missing reason, duplicate NCF."""
        report = self.report("608", "202603", generate=False)
        report.write(
            {
                "manual_line_ids": [
                    (0, 0, {"manual_ncf": "B0100000007", "manual_date": "2026-04-01"}),
                    (
                        0,
                        0,
                        {
                            "manual_ncf": "b01-00000007",
                            "manual_date": "2026-03-02",
                            "manual_reason": "02",
                        },
                    ),
                ]
            }
        )
        report.action_generate()
        messages = report.finding_ids.mapped("message")
        self.assertIn("void date 20260401 is outside the period", messages)
        self.assertIn("void reason missing", messages)
        self.assertEqual(len([m for m in messages if m.startswith("NCF repeated")]), 2)

    def test_r81_void_date_on_cancel(self):
        """R81: cancelling a sale with a pre-electronic NCF records the void date;
        an e-NCF or a bill is not voided this way."""
        sale = self.invoice(
            self.cliente, "B0100000008", "2026-03-10", [(self.consulting, 100.0, False)]
        )
        bill = self.bill(
            self.suplidor,
            "B0100000008",
            "2026-03-10",
            [(self.consulting, 100.0, False)],
        )
        (sale | bill).button_cancel()
        self.assertTrue(sale.l10n_do_dgii_void_date)
        self.assertFalse(bill.l10n_do_dgii_void_date)


@tagged("post_install_l10n", "post_install", "-at_install")
class Test609(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.foreign.write(
            {"l10n_do_dgii_service_type": "8", "l10n_do_dgii_service_detail": "84"}
        )

    def bill_at16(self):
        move = self.bill(
            self.foreign,
            "B1700000001",
            "2026-03-12",
            [
                (
                    self.cloud,
                    100000.0,
                    self.taxes("ret_15_income_foreign_royalties_technology"),
                )
            ],
            ref="INV-2026-0042",
        )
        self.assertEqual(move.l10n_do_dgii_service_type, "8")
        self.assertEqual(move.l10n_do_dgii_service_detail, "84")
        self.assertAlmostEqual(move.amount_total, 85000.0)
        self.pay(move, 85000.0, "2026-03-31", self.bank)
        return move

    def test_at16_payment_abroad(self):
        """AT-16 (R40, R84-R87): the 606 row carries the company's own RNC and no
        ISR; the 609 row carries the ISR."""
        move = self.bill_at16()
        report_606 = self.report("606", "202603")
        self.assertEqual(
            self.rows(report_606, move),
            [
                "199009001|1|02|B1700000001||20260312|20260331|100000.00||100000.00|"
                "0.00||||0.00||||||||02"
            ],
        )
        self.assertFalse(self.messages(report_606, move, "error"))
        self.assert_dgii_file(report_606, "at16")
        report = self.report("609", "202603")
        self.assertEqual(report.file_name, "DGII_F_609_199009001_202603.txt")
        self.assertEqual(
            report.attachment_id.raw,
            b"609|199009001|202603|1\r\n"
            b"Foreign Cloud Inc.|2|US987654321|840|8|84|0|INV-2026-0042|20260312|"
            b"100000.00|20260331|100000.00|15000.00",
        )
        self.assert_dgii_file(report, "at16")
        move.l10n_do_dgii_service_detail = "21"
        report.action_generate()
        self.assertIn(
            "service detail 21 does not belong to service type 8",
            self.messages(report, move, "error"),
        )
        move.l10n_do_dgii_service_detail = "84"
        self.foreign.country_id = self.env.ref("base.xk")
        report.action_generate()
        self.assertTrue(
            any(
                "has no code in DGII's 609 list" in m
                for m in self.messages(report, move, "error")
            )
        )

    def test_r86_country_codes(self):
        """R86, Appendix D: Babel's numeric codes with DGII's overrides."""
        self.assertEqual(numeric_country_code("US"), "840")
        self.assertEqual(numeric_country_code("DE"), "276")
        self.assertEqual(numeric_country_code("FR"), "250")
        self.assertEqual(numeric_country_code("SD"), "736")
        self.assertEqual(numeric_country_code("CW"), "530")
        self.assertEqual(numeric_country_code("ES"), "724")
        for code in ("DO", "XK", "SS", "MF"):
            self.assertIsNone(numeric_country_code(code))
        missing = [
            country.code
            for country in self.env["res.country"].search([])
            if not numeric_country_code(country.code)
        ]
        self.assertFalse(set(missing) - {"DO", "MF", "SS", "XI", "XK"})

    def test_r85_r80_texts(self):
        """R85, R80: long names are truncated with a warning; separators are
        replaced; characters outside Windows-1252 are a report error."""
        self.foreign.name = "Cloud | Services " + "x" * 60
        move = self.bill_at16()
        report = self.report("609", "202603")
        line = report.line_ids.filtered(lambda r: r.move_id == move)
        self.assertEqual(len(line.f609_01), 50)
        self.assertNotIn("|", line.f609_01)
        self.assertIn(
            "supplier name truncated to 50 characters",
            self.messages(report, move, "warning"),
        )
        self.foreign.name = "Łódź Cloud"
        report.action_generate()
        self.assertTrue(
            any(
                "Windows-1252" in f.message and f.severity == "error"
                for f in report.report_finding_ids
            )
        )
        self.assertFalse(report.attachment_id)

    def test_r84_foreign_services_without_abroad_ncf(self):
        """R84: a foreign service bill without a type 17/47 NCF is a warning."""
        move = self.bill(
            self.foreign, "B0100000900", "2026-03-12", [(self.cloud, 100.0, False)]
        )
        report = self.report("609", "202603")
        self.assertFalse(report.line_ids)
        self.assertTrue(
            any(
                f.record_ref == move and f.severity == "warning"
                for f in report.report_finding_ids
            )
        )

    def test_r38_609_withholding_row(self):
        """R38, R84: ISR withheld when paying in a later month."""
        move = self.bill(
            self.foreign,
            "B1700000002",
            "2026-03-12",
            [
                (
                    self.cloud,
                    1000.0,
                    self.taxes("ret_15_income_foreign_royalties_technology"),
                )
            ],
        )
        march = self.report("609", "202603")
        self.assertEqual(march.line_ids.f609_13, "0.00")
        self.assertEqual(march.line_ids.f609_12, "0.00")
        self.assertFalse(march.line_ids.f609_11)
        self.pay(move, 850.0, "2026-04-10", self.bank)
        april = self.report("609", "202604")
        self.assertEqual(april.line_ids.kind, "withholding")
        self.assertEqual(april.line_ids.f609_11, "20260410")
        self.assertEqual(april.line_ids.f609_13, "150.00")
        self.assertEqual(april.line_ids.f609_12, "1000.00")
        self.assertEqual(april.line_ids.f609_09, "20260312")
