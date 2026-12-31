# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "BTCPay setup: connection test, legal choices and guide",
    "summary": "Connection test of a BTCPay provider with a diagnosis per check, "
    "setup checklist and guide, legal and tax choices, gate before going live",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["payment_btcpay_coins"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "wizards/payment_btcpay_policy_choice_wizard_views.xml",
        "views/payment_btcpay_policy_choice_views.xml",
        "wizards/payment_btcpay_setup_guide_views.xml",
        "views/setup_guide_templates.xml",
        "views/payment_provider_views.xml",
        "views/payment_form_templates.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_btcpay_setup/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
