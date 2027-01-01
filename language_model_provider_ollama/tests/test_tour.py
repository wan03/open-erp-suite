# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import TAGS_URL, VERSION_URL, OllamaCommon
from .fake_server import fake_http_server


@tagged("post_install", "-at_install")
class TestTour(OllamaCommon, HttpCase):
    def test_tour_ollama_provider(self):
        """R70, R74, R16 (tour): an administrator (Spanish) adds an Ollama
        provider: the kind's defaults, no key field, the extra fields, and a
        connection test against the fake server."""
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
            server.add("GET", VERSION_URL, body={"version": "0.5.1"})
            server.add(
                "GET",
                TAGS_URL,
                body={
                    "models": [{"name": "llama3.2:latest", "model": "llama3.2:latest"}]
                },
            )
            self.start_tour(
                "/odoo/action-language_model_provider.language_model_provider_action",
                "language_model_provider_ollama_tour",
                login=user.login,
            )
        provider = self.env["language.model.provider"].search(
            [("name", "=", "Servidor de la oficina")]
        )
        self.assertEqual(provider.kind, "ollama")
        self.assertEqual(provider.sudo().base_url, "http://localhost:11434")
        self.assertEqual(provider.location, "on_premises")
        self.assertEqual(provider.ollama_keep_alive, "5m")
        self.assertFalse(provider.sudo().api_key)
        self.assertEqual(len(server.calls), 2)
        log = (
            self.env["language.model.request"]
            .sudo()
            .search([("provider_id", "=", provider.id)])
        )
        self.assertEqual((log.purpose, log.status), ("connection_test", "ok"))
