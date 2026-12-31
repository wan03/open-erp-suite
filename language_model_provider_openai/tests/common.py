# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of the acceptance tests of step 2b (spec crm_lead_suggestion):
the data of step 1 and the provider PH."""

from odoo import Command

from odoo.addons.language_model_provider.tests.common import LanguageModelCommon

BASE = "https://api.ejemplo.test/v1"
CHAT_URL = f"{BASE}/chat/completions"
MODELS_URL = f"{BASE}/models"
KEY = "sk-prueba-123"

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


def openai_answer(content="Hola", finish_reason="stop", usage=True, **message):
    """An answer of R92, with made-up values."""
    msg = {"role": "assistant", "content": content, "refusal": None}
    msg.update(message)
    answer = {
        "id": "chatcmpl-prueba-1",
        "object": "chat.completion",
        "created": 1798725600,
        "model": "modelo-prueba",
        "choices": [
            {
                "index": 0,
                "message": msg,
                "logprobs": None,
                "finish_reason": finish_reason,
            }
        ],
    }
    if usage:
        answer["usage"] = {
            "prompt_tokens": 812,
            "completion_tokens": 154,
            "total_tokens": 966,
        }
    return answer


class OpenAICommon(LanguageModelCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider", "language_model_provider_openai"],
            ["es_ES"],
            overwrite=True,
        )
        cls.as_admin(cls.c1).write({"language_model_transfer_basis": "precontractual"})
        cls.ph = cls.env["language.model.provider"].create(
            {
                "name": "Servicio de pago",
                "kind": "openai",
                "base_url": f"{BASE}/",
                "model_name": "modelo-prueba",
                "api_key": KEY,
                "company_ids": [Command.set(cls.c1.ids)],
            }
        )
