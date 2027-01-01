# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Binance Pay for merchants",
    "summary": "Take online payments with a Binance Pay merchant account: orders, "
    "signed webhooks, payment states, refunds and an optional QR code page",
    "version": "19.0.1.1.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["payment"],
    "data": [
        "security/ir.model.access.csv",
        "views/payment_binance_templates.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "wizards/payment_provider_decision_wizard_views.xml",
        "data/payment_method_data.xml",
        "data/payment_provider_data.xml",
        "data/ir_cron.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "payment_binance_merchant/static/src/interactions/*.js",
        ],
        "web.assets_tests": [
            "payment_binance_merchant/static/tests/tours/*.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
