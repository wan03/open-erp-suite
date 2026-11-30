# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import BanescoCommon


@tagged("post_install", "-at_install")
class TestTour(BanescoCommon, HttpCase):
    """Acceptance test 18 as a browser journey (standards/testing.md)."""

    # The browser runs on the real clock; the tour picks an execution date in
    # the future instead of the spec's 2026-12-15 (see the tour's comment).
    freeze_date = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(
            cls.env,
            login="contable_banesco",
            groups="account.group_account_user,base.group_partner_manager,"
            "account_payment_batch_oca.group_account_payment",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_at18_accountant_pays_by_banesco_file(self):
        """AT-18 (R13, R20, R31, R48): set the supplier account's type, add two
        bills to a Banesco payment order, confirm, generate the file; the
        reminder to upload it at the bank is shown."""
        self.s2_account.l10n_do_account_type = False
        self.start_tour(
            f"/odoo/action-base.action_res_partner_bank_account_form/{self.s2_account.id}",
            "l10n_do_bank_payment_file_tour",
            login="contable_banesco",
        )
        self.assertEqual(self.s2_account.l10n_do_account_type, "savings")
        order = self.env["account.payment.order"].search(
            [("payment_method_line_id", "=", self.method_line.id)]
        )
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, "generated")
        self.assertEqual(
            order.payment_line_ids.move_line_id.move_id, self.b3 | self.b4
        )
        self.assertEqual(order.payment_file_id.name, f"{order.name}.txt")
        self.assertTrue(order.payment_file_id.raw.startswith(b"C"))
