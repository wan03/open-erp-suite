# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Website - Business data for search engines",
    "summary": "Describe the business to search engines with schema.org "
    "structured data on the home page",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["website"],
    "data": [
        "security/ir.model.access.csv",
        "views/website_business_hours_views.xml",
        "views/res_config_settings_views.xml",
        "views/website_templates.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "website_seo_structured_data/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
