# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Rental late fees",
    "summary": "Late-return fee policies by company, category and product, "
    "fees computed at each return, shown before they are charged, and waivers",
    "version": "19.0.1.0.0",
    "category": "Rental",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["rental_return"],
    "data": [
        "security/rental_late_fee_security.xml",
        "security/ir.model.access.csv",
        "views/rental_late_fee_policy_views.xml",
        "views/product_views.xml",
        "views/sale_rental_views.xml",
        "views/rental_charge_views.xml",
        "views/sale_order_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "wizards/rental_return_wizard_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "rental_late_fee/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
