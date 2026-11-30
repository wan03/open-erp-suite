from odoo.tests import tagged

from .common import DataSetM

TEST3_LINES = {
    "11080101": (0.0, 5400.0),
    "11080102": (0.0, 5400.0),
    "11080104": (0.0, 5400.0),
    "11080301": (0.0, 5400.0),
    "11080303": (2828.57, 0.0),
    "21030102": (17100.0, 0.0),
    "21030201": (1800.0, 0.0),
    "21030202": (3600.0, 0.0),
    "21030510": (0.0, 5400.0),
    "51010500": (771.43, 0.0),
    "61089900": (900.0, 0.0),
}


@tagged("post_install_l10n", "post_install", "-at_install")
class TestClosing(DataSetM):
    def file_and_close(self, ret, receipt=False):
        if receipt:
            ret.ofv_receipt_number = receipt
        ret.action_mark_filed()
        self.assertEqual(ret.state, "filed")
        ret.action_post_closing()
        self.assertEqual(ret.state, "closed")
        return ret.closing_move_id

    def close_202608(self):
        ret = self.new_return("it1", "202608")
        move = self.file_and_close(ret, "TEST-0001")
        return ret, move

    def test_03_it1_closing(self):
        """Test 3 (R9, R10, R62, R63): IT-1 closing entry for 202608."""
        ret, move = self.close_202608()
        self.assertEqual(ret.ofv_receipt_number, "TEST-0001")
        self.assertEqual(ret.filed_by_id, self.env.user)
        self.assertTrue(ret.filed_at)
        self.assertEqual(move.state, "posted")
        self.assertEqual(str(move.date), "2026-08-31")
        self.assertEqual(move.ref, "IT-1 202608 v1")
        self.assertEqual(move.journal_id, self.misc)
        self.assertEqual(len(move.line_ids), len(TEST3_LINES))
        self.assertEqual(self.closing_lines(move), TEST3_LINES)
        self.assertAlmostEqual(sum(move.line_ids.mapped("debit")), 27000.0, 2)
        self.assertFalse(move.line_ids.tax_ids)
        self.assertFalse(move.line_ids.tax_tag_ids)
        self.assertEqual(str(self.company.tax_lock_date), "2026-08-31")
        # P4's ITBIS carried to cost stays on 51010500.
        p4_line = self.p4.line_ids.filtered(lambda line: line.tax_line_id)
        self.assertEqual(p4_line.account_id.code, "51010500")
        self.assertAlmostEqual(p4_line.balance, 900.0, 2)

    def test_04_ir17_closing(self):
        """Test 4 (R64): IR-17 closing entry for 202608, lock date untouched."""
        before = self.company.tax_lock_date
        ret = self.new_return("ir17", "202608")
        move = self.file_and_close(ret)
        self.assertEqual(move.ref, "IR-17 202608 v1")
        self.assertEqual(str(move.date), "2026-08-31")
        self.assertEqual(
            self.closing_lines(move),
            {
                "21030301": (3000.0, 0.0),
                "21030303": (10000.0, 0.0),
                "21030511": (0.0, 13000.0),
            },
        )
        self.assertEqual(self.company.tax_lock_date, before)

    def test_05_next_month_uses_credit(self):
        """Test 5 (R42, R43, R63): the next IT-1 takes the credit carried
        forward."""
        self.close_202608()
        s7 = self.invoice(
            self.cliente_dos,
            "B0100000102",
            "2026-09-05",
            [(self.consulting, 20000.0, self.taxes("tax_18_sale"))],
        )
        self.pay(s7, 23600.0, "2026-09-10")
        ret = self.new_return("it1", "202609")
        self.assert_values(
            ret,
            {
                "anexo_1": (1, 20000.0),
                "anexo_13": 23600.0,
                "anexo_20": 20000.0,
                "it1_1": 20000.0,
                "it1_10": 20000.0,
                "it1_11": 20000.0,
                "it1_16": 3600.0,
                "it1_21": 3600.0,
                "it1_26": 3600.0,
                "it1_29": 2828.57,
                "it1_33": 771.43,
                "it1_34": 0.0,
                "it1_38": 771.43,
                "it1_68": 771.43,
            },
        )
        self.assertFalse(
            [w for w in self.messages(ret, "warning") if "previous" in w.lower()]
        )
        move = self.file_and_close(ret)
        self.assertEqual(str(move.date), "2026-09-30")
        self.assertEqual(
            self.closing_lines(move),
            {
                "21030102": (3600.0, 0.0),
                "11080303": (0.0, 2828.57),
                "21030510": (0.0, 771.43),
            },
        )

    def test_06_rectification(self):
        """Test 6 (R11, R30, R38, R66): a second version with a manual entry."""
        first, first_move = self.close_202608()
        action = first.action_new_version()
        ret = self.env["l10n_do_dgii.return"].browse(action["res_id"])
        self.assertEqual(ret.version, 2)
        self.assertEqual(ret.state, "draft")
        self.assertEqual(ret.declaration_type, "rectification")
        self.assertEqual(ret.previous_version_id, first)
        self.env["l10n_do_dgii.return.entry"].create(
            {
                "return_id": ret.id,
                "name": "Goods taken for own use",
                "sign": "positive",
                "it1_class": "11",
                "amount": 2000.0,
            }
        )
        ret.action_compute()
        self.assert_values(
            ret,
            {
                "anexo_9": (2, 7000.0),
                "anexo_11": 352000.0,
                "it1_1": 352000.0,
                "it1_10": 102000.0,
                "it1_11": 102000.0,
                "it1_16": 18360.0,
                "anexo_54": 85.80,
                "anexo_55_services": 4632.95,
                "anexo_56_services": 10032.95,
                "anexo_56_total": 15432.95,
                "it1_25": 15432.95,
                "it1_26": 2927.05,
                "it1_34": 2472.95,
            },
        )
        changed = {
            (box.form, box.number) for box in ret.box_ids.filtered("differs")
        }
        self.assertEqual(
            changed,
            {("anexo", n) for n in (9, 11, 54, 55, 56)}
            | {("it1", n) for n in (1, 10, 11, 16, 21, 23, 25, 26, 34)},
        )
        move = self.file_and_close(ret)
        reversal = ret.reversed_closing_move_id
        self.assertTrue(reversal)
        self.assertEqual(reversal.reversed_entry_id, first_move)
        self.assertEqual(reversal.state, "posted")
        self.assertEqual(str(reversal.date), "2026-08-31")
        expected = dict(TEST3_LINES)
        expected.update(
            {
                "51010500": (767.05, 0.0),
                "11080303": (2472.95, 0.0),
                "61089900": (1260.0, 0.0),
            }
        )
        self.assertEqual(self.closing_lines(move), expected)
