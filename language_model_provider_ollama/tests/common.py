# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of the acceptance tests of step 2a (spec crm_lead_suggestion):
the data of step 1 and the provider PO."""

from odoo import Command

from odoo.addons.language_model_provider.tests.common import LanguageModelCommon

CHAT_URL = "http://localhost:11434/api/chat"
VERSION_URL = "http://localhost:11434/api/version"
TAGS_URL = "http://localhost:11434/api/tags"

# R132: the schema the opportunity suggestions send.
SCHEMA_R132 = {
    "type": "object",
    "properties": {
        "next_step": {"type": "string"},
        "summary": {"type": "string"},
        "reply": {"type": "string"},
    },
    "required": ["next_step", "summary", "reply"],
    "additionalProperties": False,
}


def ollama_answer(content="Hola", **values):
    """An answer of R72 (stream off), with made-up figures."""
    answer = {
        "model": "llama3.2",
        "created_at": "2026-12-31T14:13:43.416799Z",
        "message": {"role": "assistant", "content": content},
        "done": True,
        "done_reason": "stop",
        "total_duration": 5191566416,
        "load_duration": 2154458,
        "prompt_eval_count": 26,
        "prompt_eval_duration": 38380900,
        "eval_count": 298,
        "eval_duration": 4799921000,
    }
    answer.update(values)
    return answer


class OllamaCommon(LanguageModelCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider", "language_model_provider_ollama"],
            ["es_ES"],
            overwrite=True,
        )
        cls.po = cls.env["language.model.provider"].create(
            {
                "name": "Servidor local",
                "kind": "ollama",
                "base_url": "http://localhost:11434/",
                "model_name": "llama3.2",
                "company_ids": [Command.set(cls.c1.ids)],
            }
        )
