# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import MODELS_URL, OpenAICommon
from .fake_server import fake_http_server

TOUR_KEY = "sk-tour-456"


@tagged("post_install", "-at_install")
class TestTour(OpenAICommon, HttpCase):
    def test_tour_openai_provider(self):
        """R90, R96, R95, R10, R16 (tour): an administrator (Spanish) adds a
        provider of an OpenAI-compatible service: the kind's defaults and
        fields, a key that is never shown back, and a connection test against
        the fake server."""
        company = self.env.ref("base.main_company")
        user = new_test_user(
            self.env,
            login="gerencia.prueba",
            name="Gerencia Prueba",
            groups="base.group_system",
            lang="es_ES",
            tz="UTC",
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
        )
        with fake_http_server() as server:
            server.add(
                "GET",
                MODELS_URL,
                body={
                    "object": "list",
                    "data": [{"id": "modelo-prueba", "object": "model"}],
                },
            )
            self.start_tour(
                "/odoo/action-language_model_provider.language_model_provider_action",
                "language_model_provider_openai_tour",
                login=user.login,
            )
        provider = self.env["language.model.provider"].search(
            [("name", "=", "Servicio en la nube")]
        )
        self.assertEqual(provider.kind, "openai")
        self.assertEqual(provider.sudo().base_url, "https://api.ejemplo.test/v1")
        self.assertEqual(provider.location, "abroad")
        self.assertEqual(provider.sudo().api_key, TOUR_KEY)
        self.assertEqual(provider.openai_token_field, "max_tokens")
        self.assertEqual(len(server.calls), 1)
        self.assertEqual(
            server.calls[0]["headers"]["Authorization"], f"Bearer {TOUR_KEY}"
        )
        log = (
            self.env["language.model.request"]
            .sudo()
            .search([("provider_id", "=", provider.id)])
        )
        self.assertEqual((log.purpose, log.status), ("connection_test", "ok"))
