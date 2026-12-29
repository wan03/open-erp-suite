# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contract recurring revenue report",
    "summary": "Monthly recurring revenue of customer contracts, with new, expansion, "
    "reactivation, contraction and churn",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["contract"],
    "data": [
        "security/ir.model.access.csv",
        "security/contract_revenue_security.xml",
        "data/ir_cron.xml",
        "views/contract_revenue_month_views.xml",
        "views/contract_revenue_summary_views.xml",
        "views/contract_contract_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "contract_revenue_report/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
