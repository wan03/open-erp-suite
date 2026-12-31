# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import LanguageModelCommon, fake_language_model


@tagged("post_install", "-at_install")
class TestTours(LanguageModelCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider"], ["es_ES"], overwrite=True
        )

    def _es_user(self, login, name, groups, company):
        return new_test_user(
            self.env,
            login=login,
            name=name,
            groups=groups,
            lang="es_ES",
            tz="UTC",
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
        )

    def test_tour_settings_and_provider(self):
        """R10, R16, R30, R31, R32 (tour): the settings block and the provider
        form, in Spanish."""
        company = self.env.ref("base.main_company")
        user = self._es_user(
            "gerencia.prueba", "Gerencia Prueba", "base.group_system", company
        )
        # The groups of the standard administrator, so that settings fields that
        # other installed modules restrict to their own managers can be saved.
        user.group_ids |= self.env.ref("base.user_admin").group_ids
        self.assertFalse(company.language_model_enabled)
        with fake_language_model() as fake:
            fake.answer("ok")
            self.start_tour(
                "/odoo/action-base_setup.action_general_configuration",
                "language_model_provider_settings_tour",
                login=user.login,
            )
        self.assertEqual(fake.connection_tests, 1)
        self.assertEqual(fake.requests, [])
        self.assertTrue(company.language_model_enabled)
        self.assertEqual(company.language_model_personal_data_basis, "relationship")
        choice = self.env["language.model.legal.choice"].search(
            [("company_id", "=", company.id)]
        )
        self.assertEqual(choice.user_id, user)
        provider = self.env["language.model.provider"].search(
            [("name", "=", "Servidor de prueba")]
        )
        self.assertEqual(provider.kind, "fake")
        self.assertEqual(provider.model_name, "modelo-prueba")
        log = self.env["language.model.request"].search(
            [("provider_id", "=", provider.id)]
        )
        self.assertEqual(log.purpose, "connection_test")
        self.assertEqual(log.status, "ok")

    def test_tour_partner_consent(self):
        """R33, R34 (tour): consent and exclusion on a contact."""
        user = self._es_user(
            "gerencia.prueba",
            "Gerencia Prueba",
            "base.group_user,base.group_partner_manager",
            self.c1,
        )
        self.start_tour(
            f"/odoo/res.partner/{self.p1.id}",
            "language_model_provider_partner_tour",
            login=user.login,
        )
        self.assertFalse(self.p1.language_model_consent_date)
        self.assertTrue(self.p1.language_model_excluded)
        self.assertTrue(self.c1._language_model_partner_block(self.p1, self.pf))

    def test_tour_request_log(self):
        """R54 (tour): the log's filters and pivot."""
        user = self._es_user(
            "gestor.prueba",
            "Gestor Prueba",
            "base.group_user,language_model_provider.group_language_model_manager",
            self.c1,
        )
        now = self.env.cr.now()
        self.make_log(now, user=self.u1, input_tokens=100, output_tokens=20)
        self.make_log(now, user=self.u1, status="cache", sent=False)
        self.make_log(now, user=self.u2, status="error", error_kind="server")
        self.make_log(now, user=self.u1, company=self.c2)
        self.start_tour(
            "/odoo/action-language_model_provider.language_model_request_action",
            "language_model_provider_log_tour",
            login=user.login,
        )
