from decimal import Decimal

from odoo.tests import tagged

from ..models.return_compute import (
    blocking_findings,
    it1_result,
    proportional_amount,
    section_a_amount,
)
from .common import DataSetM, ReturnsCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIt1DataSetM(DataSetM):
    def test_01_it1_data_set_m(self):
        """Test 1 (R19-R21, R29, R31-R33, R35-R43, R45, R46, R56): IT-1 for
        202608 from data set M."""
        ret = self.new_return("it1", "202608")
        self.assertEqual(ret.layout, "2020")
        self.assertEqual(str(ret.due_date), "2026-09-20")
        self.assertEqual(ret.declaration_type, "normal")
        expected = {
            "anexo_1": (2, 150000.0),
            "anexo_2": (1, 10000.0),
            "anexo_4": (2, 15000.0),
            "anexo_8": (1, 200000.0),
            "anexo_9": (1, 5000.0),
            # Box 11's quantity is not given by the spec: we count every document
            # and entry of boxes 1-10 (our reading; question on the issue).
            "anexo_11": (7, 350000.0),
            "anexo_13": 318000.0,
            "anexo_12": 11800.0,
            "anexo_15": 50000.0,
            "anexo_19": 379800.0,
            "anexo_20": 345000.0,
            "anexo_26": 345000.0,
            "anexo_29": 5400.0,
            "anexo_33": 5400.0,
            "anexo_43": 5000.0,
            "anexo_47_services": 900.0,
            "anexo_47_total": 900.0,
            "anexo_48_services": 900.0,
            "anexo_48_total": 900.0,
            "anexo_50_goods": 5400.0,
            "anexo_50_services": 5400.0,
            "anexo_50_total": 10800.0,
            "anexo_52_goods": 5400.0,
            "anexo_52_services": 5400.0,
            "anexo_52_total": 10800.0,
            "anexo_53_services": 5400.0,
            "anexo_53_total": 5400.0,
            "anexo_54": 85.71,
            "anexo_55_services": 4628.57,
            "anexo_55_total": 4628.57,
            "anexo_56_goods": 5400.0,
            "anexo_56_services": 10028.57,
            "anexo_56_total": 15428.57,
            "it1_1": 350000.0,
            "it1_2": 200000.0,
            "it1_4": 50000.0,
            "it1_9": 250000.0,
            "it1_10": 100000.0,
            "it1_11": 100000.0,
            "it1_16": 18000.0,
            "it1_21": 18000.0,
            "it1_22": 5400.0,
            "it1_23": 10028.57,
            "it1_25": 15428.57,
            "it1_26": 2571.43,
            "it1_30": 5400.0,
            "it1_33": 0.0,
            "it1_34": 2828.57,
            "it1_38": 0.0,
            "it1_39": 20000.0,
            "it1_41": 20000.0,
            "it1_42": 10000.0,
            "it1_50": 3600.0,
            "it1_51": 1800.0,
            "it1_60": 5400.0,
            "it1_62": 5400.0,
            "it1_67": 5400.0,
            "it1_68": 5400.0,
        }
        self.assert_boxes(ret, expected)
        self.assertFalse(self.messages(ret, "error"))
        warnings = self.messages(ret, "warning")
        self.assertEqual(len(warnings), 3, warnings)
        text = "\n".join(warnings)
        self.assertIn("202607", text)
        self.assertIn("IR-17", text)
        self.assertIn("17,100.00", text)
        self.assertIn("18,000.00", text)
        self.assertIn("B0400000012", text)
        self.assertIn("900.00", text)
        # R7: box 11 of the IT-1 opens its documents.
        sources = self.box(ret, "it1_11").source_ids
        self.assertEqual(
            sorted((s.move_id, round(s.amount, 2)) for s in sources),
            sorted(
                [(self.s1, 100000.0), (self.s2, 10000.0), (self.s5, -10000.0)]
            ),
        )

    def test_18_agreement_with_sent_formats(self):
        """Test 18 (R53, R54): a bill changed after 606 was sent, and no sent 607."""
        self.p1.button_draft()
        line = self.p1.invoice_line_ids
        line.price_unit = 31000.0
        self.p1.action_post()
        ret = self.new_return("it1", "202608")
        warnings = [w for w in self.messages(ret, "warning") if "606" in w]
        self.assertTrue(
            any(
                "16,200.00" in w and "16,380.00" in w and "B0100000201" in w
                for w in warnings
            ),
            warnings,
        )
        # Without any sent 607 for 202608: R53.
        self.formats["607"].with_context(l10n_do_dgii_generating=True).write(
            {"state": "generated"}
        )
        ret.action_compute()
        self.assertTrue(
            any(
                "607" in w and "sent" in w.lower()
                for w in self.messages(ret, "warning")
            )
        )


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIt1Cases(ReturnsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sale18 = cls.taxes("tax_18_sale")
        cls.sale0 = cls.taxes("tax_0_sale")

    # Test 7 (R21): late credit notes, each case alone.

    def make_s7(self):
        s7 = self.invoice(
            self.cliente_dos,
            "B0100000102",
            "2026-09-05",
            [(self.consulting, 20000.0, self.sale18)],
        )
        self.pay(s7, 23600.0, "2026-09-10")
        return s7

    def check_late(self, ret, late):
        self.assert_values(
            ret,
            {
                "anexo_4": (1, 1000.0),
                "anexo_9": (1, 1000.0) if late else (0, 0.0),
                "anexo_43": 1000.0 if late else 0.0,
                "it1_11": 0.0 if late else -1000.0,
            },
        )

    def test_07a_late_note_ecf_modified_date(self):
        """Test 7a (R21): an e-NCF note dated 49 days after l10n_do_ecf's
        modified-document date is late."""
        self.make_s7()
        note = self.refund(
            self.cliente_dos,
            False,
            "2026-10-20",
            [(self.consulting, 1000.0, self.sale18)],
        )
        note.write(
            {
                "l10n_do_ecf_encf": "E340000000005",
                "l10n_do_ecf_modified_date": "2026-09-01",
            }
        )
        self.check_late(self.new_return("it1", "202610"), True)

    def test_07b_late_note_modified_ncf(self):
        """Test 7b (R21): the credited document found by its fiscal number."""
        self.make_s7()
        self.refund(
            self.cliente_dos,
            "B0400000020",
            "2026-10-21",
            [(self.consulting, 1000.0, self.sale18)],
            l10n_do_dgii_modified_fiscal_number="B0100000102",
        )
        self.check_late(self.new_return("it1", "202610"), True)

    def test_07c_note_not_late(self):
        """Test 7c (R21): 27 days is not late."""
        self.make_s7()
        self.refund(
            self.cliente_dos,
            "B0400000021",
            "2026-10-02",
            [(self.consulting, 1000.0, self.sale18)],
            l10n_do_dgii_modified_fiscal_number="B0100000102",
        )
        self.check_late(self.new_return("it1", "202610"), False)

    def test_07d_note_credited_unknown(self):
        """Test 7d (R21): a credited document not in the database: not late, with
        a warning."""
        self.make_s7()
        self.refund(
            self.cliente_dos,
            "B0400000022",
            "2026-10-22",
            [(self.consulting, 1000.0, self.sale18)],
            l10n_do_dgii_modified_fiscal_number="B0100000999",
        )
        ret = self.new_return("it1", "202610")
        self.check_late(ret, False)
        self.assertTrue(
            any(
                "date of credited document unknown" in w
                for w in self.messages(ret, "warning")
            )
        )

    # Test 8 (R20, R32-R34, R38-R40)

    def make_test8(self):
        self.invoice(
            self.zona_franca,
            "B1400000001",
            "2026-10-05",
            [(self.consulting, 40000.0, self.sale0)],
        )
        export = self.invoice(
            self.foreign_buyer,
            False,
            "2026-10-06",
            [(self.consulting, 60000.0, self.sale0)],
        )
        export.l10n_do_ecf_encf = "E460000000002"
        self.invoice(
            self.cliente_dos,
            "B0100000104",
            "2026-10-07",
            [(self.used_truck, 50000.0, self.sale18)],
            l10n_do_ecf_income_type="05",
        )
        self.invoice(
            self.cliente_dos,
            "B0100000105",
            "2026-10-08",
            [(self.technical_direction, 100000.0, self.taxes("tax_18_of_10"))],
        )
        government = self.invoice(
            self.gobierno,
            "B1500000001",
            "2026-10-09",
            [(self.consulting, 10000.0, self.sale18 | self.tax_customer_withheld)],
        )
        self.pay(government, 11260.0, "2026-10-20")

    def test_08_classes(self):
        """Test 8 (R20, R32, R33, R34, R38, R39, R40): classes and boxes."""
        self.make_test8()
        ret = self.new_return("it1", "202610")
        self.assert_values(
            ret,
            {
                "anexo_1": (2, 150000.0),
                "anexo_6": (1, 40000.0),
                "anexo_7": (1, 10000.0),
                "anexo_8": (1, 60000.0),
                "anexo_11": 260000.0,
                "anexo_20": 210000.0,
                "anexo_24": 50000.0,
                "anexo_26": 260000.0,
                "anexo_31": 540.0,
                "anexo_29": 0.0,
                "anexo_33": 540.0,
                "anexo_34": 100000.0,
                "anexo_37": 100000.0,
                "anexo_38": 90000.0,
                "anexo_54": 42.31,
                "it1_1": 260000.0,
                "it1_2": 0.0,
                "it1_3": 60000.0,
                "it1_4": 0.0,
                "it1_5": 40000.0,
                "it1_6": 90000.0,
                "it1_9": 190000.0,
                "it1_10": 70000.0,
                "it1_11": 20000.0,
                "it1_15": 50000.0,
                "it1_16": 3600.0,
                "it1_20": 9000.0,
                "it1_21": 12600.0,
                "it1_30": 540.0,
            },
        )
        self.assertAlmostEqual(self.box(ret, "anexo_34").second_amount, 10000.0, 2)
        self.assertAlmostEqual(self.box(ret, "anexo_37").second_amount, 10000.0, 2)
        self.assertFalse(self.messages(ret, "error"))
        self.assertFalse(
            [w for w in self.messages(ret, "warning") if "ITBIS charged" in w]
        )

    def test_08_variant_line_without_itbis(self):
        """Test 8 variant (R39): a product line without ITBIS is an error naming
        the document."""
        self.invoice(
            self.cliente_dos,
            "B0100000106",
            "2026-10-07",
            [(self.consulting, 100.0, False)],
        )
        ret = self.new_return("it1", "202610")
        errors = self.messages(ret, "error")
        self.assertTrue(any("B0100000106" in e for e in errors), errors)

    def test_08_variant_buyer_ncf_type(self):
        """Test 8 variant (R20): a buyer-issued NCF type on a customer invoice."""
        self.invoice(
            self.cliente_dos,
            "B1100000001",
            "2026-10-07",
            [(self.consulting, 100.0, self.sale18)],
        )
        ret = self.new_return("it1", "202610")
        errors = self.messages(ret, "error")
        self.assertTrue(any("B1100000001" in e for e in errors), errors)

    def test_09_imports_and_missing_ncf(self):
        """Test 9 (R36, R57): imports without NCF count; other ITBIS without NCF
        does not; a customer invoice without NCF is listed."""
        imported = self.bill(
            self.agencia,
            False,
            "2026-10-12",
            [(self.paper, 100000.0, self.taxes("tax_18_importation"))],
        )
        local = self.bill(
            self.suplidor_uno,
            False,
            "2026-10-13",
            [(self.paper, 10000.0, self.taxes("tax_18_purch"))],
        )
        sale = self.invoice(
            self.cliente_dos,
            False,
            "2026-10-14",
            [(self.consulting, 1000.0, self.sale18)],
        )
        ret = self.new_return("it1", "202610")
        self.assert_values(
            ret,
            {
                "anexo_50_imports": 18000.0,
                "anexo_50_goods": 0.0,
                "anexo_56_imports": 18000.0,
                "it1_24": 18000.0,
                "anexo_1": (0, 0.0),
                "anexo_11": 0.0,
            },
        )
        warnings = self.messages(ret, "warning")
        self.assertTrue(
            any(
                "ITBIS not deductible this period" in w and local.name in w
                for w in warnings
            ),
            warnings,
        )
        self.assertFalse([w for w in warnings if imported.name in w], warnings)
        self.assertTrue(any(sale.name in w for w in warnings), warnings)

    def test_10_proportionality_example(self):
        """Test 10 (R38): DGII's proportionality example; the coefficient
        function with DGII's examples 2 and 3."""
        self.invoice(
            self.cliente_dos,
            "B0100000106",
            "2026-11-02",
            [(self.consulting, 1202000.0, self.sale18)],
        )
        rice = self.invoice(
            self.cliente_dos, False, "2026-11-03", [(self.rice, 800000.0, self.sale0)]
        )
        rice.l10n_do_ecf_encf = "E310000000020"
        self.bill(
            self.suplidor_uno,
            "B0100000300",
            "2026-11-04",
            [(self.advertising, 172000.0, self.tax_proportional)],
        )
        ret = self.new_return("it1", "202611")
        self.assert_values(
            ret,
            {
                "anexo_53_services": 30960.0,
                "anexo_54": 60.04,
                "anexo_55_services": 18588.37,
            },
        )
        self.assertEqual(
            proportional_amount(Decimal("3240.00"), 225000, 285000), Decimal("2557.89")
        )
        self.assertEqual(
            proportional_amount(Decimal("621000.00"), 30453821, 43351021),
            Decimal("436248.61"),
        )

    def test_11_section_a_rates(self):
        """Test 11 (R26, R46, R47): the form's rates against the withheld ITBIS."""
        moral = self.bill(
            self.suplidor_uno,
            "B0100000400",
            "2026-10-05",
            [
                (
                    self.consulting,
                    50000.0,
                    self.taxes("tax_18_purch_serv", "ret_30_tax_moral"),
                )
            ],
        )
        self.pay(moral, 56300.0, "2026-10-10")
        nonformal = self.tax_ref("ret_75_tax_nonformal")
        nonformal.active = True
        receipt = self.bill(
            self.luis,
            "B1100000005",
            "2026-10-06",
            [(self.paper, 10000.0, self.taxes("tax_18_purch") | nonformal)],
        )
        self.pay(receipt, 10450.0, "2026-10-10")
        ret = self.new_return("it1", "202610")
        self.assert_values(
            ret,
            {"it1_43": 50000.0, "it1_52": 2700.0, "it1_47": 10000.0, "it1_56": 1800.0},
        )
        errors = ret.finding_ids.filtered(lambda f: f.severity == "error")
        self.assertEqual(len(errors), 1, errors.mapped("message"))
        self.assertEqual(errors.box_id.code, "it1_56")
        self.assertIn("1,350.00", errors.message)
        self.assertIn("1,800.00", errors.message)
        self.assertIn("18", errors.message)
        self.assertEqual(section_a_amount(Decimal("12345.67"), 43), Decimal("666.67"))

    def test_11_section_a_full_withholding(self):
        """Test 11 (R47): 100 % withheld on a purchase receipt: no error."""
        receipt = self.bill(
            self.luis,
            "B1100000005",
            "2026-10-06",
            [
                (
                    self.paper,
                    10000.0,
                    self.taxes("tax_18_purch", "ret_100_tax_nonformal"),
                )
            ],
        )
        self.pay(receipt, 10000.0, "2026-10-10")
        ret = self.new_return("it1", "202610")
        self.assert_values(ret, {"it1_47": 10000.0, "it1_56": 1800.0})
        self.assertFalse(self.messages(ret, "error"))

    def norma_0226(self, ncf, paid):
        self.suplidor_dos.l10n_do_dgii_electronic_since = "2026-01-01"
        move = self.bill(
            self.suplidor_dos,
            ncf,
            "2026-09-10",
            [
                (
                    self.security,
                    10000.0,
                    self.taxes("tax_18_purch_serv", "ret_100_tax_security"),
                )
            ],
        )
        self.pay(move, 10000.0, paid)
        ret = self.new_return("it1", "202609")
        self.assertAlmostEqual(self.box(ret, "it1_42").amount, 10000.0, 2)
        return [w for w in self.messages(ret, "warning") if "02-26" in w]

    def test_12_norma_0226(self):
        """Test 12 (R58): an e-CF of an electronic issuer paid from 2026-09-16."""
        warnings = self.norma_0226("E310000000010", "2026-09-20")
        self.assertEqual(len(warnings), 1)
        self.assertIn("E310000000010", warnings[0])

    def test_12_norma_0226_paid_before(self):
        """Test 12 (R58): paid on 2026-09-15: no warning."""
        self.assertFalse(self.norma_0226("E310000000010", "2026-09-15"))

    def test_12_norma_0226_series_b(self):
        """Test 12 (R58): a series B fiscal number: no warning."""
        self.assertFalse(self.norma_0226("B0100000079", "2026-09-20"))

    def test_13_result_formulas(self):
        """Test 13 (R43): IT-1 33 and 34."""
        zero = Decimal("0")
        self.assertEqual(
            it1_result(zero, Decimal("500"), zero, Decimal("100"), zero, zero, zero),
            (Decimal("0.00"), Decimal("600.00")),
        )
        self.assertEqual(
            it1_result(Decimal("1000"), zero, zero, zero, Decimal("400"), zero, zero),
            (Decimal("600.00"), Decimal("0.00")),
        )
        self.assertEqual(
            it1_result(Decimal("1000"), zero, zero, zero, Decimal("1500"), zero, zero),
            (Decimal("0.00"), Decimal("500.00")),
        )

    def test_14_blocking_checks(self):
        """Test 14 (R55): DGII's blocking checks."""
        d = Decimal
        self.assertEqual(
            len(blocking_findings(d("16200.01"), d("16200.00"), d("0"), d("0"))), 1
        )
        self.assertFalse(
            blocking_findings(d("16200.00"), d("16200.00"), d("0"), d("0"))
        )
        self.assertEqual(
            len(blocking_findings(d("0"), d("0"), d("5399.99"), d("5400.00"))), 1
        )
        self.assertFalse(blocking_findings(d("0"), d("0"), d("5400.00"), d("5400.00")))

    def test_21_missing_attributes(self):
        """Test 21 (R23, R26, R27): taxes without the attribute the return needs."""
        twelve = self.env["account.tax"].create(
            {
                "name": "ITBIS 12 % test",
                "amount": 12.0,
                "type_tax_use": "sale",
                "company_id": self.company.id,
                "l10n_do_dgii_category": "itbis",
            }
        )
        self.assertFalse(twelve.l10n_do_dgii_it1_sales_class)
        self.invoice(
            self.cliente_dos,
            "B0100000107",
            "2026-10-05",
            [(self.consulting, 100.0, twelve)],
        )
        itbis_wh = self.make_tax(
            "ITBIS withheld without box (test)",
            -18.0,
            "purchase",
            "21030201",
            l10n_do_dgii_category="itbis_withholding",
        )
        isr_wh = self.make_tax(
            "ISR type 05 without concept (test)",
            -1.0,
            "purchase",
            "21030305",
            l10n_do_dgii_category="isr_withholding",
            l10n_do_dgii_isr_type="05",
        )
        self.assertFalse(itbis_wh.l10n_do_dgii_it1_withholding_box)
        self.assertFalse(isr_wh.l10n_do_dgii_ir17_concept)
        bill = self.bill(
            self.suplidor_uno,
            "B0100000500",
            "2026-10-06",
            [
                (
                    self.consulting,
                    1000.0,
                    self.taxes("tax_18_purch_serv") | itbis_wh | isr_wh,
                )
            ],
        )
        self.pay(bill, bill.amount_total, "2026-10-07")
        it1 = self.new_return("it1", "202610")
        errors = self.messages(it1, "error")
        self.assertEqual(len([e for e in errors if "ITBIS 12 % test" in e]), 1, errors)
        self.assertEqual(
            len([e for e in errors if "ITBIS withheld without box (test)" in e]),
            1,
            errors,
        )
        ir17 = self.new_return("ir17", "202610")
        errors = self.messages(ir17, "error")
        self.assertEqual(
            len([e for e in errors if "ISR type 05 without concept (test)" in e]),
            1,
            errors,
        )
