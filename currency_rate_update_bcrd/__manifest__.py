# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Currency Rate Update: Banco Central de la República Dominicana",
    "summary": "Daily exchange rates from BCRD's published workbooks for OCA's "
    "currency rate updater",
    "version": "19.0.1.0.0",
    "category": "Financial Management/Configuration",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["currency_rate_update"],
    "external_dependencies": {"python": ["openpyxl"]},
    "data": [
        "data/ir_config_parameter.xml",
        "data/ir_cron.xml",
        "views/res_currency_rate_provider_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "currency_rate_update_bcrd/static/src/js/tours/currency_rate_update_bcrd_tour.esm.js",
        ],
    },
    "installable": True,
}
