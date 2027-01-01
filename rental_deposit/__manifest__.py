# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Rental deposits",
    "summary": "Security deposits for rental orders: rules, requests, payment by "
    "any enabled method, the liability account, blocks, receipts and settlement",
    "version": "19.0.1.0.0",
    "category": "Rental",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["rental_return", "account_payment"],
    "data": [
        "security/rental_deposit_security.xml",
        "security/ir.model.access.csv",
        "data/ir_cron_data.xml",
        "report/rental_deposit_reports.xml",
        "report/rental_deposit_templates.xml",
        "data/mail_template_data.xml",
        "wizards/rental_deposit_register_wizard_views.xml",
        "wizards/rental_deposit_settle_wizard_views.xml",
        "wizards/rental_deposit_override_wizard_views.xml",
        "wizards/rental_deposit_account_wizard_views.xml",
        "views/rental_deposit_views.xml",
        "views/sale_order_views.xml",
        "views/sale_rental_views.xml",
        "views/product_views.xml",
        "views/res_partner_views.xml",
        "views/account_views.xml",
        "views/res_config_settings_views.xml",
        "views/sale_portal_templates.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "rental_deposit/static/tests/tours/*.esm.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
