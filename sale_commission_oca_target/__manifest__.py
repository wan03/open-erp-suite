# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Commission target plans",
    "summary": "Pay agents and sales teams by how much of a period target they "
    "reach, through a payout curve, and settle it with OCA commissions",
    "version": "19.0.1.0.0",
    "category": "Sales Management",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["sale_commission_oca"],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/commission_data.xml",
        "data/ir_cron_data.xml",
        "views/commission_target_plan_views.xml",
        "views/commission_target_result_views.xml",
        "views/commission_settlement_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "sale_commission_oca_target/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
