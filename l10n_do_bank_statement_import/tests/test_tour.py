# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 12 of specs/l10n_do_bank_statement_import.md (R7, R11)."""

from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        new_test_user(
            cls.env,
            login="do_accountant",
            name="Contable Ficticio",
            groups="base.group_user,account.group_account_manager",
        )

    def test_12_accountant_finds_templates(self):
        """Test 12: an accounting administrator finds and opens the templates."""
        action = self.env.ref(
            "account_statement_import_sheet_file."
            "action_statement_import_sheet_report_mappings"
        )
        self.start_tour(
            f"/odoo/action-{action.id}",
            "l10n_do_bank_statement_import_find_templates",
            login="do_accountant",
        )
