# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec section 1 and F: the module installs itself when l10n_do_ecf,
rental_late_fee and rental_deposit are installed."""

from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestModule(TransactionCase):
    def test_auto_install(self):
        """Section F: auto_install on exactly the three modules."""
        manifest = get_manifest("l10n_do_ecf_rental")
        self.assertEqual(
            set(manifest["depends"]),
            {"l10n_do_ecf", "rental_late_fee", "rental_deposit"},
        )
        self.assertTrue(manifest["auto_install"])
        module = self.env["ir.module.module"].search(
            [("name", "=", "l10n_do_ecf_rental")]
        )
        self.assertTrue(module.auto_install)
        self.assertEqual(module.state, "installed")
