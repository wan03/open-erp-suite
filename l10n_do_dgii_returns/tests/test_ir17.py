from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DataSetM, ReturnsCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIr17DataSetM(DataSetM):
    def test_02_ir17_data_set_m(self):
        """Test 2 (R22, R48, R50, R51): IR-17 for 202608 from data set M."""
        ret = self.new_return("ir17", "202608")
        self.assertEqual(ret.layout, "2026")
        self.assertEqual(str(ret.due_date), "2026-09-10")
        self.assert_boxes(
            ret,
            {
                "ir17_2": 20000.0,
                "ir17_5": 100000.0,
                "ir17_25": 13000.0,
                "r9c_35": 0.0,
                "ir17_26": 0.0,
                "ir17_27": 13000.0,
                "ir17_29": 13000.0,
                "ir17_33": 13000.0,
                "ir17_37": 13000.0,
            },
        )
        line2 = self.box(ret, "ir17_2")
        self.assertAlmostEqual(line2.rate, 15.0)
        self.assertAlmostEqual(line2.second_amount, 3000.0, 2)
        line5 = self.box(ret, "ir17_5")
        self.assertAlmostEqual(line5.rate, 10.0)
        self.assertAlmostEqual(line5.second_amount, 10000.0, 2)
        self.assertFalse(self.messages(ret), self.messages(ret))


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIr17Cases(ReturnsCommon):
    def fees_bill(self, taxes, paid_amount):
        move = self.bill(
            self.ana, "B0100000032", "2026-06-10", [(self.consulting, 20000.0, taxes)]
        )
        self.pay(move, paid_amount, "2026-06-20")
        return move

    def test_15_layout_2025(self):
        """Test 15 (R3, R48, R49, R51): layout 2025 and its rates."""
        self.fees_bill(self.tax_isr_fees, 18000.0)
        ret = self.new_return("ir17", "202606")
        self.assertEqual(ret.layout, "2025")
        self.assert_boxes(
            ret,
            {
                "ir17_2": 20000.0,
                "ir17_22": 2000.0,
                "ir17_24": 2000.0,
                "ir17_26": 2000.0,
                "ir17_30": 2000.0,
                "ir17_34": 2000.0,
            },
        )
        line2 = self.box(ret, "ir17_2")
        self.assertAlmostEqual(line2.rate, 10.0)
        self.assertAlmostEqual(line2.second_amount, 2000.0, 2)
        self.assertFalse(self.messages(ret, "error"))

    def test_15_old_rate_error(self):
        """Test 15 (R49): 15 % withheld where the form applies 10 %."""
        self.fees_bill(self.taxes("ret_15_income_person"), 17000.0)
        ret = self.new_return("ir17", "202606")
        errors = ret.finding_ids.filtered(lambda f: f.severity == "error")
        self.assertEqual(len(errors), 1, errors.mapped("message"))
        self.assertEqual(errors.box_id.code, "ir17_2")
        for part in ("3,000.00", "2,000.00", "10 %", "202606"):
            self.assertIn(part, errors.message)

    def test_16_r9c(self):
        """Test 16 (R50): a treaty withholding goes to R9C."""
        move = self.bill(
            self.banco_iberico,
            "B1700000002",
            "2026-08-12",
            [(self.loan_interest, 50000.0, self.tax_treaty)],
        )
        self.pay(move, 45000.0, "2026-08-20")
        ret = self.new_return("ir17", "202608")
        box5 = self.box(ret, "r9c_5")
        self.assertAlmostEqual(box5.amount, 50000.0, 2)
        self.assertAlmostEqual(box5.second_amount, 5000.0, 2)
        self.assertAlmostEqual(box5.rate, 10.0, 2)
        self.assert_boxes(
            ret,
            {
                "r9c_5": 50000.0,
                "r9c_17": 5000.0,
                "r9c_34": 0.0,
                "r9c_35": 5000.0,
                "ir17_25": 0.0,
                "ir17_26": 5000.0,
                "ir17_27": 5000.0,
                "ir17_29": 5000.0,
                "ir17_33": 5000.0,
                "ir17_37": 5000.0,
            },
        )

    def test_17_complementary_benefits(self):
        """Test 17 (R51, R64): box 28, and its closing entry."""
        ret = self.new_return("ir17", "202611")
        box28 = self.box(ret, "ir17_28")
        box28.manual_amount = 100000.0
        self.assertAlmostEqual(box28.amount, 100000.0, 2)
        self.assertAlmostEqual(box28.second_amount, 27000.0, 2)
        self.assert_values(ret, {"ir17_29": 27000.0, "ir17_33": 27000.0})
        ret.action_compute()
        ret.action_mark_filed()
        with self.assertRaisesRegex(UserError, "Complementary-benefits"):
            ret.action_post_closing()
        self.company.l10n_do_dgii_returns_complementary_account_id = (
            self.complementary_expense
        )
        ret.action_post_closing()
        self.assertEqual(ret.state, "closed")
        self.assertEqual(
            self.closing_lines(ret.closing_move_id),
            {"61089901": (27000.0, 0.0), "21030511": (0.0, 27000.0)},
        )
