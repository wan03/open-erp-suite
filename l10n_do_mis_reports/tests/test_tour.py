# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import L10nDoMisReportsCommon


@tagged("post_install", "-at_install")
class TestTour(HttpCase, L10nDoMisReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_do1()
        cls.accountant = new_test_user(
            cls.env,
            login="do_mis_tour",
            password="do_mis_tour",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_21_tour(self):
        """Acceptance test 21. R40, R41: menu, wizard, MIS preview."""
        self.start_tour(
            "/odoo",
            "l10n_do_mis_reports_tour",
            login="do_mis_tour",
        )
