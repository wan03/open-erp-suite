# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Rental returns",
    "summary": "Due moments, returns, overdue rentals and reminders, damaged and "
    "lost items, rental charges and their invoices, legal settings",
    "version": "19.0.1.0.2",
    "category": "Rental",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["rental_base"],
    "data": [
        "security/rental_return_security.xml",
        "security/ir.model.access.csv",
        "data/ir_cron_data.xml",
        "data/mail_template_data.xml",
        "wizards/rental_return_wizard_views.xml",
        "wizards/rental_charge_waive_wizard_views.xml",
        "wizards/rental_extend_wizard_views.xml",
        "wizards/rental_legal_settings_wizard_views.xml",
        "views/rental_charge_views.xml",
        "views/rental_loss_views.xml",
        "views/rental_reminder_views.xml",
        "views/rental_legal_choice_views.xml",
        "views/sale_rental_views.xml",
        "views/sale_order_views.xml",
        "views/account_move_views.xml",
        "views/stock_warehouse_views.xml",
        "views/product_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "report/sale_order_report.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "rental_return/static/tests/tours/*.esm.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
