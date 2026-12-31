# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.language_model_provider.tests.common import fake_language_model


@tagged("post_install", "-at_install")
class TestInstall(TransactionCase):
    def test_40_off_after_installation(self):
        """R1, R2, R120 (test 40): after installation the suggestions are off,
        no user has the group, the module has no scheduled action, and the
        clean-up sends nothing."""
        company = self.env.ref("base.main_company")
        self.assertFalse(company.lead_suggestion_enabled)
        self.assertFalse(company.lead_suggestion_provider_id)
        self.assertFalse(company.lead_suggestion_disclosure)
        group = self.env.ref("crm_lead_suggestion.group_lead_suggestion_user")
        self.assertFalse(group.with_context(active_test=False).all_user_ids)
        crons = self.env["ir.model.data"].search(
            [("module", "=", "crm_lead_suggestion"), ("model", "=", "ir.cron")]
        )
        self.assertFalse(crons)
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

    def test_r120_defaults(self):
        """R120: the defaults of a company, existing or new."""
        main = self.env.ref("base.main_company")
        new = self.env["res.company"].create({"name": "Empresa Nueva Ejemplo"})
        for company in (main, new):
            self.assertEqual(
                set(company.lead_suggestion_field_ids.mapped("name")),
                {
                    "name",
                    "stage_id",
                    "expected_revenue",
                    "probability",
                    "priority",
                    "tag_ids",
                    "date_deadline",
                },
            )
            self.assertFalse(company.lead_suggestion_personal_field_ids)
            self.assertTrue(company.lead_suggestion_send_messages)
            self.assertEqual(company.lead_suggestion_max_messages, 10)
            self.assertEqual(company.lead_suggestion_max_message_chars, 2000)
            self.assertEqual(company.lead_suggestion_max_total_chars, 12000)
            self.assertFalse(company.lead_suggestion_include_notes)
            self.assertFalse(company.lead_suggestion_attachment_names)
            self.assertTrue(company.lead_suggestion_mask)
            self.assertTrue(company.lead_suggestion_mailing_optout)
            self.assertEqual(company.lead_suggestion_reuse_days, 30)
            self.assertFalse(company.lead_suggestion_allow_regenerate)
            self.assertEqual(company.lead_suggestion_default_reply_lang, "es")
            self.assertEqual(company.lead_suggestion_retention_days, 180)
            self.assertEqual(
                company.with_context(lang="en_US").lead_suggestion_disclosure_text,
                "This message was prepared with the help of an automated system "
                "and reviewed by a person before sending.",
            )
