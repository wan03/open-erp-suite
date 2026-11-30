# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Website Lead Capture",
    "summary": "Website forms that tag leads, keep their campaign source, record "
    "marketing consent and stop spam bots",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "website_crm",
        "mass_mailing",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_model_data.xml",
        "views/crm_lead_views.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_crm_lead_capture/static/src/interactions/*.js",
        ],
        "website.website_builder_assets": [
            "website_crm_lead_capture/static/src/website_builder/*",
        ],
        "web.assets_tests": [
            "website_crm_lead_capture/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
