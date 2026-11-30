# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import BanescoCommon


@tagged("post_install", "-at_install")
class TestSettings(BanescoCommon):
    def test_r16_payment_method(self):
        """R16, R18: one outbound method for payment orders that needs a bank
        account, usable on any bank journal, whose payments show the
        recipient's bank account."""
        method = self.banesco_method
        self.assertEqual(method.code, "l10n_do_banesco")
        self.assertEqual(method.payment_type, "outbound")
        self.assertTrue(method.payment_order_ok)
        self.assertTrue(method.bank_account_required)
        info = self.env["account.payment.method"]._get_payment_method_information()
        self.assertEqual(info["l10n_do_banesco"], {"mode": "multi", "type": ("bank",)})
        self.assertIn(
            "l10n_do_banesco",
            self.env["account.payment"]._get_method_codes_using_bank_account(),
        )

    def test_at05_method_line_and_order_channel(self):
        """AT-5 (R19, R20): a new method line has transaction type PP, channel
        ACH and a fixed execution date; the order takes the line's channel,
        which is locked once the file is generated."""
        line = self.env["account.payment.method.line"].create(
            {
                "name": "Banesco new",
                "journal_id": self.journal.id,
                "payment_method_id": self.banesco_method.id,
                "selectable": True,
            }
        )
        self.assertEqual(line.l10n_do_transaction_type, "PP")
        self.assertEqual(line.l10n_do_channel, "ach")
        self.assertEqual(line.default_date_prefered, "fixed")
        first = self._order(self.b3, method_line=line)
        self.assertEqual(first.l10n_do_channel, "ach")
        self.assertEqual(first.date_prefered, "fixed")
        line.l10n_do_channel = "lbtr"
        second = self._order(self.b4, method_line=line)
        self.assertEqual(second.l10n_do_channel, "lbtr")
        self.assertEqual(first.l10n_do_channel, "ach")
        # It can change while draft or confirmed...
        first.l10n_do_channel = "lbtr"
        first.draft2open()
        first.l10n_do_channel = "ach"
        first.open2generated()
        # ...and not afterwards.
        with self.assertRaises(UserError):
            first.l10n_do_channel = "lbtr"
        self.assertEqual(first.l10n_do_channel, "ach")

    def test_r19_other_methods_untouched(self):
        """R4, R19, R20: a method line of another method keeps OCA's default
        date type, and its orders have no channel."""
        self.assertFalse(self.manual_line.default_date_prefered)
        order = self._order(
            self.b3, method_line=self.manual_line, date_prefered="due"
        )
        self.assertFalse(order.l10n_do_channel)

    def test_r20_order_form(self):
        """R20, R48: the order form shows the channel for Banesco orders."""
        arch = self.env["account.payment.order"].get_view(view_type="form")["arch"]
        self.assertIn('name="l10n_do_channel"', arch)
        self.assertIn('name="l10n_do_banesco_reminder"', arch)
        Order = self.env["account.payment.order"].with_context(
            default_payment_type="outbound"
        )
        with Form(Order) as form:
            form.payment_method_line_id = self.method_line
            self.assertEqual(form.l10n_do_channel, "ach")
            form.date_scheduled = "2026-12-15"

    def test_r12_account_type(self):
        """R12, R13, R15: the Dominican account type is empty by default and
        shown for Dominican banks or Dominican companies."""
        account = self.env["res.partner.bank"].create(
            {"acc_number": "5555", "partner_id": self.s2.id}
        )
        self.assertFalse(account.l10n_do_account_type)
        # The test company is Dominican.
        self.assertTrue(account.l10n_do_show_account_type)
        foreign_company = self.env["res.company"].create(
            {"name": "Foreign Co", "country_id": self.env.ref("base.us").id}
        )
        other_account = (
            self.env["res.partner.bank"]
            .with_company(foreign_company)
            .create({"acc_number": "6666", "partner_id": self.s2.id})
        )
        self.assertFalse(other_account.l10n_do_show_account_type)
        other_account.bank_id = self.bank_popular
        self.assertTrue(other_account.l10n_do_show_account_type)
        Account = self.env["res.partner.bank"]
        self.assertIn(
            'name="l10n_do_account_type"', Account.get_view(view_type="form")["arch"]
        )
        self.assertIn(
            'name="l10n_do_account_type"', Account.get_view(view_type="list")["arch"]
        )
