# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R1 of specs/l10n_do_payroll_filings.md: the module's manifest."""

from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestModule(TransactionCase):
    def test_r1_manifest(self):
        """R1: version, licence, author and status; its only dependency is the
        TSS files module."""
        manifest = get_manifest("l10n_do_payroll_profit_sharing")
        self.assertEqual(
            (
                manifest["version"],
                manifest["license"],
                manifest["author"],
                manifest["development_status"],
            ),
            ("19.0.1.0.0", "AGPL-3", "open-erp-suite contributors", "Alpha"),
        )
        self.assertEqual(manifest["depends"], ["l10n_do_payroll_tss"])
        module = self.env["ir.module.module"].search(
            [("name", "=", "l10n_do_payroll_profit_sharing")]
        )
        self.assertEqual(module.state, "installed")
