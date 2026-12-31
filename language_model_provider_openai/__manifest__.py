# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Language Model Providers: OpenAI-compatible services",
    "summary": "Paid hosted language models through the OpenAI-compatible "
    "Chat Completions API, with the business's own key",
    "version": "19.0.1.0.0",
    "category": "Hidden/Tools",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "language_model_provider",
    ],
    "data": [
        "views/language_model_provider_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "language_model_provider_openai/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
