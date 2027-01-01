# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from .common import fake_language_model


@tagged("post_install", "-at_install")
class TestInstall(TransactionCase):
    def test_01_nothing_on_after_install(self):
        """Test 1 (R1, R2, R30): after installation language models are off for
        the main company, there is no provider and no scheduled action of the
        module, and the clean-up run sends nothing."""
        self.assertFalse(self.env.ref("base.main_company").language_model_enabled)
        self.assertFalse(
            self.env["res.company"].search([("language_model_enabled", "=", True)])
        )
        Provider = self.env["language.model.provider"].with_context(active_test=False)
        self.assertEqual(Provider.search_count([]), 0)
        self.assertFalse(
            self.env["ir.model.data"].search(
                [("module", "=", "language_model_provider"), ("model", "=", "ir.cron")]
            )
        )
        self.assertFalse(
            self.env["ir.cron"]
            .with_context(active_test=False)
            .search(
                [
                    (
                        "model_id.model",
                        "in",
                        [
                            "language.model.provider",
                            "language.model.request",
                            "language.model.legal.choice",
                        ],
                    )
                ]
            )
        )
        cron = self.env.ref("base.autovacuum_job")
        Cron = type(self.env["ir.cron"])
        with (
            fake_language_model() as fake,
            patch.object(Cron, "_commit_progress", lambda *a, **k: float("inf")),
            # Some clean-up methods of other modules commit; a test cannot.
            patch.object(self.env.cr, "commit", lambda: None),
        ):
            self.env["ir.autovacuum"].with_context(
                cron_id=cron.id
            )._run_vacuum_cleaner()
        self.assertEqual(fake.requests, [])
