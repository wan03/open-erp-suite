# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Language Model Providers",
    "summary": "Language models the business chooses: providers, legal choices, "
    "contact exclusion and consent, masking, a request log without content and "
    "monthly limits",
    "version": "19.0.1.0.0",
    "category": "Hidden/Tools",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "base_setup",
        "mail",
    ],
    "data": [
        "security/language_model_provider_security.xml",
        "security/ir.model.access.csv",
        "views/language_model_provider_views.xml",
        "views/language_model_request_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "language_model_provider/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
