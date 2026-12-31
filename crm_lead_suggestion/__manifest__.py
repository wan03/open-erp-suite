# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Suggestions on Opportunities",
    "summary": "A next step, a summary and a draft reply on opportunities, from a "
    "language model the business chooses; a person reviews and sends",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "crm",
        "language_model_provider",
    ],
    "data": [
        "security/crm_lead_suggestion_security.xml",
        "security/ir.model.access.csv",
        "views/crm_lead_suggestion_views.xml",
        "views/crm_lead_views.xml",
        "views/res_config_settings_views.xml",
        "wizards/crm_lead_suggestion_preview_views.xml",
        "wizards/crm_lead_suggestion_feedback_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "crm_lead_suggestion/static/tests/tours/*.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
