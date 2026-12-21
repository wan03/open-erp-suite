# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import format_date

from .common import BanescoCommon


@tagged("post_install", "-at_install")
class TestChecks(BanescoCommon):
    def _assert_confirm_fails(self, order, *fragments):
        with self.assertRaises(UserError) as error:
            order.draft2open()
        message = str(error.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.payment_ids)
        self.assertFalse(order.payment_lot_ids)
        return message

    def test_at06_missing_account_type(self):
        """AT-6 (R24.3, R30): a beneficiary account with no Dominican account
        type stops confirmation of a Banesco order, not of a manual one."""
        self.s2_account.l10n_do_account_type = False
        order = self._order(self.b3)
        line = order.payment_line_ids
        self._assert_confirm_fails(
            order, line.name, "José Pérez Núñez", "Dominican account type"
        )
        manual = self._order(
            self.b4 | self.b5, method_line=self.manual_line, date_prefered="due"
        )
        self.s3_account.l10n_do_account_type = False
        manual.draft2open()
        self.assertEqual(manual.state, "open")
        self.s2_account.l10n_do_account_type = "savings"
        order.draft2open()
        self.assertEqual(order.state, "open")
        self.assertEqual(len(order.payment_ids), 1)

    def test_at07a_debit_account_not_banesco(self):
        """AT-7 (a) (R21): the journal's account must be at Banesco."""
        self.company_account.bank_id = self.bank_popular
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "1234567890", "Banesco")

    def test_at07b_debit_account_too_long(self):
        """AT-7 (b) (R21): the journal's account has at most 12 digits."""
        self.company_account.sudo().acc_number = "1234-567890-123"
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "1234567890123", "12 digits")

    def test_r21_debit_account_missing(self):
        """R21: the journal must have a bank account."""
        order = self._order(self.b1)
        self.journal.bank_account_id = False
        self._assert_confirm_fails(order, "Banesco DOP", "bank account")

    def test_at07c_beneficiary_account_not_digits(self):
        """AT-7 (c) (R24.2): the beneficiary account is 1-20 digits."""
        self.s2_account.sudo().acc_number = "07-12345A"
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "José Pérez Núñez", "0712345A", "20 digits")

    def test_at07d_bank_without_routing(self):
        """AT-7 (d) (R24.5): an ACH payment needs the bank's routing number."""
        bank = self.env["res.bank"].create({"name": "Banco sin código"})
        self.s2_account.bank_id = bank
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "Banco sin código", "routing number")

    def test_at07e_bank_without_lbtr_code(self):
        """AT-7 (e) (R24.5): an LBTR payment needs the bank's LBTR code."""
        self.bank_popular.l10n_do_lbtr_code = False
        order = self._order(self.b1 | self.b3, l10n_do_channel="lbtr")
        self.assertEqual(order.l10n_do_channel, "lbtr")
        self._assert_confirm_fails(order, "Banco Popular Dominicano", "LBTR code")

    def test_at07f_no_tax_id(self):
        """AT-7 (f) (R26): the beneficiary needs a tax ID."""
        self.s2.vat = False
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "José Pérez Núñez", "tax ID")

    def test_r26_tax_id_too_long(self):
        """R26, R43: the identification has at most 15 characters."""
        self.s2.with_context(no_vat_validation=True).vat = "001-0000000-9-123456"
        order = self._order(self.b3)
        self._assert_confirm_fails(order, "00100000009123456", "15 characters")

    def test_at07g_account_currency(self):
        """AT-7 (g) (R24.4): an account with a currency must match the payment's."""
        self.s2_account.currency_id = self.usd
        order = self._order(self.b1 | self.b3)
        self._assert_confirm_fails(order, "José Pérez Núñez", "USD", "DOP")

    def test_at07_two_problems_one_error(self):
        """AT-7 (c)+(f): every problem is listed in one error, one per line."""
        self.s2_account.sudo().acc_number = "07-12345A"
        self.s2.vat = False
        order = self._order(self.b1 | self.b3)
        message = self._assert_confirm_fails(order, "20 digits", "tax ID")
        self.assertGreaterEqual(len(message.splitlines()), 3)

    def test_r24_missing_bank(self):
        """R24.1: the beneficiary account must have a bank."""
        self.s2_account.bank_id = False
        order = self._order(self.b3)
        self._assert_confirm_fails(order, "0712345678", "no bank")

    def test_r27_holder_name(self):
        """R27: the holder's name must keep something after normalisation."""
        self.s2_account.acc_holder_name = "%#&"
        order = self._order(self.b3)
        self._assert_confirm_fails(order, "José Pérez Núñez", "holder")

    def test_r22_currency(self):
        """R22: only DOP and USD can be paid in a Banesco file."""
        eur = self.setup_other_currency("EUR")
        bill = self._bill(self.s1, 100.0, "FACT-EUR", "2026-12-15", currency=eur)
        order = self._order(bill)
        self._assert_confirm_fails(order, "EUR", "DOP or USD")

    def test_at08_one_date(self):
        """AT-8 (R25): due dates that differ give two lots, which a Banesco file
        cannot hold; a fixed date gives one lot."""
        order = self._order(self.b1 | self.b5, date_prefered="due")
        message = self._assert_confirm_fails(
            order,
            format_date(self.env, date(2026, 12, 12)),
            format_date(self.env, date(2026, 12, 11)),
            "fixed execution date",
            "split",
        )
        self.assertIn("DOP", message)
        order.write({"date_prefered": "fixed", "date_scheduled": "2026-12-15"})
        order.draft2open()
        self.assertEqual(order.state, "open")
        self.assertEqual(order.payment_lot_count, 1)

    def test_at14_amount_limit(self):
        """AT-14 (R28): an amount over 9,999,999,999.99 stops the file; the
        limit itself is written as 999999999999."""
        big = self._bill(self.s1, 10000000000.00, "FACT-BIG", "2026-12-15")
        order = self._order(big)
        order.draft2open()
        payment = order.payment_ids
        with self.assertRaises(UserError) as error:
            order.open2generated()
        self.assertIn(payment.memo, str(error.exception))
        self.assertIn("12 digits", str(error.exception))
        self.assertEqual(order.state, "open")
        self.assertFalse(order.payment_file_id)

        limit = self._bill(self.s1, 9999999999.99, "FACT-LIMIT", "2026-12-15")
        order = self._order(limit)
        header, detail = self._records(self._generate(order))
        self.assertEqual(header[58:70], "999999999999")
        self.assertEqual(detail[65:77], "999999999999")

    def test_r28_total_limit(self):
        """R28: the header total must fit in 12 digits too."""
        b_a = self._bill(self.s1, 6000000000.00, "FACT-A", "2026-12-15")
        b_b = self._bill(self.s2, 6000000000.00, "FACT-B", "2026-12-15")
        order = self._order(b_a | b_b)
        order.draft2open()
        with self.assertRaises(UserError) as error:
            order.open2generated()
        self.assertIn("total", str(error.exception))
        self.assertEqual(order.state, "open")

    def test_r21_checked_again_at_generation(self):
        """Section E: the checks run again when the file is generated."""
        order = self._order(self.b3)
        order.draft2open()
        self.s2_account.l10n_do_account_type = False
        with self.assertRaises(UserError) as error:
            order.open2generated()
        self.assertIn("Dominican account type", str(error.exception))
        self.assertEqual(order.state, "open")
        self.assertFalse(order.payment_file_id)
