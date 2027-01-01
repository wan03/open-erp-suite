# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R90 and acceptance test A8 of specs/l10n_do_payroll_statutory_pay.md for the
Christmas salary: who reads and confirms a Christmas payslip, who answers D11
and who sets the company's default for paying one twelfth without the cap."""

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import D, DoChristmasCase


@tagged("post_install", "-at_install")
class TestAccess(DoChristmasCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._officer_manages_ventas()

    def setUp(self):
        super().setUp()
        self.year_history(self.ana, 60000.0)
        self.slip = self.christmas(self.ana)

    def test_a8_outsiders_read_nothing(self):
        """A8 (R90): an HR user and an accountant get an access error reading
        Ana's Christmas payslip of test B1, or a Christmas run."""
        run = self.christmas_run(self.gerardo)
        for user in (self.hr_user, self.accountant):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.slip.with_user(user).read(["number"])
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    run.with_user(user).read(["name"])

    def test_a8_officer_reads_and_confirms(self):
        """A8 (R90): the payroll officer reads, computes and confirms Ana's
        Christmas payslip of test B1."""
        slip = self.slip.with_user(self.officer)
        self.assertEqual(slip.employee_id, self.ana)
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NAV": 60000.00})
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")

    def test_a8_only_managers_answer_d11(self):
        """A8 (R90): answering D11 gives the payroll officer an access error;
        the payroll manager answers it."""
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.answer("D11", "minimo_empresa", D(2026, 1, 1), user=self.officer)
        answer = self.answer(
            "D11", "minimo_empresa", D(2026, 1, 1), user=self.manager
        )
        self.assertEqual(answer.option_id.code, "minimo_empresa")

    def test_r90_uncapped_default_only_for_managers(self):
        """R90: only the payroll manager sets "pay one twelfth without the
        cap" as the company's default, on the settings page."""
        Setup = self.env["l10n_do.payroll.setup"]
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            Setup.with_user(self.officer).action_open()
        action = Setup.with_user(self.manager).action_open()
        setup = Setup.with_user(self.manager).browse(action["res_id"])
        setup.christmas_uncapped = True
        setup.action_apply()
        self.assertTrue(self.company.l10n_do_christmas_uncapped)
